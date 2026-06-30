"""Moyun Coding Agent -- CLI entry point.

All implementation modules live under `core/` so they can be maintained
and tested independently.
"""

from __future__ import annotations

from core.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
