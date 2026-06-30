# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec for the Coding Agent FastAPI backend sidecar.

Usage:
    cd server
    pyinstaller server.spec

Output: server/dist/server.exe
"""
import os

block_cipher = None

# Resolve project root (parent of server/)
PROJECT_ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

a = Analysis(
    ["server_entry.py"],
    pathex=["."],
    binaries=[],
    datas=[
        # Bundle the core agent module
        (os.path.join(PROJECT_ROOT, "core"), "core"),
        # Bundle the built frontend (FastAPI serves it via StaticFiles)
        (os.path.join(PROJECT_ROOT, "web", "dist"), "web/dist"),
        # Bundle server modules (main.py, api.py, runner.py, ws.py)
        ("main.py", "."),
        ("api.py", "."),
        ("runner.py", "."),
        ("ws.py", "."),
    ],
    hiddenimports=[
        # uvicorn internals that PyInstaller can't detect automatically
        "uvicorn.logging",
        "uvicorn.loops",
        "uvicorn.loops.auto",
        "uvicorn.protocols",
        "uvicorn.protocols.http",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.http.h11_impl",
        "uvicorn.protocols.http.httptools_impl",
        "uvicorn.protocols.websockets",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.protocols.websockets.wsproto_impl",
        "uvicorn.protocols.websockets.websockets_impl",
        "uvicorn.lifespan",
        "uvicorn.lifespan.on",
        # FastAPI / Starlette middleware
        "fastapi.middleware",
        "fastapi.middleware.cors",
        "starlette.middleware",
        "starlette.middleware.cors",
        "starlette.responses",
        "starlette.routing",
        "starlette.websockets",
        # openai SDK
        "openai",
        "openai._streaming",
        "openai._models",
        # websockets
        "websockets",
        "websockets.legacy",
        "websockets.legacy.server",
        # dotenv
        "dotenv",
        # misc
        "h11",
        "httptools",
        "anyio",
        "anyio._backends",
        "anyio._backends._asyncio",
        "multipart",
        "python_multipart",
        "email_validator",
        # pkg_resources needs jaraco (setuptools dependency)
        "jaraco.text",
        "jaraco.functools",
        "jaraco.context",
        "jaraco",
        "more_itertools",
    ],
    hookspath=["hooks"],
    hooksconfig={},
    runtime_hooks=["hook_runtime.py"],
    excludes=[
        # Heavy ML frameworks (NOT needed)
        "torch", "torchvision", "torchaudio", "torchtext",
        "tensorflow", "tensorflow_intel", "tensorflow_estimator",
        "tf_keras", "keras",
        "paddle", "paddlepaddle",
        "onnx", "onnxruntime",
        "sklearn", "scikit-learn", "scikit_learn",
        "xgboost", "lightgbm", "catboost",
        # Heavy data-science (NOT needed)
        "numpy", "pandas", "scipy", "matplotlib", "seaborn",
        "statsmodels", "sympy", "networkx",
        # Image/media (NOT needed)
        "PIL", "Pillow", "cv2", "opencv-python", "imageio",
        "pygame", "pyglet",
        # GUI frameworks (NOT needed)
        "tkinter", "PySide6", "PySide2", "PyQt5", "PyQt6",
        "wx", "kivy",
        # Notebook / IDE
        "IPython", "ipykernel", "jupyter", "notebook", "nbformat",
        # Other heavy packages
        "pyspark", "dask", "ray", "distributed",
        "faiss", "faiss_cpu",
        "pyarrow", "fastparquet",
        "transformers", "diffusers", "accelerate",
        "spacy", "nltk", "gensim",
        "llvmlite", "numba",
        "h5py", "tables",
        "bokeh", "plotly", "dash",
        "sphinx", "pytest",
        "pip", "wheel", "distutils",
        "_tkinter",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="server",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
