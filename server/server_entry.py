"""Entry point for PyInstaller sidecar bundle.

When packaged, this exe bundles core/ and web/dist/ and starts
uvicorn serving the FastAPI app on port 8000.
"""
import os
import sys

if getattr(sys, "frozen", False):
    # PyInstaller onefile: bundled data extracted to _MEIPASS
    base_dir = sys._MEIPASS
    # Directory where the .exe itself lives (for .env, session data, etc.)
    exe_dir = os.path.dirname(sys.executable)
    sys.path.insert(0, base_dir)
    os.chdir(exe_dir)
else:
    # Development: running from server/ directory directly
    base_dir = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, base_dir)

# Load environment variables
try:
    from dotenv import load_dotenv

    # Search for .env in multiple locations
    env_candidates = []
    if getattr(sys, "frozen", False):
        env_candidates.append(os.path.join(os.path.dirname(sys.executable), ".env"))
        env_candidates.append(os.path.join(os.path.dirname(sys.executable), "..", ".env"))
        env_candidates.append(os.path.join(os.path.dirname(sys.executable), "..", "..", ".env"))
        env_candidates.append(os.path.join(os.getcwd(), ".env"))
    else:
        env_candidates.append(os.path.join(os.path.dirname(base_dir), ".env"))
        env_candidates.append(os.path.join(base_dir, ".env"))

    for env_path in env_candidates:
        env_path = os.path.normpath(env_path)
        if os.path.exists(env_path):
            load_dotenv(env_path, override=True)
            print(f"[sidecar] Loaded .env from {env_path}")
            break
    else:
        print("[sidecar] WARNING: .env not found in any searched location")
        print(f"[sidecar] sys.executable = {sys.executable}")
        print(f"[sidecar] cwd = {os.getcwd()}")
except ImportError:
    pass  # python-dotenv not installed, rely on env vars

# Start the server
import uvicorn

port = int(os.environ.get("SERVER_PORT", "8000"))
uvicorn.run("main:app", host="127.0.0.1", port=port, log_level="info")
