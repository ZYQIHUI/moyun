"""Live repository context: git snapshot, memory files, environment prompt."""

from __future__ import annotations

import os
import platform
import re
import subprocess
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from .config import (
    FRONTMATTER_RE,
    IGNORED_PATH_NAMES,
    MAX_MEMORY_CHARS,
    MAX_STATUS_CHARS,
    MEMORY_INSTRUCTION_PROMPT,
)
from .utils import clip


@dataclass
class MemoryFile:
    """One discovered project/instruction file (AGENTS.md, CLAUDE.md, etc.)."""
    display_path: str
    path: str
    type: str
    content: str


@dataclass
class WorkspaceContext:
    """Snapshot of the workspace: git status, project docs, environment hints."""

    cwd: str
    repo_root: str
    branch: str
    default_branch: str
    status: str
    recent_commits: list[str]
    project_docs: dict[str, str]
    is_git_repository: bool = False
    environment_prompt: str = ""
    system_context: dict[str, str] = field(default_factory=dict)
    user_context: dict[str, str] = field(default_factory=dict)
    memory_files: list[MemoryFile] = field(default_factory=list)

    # ------------------------------------------------------------------
    # Factory
    # ------------------------------------------------------------------
    @classmethod
    def build(cls, cwd: str | os.PathLike[str]) -> "WorkspaceContext":
        cwd_path = Path(cwd).resolve()
        git_root = cls.find_git_root(cwd_path)
        canonical_root = cls.find_canonical_git_root(cwd_path)
        repo_root = (canonical_root or git_root or cwd_path).resolve()
        is_git_repository = git_root is not None

        branch = cls.detect_branch(cwd_path, is_git_repository)
        default_branch = cls.detect_default_branch(cwd_path, is_git_repository)
        git_user = (
            cls.git(cwd_path, ["config", "user.name"], "")
            if is_git_repository
            else ""
        )
        status = (
            cls.git(cwd_path, ["--no-optional-locks", "status", "--short"], "")
            if is_git_repository
            else ""
        )
        recent_commits = (
            [
                line
                for line in cls.git(
                    cwd_path,
                    ["--no-optional-locks", "log", "--oneline", "-n", "5"],
                    "",
                ).splitlines()
                if line.strip()
            ]
            if is_git_repository
            else []
        )

        if len(status) > MAX_STATUS_CHARS:
            status = (
                status[:MAX_STATUS_CHARS].rstrip()
                + '\n... (truncated because it exceeds 2k characters. '
                'If you need more information, run "git status" using BashTool)'
            )

        is_worktree = (
            git_root is not None
            and canonical_root is not None
            and git_root.resolve() != canonical_root.resolve()
        )

        environment_prompt = cls.build_environment_prompt(
            cwd=cwd_path,
            is_git_repository=is_git_repository,
            is_worktree=is_worktree,
        )
        memory_files = cls.collect_memory_files(
            cwd_path, repo_root, git_root, canonical_root
        )

        system_context: dict[str, str] = {}
        if is_git_repository:
            system_context["gitStatus"] = cls.build_git_snapshot(
                branch=branch,
                default_branch=default_branch,
                git_user=git_user,
                status=status or "(clean)",
                recent_commits=recent_commits,
            )

        user_context = {"currentDate": f"Today's date is {date.today().isoformat()}."}
        moyun_md = cls.render_memory_prompt(memory_files)
        if moyun_md:
            user_context["moyunMd"] = moyun_md

        return cls(
            cwd=str(cwd_path),
            repo_root=str(repo_root),
            branch=branch,
            default_branch=default_branch,
            status=status or "(clean)",
            recent_commits=recent_commits,
            project_docs={item.display_path: item.content for item in memory_files},
            is_git_repository=is_git_repository,
            environment_prompt=environment_prompt,
            system_context=system_context,
            user_context=user_context,
            memory_files=memory_files,
        )

    # ------------------------------------------------------------------
    # Environment prompt
    # ------------------------------------------------------------------
    @staticmethod
    def build_environment_prompt(
        *,
        cwd: Path,
        is_git_repository: bool,
        is_worktree: bool,
    ) -> str:
        items = [
            f"Primary working directory: {cwd}",
            (
                "This is a git worktree - an isolated copy of the repository. "
                "Run all commands from this directory. Do NOT `cd` to the original repository root."
                if is_worktree
                else None
            ),
            f"Is a git repository: {str(is_git_repository).lower()}",
            f"Platform: {os.name}/{platform.system().lower()}",
            WorkspaceContext.shell_info_line(),
            f"OS Version: {WorkspaceContext.os_version_line()}",
        ]
        return (
            "# Environment\n"
            "You have been invoked in the following environment:\n"
            f"{WorkspaceContext.prepend_bullets(items)}"
        )

    @staticmethod
    def build_git_snapshot(
        *,
        branch: str,
        default_branch: str,
        git_user: str,
        status: str,
        recent_commits: list[str],
    ) -> str:
        parts = [
            "This is the git status at the start of the conversation. "
            "Note that this status is a snapshot in time, and will not update during the conversation.",
            f"Current branch: {branch}",
            f"Main branch (you will usually use this for PRs): {default_branch}",
        ]
        if git_user:
            parts.append(f"Git user: {git_user}")
        parts.append(f"Status:\n{status}")
        parts.append(f"Recent commits:\n{chr(10).join(recent_commits) or '(none)'}")
        return "\n\n".join(parts)

    # ------------------------------------------------------------------
    # Memory files (AGENTS.md / CLAUDE.md)
    # ------------------------------------------------------------------
    @classmethod
    def collect_memory_files(
        cls,
        cwd: Path,
        repo_root: Path,
        git_root: Path | None,
        canonical_root: Path | None,
    ) -> list[MemoryFile]:
        candidate_names = (
            "AGENTS.md",
            "AGENT.md",
            "CLAUDE.md",
            "MOYUN.md",
            "agents.md",
            "agent.md",
            "claude.md",
            "moyun.md",
        )
        results: list[MemoryFile] = []
        seen_paths: set[str] = set()
        # Per-file char budget so total doesn't exceed MAX_MEMORY_CHARS
        per_file_budget = MAX_MEMORY_CHARS // 3
        current = cwd.resolve()
        while True:
            for name in candidate_names:
                path = current / name
                resolved = str(path.resolve())
                if resolved in seen_paths:
                    continue
                if not path.is_file():
                    continue
                raw = cls.read_text(path)
                if not raw:
                    continue
                content = clip(cls.strip_frontmatter(raw).strip(), per_file_budget)
                if not content:
                    continue
                seen_paths.add(resolved)
                results.append(
                    MemoryFile(
                        display_path=cls.doc_key(path, repo_root, cwd),
                        path=resolved,
                        type="Instruction",
                        content=content,
                    )
                )
            if current.parent == current:
                break
            current = current.parent
        return results

    @staticmethod
    def render_memory_prompt(memory_files: list[MemoryFile]) -> str:
        if not memory_files:
            return ""
        blocks = [
            f"Contents of {memory.path}"
            f"{WorkspaceContext.memory_label(memory.type)}:\n\n{memory.content}"
            for memory in memory_files
        ]
        return MEMORY_INSTRUCTION_PROMPT + "\n\n" + "\n\n".join(blocks)

    # ------------------------------------------------------------------
    # Context assembly
    # ------------------------------------------------------------------
    def append_system_context(self, parts: list[str]) -> list[str]:
        tail = "\n".join(
            f"{key}: {value}"
            for key, value in self.system_context.items()
            if value
        )
        return [*parts, tail] if tail else list(parts)

    def user_context_message(self) -> str:
        if not self.user_context:
            return ""
        body = "\n".join(
            f"# {key}\n{value}"
            for key, value in self.user_context.items()
            if value
        )
        return (
            "<system-reminder>\n"
            "As you answer the user's questions, you can use the following context:\n"
            f"{body}\n\n"
            "IMPORTANT: this context may or may not be relevant to your tasks. "
            "You should not respond to this context unless it is highly relevant to your task.\n"
            "</system-reminder>\n"
        )

    def text(self) -> str:
        commits = "\n".join(f"- {item}" for item in self.recent_commits) or "- none"
        docs = (
            "\n".join(f"- {path}\n{snippet}" for path, snippet in self.project_docs.items())
            or "- none"
        )
        return "\n".join(
            [
                "Workspace:",
                f"- cwd: {self.cwd}",
                f"- repo_root: {self.repo_root}",
                f"- is_git_repository: {str(self.is_git_repository).lower()}",
                f"- branch: {self.branch}",
                f"- default_branch: {self.default_branch}",
                "- status:",
                self.status,
                "- recent_commits:",
                commits,
                "- project_docs:",
                docs,
            ]
        )

    # ------------------------------------------------------------------
    # Git helpers
    # ------------------------------------------------------------------
    @staticmethod
    def run(
        argv: list[str], cwd: Path, timeout: int = 5
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            argv,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )

    @staticmethod
    def git(cwd: Path, args: list[str], fallback: str = "") -> str:
        try:
            result = WorkspaceContext.run(["git", *args], cwd=cwd)
        except Exception:
            return fallback
        if result.returncode != 0:
            return fallback
        return result.stdout.strip() or fallback

    @staticmethod
    def git_ok(cwd: Path, args: list[str]) -> bool:
        try:
            return WorkspaceContext.run(["git", *args], cwd=cwd).returncode == 0
        except Exception:
            return False

    @staticmethod
    def is_relative_to(path: Path, base: Path) -> bool:
        try:
            path.resolve().relative_to(base.resolve())
            return True
        except Exception:
            return False

    @staticmethod
    def get_moyun_config_home_dir() -> Path:
        return Path(
            os.environ.get("MOYUN_CONFIG_DIR") or (Path.home() / ".moyun")
        ).resolve()

    @staticmethod
    def get_managed_file_path() -> Path:
        system = platform.system().lower()
        if system == "darwin":
            return Path("/Library/Application Support/MoyunAgent")
        if system == "windows":
            return Path(r"C:\Program Files\MoyunAgent")
        return Path("/etc/moyun-agent")

    @staticmethod
    def find_git_root(start: Path) -> Path | None:
        current = start.resolve()
        while True:
            if (current / ".git").exists():
                return current
            if current.parent == current:
                return None
            current = current.parent

    @staticmethod
    def resolve_git_dir(repo_root: Path) -> Path | None:
        marker = repo_root / ".git"
        if marker.is_dir():
            return marker.resolve()
        if not marker.is_file():
            return None
        try:
            content = marker.read_text(encoding="utf-8", errors="replace").strip()
        except Exception:
            return None
        if content.startswith("gitdir:"):
            return (repo_root / content[len("gitdir:") :].strip()).resolve()
        return None

    @staticmethod
    def find_canonical_git_root(start: Path) -> Path | None:
        git_root = WorkspaceContext.find_git_root(start)
        if not git_root:
            return None
        git_dir = WorkspaceContext.resolve_git_dir(git_root)
        if not git_dir:
            return git_root
        commondir = git_dir / "commondir"
        if not commondir.exists():
            return git_root
        try:
            common_dir = (
                git_dir / commondir.read_text(encoding="utf-8").strip()
            ).resolve()
        except Exception:
            return git_root
        return common_dir.parent if common_dir.name == ".git" else common_dir

    @staticmethod
    def detect_branch(cwd: Path, is_git_repository: bool) -> str:
        if not is_git_repository:
            return "HEAD"
        return (
            WorkspaceContext.git(
                cwd, ["symbolic-ref", "--quiet", "--short", "HEAD"], ""
            )
            or "HEAD"
        )

    @staticmethod
    def detect_default_branch(cwd: Path, is_git_repository: bool) -> str:
        if not is_git_repository:
            return "main"
        origin_head = WorkspaceContext.git(
            cwd,
            ["symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD"],
            "",
        )
        if origin_head.startswith("origin/"):
            return origin_head.removeprefix("origin/")
        for candidate in ("main", "master"):
            if WorkspaceContext.git_ok(
                cwd,
                ["show-ref", "--verify", "--quiet", f"refs/remotes/origin/{candidate}"],
            ):
                return candidate
        return "main"

    @staticmethod
    def shell_info_line() -> str:
        import os as _os
        if _os.name == "nt":
            # On Windows, subprocess.Popen(shell=True) uses COMSPEC (cmd.exe).
            # SHELL env var (set by Git Bash) is irrelevant to actual execution.
            shell = _os.environ.get("COMSPEC") or "cmd.exe"
            return (
                f"Shell: {shell} (Windows cmd.exe — use Windows commands: "
                "dir, type, findstr, copy, move, del, rmdir. "
                "Use backslashes or forward slashes for paths. "
                "Common Unix commands like ls/cat/grep/rm are NOT available — "
                "use their Windows equivalents.)"
            )
        shell = _os.environ.get("SHELL") or "unknown"
        if "zsh" in shell:
            shell = "zsh"
        elif "bash" in shell:
            shell = "bash"
        return f"Shell: {shell}"

    @staticmethod
    def os_version_line() -> str:
        return f"{platform.system()} {platform.release()}"

    # ------------------------------------------------------------------
    # Text / path utilities
    # ------------------------------------------------------------------
    @staticmethod
    def strip_frontmatter(text: str) -> str:
        match = FRONTMATTER_RE.match(text)
        return text[match.end() :] if match else text

    @staticmethod
    def has_conditional_paths_frontmatter(text: str) -> bool:
        match = FRONTMATTER_RE.match(text)
        if not match:
            return False
        return bool(re.search(r"(?m)^\s*paths\s*:", match.group(1)))

    @staticmethod
    def read_text(path: Path) -> str:
        try:
            return path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return ""

    @staticmethod
    def doc_key(path: Path, repo_root: Path, cwd: Path) -> str:
        for base in (repo_root, cwd):
            try:
                return str(path.resolve().relative_to(base.resolve()))
            except Exception:
                pass
        return str(path.resolve())

    @staticmethod
    def prepend_bullets(items: list[Any]) -> str:
        lines: list[str] = []
        for item in items:
            if item is None:
                continue
            if isinstance(item, list):
                lines.extend(f"- {value}" for value in item if value)
            else:
                lines.append(f"- {item}")
        return "\n".join(lines)

    @staticmethod
    def memory_label(kind: str) -> str:
        labels = {
            "Managed": " (managed global instructions for all users)",
            "User": " (user's private global instructions for all projects)",
            "Project": " (project instructions, checked into the codebase)",
            "Local": " (user's private project instructions, not checked in)",
        }
        return labels.get(kind, "")
