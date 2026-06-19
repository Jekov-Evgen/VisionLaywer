"use strict";
const { app, BrowserWindow } = require("electron");
const { spawn } = require("child_process");
const http = require("http");
const path = require("path");
const fs = require("fs");

const PORT = process.env.VL_PORT || "8765";
const HOST = "127.0.0.1";
const BASE = `http://${HOST}:${PORT}`;

let backend = null;
let win = null;

// Спавнить бекенд: у запакованому застосунку — бінар PyInstaller з resources,
// у режимі розробки — python -m app.server з кореня проєкту.
function startBackend() {
  const env = { ...process.env, VL_HOST: HOST, VL_PORT: PORT };

  if (app.isPackaged) {
    const res = process.resourcesPath;
    const exe = process.platform === "win32" ? "backend/server.exe" : "backend/server";
    const bin = path.join(res, exe);
    env.VL_CHROMA_DIR = path.join(res, "chroma_db");
    backend = spawn(bin, [], { env, cwd: res });
  } else {
    const root = path.resolve(__dirname, "..");
    const py =
      process.env.VL_PYTHON ||
      path.join(
        root,
        ".venv",
        process.platform === "win32" ? "Scripts/python.exe" : "bin/python"
      );
    env.PYTHONPATH = path.join(root, "src");
    backend = spawn(py, ["-m", "app.server"], { env, cwd: root });
  }

  backend.stdout.on("data", (d) => process.stdout.write(`[backend] ${d}`));
  backend.stderr.on("data", (d) => process.stderr.write(`[backend] ${d}`));
  backend.on("exit", (code) => console.log(`backend exited: ${code}`));
}

function waitForBackend(retries = 60) {
  return new Promise((resolve, reject) => {
    const tryOnce = (n) => {
      http
        .get(`${BASE}/api/health`, (r) => {
          if (r.statusCode === 200) resolve();
          else retry(n);
        })
        .on("error", () => retry(n));
    };
    const retry = (n) => {
      if (n <= 0) return reject(new Error("backend not ready"));
      setTimeout(() => tryOnce(n - 1), 500);
    };
    tryOnce(retries);
  });
}

function createWindow() {
  win = new BrowserWindow({
    width: 1000,
    height: 760,
    minWidth: 720,
    minHeight: 540,
    backgroundColor: "#0f1115",
    title: "VisionLawyer",
    webPreferences: { contextIsolation: true },
  });
  const loading = path.join(__dirname, "loading.html");
  if (fs.existsSync(loading)) win.loadFile(loading);

  waitForBackend()
    .then(() => win.loadURL(BASE))
    .catch((e) => {
      console.error(e);
      win.loadURL(
        "data:text/html;charset=utf-8," +
          encodeURIComponent(
            "<body style='background:#0f1115;color:#e7e9ee;font-family:sans-serif;padding:40px'>" +
              "<h2>Не вдалося запустити бекенд</h2><p>Перевірте Python-оточення та індекс.</p></body>"
          )
      );
    });
}

app.whenReady().then(() => {
  startBackend();
  createWindow();
  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on("window-all-closed", () => {
  if (backend) backend.kill();
  if (process.platform !== "darwin") app.quit();
});

app.on("before-quit", () => {
  if (backend) backend.kill();
});
