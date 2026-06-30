"""Shared constants, regexes, and settings for the moyun-agent agent."""

from __future__ import annotations

import re
from pathlib import Path

# --- API / model defaults ---
DEFAULT_BASE_URL = "https://api.siliconflow.cn/v1"
DEFAULT_MODEL = "nex-agi/Nex-N2-Pro"
"""
    这里可以进行扩展,支持多种,后续GUI继续探讨
"""

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"

# --- Interactive commands ---
HELP_DETAILS = "\n".join(
    [
        "Commands:",
        "/help    Show this help message.",
        "/memory  Show working memory.",
        "/session Show the current session file path.",
        "/reset   Clear history and working memory.",
        "/exit    Exit the agent.",
    ]
)

# --- Size / step limits ---
MAX_TOOL_OUTPUT = 400000
MAX_STORED_RESULT = 2000  # Max chars stored in history per tool result
MAX_HISTORY = 150000
# Context compression: when estimated tokens in history exceed this, summarize
COMPRESS_TOKEN_THRESHOLD = 50000
# Keep at most this many recent raw history entries after compression
KEEP_RECENT_ENTRIES = 20
# Max chars for the compressed context summary
MAX_COMPRESSED_CONTEXT = 4000
MAX_STATUS_CHARS = 5000
MAX_MEMORY_CHARS = 100000
MAX_WEB_BYTES = 500_000
MAX_WEB_TEXT = 50000
DEFAULT_WEB_TIMEOUT = 20

NETWORK_USER_AGENT = (
    "Mozilla/5.0 (compatible; moyun-agent/1.0; +https://example.invalid)"
)

# --- Model pricing (per 1K tokens, in USD) ---
# Format: {model_prefix: (input_price_per_1k, output_price_per_1k)}
MODEL_PRICING = {
    "deepseek-chat": (0.00014, 0.00028),
    "deepseek-coder": (0.00014, 0.00028),
    "deepseek-r1": (0.00055, 0.00219),
    "deepseek-reasoner": (0.00055, 0.00219),
    "glm-4": (0.00014, 0.00014),
    "glm-4-flash": (0.0, 0.0),
    "glm-4-air": (0.00007, 0.00007),
    "nex-n2-pro": (0.00014, 0.00028),
    "nex-agi": (0.00014, 0.00028),
    "qwen": (0.00014, 0.00028),
    "gpt-4o": (0.0025, 0.01),
    "gpt-4": (0.03, 0.06),
    "gpt-3.5": (0.0005, 0.0015),
    "claude-3-opus": (0.015, 0.075),
    "claude-3-sonnet": (0.003, 0.015),
    "claude-3-haiku": (0.00025, 0.00125),
}


def estimate_cost(model: str, input_tokens: int, output_tokens: int, cached_tokens: int = 0) -> float:
    """Estimate cost in USD based on model and token counts.

    Cached tokens (from prefix cache hits) are charged at 10% of the normal
    input price, matching DeepSeek / OpenAI cache-read pricing.
    """
    model_lower = model.lower()
    for prefix, (input_price, output_price) in MODEL_PRICING.items():
        if prefix in model_lower:
            fresh_input = max(0, input_tokens - cached_tokens)
            cache_cost = cached_tokens * input_price * 0.1 / 1000
            input_cost = fresh_input * input_price / 1000
            output_cost = output_tokens * output_price / 1000
            return input_cost + cache_cost + output_cost
    # Default: assume $0.001/1K input, $0.002/1K output
    fresh_input = max(0, input_tokens - cached_tokens)
    return (fresh_input * 0.000001) + (cached_tokens * 0.0000001) + (output_tokens * 0.000002)

# --- Filesystem-ignore set ---
IGNORED_PATH_NAMES = {
    ".git",
    ".moyun-agent",
    ".pytest_cache",
    ".ruff_cache",
    "__pycache__",
    ".venv",
    "venv",
    "node_modules",
}

# --- Frontmatter / memory ---
FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n?", re.DOTALL)
MEMORY_INSTRUCTION_PROMPT = (
    "Codebase and user instructions are shown below. Be sure to adhere to these "
    "instructions. IMPORTANT: These instructions OVERRIDE any default behavior "
    "and you MUST follow them exactly as written."
)


# --- Thinking mode detection ---
# Models known to handle enable_thinking well (reasoning/CoT trained)
_THINKING_MODEL_PATTERNS = (
    "qwq", "nex-n2", "nex-agi", "deepseek-r1", "deepseek-reasoner",
)


def supports_thinking(model: str) -> bool:
    """Check if a model name suggests it supports thinking/reasoning mode."""
    lower = model.lower()
    return any(p in lower for p in _THINKING_MODEL_PATTERNS)
