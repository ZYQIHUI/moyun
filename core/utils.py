"""Small utility helpers shared across the agent."""

from __future__ import annotations

from typing import Any

from dotenv import load_dotenv

from .config import ENV_FILE, MAX_TOOL_OUTPUT


def init_env() -> None:
    """Load environment variables from the .env file."""
    if load_dotenv is not None:
        load_dotenv(dotenv_path=ENV_FILE)


def clip(text: Any, limit: int = MAX_TOOL_OUTPUT) -> str:
    """Truncate a string to *limit* characters, appending a truncation notice."""
    text = str(text).strip()
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + f"\n...[truncated {len(text) - limit} chars]"
