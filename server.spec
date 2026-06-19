# -*- mode: python ; coding: utf-8 -*-
# Збірка бекенду VisionLawyer у standalone-бінар (onefile).
# Запуск:  pyinstaller server.spec --distpath dist/backend --clean -y
from PyInstaller.utils.hooks import collect_all, collect_submodules

datas = [
    ('app/web', 'web'),     # статика чату
    ('.env', '.'),          # ключ OPENAIAPI
]
binaries = []
hiddenimports = []

# Пакети, які PyInstaller погано підхоплює автоматично — збираємо повністю.
# certifi — КРИТИЧНО: без CA-сертифікатів HTTPS-виклики до OpenAI падають у запакованому .exe.
for pkg in ('chromadb', 'onnxruntime', 'tokenizers', 'tiktoken', 'tiktoken_ext',
            'certifi', 'openai', 'httpx', 'httpcore'):
    try:
        d, b, h = collect_all(pkg)
        datas += d; binaries += b; hiddenimports += h
    except Exception:
        pass

# uvicorn / fastapi / наш код
hiddenimports += collect_submodules('uvicorn')
hiddenimports += [
    'certifi', 'openai', 'httpx', 'httpcore', 'h11', 'anyio', 'sniffio',
    'app.server',
    'visionlawyer', 'visionlawyer.config', 'visionlawyer.rag',
    'visionlawyer.retriever', 'visionlawyer.store',
    'visionlawyer.embeddings', 'visionlawyer.parsing', 'visionlawyer.chunking',
]

a = Analysis(
    ['app/server.py'],
    pathex=['src', '.'],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter'],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='server',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
)
