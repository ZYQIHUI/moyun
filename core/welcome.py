"""Welcome / banner rendering for the moyun-agent CLI."""

from __future__ import annotations

import re


def build_welcome(agent, model: str, endpoint: str) -> str:
    """Render the ASCII-art welcome banner with workspace and session info."""
    RESET = "\033[0m"
    BOLD = "\033[1m"

    FG_TITLE = "\033[38;5;223m"  # warm white
    FG_CAT = "\033[38;5;216m"    # cream orange
    FG_LABEL = "\033[38;5;110m"  # blue-grey
    FG_VALUE = "\033[38;5;252m"  # light grey
    FG_BOX = "\033[38;5;67m"     # blue-grey
    FG_CMD = "\033[38;5;180m"    # light gold

    cat_art = [
        f"{FG_CAT}    /\_/\             {RESET}",
        f"{FG_CAT}  >(L@.@I)<  >>!!   {RESET}",
        f"{FG_CAT}    > ^ <   >>    {RESET}",
        f"{FG_CAT}   /| u |\   >>!!     {RESET}",
        f"{FG_CAT}  (_^___^_)       {RESET}",
    ]

    info = [
        ("workspace", agent.workspace.cwd),
        ("model", model),
        ("endpoint", endpoint),
        ("branch", agent.workspace.branch),
        ("approval", agent.approval_policy),
        ("session", agent.session["id"]),
    ]

    def _plain(s: str) -> str:
        return re.sub(r"\033\[[0-9;]*m", "", s)

    cat_width = max(len(_plain(line)) for line in cat_art)
    label_width = max(len(k) for k, _v in info)

    info_plain_lines = [f"{k}: {v}" for k, v in info]
    right_width = max(len(line) for line in info_plain_lines)

    gap = "  │  "
    content_inner_width = cat_width + len(_plain(gap)) + right_width

    cmd_text = "commands: /help, /memory, /session, /reset, /exit"
    title_text = "MOYUN"
    total_inner_width = max(content_inner_width, len(cmd_text), len(title_text)) + 4

    lines = []

    lines.append(f"{FG_BOX}╭{'─' * total_inner_width}╮{RESET}")

    title_pad = (total_inner_width - len(title_text)) // 2
    lines.append(
        f"{FG_BOX}│{RESET}{' ' * title_pad}{BOLD}{FG_TITLE}{title_text}{RESET}"
        f"{' ' * (total_inner_width - len(title_text) - title_pad)}{FG_BOX}│{RESET}"
    )

    lines.append(f"{FG_BOX}├{'─' * total_inner_width}┤{RESET}")

    max_rows = max(len(cat_art), len(info))
    for i in range(max_rows):
        left = cat_art[i] if i < len(cat_art) else " " * cat_width
        if i < len(info):
            k, v = info[i]
            k_str = f"{FG_LABEL}{k.ljust(label_width)}{RESET}"
            right = f"{k_str}: {FG_VALUE}{v}{RESET}"
            right_plain_len = label_width + 2 + len(str(v))
        else:
            right = ""
            right_plain_len = 0

        current_row_plain_width = cat_width + len(_plain(gap)) + right_plain_len
        padding = " " * (total_inner_width - current_row_plain_width - 2)

        lines.append(
            f"{FG_BOX}│{RESET} {left}{gap}{right}{padding} {FG_BOX}│{RESET}"
        )

    lines.append(f"{FG_BOX}├{'─' * total_inner_width}┤{RESET}")
    cmd_padding = " " * (total_inner_width - len(cmd_text) - 2)
    lines.append(
        f"{FG_BOX}│{RESET} {FG_CMD}{cmd_text}{RESET}{cmd_padding} {FG_BOX}│{RESET}"
    )
    lines.append(f"{FG_BOX}╰{'─' * total_inner_width}╯{RESET}")

    return "\n".join(lines)
