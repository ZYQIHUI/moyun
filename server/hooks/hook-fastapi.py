"""PyInstaller build-time hook: collect all of fastapi + starlette."""
from PyInstaller.utils.hooks import collect_all, collect_submodules

datas, binaries, hiddenimports = collect_all("fastapi")

# Also collect starlette submodules
starlette_hidden = collect_submodules("starlette")
hiddenimports.extend(starlette_hidden)
