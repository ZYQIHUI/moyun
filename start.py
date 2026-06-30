"""Unified launcher: starts FastAPI server + Vite web dev server concurrently.

Usage:
    python start.py          # Dev mode: server(8000) + web(3000)
    python start.py --prod   # Prod mode: build web, then serve on 8000 only
"""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SERVER_DIR = ROOT / "server"
WEB_DIR = ROOT / "web"

SERVER_HOST = "0.0.0.0"
SERVER_PORT = 8000
WEB_PORT = 3000


def start_server():
    """Start the FastAPI backend via uvicorn."""
    return subprocess.Popen(
        [
            sys.executable, "-m", "uvicorn",
            "main:app",
            "--host", SERVER_HOST,
            "--port", str(SERVER_PORT),
            "--reload",
            "--reload-dir", str(SERVER_DIR),
            "--reload-dir", str(ROOT / "core"),
        ],
        cwd=str(SERVER_DIR),
        env={**os.environ},
    )


def start_web_dev():
    """Start the Vite frontend dev server."""
    cmd = "npm run dev"
    if sys.platform == "win32":
        return subprocess.Popen(cmd, shell=True, cwd=str(WEB_DIR))
    return subprocess.Popen(cmd.split(), cwd=str(WEB_DIR))


def build_web():
    """Build the frontend for production."""
    print("[start] Building web for production...")
    cmd = "npm run build"
    if sys.platform == "win32":
        result = subprocess.run(cmd, shell=True, cwd=str(WEB_DIR))
    else:
        result = subprocess.run(cmd.split(), cwd=str(WEB_DIR))
    if result.returncode != 0:
        print("[start] Web build failed!")
        sys.exit(1)
    print("[start] Web build complete → web/dist/")


def main():
    parser = argparse.ArgumentParser(description="Moyun Coding Agent launcher")
    parser.add_argument(
        "--prod", action="store_true",
        help="Production mode: build web, serve static via backend only",
    )
    parser.add_argument(
        "--no-web", action="store_true",
        help="Skip starting the web dev server (server only)",
    )
    args = parser.parse_args()

    processes: list[subprocess.Popen] = []

    def shutdown(signum=None, frame=None):
        print("\n[start] Shutting down...")
        for p in processes:
            if p.poll() is None:
                p.terminate()
        for p in processes:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
        print("[start] Done.")
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    if args.prod:
        build_web()
        print(f"[start] Production server: http://localhost:{SERVER_PORT}")
        server = start_server()
        processes.append(server)
        server.wait()
    else:
        print(f"[start] Server:  http://localhost:{SERVER_PORT}")
        if not args.no_web:
            print(f"[start] Web:     http://localhost:{WEB_PORT}")
        print("[start] Press Ctrl+C to stop.\n")

        server = start_server()
        processes.append(server)

        if not args.no_web:
            time.sleep(1)
            web = start_web_dev()
            processes.append(web)

        try:
            while True:
                if server.poll() is not None:
                    print("[start] Server exited unexpectedly.")
                    break
                time.sleep(1)
        finally:
            shutdown()


if __name__ == "__main__":
    main()
