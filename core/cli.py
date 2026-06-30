"""CLI entry point: argument parsing, agent construction, and the interactive REPL."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .agent import MoyunAgent
from .config import DEFAULT_BASE_URL, DEFAULT_MODEL, HELP_DETAILS
from .model_client import DashScopeModelClient
from .session import SessionStore
from .utils import init_env
from .welcome import build_welcome
from .workspace import WorkspaceContext


def build_agent(args: argparse.Namespace) -> MoyunAgent:
    """Construct a MoyunAgent from parsed CLI arguments."""
    workspace = WorkspaceContext.build(args.cwd)
    store = SessionStore(
        Path(workspace.repo_root) / ".moyun-agent" / "sessions"
    )
    api_key = (
        args.api_key or os.getenv("DASHSCOPE_API_KEY") or ""
    ).strip() or None
    model_client = DashScopeModelClient(
        model=args.model,
        api_key=api_key,
        base_url=args.base_url,
        temperature=args.temperature,
        top_p=args.top_p,
        timeout=args.request_timeout,
        enable_thinking=not args.disable_thinking,
    )

    session_id = args.resume
    if session_id == "latest":
        session_id = store.latest()
    if session_id:
        return MoyunAgent.from_session(
            model_client=model_client,
            workspace=workspace,
            session_store=store,
            session_id=session_id,
            approval_policy=args.approval,
            max_steps=args.max_steps,
            max_new_tokens=args.max_new_tokens,
        )
    return MoyunAgent(
        model_client=model_client,
        workspace=workspace,
        session_store=store,
        approval_policy=args.approval,
        max_steps=args.max_steps,
        max_new_tokens=args.max_new_tokens,
    )


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
        description="Moyun (墨韵) coding agent for DashScope-compatible chat models.",
    )
    parser.add_argument("prompt", nargs="*", help="Optional one-shot prompt.")
    parser.add_argument("--cwd", default=".", help="Primary working directory.")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Model name.")
    parser.add_argument(
        "--api-key",
        default=None,
        help="API key; falls back to DASHSCOPE_API_KEY.",
    )
    parser.add_argument(
        "--base-url",
        default=DEFAULT_BASE_URL,
        help="DashScope-compatible OpenAI base URL.",
    )
    parser.add_argument(
        "--request-timeout",
        type=int,
        default=300,
        help="Model request timeout in seconds.",
    )
    parser.add_argument(
        "--resume",
        default=None,
        help="Session id to resume or 'latest'.",
    )
    parser.add_argument(
        "--approval",
        choices=("ask", "auto", "never"),
        default="ask",
        help="Approval policy for risky tools.",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=100,
        help="Maximum tool/model iterations per request.",
    )
    parser.add_argument(
        "--max-new-tokens",
        type=int,
        default=512,
        help="Maximum model output tokens per step.",
    )
    parser.add_argument(
        "--temperature",
        type=float,
        default=0.2,
        help="Sampling temperature.",
    )
    parser.add_argument(
        "--top-p",
        type=float,
        default=0.9,
        help="Top-p sampling value.",
    )
    parser.add_argument(
        "--disable-thinking",
        action="store_true",
        help="Disable reasoning mode if supported.",
    )
    return parser


def main(argv=None) -> int:
    init_env()
    args = build_arg_parser().parse_args(argv)
    try:
        agent = build_agent(args)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(build_welcome(agent, model=args.model, endpoint=args.base_url))

    if args.prompt:
        prompt = " ".join(args.prompt).strip()
        if prompt:
            print()
            try:
                print(agent.ask(prompt))
            except RuntimeError as exc:
                print(str(exc), file=sys.stderr)
                return 1
        return 0

    while True:
        try:
            user_input = input("\nmoyun-agent> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("")
            return 0

        if not user_input:
            continue
        if user_input in {"/exit", "/quit"}:
            return 0
        if user_input == "/help":
            print(HELP_DETAILS)
            continue
        if user_input == "/memory":
            print(agent.memory_text())
            continue
        if user_input == "/session":
            print(agent.session_path)
            continue
        if user_input == "/reset":
            agent.reset()
            print("session reset")
            continue

        print()
        try:
            print(agent.ask(user_input))
        except RuntimeError as exc:
            print(str(exc), file=sys.stderr)
