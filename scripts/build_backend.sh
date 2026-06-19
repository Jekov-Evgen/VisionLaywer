#!/usr/bin/env bash
# Збирає бекенд у standalone-бінар через PyInstaller -> dist/backend/server
# Потім desktop/ пакується electron-builder'ом, який кладе цей бінар у resources.
set -euo pipefail
cd "$(dirname "$0")/.."

.venv/bin/pip install -q pyinstaller

.venv/bin/pyinstaller \
  --name server \
  --distpath dist/backend \
  --workpath build/pyinstaller \
  --specpath build \
  --onedir --noconfirm --clean \
  --paths src \
  --collect-all chromadb \
  --collect-all onnxruntime \
  --collect-all tiktoken_ext \
  --hidden-import app.server \
  app/server.py

echo "Готово: dist/backend/server"
