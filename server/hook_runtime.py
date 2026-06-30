"""PyInstaller runtime hook: fix PROJECT_ROOT for frozen app."""
import os
import sys

if getattr(sys, "frozen", False):
    # In onefile mode, sys._MEIPASS is where bundled data was extracted
    meipass = sys._MEIPASS
    # Set PROJECT_ROOT env var so main.py can use it
    os.environ["_FROZEN_PROJECT_ROOT"] = meipass
    # Also set working directory to exe location (for session files, etc.)
    exe_dir = os.path.dirname(sys.executable)
    os.chdir(exe_dir)
