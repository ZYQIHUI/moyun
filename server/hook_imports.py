"""PyInstaller runtime hook to ensure all required modules are importable."""
import importlib

# Force import critical modules that PyInstaller misses
modules_to_import = [
    "fastapi.middleware.cors",
    "starlette.middleware.cors",
    "starlette.responses",
    "starlette.routing",
    "starlette.websockets",
    "websockets.legacy.server",
]

for mod in modules_to_import:
    try:
        importlib.import_module(mod)
    except ImportError as e:
        print(f"[hook] WARNING: Could not import {mod}: {e}")
