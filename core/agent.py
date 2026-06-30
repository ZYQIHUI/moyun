"""Core MoyunAgent: tool definitions, parsing, prompting, main loop, delegation."""

from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
import time
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib import error as urllib_error
from urllib import parse as urllib_parse
from urllib import request as urllib_request

from .config import (
    COMPRESS_TOKEN_THRESHOLD,
    DEFAULT_WEB_TIMEOUT,
    IGNORED_PATH_NAMES,
    KEEP_RECENT_ENTRIES,
    MAX_COMPRESSED_CONTEXT,
    MAX_HISTORY,
    MAX_STORED_RESULT,
    MAX_TOOL_OUTPUT,
    MAX_WEB_BYTES,
    MAX_WEB_TEXT,
    NETWORK_USER_AGENT,
    estimate_cost,
)
from .model_client import DashScopeModelClient
from .session import SessionStore
from .utils import clip
from .workspace import WorkspaceContext


class MoyunAgent:
    """Conversational coding agent with tool-use loop, context compression, and sub-agent delegation."""

    def __init__(
        self,
        model_client: DashScopeModelClient,
        workspace: WorkspaceContext,
        session_store: SessionStore,
        session: dict[str, Any] | None = None,
        approval_policy: str = "ask",
        max_steps: int = 50,
        max_new_tokens: int = 12800,
        depth: int = 0,
        max_depth: int = 1,
        read_only: bool = False,
        event_callback=None,
        doc_manager=None,
    ):
        self.model_client = model_client
        self.workspace = workspace
        self.session_store = session_store
        self.approval_policy = approval_policy
        self.max_steps = max_steps
        self.max_new_tokens = max_new_tokens
        self.doc_manager = doc_manager
        self.reply_preference = ""
        self.depth = depth
        self.max_depth = max_depth
        self.read_only = read_only
        self.event_callback = event_callback or (lambda *a, **kw: None)
        self.aborted = False
        self.scope_root = Path(workspace.repo_root).resolve()
        self.workdir = Path(workspace.cwd).resolve()
        # Remember the server's own root so set_workspace can distinguish
        # "user project directory" from "agent's own source directory"
        self._server_root = Path(workspace.cwd).resolve()
        self.aliases = {
            "list_files": "Glob",
            "list_dir": "ListDir",
            "read_file": "Read",
            "search": "Grep",
            "web_search": "WebSearch",
            "web_fetch": "WebFetch",
            "run_shell": "Bash",
            "write_file": "Write",
            "patch_file": "Edit",
            "delegate": "Agent",
            "create_dir": "MkDir",
            "mkdir": "MkDir",
            "run_tests": "TestRunner",
            "test": "TestRunner",
            "code_graph": "CodeGraph",
            "imports": "CodeGraph",
            "doc_search": "DocSearch",
            "search_docs": "DocSearch",
            "search_documents": "DocSearch",
        }
        self.session = session or {
            "id": datetime.now().strftime("%Y%m%d-%H%M%S")
            + "-"
            + uuid.uuid4().hex[:6],
            "created_at": self.now(),
            "workspace_root": workspace.repo_root,
            "history": [],
            "memory": {"task": "", "files": [], "notes": [], "todos": []},
        }
        self.tools = self.build_tools()
        self.prefix = self.build_prefix()
        self.session_path = self.session_store.save(self.session)
        self.session_stats: dict[str, Any] = {
            "input_tokens": 0,
            "output_tokens": 0,
            "cached_tokens": 0,
            "total_cost": 0.0,
            "api_calls": 0,
            "cache_hit_rate": 0.0,
            "context_tokens": 0,
        }
        self._matched_skills: list[dict[str, str]] = []

    def set_doc_manager(self, dm):
        """Set or replace the document manager and rebuild tools accordingly.

        This is necessary because build_tools() runs in __init__, but doc_manager
        may be assigned later (e.g. after DocumentManager finishes initialization
        in main.py). Without this, DocSearch would never appear in the tool list.
        """
        self.doc_manager = dm
        self.tools = self.build_tools()
        self.prefix = self.build_prefix()

    # ==================================================================
    # Prompt construction
    # ==================================================================
    def build_prefix(self) -> str:
        """Stable prompt prefix: identity, environment, rules, tools, examples."""
        tool_lines = []
        for name, tool in self.tools.items():
            fields = ", ".join(
                f"{key}: {value}" for key, value in tool["schema"].items()
            )
            mode = "approval required" if tool["risky"] else "safe"
            tool_lines.append(
                f"- {name}({fields}) [{mode}] {tool['description']}"
            )

        rules = "\n".join(
            [
                "- ACTION OVER EXPLANATION: When the user asks you to do something, USE TOOLS IMMEDIATELY. Do NOT explain what you plan to do — just do it. Do NOT describe your capabilities or what tools are available.",
                "- Use tools instead of guessing about the workspace.",
                "- Persist until the task is complete or you are truly blocked.",
                "- Prefer Glob, Grep, Read, WebFetch, WebSearch, Write, and Edit over Bash when possible.",
                f"- Use WebSearch for current or external information; include the current year ({date.today().year}) in latest-information queries when helpful.",
                "- Use WebFetch for a specific public URL. It may fail on authenticated or private pages.",
                "- Use TodoWrite for tasks with multiple meaningful steps.",
                "- Tool results and user messages may include <system-reminder> tags. They contain system context.",
                "- Before EVERY tool call or final answer, you MUST output your reasoning inside <thinking>...</thinking> tags. The thinking block goes BEFORE any <tool> or <final> blocks. This is mandatory.",
                "- You may return one or more <tool>...</tool> blocks when the tools are independent. End with exactly one <final>...</final> when done.",
                '- JSON tool calls must look EXACTLY like: <tool>{"name":"ToolName","args":{...}}</tool>',
                "- CRITICAL: NEVER output tool calls as plain text like 'Bash command=\"...\"'. You MUST wrap every tool call in <tool>...</tool> tags. Plain-text tool calls will be rejected.",
                "- For multi-line Write or Edit calls, prefer XML-style <tool ...> blocks.",
                "- Never invent tool results.",
                "- If you use WebSearch in the answer, include a Sources section with relevant markdown links.",
                "- FINAL ANSWERS MUST BE SHORT AND CONCRETE. State what was done and the result in 1-3 sentences. Do NOT summarize the steps you took. Do NOT explain what you are about to do — just do it.",
                "- NEVER say things like 'I can help with that', 'Let me help you', 'I'll use tools to...', 'Here is what I found'. Just perform the action and show the result.",
                "- NEVER repeat a similar tool call with incrementally added parameters. If you need more info, use a single comprehensive call instead of multiple incremental ones.",
                "- When using Bash or exploratory tools, include ALL needed flags/parameters in the FIRST call. Do NOT iteratively add parameters across multiple calls. Combine your requirements into one comprehensive command.",
                "- Use MkDir to create directories instead of Bash mkdir. Use ListDir to inspect directory structure before modifying it. Always prefer dedicated filesystem tools over Bash for file and directory operations.",
            ]
        )

        examples = "\n".join(
            [
                '<thinking>I should plan my approach before taking action.</thinking>',
                '<tool>{"name":"TodoWrite","args":{"todos":[{"content":"Inspect the target file","status":"in_progress","activeForm":"Inspecting the target file"}]}}</tool>',
                '<tool>{"name":"Glob","args":{"pattern":"*.py","path":"."}}</tool>',
                '<tool>{"name":"Read","args":{"file_path":"cli.py","offset":1,"limit":10000}}</tool>',
                '<tool>{"name":"Grep","args":{"pattern":"WorkspaceContext","path":"."}}</tool>',
                '<tool>{"name":"WebSearch","args":{"query":"latest bun documentation 2026","allowed_domains":["bun.sh"]}}</tool>',
                '<tool>{"name":"WebFetch","args":{"url":"https://example.com","prompt":"Summarize the page briefly."}}</tool>',
                '<tool>{"name":"Bash","args":{"command":"python -m py_compile cli.py","timeout":20}}</tool>',
                '<tool>{"name":"GitDiff","args":{"path":".","staged":false}}</tool>',
                '<tool name="Write" file_path="example.py"><content>def main():\n    return 0\n</content></tool>',
                '<tool name="Edit" file_path="example.py"><old_string>return 0</old_string><new_string>return 1</new_string></tool>',
                '<tool>{"name":"Agent","args":{"description":"inspect file","prompt":"Read cli.py and summarize the main loop.","max_steps":3}}</tool>',
                "<final>Done.</final>",
            ]
        )

        sections = [
            "You are Moyun Coding Agent (墨韵), a coding agent for software engineering tasks.",
            "You are helping with software engineering work inside a local workspace.",
            self.workspace.environment_prompt,
            "Rules:\n" + rules,
            "Tools:\n" + "\n".join(tool_lines),
            "Valid response examples:\n" + examples,
        ]
        # Append user reply preference if set
        pref = getattr(self, "reply_preference", "")
        if pref and pref.strip():
            sections.append(f"User Reply Preference:\n{pref.strip()}")
        return "\n\n".join(section for section in sections if section)

    def prompt(self, user_message: str, force_action: bool = False) -> list[dict[str, str]]:
        # System prompt is STABLE across calls (critical for prefix caching)
        system_prompt = "\n\n".join(self.workspace.append_system_context([self.prefix]))

        # ---- Skill injection (matched per call, injected into user message) ----
        self._matched_skills = []
        skills_text, matched = self._load_matching_skills(user_message)
        self._matched_skills = matched
        # -------------------------

        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        meta = self.workspace.user_context_message()
        if meta:
            messages.append({"role": "user", "content": meta})

        # Build user content with optional force-action directive
        user_parts = []

        # Inject matched skills into user message (not system, to preserve stable prefix)
        if skills_text:
            user_parts.append(skills_text)

        # Inject compressed context from earlier conversation (if any)
        compressed = self._compressed_context_text()
        if compressed:
            user_parts.append(compressed)

        user_parts.extend([
            self.memory_text(),
            "Transcript:\n" + self.history_text(),
            "Current user request:\n" + user_message,
        ])
        if force_action:
            user_parts.append(
                "\n[IMPORTANT] You have already analyzed this request and started executing. "
                "Do NOT re-analyze or repeat your reasoning. "
                "Skip thinking entirely and proceed directly with the next tool call or final answer. "
                "Act now, don't deliberate."
            )

        messages.append(
            {
                "role": "user",
                "content": "\n\n".join(user_parts),
            }
        )
        return messages

    def _load_matching_skills(self, user_message: str) -> tuple[str, list[dict[str, str]]]:
        """Load skill files whose name or description matches the user request.

        Matching is keyword-based: each word in the skill name/description is
        checked against the lowercase user message. A skill matches if ANY
        keyword from its name/description appears in the message.

        Returns:
            Tuple of (formatted skills text for prompt, list of matched skill metadata).
        """
        import os
        from pathlib import Path

        # Skills directory: data/skills/ under workspace root
        # Try common locations
        candidates = [
            Path("data/skills"),
            Path("server/data/skills"),
        ]
        skills_dir = None
        for c in candidates:
            if c.exists() and c.is_dir():
                skills_dir = c
                break

        if not skills_dir:
            return "", []

        msg_lower = user_message.lower()
        matched = []
        matched_meta = []

        for d in sorted(skills_dir.iterdir()):
            if not d.is_dir():
                continue
            md = d / "SKILL.md"
            if not md.exists():
                continue
            try:
                content = md.read_text(encoding="utf-8")
            except Exception:
                continue

            # Extract name + description from frontmatter
            name = d.name
            desc = ""
            if content.startswith("---"):
                parts = content.split("---", 2)
                if len(parts) >= 3:
                    try:
                        import yaml
                        fm = yaml.safe_load(parts[1])
                        if isinstance(fm, dict):
                            name = fm.get("name", name)
                            desc = fm.get("description", "")
                    except Exception:
                        pass

            # Keywords to match against
            keywords = name.lower().replace("-", " ").replace("_", " ").split()
            if desc:
                keywords += desc.lower().split()

            # Also extract Chinese n-grams (single chars + bigrams) so
            # "git 提交" can match "创建规范的 git 提交信息"
            import re
            chinese_chars = re.findall(r'[\u4e00-\u9fff]+', name.lower())
            if desc:
                chinese_chars += re.findall(r'[\u4e00-\u9fff]+', desc.lower())
            for chunk in chinese_chars:
                keywords.extend(list(chunk))              # single chars
                if len(chunk) >= 2:
                    keywords.extend(chunk[i:i+2] for i in range(len(chunk)-1))  # bigrams

            # Match: any keyword appears in user message
            if any(kw in msg_lower for kw in keywords):
                # Strip frontmatter for injection (keep body only)
                body = content
                if body.startswith("---"):
                    body_parts = body.split("---", 2)
                    body = body_parts[2].strip() if len(body_parts) >= 3 else body
                matched.append(f"## Skill: {name}\n{body}")
                matched_meta.append({"name": name, "description": desc})

        if not matched:
            return "", []

        header = (
            "Skills matched for this task (from local data/skills/):\n"
            + "-" * 40
        )
        return header + "\n\n" + "\n\n---\n\n".join(matched), matched_meta

    # ==================================================================
    # Response parsing
    # ==================================================================
    @staticmethod
    def parse(raw: str):
        raw = str(raw)
        # Strip <thinking> blocks before parsing
        raw = re.sub(r"<thinking>.*?</thinking>", "", raw, flags=re.S).strip()

        # Collect all tool blocks (JSON + XML)
        tools = []

        # JSON-style tools: <tool>{"name":...,"args":...}</tool>
        json_pattern = re.compile(r"<tool>\s*(\{.*?\})\s*</tool>", re.S)
        for match in json_pattern.finditer(raw):
            try:
                payload = json.loads(match.group(1))
            except Exception:
                continue
            if isinstance(payload, dict) and str(payload.get("name", "")).strip():
                args = payload.get("args", {})
                if args is None:
                    payload["args"] = {}
                elif not isinstance(args, dict):
                    continue
                tools.append(payload)

        # XML-style tools: <tool name="..." attr="...">...</tool>
        xml_pattern = re.compile(r"<tool(?P<attrs>[^>]*)>(?P<body>.*?)</tool>", re.S)
        for match in xml_pattern.finditer(raw):
            full = match.group(0)
            # Skip if this was already matched as JSON
            if re.match(r"<tool>\s*\{", full):
                continue
            payload = MoyunAgent._parse_single_xml(full)
            if payload:
                tools.append(payload)

        if tools:
            return ("tools", tools)

        # Fallback: detect bare JSON tool calls without <tool> wrappers.
        # Some models (e.g. glm-4.5-air) output tool calls as raw JSON or
        # inside markdown code blocks instead of proper <tool> tags.
        _KNOWN_TOOLS = {
            "Glob", "ListDir", "MkDir", "Read", "Grep", "Write", "Edit",
            "Bash", "WebFetch", "WebSearch", "TodoWrite", "Agent", "GitDiff",
            "TestRunner", "CodeGraph", "DocSearch",
        }
        bare_json_pattern = re.compile(
            r'\{[^{}]*"name"\s*:\s*"(' + "|".join(_KNOWN_TOOLS) + r')"[^{}]*"args"\s*:\s*(\{[^}]*(?:\{[^}]*\}[^}]*)*\})[^{}]*\}',
            re.S,
        )
        for match in bare_json_pattern.finditer(raw):
            try:
                payload = json.loads(match.group(0))
            except Exception:
                continue
            if isinstance(payload, dict) and payload.get("name") in _KNOWN_TOOLS:
                args = payload.get("args", {})
                if isinstance(args, dict):
                    tools.append(payload)
        if tools:
            return ("tools", tools)

        if "<final>" in raw:
            final = MoyunAgent.extract(raw, "final").strip()
            return (
                ("final", final)
                if final
                else ("retry", MoyunAgent.retry_notice(
                    "model returned an empty <final> answer"
                ))
            )

        raw = raw.strip()

        # Strip bare <tool>...</tool> wrappers so malformed content inside
        # (e.g. "<tool>Bash command="dir" ...></tool>") can be detected below.
        # Valid JSON/XML tool blocks were already extracted above.
        raw_for_check = re.sub(r"</?tool\s*>", "", raw).strip()

        # Detect malformed tool calls: plain text that looks like
        # "ToolName key="value"" or "<tool>ToolName key="value"</tool>"
        # — the model used wrong format inside (or without) <tool> tags.
        if raw_for_check and re.search(
            r"(?:^|\n)(Glob|ListDir|MkDir|Read|Grep|Write|Edit|Bash|WebFetch|WebSearch|TodoWrite|Agent|GitDiff|TestRunner|CodeGraph)[\s,]+\w+\s*=",
            raw_for_check,
        ):
            return ("retry", MoyunAgent.retry_notice(
                "model output a malformed tool call. "
                'Use JSON format: <tool>{"name":"ToolName","args":{...}}</tool>'
            ))

        return (
            ("final", raw)
            if raw
            else ("retry", MoyunAgent.retry_notice(
                "model returned an empty response"
            ))
        )

    @staticmethod
    def retry_notice(problem: str | None = None) -> str:
        prefix = (
            f"Runtime notice: {problem}"
            if problem
            else "Runtime notice: model returned malformed tool output"
        )
        return (
            f"{prefix}. Reply with a valid <tool> call or a non-empty <final> answer. "
            'For multi-line Write or Edit payloads, prefer <tool name="Write" file_path="file.py"><content>...</content></tool>.'
        )

    @staticmethod
    def parse_xml_tool(raw: str) -> dict[str, Any] | None:
        match = re.search(r"<tool(?P<attrs>[^>]*)>(?P<body>.*?)</tool>", raw, re.S)
        if not match:
            return None
        attrs = MoyunAgent.parse_attrs(match.group("attrs"))
        name = str(attrs.pop("name", "")).strip()
        if not name:
            return None
        body = match.group("body")
        args = dict(attrs)
        for key in (
            "content",
            "old_string",
            "new_string",
            "command",
            "description",
            "prompt",
            "query",
            "url",
            "allowed_domains",
            "blocked_domains",
            "pattern",
            "path",
            "file_path",
        ):
            if f"<{key}>" in body:
                args[key] = MoyunAgent.extract_raw(body, key)
        for key in ("allowed_domains", "blocked_domains"):
            if key in args and isinstance(args[key], str):
                args[key] = MoyunAgent.normalize_domains(args[key])
        body_text = body.strip("\n")
        if name == "Write" and "content" not in args and body_text:
            args["content"] = body_text
        if name == "Agent" and "prompt" not in args and body_text:
            args["prompt"] = body_text.strip()
        return {"name": name, "args": args}

    @staticmethod
    def _parse_single_xml(single: str) -> dict[str, Any] | None:
        match = re.search(r"<tool(?P<attrs>[^>]*)>(?P<body>.*?)</tool>", single, re.S)
        if not match:
            return None
        attrs = MoyunAgent.parse_attrs(match.group("attrs"))
        name = str(attrs.pop("name", "")).strip()
        if not name:
            return None
        body = match.group("body")
        args = dict(attrs)
        for key in (
            "content", "old_string", "new_string", "command",
            "description", "prompt", "query", "url",
            "allowed_domains", "blocked_domains", "pattern", "path", "file_path",
        ):
            if f"<{key}>" in body:
                args[key] = MoyunAgent.extract_raw(body, key)
        for key in ("allowed_domains", "blocked_domains"):
            if key in args and isinstance(args[key], str):
                args[key] = MoyunAgent.normalize_domains(args[key])
        body_text = body.strip("\n")
        if name == "Write" and "content" not in args and body_text:
            args["content"] = body_text
        if name == "Agent" and "prompt" not in args and body_text:
            args["prompt"] = body_text.strip()
        return {"name": name, "args": args}

    @staticmethod
    def strip_thinking(text: str) -> str:
        """Remove <thinking>...</thinking> blocks from text.

        Thinking content is only useful for the current turn. Storing it in
        history causes the model to re-read its own reasoning on every turn,
        leading to token bloat and thinking loops (especially with models like
        glm-4.5-air).
        """
        return re.sub(r"<thinking>.*?</thinking>", "", text, flags=re.S).strip()

    @staticmethod
    def parse_attrs(text: str) -> dict[str, str]:
        attrs: dict[str, str] = {}
        for match in re.finditer(
            r"""([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?:"([^"]*)"|'([^']*)')""",
            text,
        ):
            attrs[match.group(1)] = (
                match.group(2) if match.group(2) is not None else match.group(3)
            )
        return attrs

    @staticmethod
    def extract(text: str, tag: str) -> str:
        start_tag = f"<{tag}>"
        end_tag = f"</{tag}>"
        start = text.find(start_tag)
        if start == -1:
            return text
        start += len(start_tag)
        end = text.find(end_tag, start)
        return text[start:] if end == -1 else text[start:end]

    @staticmethod
    def extract_raw(text: str, tag: str) -> str:
        return MoyunAgent.extract(text, tag)

    # ==================================================================
    # Tool registry
    # ==================================================================
    def build_tools(self) -> dict[str, dict[str, Any]]:
        tools: dict[str, dict[str, Any]] = {
            "Glob": {
                "schema": {"pattern": "str", "path": "str='.'", "include_hidden": "bool=false"},
                "description": "Find files matching a glob pattern. For recursive search use \"**/*.py\". For structured directory listing prefer ListDir. Set include_hidden=true to search in .git, node_modules, etc. Returns one file path per line, up to 500 matches.",
                "risky": False,
                "run": self.tool_glob,
            },
            "ListDir": {
                "schema": {"path": "str='.'", "depth": "int=2", "offset": "int=0", "limit": "int=200", "include_hidden": "bool=false"},
                "description": "List directory structure as a compact tree. Directories shown first with \"/\" suffix, files show size (e.g. \"file.py (2K)\"). Use depth=2 for overview, depth=5+ for detail. Paginate with offset/limit if output is truncated. Set include_hidden=true to see hidden directories.",
                "risky": False,
                "run": self.tool_list_dir,
            },
            "MkDir": {
                "schema": {"dir_path": "str", "parents": "bool=true"},
                "description": "Create a directory. Idempotent â never fails if it already exists. Use parents=true (default) to also create all ancestor directories. Prefer this over Bash mkdir for directory creation.",
                "risky": False,
                "run": self.tool_mkdir,
            },
            "Read": {
                "schema": {"file_path": "str", "offset": "int=1", "limit": "int=10000"},
                "description": "Read file content with line numbers. offset=line number to start from (default 1), limit=max lines to read (default 10000). Most files fit in one call. Header shows total lines and token estimate. Prefer this over Bash cat for code files.",
                "risky": False,
                "run": self.tool_read,
            },
            "Grep": {
                "schema": {"pattern": "str", "path": "str='.'", "glob": "str=''", "max_results": "int=50"},
                "description": "Search file contents using regex or literal text. Faster and more precise than Bash grep. Use simple strings for literal search. Results show file:line:content. Use glob to filter by file type (e.g. glob=\"*.py\"). Limited by max_results.",
                "risky": False,
                "run": self.tool_grep,
            },
            "WebFetch": {
                "schema": {"url": "str", "prompt": "str"},
                "description": "Fetch a web page and extract content matching your prompt. Provide a specific prompt describing what to extract (e.g. \"Extract the installation instructions\"). May fail on private, authenticated, or JavaScript-rendered pages. Returns extracted text, not raw HTML.",
                "risky": True,
                "run": self.tool_web_fetch,
            },
            "WebSearch": {
                "schema": {
                    "query": "str",
                    "allowed_domains": "list[str]=[]",
                    "blocked_domains": "list[str]=[]",
                },
                "description": "Search the web for current information. Use allowed_domains to restrict to trusted sources (e.g. [\"docs.python.org\"]). Include year in queries for latest info. Returns search result snippets. Prefer official documentation sources.",
                "risky": True,
                "run": self.tool_web_search,
            },
            "Bash": {
                "schema": {
                    "command": "str",
                    "timeout": "int=20",
                    "description": "str=''",
                },
                "description": "Run a shell command in the workspace directory. Use only when no other tool fits. Output streams in real-time. Set timeout for safety (default 20s). Prefer GitDiff over git commands, Glob over ls, Grep over grep. Commands run with shell=True.",
                "risky": True,
                "run": self.tool_bash,
            },
            "Write": {
                "schema": {"file_path": "str", "content": "str"},
                "description": "Create or overwrite a file. Parent directories are created automatically. Use for new files. For targeted changes to existing files, prefer Edit. Content must be valid UTF-8 text. Returns confirmation with file path and size.",
                "risky": True,
                "run": self.tool_write,
            },
            "Edit": {
                "schema": {
                    "file_path": "str",
                    "old_string": "str",
                    "new_string": "str",
                    "replace_all": "bool=false",
                },
                "description": "Replace text in an existing file by exact match. The old_string must be unique (or use replace_all=true for all occurrences). Include enough surrounding context to make the match unique. Returns confirmation with replacement count. Syntax is auto-verified for .py files.",
                "risky": True,
                "run": self.tool_edit,
            },
            "TodoWrite": {
                "schema": {"todos": "list[Todo]"},
                "description": "Track multi-step task progress. Each todo needs: content (what to do), status (pending/in_progress/completed), activeForm (gerund: \"Reading file...\"). Use BEFORE starting complex tasks. Mark items completed as you go. Returns the updated todo list.",
                "risky": False,
                "run": self.tool_todo_write,
            },
            "GitDiff": {
                "schema": {"path": "str='.'", "staged": "bool=false"},
                "description": "Show uncommitted changes in the git repo. Use staged=true for changes added with git add. Shows summary first, then full diff. Works only in git repositories. Returns \"(no changes)\" if working tree is clean.",
                "risky": False,
                "run": self.tool_git_diff,
            },
            "TestRunner": {
                "schema": {"path": "str='.'", "test_file": "str=''", "framework": "str='auto'"},
                "description": "Run tests and parse results. Auto-detects framework (pytest/unittest/npm test/go test/java maven) or specify manually. Shows passed/failed/error counts and extracts failure details. Use after code changes to verify correctness.",
                "risky": True,
                "run": self.tool_test_runner,
            },
            "CodeGraph": {
                "schema": {"action": "str", "target": "str=''"},
                "description": "Query code structure for cross-file understanding. action: 'scan' (rebuild import+symbol graph), 'refs' (who imports this file), 'deps' (what this file imports), 'locate' (find files related to error), 'symbols' (list functions/classes in file), 'calls' (call graph of a file). target: file path or error text.",
                "risky": False,
                "run": self.tool_code_graph,
            },
        }
        if self.doc_manager is not None:
            tools["DocSearch"] = {
                "schema": {"query": "str", "top_k": "int=5"},
                "description": "Search uploaded documents using vector+keyword hybrid retrieval (RAG). Returns the most relevant text chunks from parsed documents (PDF, DOCX, PPTX, XLSX, images, etc.). Use when the user has uploaded files and asks questions about their content.",
                "risky": False,
                "run": self.tool_doc_search,
            }
        if self.depth < self.max_depth:
            tools["Agent"] = {
                "schema": {
                    "description": "str",
                    "prompt": "str",
                    "max_steps": "int=3",
                },
                "description": "Delegate a focused subtask to a read-only sub-agent. Use for exploration that needs multiple tool calls. The sub-agent CANNOT modify files. Keep prompts specific and narrow. Set max_steps to control depth (1-8). Returns findings as text.",
                "risky": False,
                "run": self.tool_agent,
            }
        return tools

    def resolve_tool_name(self, name: str) -> str:
        return self.aliases.get(name, name)

    def tool_example(self, name: str) -> str:
        examples = {
            "Glob": '<tool>{"name":"Glob","args":{"pattern":"*.py","path":"."}}</tool>',
            "ListDir": '<tool>{"name":"ListDir","args":{"path":".","depth":2,"limit":100}}</tool>',
            "MkDir": '<tool>{"name":"MkDir","args":{"dir_path":"src/utils"}}</tool>',
            "Read": '<tool>{"name":"Read","args":{"file_path":"README.md","offset":1,"limit":10000}}</tool>',
            "Grep": '<tool>{"name":"Grep","args":{"pattern":"MoyunAgent","path":"."}}</tool>',
            "WebFetch": '<tool>{"name":"WebFetch","args":{"url":"https://example.com","prompt":"Summarize the page."}}</tool>',
            "WebSearch": '<tool>{"name":"WebSearch","args":{"query":"latest rust release 2026","allowed_domains":["blog.rust-lang.org"]}}</tool>',
            "Bash": '<tool>{"name":"Bash","args":{"command":"python -m py_compile cli.py","timeout":20}}</tool>',
            "Write": '<tool name="Write" file_path="example.py"><content>def main():\n    return 0\n</content></tool>',
            "Edit": '<tool name="Edit" file_path="example.py"><old_string>return 0</old_string><new_string>return 1</new_string></tool>',
            "TodoWrite": '<tool>{"name":"TodoWrite","args":{"todos":[{"content":"Inspect the file","status":"in_progress","activeForm":"Inspecting the file"}]}}</tool>',
            "GitDiff": '<tool>{"name":"GitDiff","args":{"path":".","staged":false}}</tool>',
            "Agent": '<tool>{"name":"Agent","args":{"description":"inspect file","prompt":"Read the target file and summarize the relevant logic.","max_steps":3}}</tool>',
            "TestRunner": '<tool>{"name":"TestRunner","args":{"path":".","framework":"auto"}}</tool>',
            "CodeGraph": '<tool>{"name":"CodeGraph","args":{"action":"scan"}}</tool>',
            "DocSearch": '<tool>{"name":"DocSearch","args":{"query":"关键词或问题","top_k":5}}</tool>',
        }
        return examples.get(name, "")

    # ==================================================================
    # Validation
    # ==================================================================
    def validate_tool(self, name: str, args: dict[str, Any]) -> None:
        if name == "Glob":
            pattern = str(args.get("pattern", "")).strip()
            if not pattern:
                raise ValueError("pattern is required. Example: \"*.py\" or \"**/*.ts\"")
            if not self.path(args.get("path", ".")).exists():
                raise ValueError("path does not exist. Use ListDir to see available directories.")
            return

        if name == "Read":
            path = self.path(args.get("file_path", ""))
            if not path.is_file():
                raise ValueError("file_path is not a file or does not exist. Check with ListDir or Glob first. Example: \"src/main.py\"")
            offset = self.as_int(args.get("offset"), 1)
            limit = self.as_int(args.get("limit"), 10000)
            if offset < 1 or limit < 1:
                raise ValueError("offset (line number, >= 1) and limit (max lines, >= 1) must be positive integers. Example: offset=1, limit=10000")
            return

        if name == "Grep":
            pattern = str(args.get("pattern", "")).strip()
            if not pattern:
                raise ValueError("pattern is required. Example: \"*.py\" or \"**/*.ts\"")
            if not self.path(args.get("path", ".")).exists():
                raise ValueError("path does not exist. Use ListDir to see available directories.")
            return

        if name == "MkDir":
            if not str(args.get("dir_path", "")).strip():
                raise ValueError("dir_path is required. Example: \"src/components\"")
            return

        if name == "WebFetch":
            url = str(args.get("url", "")).strip()
            prompt = str(args.get("prompt", "")).strip()
            if not url:
                raise ValueError("url is required. Example: \"https://docs.python.org/3/\"")
            if not prompt:
                raise ValueError("prompt is required. Describe what to extract. Example: \"Extract the function reference\"")
            parsed = urllib_parse.urlparse(url)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise ValueError("url must be a valid http(s) URL")
            return

        if name == "WebSearch":
            query = str(args.get("query", "")).strip()
            if len(query) < 2:
                raise ValueError("query must be at least 2 characters")
            allowed_domains = self.normalize_domains(args.get("allowed_domains"))
            blocked_domains = self.normalize_domains(args.get("blocked_domains"))
            if allowed_domains and blocked_domains:
                raise ValueError(
                    "cannot specify both allowed_domains and blocked_domains"
                )
            return

        if name == "Bash":
            command = str(args.get("command", "")).strip()
            timeout = self.as_int(args.get("timeout"), 20)
            if not command:
                raise ValueError("command is required. Example: \"python --version\". Prefer dedicated tools over Bash when available.")
            if timeout < 1 or timeout > 120:
                raise ValueError("timeout must be 1-120 seconds. Increase timeout for long operations. Default: 20")
            return

        if name == "Write":
            path = self.path(args.get("file_path", ""))
            if path.exists() and path.is_dir():
                raise ValueError("file_path is a directory")
            if "content" not in args:
                raise ValueError("content is required. Provide the full file content as a string.")
            return

        if name == "Edit":
            path = self.path(args.get("file_path", ""))
            if not path.is_file():
                raise ValueError("file_path is not a file or does not exist. Check with ListDir or Glob first. Example: \"src/main.py\"")
            old_string = str(args.get("old_string", ""))
            if not old_string:
                raise ValueError("old_string is required. Provide the exact text to replace. Include enough surrounding context (3-5 lines) to make it unique.")
            if "new_string" not in args:
                raise ValueError("new_string is required. Provide the replacement text.")
            text = path.read_text(encoding="utf-8", errors="replace")
            count = text.count(old_string)
            if count == 0:
                raise ValueError("old_string not found in file. Read the file first to get the exact text to replace, including surrounding context for uniqueness.")
            if not self.as_bool(args.get("replace_all"), False) and count != 1:
                raise ValueError(
                    f"old_string must occur exactly once, found {count}"
                )
            return

        if name == "TodoWrite":
            todos = args.get("todos")
            if not isinstance(todos, list) or not todos:
                raise ValueError("todos must be a non-empty list")
            valid = {"pending", "in_progress", "completed"}
            for todo in todos:
                if not isinstance(todo, dict):
                    raise ValueError("each todo must be an object")
                if not str(todo.get("content", "")).strip():
                    raise ValueError("todo content must not be empty")
                if todo.get("status") not in valid:
                    raise ValueError(
                        "todo status must be pending, in_progress, or completed"
                    )
                if not str(todo.get("activeForm", "")).strip():
                    raise ValueError("todo activeForm must not be empty")
            return

        if name == "GitDiff":
            path = self.path(args.get("path", "."))
            if not path.exists():
                raise ValueError("path does not exist. Use ListDir to see available directories.")
            return

        if name == "Agent":
            if self.depth >= self.max_depth:
                raise ValueError("delegate depth exceeded")
            if not str(args.get("description", "")).strip():
                raise ValueError("description must not be empty")
            if not str(args.get("prompt", "")).strip():
                raise ValueError("prompt is required. Describe what to extract. Example: \"Extract the function reference\"")
            max_steps = self.as_int(args.get("max_steps"), 3)
            if max_steps < 1 or max_steps > 8:
                raise ValueError("max_steps must be in [1, 8]")
            return

        if name == "ListDir":
            path = self.path(args.get("path", "."))
            if not path.exists():
                raise ValueError("path does not exist. Use Glob or ListDir on parent directory first.")
            return

        if name == "TestRunner":
            path = self.path(args.get("path", "."))
            if not path.exists():
                raise ValueError("path does not exist.")
            fw = args.get("framework", "auto")
            valid_fw = {"auto", "pytest", "unittest", "npm", "go", "maven"}
            if fw not in valid_fw:
                raise ValueError(f"framework must be one of {valid_fw}")
            return

        if name == "CodeGraph":
            action = args.get("action", "")
            valid_actions = {"scan", "refs", "deps", "locate", "symbols", "calls"}
            if action not in valid_actions:
                raise ValueError(f"action must be one of {valid_actions}")
            target = args.get("target", "")
            if action in ("refs", "deps") and not target:
                raise ValueError("target file path is required for 'refs' and 'deps' actions")
            if action == "locate" and not target:
                raise ValueError("target error text is required for 'locate' action")
            if action in ("symbols", "calls") and not target:
                raise ValueError("target file path is required for 'symbols' and 'calls' actions")
            return

        if name == "DocSearch":
            if not args.get("query", "").strip():
                raise ValueError("query is required")
            top_k = args.get("top_k", 5)
            if not isinstance(top_k, int) or top_k < 1 or top_k > 20:
                raise ValueError("top_k must be between 1 and 20")
            return

        raise ValueError(f"unsupported tool {name}")

    # ==================================================================
    # Tool execution
    # ==================================================================
    def repeated_tool_call(self, name: str, args: dict[str, Any]) -> bool:
        """Check if a tool call is a repeat within the CURRENT turn only.

        Only the last ~10 tool events are checked (not the full session
        history) so that tool calls from previous conversations loaded via
        loadSession don't incorrectly block new calls.
        """
        events = [item for item in self.session["history"] if item["role"] == "tool"]
        if not events:
            return False
        # Only inspect recent tool calls (current turn), not old history
        recent_events = events[-10:]
        # Block: if this tool+args was EVER called successfully in recent events,
        # it's a repeat. The result is already in the conversation history.
        # This catches patterns like Read→Write→Read where the "last 2" check
        # misses because Write events are in between.
        for ev in recent_events:
            if ev["name"] == name and ev["args"] == args:
                content = ev.get("content", "")
                if not content.startswith("error:"):
                    return True
        # Block: if this tool+args failed in the current turn, don't retry
        for ev in recent_events:
            if ev["name"] == name and ev["args"] == args:
                content = ev.get("content", "")
                if content.startswith("error:"):
                    return True
        return False

    def approve(self, name: str, args: dict[str, Any]) -> bool:
        if self.read_only:
            return False
        if self.approval_policy == "auto":
            return True
        if self.approval_policy == "never":
            return False
        try:
            answer = input(
                f"approve {name} {json.dumps(args, ensure_ascii=True)}? [y/N] "
            )
        except EOFError:
            return False
        return answer.strip().lower() in {"y", "yes"}

    def run_tool(self, name: str, args: dict[str, Any]) -> str:
        canonical = self.resolve_tool_name(name)
        tool = self.tools.get(canonical)
        if tool is None:
            return f"error: unknown tool '{name}'"
        args = args or {}
        try:
            self.validate_tool(canonical, args)
        except Exception as exc:
            message = f"error: invalid arguments for {canonical}: {exc}"
            example = self.tool_example(canonical)
            return message if not example else f"{message}\nexample: {example}"
        if self.repeated_tool_call(canonical, args):
            return (
                f"error: repeated identical tool call for {canonical}; "
                "choose a different tool or return a final answer"
            )
        if tool["risky"] and not self.approve(canonical, args):
            return f"error: read-only mode — no project is open. Open a project folder first to use {canonical}." 
        self.event_callback({
            "type": "tool_start",
            "name": canonical,
            "args": {k: str(v)[:200] for k, v in args.items()},
        })
        # Auto-checkpoint before file-modifying tools
        if canonical in ("Edit", "Write"):
            self._create_checkpoint(canonical, args)
        try:
            result = clip(tool["run"](args))
        except Exception as exc:
            return f"error: tool {canonical} failed: {exc}"

        # Post-verification: auto-check syntax after file modifications
        if canonical in ("Edit", "Write"):
            verify_note = self._verify_file(args.get("file_path", ""), canonical)
            if verify_note:
                result = result + "\n" + verify_note
        return result

    def _verify_file(self, file_path: str, tool_name: str) -> str:
        if not file_path:
            return ""
        p = self.path(file_path)
        if not p.suffix == ".py":
            return ""
        import subprocess as sp
        try:
            proc = sp.run(
                ["python", "-m", "py_compile", str(p)],
                cwd=str(self.workdir), capture_output=True, text=True, timeout=15
            )
            if proc.returncode == 0:
                return "[verify] Python syntax: OK"
            err = proc.stderr.strip() or proc.stdout.strip()
            return "[verify] Python syntax: FAILED\n" + err[:500]
        except Exception as exc:
            return f"[verify] Could not check: {exc}"
    # ------------------------------------------------------------------
    # Checkpoints — auto-commit before file modifications for rollback
    # ------------------------------------------------------------------
    def _create_checkpoint(self, tool_name: str, args: dict) -> None:
        """Create a git checkpoint commit before Edit/Write modifies files."""
        if not self.workspace.is_git_repository:
            return
        file_path = args.get("file_path", "")
        if not file_path:
            return
        workdir = str(self.workdir)
        try:
            full_path = os.path.join(workdir, file_path)
            # Stage the file's current state (before modification)
            subprocess.run(
                ["git", "add", "--", file_path],
                cwd=workdir, capture_output=True, timeout=5,
            )
            # Only commit if there's something staged
            staged = subprocess.run(
                ["git", "diff", "--cached", "--quiet"],
                cwd=workdir, capture_output=True, timeout=5,
            )
            if staged.returncode != 0:
                checkpoints = self.session.setdefault("checkpoints", [])
                cp_num = len(checkpoints) + 1
                subprocess.run(
                    ["git", "commit", "-m", f"checkpoint-{cp_num}: before {tool_name}", "--quiet"],
                    cwd=workdir, capture_output=True, timeout=10,
                )
                # Get the commit hash
                hash_result = subprocess.run(
                    ["git", "rev-parse", "HEAD"],
                    cwd=workdir, capture_output=True, text=True, timeout=5,
                )
                cp_hash = hash_result.stdout.strip()
                checkpoints.append({
                    "id": cp_num,
                    "hash": cp_hash,
                    "timestamp": self.now(),
                    "file": file_path,
                    "tool": tool_name,
                    "label": f"checkpoint-{cp_num}",
                })
                self.event_callback({"type": "checkpoint", "checkpoints": checkpoints})
                self.event_callback({
                    "type": "commentary",
                    "content": f"📸 自动保存检查点 #{cp_num}: before {tool_name}",
                })
        except Exception:
            pass  # Non-fatal: checkpoint creation failure shouldn't block the tool

    def get_checkpoints(self) -> list[dict]:
        """Return the list of checkpoints for the current session."""
        return self.session.get("checkpoints", [])

    def rollback_checkpoint(self, cp_id: int) -> dict:
        """Revert a checkpoint commit. Returns status dict."""
        if not self.workspace.is_git_repository:
            return {"status": "error", "message": "Not a git repository"}
        checkpoints = self.session.get("checkpoints", [])
        cp = next((c for c in checkpoints if c["id"] == cp_id), None)
        if not cp:
            return {"status": "error", "message": f"Checkpoint {cp_id} not found"}
        workdir = str(self.workdir)
        try:
            # First commit any current changes so we don't lose them
            subprocess.run(
                ["git", "add", "-A"],
                cwd=workdir, capture_output=True, timeout=5,
            )
            subprocess.run(
                ["git", "commit", "-m", "auto-save before checkpoint rollback", "--quiet", "--allow-empty"],
                cwd=workdir, capture_output=True, timeout=10,
            )
            # Revert the checkpoint commit (undo the pre-modification snapshot)
            result = subprocess.run(
                ["git", "revert", "--no-edit", cp["hash"]],
                cwd=workdir, capture_output=True, text=True, timeout=15,
            )
            if result.returncode != 0:
                # Abort the revert if it failed (conflicts)
                subprocess.run(
                    ["git", "revert", "--abort"],
                    cwd=workdir, capture_output=True, timeout=5,
                )
                return {"status": "error", "message": f"Revert failed: {result.stderr[:200]}"}
            # Remove this and all later checkpoints
            self.session["checkpoints"] = [c for c in checkpoints if c["id"] < cp_id]
            self.event_callback({"type": "checkpoint", "checkpoints": self.session["checkpoints"]})
            return {"status": "ok", "reverted": cp["label"]}
        except Exception as exc:
            return {"status": "error", "message": str(exc)[:200]}

    # ------------------------------------------------------------------
    # Workspace switching
    # ------------------------------------------------------------------
    def set_workspace(self, new_workdir: str | os.PathLike[str]) -> None:
        """Switch the agent's working directory and scope root.

        Called when the user selects a different project folder in the GUI.
        Rebuilds the WorkspaceContext so environment_prompt and memory files
        reflect the new directory.
        """
        from .workspace import WorkspaceContext

        new_path = Path(new_workdir).resolve()
        if not new_path.is_dir():
            raise ValueError(f"not a directory: {new_path}")

        self.workdir = new_path
        self.workspace = WorkspaceContext.build(str(new_path))
        # Use git repo root as scope_root (same as __init__), so the agent
        # can access files across the whole repo, not just the subdirectory.
        self.scope_root = Path(self.workspace.repo_root).resolve()
        # Dynamic read_only: block risky tools only when the agent is
        # operating in its own source directory (no user project open).
        # For git repos, workdir != git_root means we are in a sub-project.
        # For non-git dirs, compare against the server's own root so that
        # E:	est (user project) != D:\MoyunAgent\Moyun (server root).
        self.read_only = (self.workdir.resolve() == self._server_root)

        # Keep session record in sync
        if self.session is not None:
            self.session["workspace_root"] = self.workspace.repo_root

        # Rebuild system prompt so it reflects the new environment
        self.prefix = self.build_prefix()

    # ------------------------------------------------------------------
    # Path helpers
    # ------------------------------------------------------------------
    def path(self, raw_path: Any) -> Path:
        raw = str(raw_path).strip()
        if not raw:
            raise ValueError("path must not be empty")
        path = Path(raw)
        resolved = (path if path.is_absolute() else self.workdir / path).resolve()
        try:
            resolved.relative_to(self.scope_root)
        except Exception as exc:
            raise ValueError(f"path escapes workspace: {raw}") from exc
        return resolved

    def display_path(self, path: Path) -> str:
        for base in (self.workdir, self.scope_root):
            try:
                return str(path.relative_to(base))
            except Exception:
                pass
        return str(path)

    def should_ignore_path(self, path: Path) -> bool:
        try:
            parts = path.relative_to(self.scope_root).parts
        except Exception:
            parts = path.parts
        return any(part in IGNORED_PATH_NAMES for part in parts)

    # ------------------------------------------------------------------
    # Tool implementations
    # ------------------------------------------------------------------
    def tool_glob(self, args: dict[str, Any]) -> str:
        pattern = str(args.get("pattern", "")).strip()
        base = self.path(args.get("path", "."))
        include_hidden = self.as_bool(args.get("include_hidden"), False)
        if base.is_file():
            matches = [base] if base.match(pattern) else []
        else:
            matches = [
                item
                for item in base.glob(pattern)
                if include_hidden or not self.should_ignore_path(item)
            ]
        return "\n".join(self.display_path(path) for path in matches[:500]) or "(no matches)"

    def tool_list_dir(self, args: dict[str, Any]) -> str:
        """List directory tree with controlled depth, dirs-first, compact format."""
        import os as _os
        base = self.path(str(args.get("path", ".")))
        depth = self.as_int(args.get("depth"), 2)
        offset = self.as_int(args.get("offset"), 0)
        limit = self.as_int(args.get("limit"), 200)

        if not base.exists():
            return f"error: path not found: {self.display_path(base)}"
        if not base.is_dir():
            return f"error: not a directory: {self.display_path(base)}"

        all_lines = []
        prefix_len = len(str(base)) + 1

        def walk(dirpath, current_depth):
            if current_depth > depth:
                return
            try:
                entries = sorted(_os.scandir(dirpath), key=lambda e: (not e.is_dir(), e.name.lower()))
            except PermissionError:
                all_lines.append(("  " * current_depth) + "[permission denied]")
                return
            dirs = [e for e in entries if e.is_dir()]
            files = [e for e in entries if e.is_file()]
            for d in dirs:
                rel = str(d.path)[prefix_len:]
                all_lines.append(("  " * current_depth) + rel + "/")
                walk(d.path, current_depth + 1)
            for f in files:
                rel = str(f.path)[prefix_len:]
                try:
                    size = f.stat().st_size
                except OSError:
                    size = 0
                if size >= 1024:
                    size_str = f" ({size // 1024}K)"
                else:
                    size_str = f" ({size}B)" if size > 0 else ""
                all_lines.append(("  " * current_depth) + rel + size_str)

        walk(base, 0)
        total = len(all_lines)
        sliced = all_lines[offset:offset + limit]
        result = "\n".join(sliced)
        if offset > 0 or total > offset + limit:
            result += f"\n\n(displaying {len(sliced)}/{total} items, offset={offset}, limit={limit})"
        return result

    def tool_mkdir(self, args: dict[str, Any]) -> str:
        """Create a directory. Idempotent with parents=true (default)."""
        dir_path = self.path(args["dir_path"])
        parents = args.get("parents", True)
        if parents:
            dir_path.mkdir(parents=True, exist_ok=True)
            return f"created: {self.display_path(dir_path)}"
        if dir_path.exists():
            return f"directory already exists: {self.display_path(dir_path)}"
        dir_path.mkdir(parents=False)
        return f"created: {self.display_path(dir_path)}"

    def tool_read(self, args: dict[str, Any]) -> str:
        path = self.path(args["file_path"])
        text = path.read_text(encoding="utf-8", errors="replace")
        total_chars = len(text)
        total_tokens_est = total_chars // 2
        # offset is line-based (1-indexed) — this is what the model expects
        # for paginated reading. limit is max lines to read.
        # Default limit 10000 lines covers virtually all source files in one call.
        offset = self.as_int(args.get("offset"), 1)
        limit = self.as_int(args.get("limit"), 10000)
        lines = text.splitlines()
        total_lines = len(lines)
        excerpt = lines[offset - 1 : offset - 1 + limit]
        body = "\n".join(
            f"{number:>6}\t{line}"
            for number, line in enumerate(excerpt, start=offset)
        )
        remaining = max(0, total_lines - (offset - 1 + limit))
        header = f"# {self.display_path(path)} ({total_lines} lines, ~{total_tokens_est} tokens"
        if remaining > 0:
            header += f", showing {offset}-{offset + len(excerpt) - 1}, {remaining} more lines below"
        header += ")\n"
        return header + body

    def tool_grep(self, args: dict[str, Any]) -> str:
        pattern = str(args.get("pattern", "")).strip()
        base = self.path(args.get("path", "."))
        glob_filter = str(args.get("glob", "")).strip()
        max_res = self.as_int(args.get("max_results"), 50)
        if shutil.which("rg"):
            command = ["rg", "-n", "--smart-case", "--max-count", str(max_res)]
            if glob_filter:
                command.extend(["--glob", glob_filter])
            command.extend([pattern, str(base)])
            result = subprocess.run(
                command,
                cwd=self.workdir,
                capture_output=True,
                text=True,
                check=False,
            )
            return (
                result.stdout.strip()
                or result.stderr.strip()
                or "(no matches)"
            )

        matches: list[str] = []
        try:
            regex = re.compile(pattern, re.IGNORECASE)
        except re.error:
            regex = re.compile(re.escape(pattern), re.IGNORECASE)

        files = (
            [base]
            if base.is_file()
            else [item for item in base.rglob("*") if item.is_file()]
        )
        for file_path in files:
            if self.should_ignore_path(file_path):
                continue
            if glob_filter and not file_path.match(glob_filter):
                continue
            lines = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
            for number, line in enumerate(lines, start=1):
                if regex.search(line):
                    matches.append(
                        f"{self.display_path(file_path)}:{number}:{line}"
                    )
                    if len(matches) >= max_res:
                        return "\n".join(matches)
        return "\n".join(matches) or "(no matches)"

    def tool_web_fetch(self, args: dict[str, Any]) -> str:
        start = time.time()
        url = str(args["url"]).strip()
        prompt = str(args["prompt"]).strip()
        final_url, status, reason, body, content_type = self.make_request(url)
        raw_text = self.decode_body(body, content_type)
        title = self.html_title(raw_text)
        result_text = (
            self.html_to_text(raw_text)
            if "html" in content_type.lower()
            else clip(raw_text, MAX_WEB_TEXT)
        )
        payload = {
            "url": url,
            "finalUrl": final_url,
            "title": title,
            "bytes": len(body),
            "code": status,
            "codeText": reason,
            "durationMs": int((time.time() - start) * 1000),
            "contentType": content_type,
            "result": f"Prompt: {prompt}\n\nFetched content:\n{result_text}",
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)

    def tool_web_search(self, args: dict[str, Any]) -> str:
        start = time.time()
        query = str(args["query"]).strip()
        allowed_domains = self.normalize_domains(args.get("allowed_domains"))
        blocked_domains = self.normalize_domains(args.get("blocked_domains"))
        query_variants = [query]
        if allowed_domains:
            query_variants.append(
                query
                + " "
                + " ".join(f"site:{domain}" for domain in allowed_domains)
            )

        last_response = {
            "query": query,
            "searchUrl": "",
            "engine": "duckduckgo-lite",
            "status": 0,
            "statusText": "",
            "results": [],
        }
        for variant in query_variants:
            for base_url, engine in (
                ("https://lite.duckduckgo.com/lite/?", "duckduckgo-lite"),
                ("https://html.duckduckgo.com/html/?", "duckduckgo-html"),
            ):
                search_url = base_url + urllib_parse.urlencode({"q": variant})
                final_url, status, reason, body, content_type = self.make_request(
                    search_url
                )
                raw_html = self.decode_body(body, content_type)
                results = self.parse_search_results(
                    raw_html, allowed_domains, blocked_domains
                )
                last_response = {
                    "query": query,
                    "searchUrl": final_url,
                    "engine": engine,
                    "status": status,
                    "statusText": reason,
                    "results": results,
                }
                if results:
                    payload = dict(last_response)
                    payload["durationSeconds"] = round(time.time() - start, 3)
                    return json.dumps(payload, ensure_ascii=False, indent=2)

        payload = {
            **last_response,
            "durationSeconds": round(time.time() - start, 3),
        }
        payload["note"] = "No results matched the query and domain filters."
        return json.dumps(payload, ensure_ascii=False, indent=2)

    def tool_bash(self, args: dict[str, Any]) -> str:
        command = str(args.get("command", "")).strip()
        timeout = self.as_int(args.get("timeout"), 20)
        import time as _time
        proc = subprocess.Popen(
            command,
            cwd=self.workdir,
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        stdout_lines = []
        stderr_lines = []
        try:
            deadline = _time.time() + timeout
            while proc.poll() is None and _time.time() < deadline:
                line = proc.stdout.readline()
                if line:
                    stdout_lines.append(line)
                    self.event_callback({
                        "type": "tool_output_delta",
                        "name": "Bash",
                        "content": line,
                    })
                else:
                    _time.sleep(0.02)
            if proc.poll() is None:
                proc.kill()
                proc.wait()
                return "error: command timed out after " + str(timeout) + "s\nstdout:\n" + "".join(stdout_lines[-30:]).strip() + "\nstderr: (killed)"
        except Exception as exc:
            proc.kill()
            proc.wait()
            return "error: command failed: " + str(exc)
        try:
            remaining = proc.stderr.read()
            if remaining:
                stderr_lines.append(remaining)
        except Exception:
            pass
        rc = proc.returncode
        out_text = "".join(stdout_lines).strip()
        err_text = "".join(stderr_lines).strip()
        parts = [f"exit_code: {rc}"]
        if out_text:
            parts.append(f"stdout:\n{out_text}")
        else:
            parts.append("stdout: (success, no output)")
        if err_text:
            parts.append(f"stderr:\n{err_text}")
        else:
            parts.append("stderr: (empty)")
        return "\n".join(parts)

    def tool_write(self, args: dict[str, Any]) -> str:
        path = self.path(args["file_path"])
        content = str(args["content"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return f"wrote {self.display_path(path)} ({len(content)} chars)"

    def tool_edit(self, args: dict[str, Any]) -> str:
        path = self.path(args["file_path"])
        old_string = str(args["old_string"])
        new_string = str(args["new_string"])
        replace_all = self.as_bool(args.get("replace_all"), False)
        text = path.read_text(encoding="utf-8", errors="replace")
        count = text.count(old_string)
        if count == 0:
            raise ValueError("old_string not found in file. Read the file first to get the exact text to replace, including surrounding context for uniqueness.")
        if replace_all:
            path.write_text(text.replace(old_string, new_string), encoding="utf-8")
            return f"patched {self.display_path(path)} ({count} replacements)"
        if count != 1:
            raise ValueError(
                f"old_string must occur exactly once, found {count}"
            )
        path.write_text(text.replace(old_string, new_string, 1), encoding="utf-8")
        return f"patched {self.display_path(path)}"

    def tool_todo_write(self, args: dict[str, Any]) -> str:
        old_todos = list(self.session["memory"].get("todos", []))
        todos = args["todos"]
        all_done = all(todo["status"] == "completed" for todo in todos)
        self.session["memory"]["todos"] = [] if all_done else todos
        if todos and not self.session["memory"]["task"]:
            self.session["memory"]["task"] = clip(str(todos[0]["content"]), 300)
        return json.dumps(
            {"oldTodos": old_todos, "newTodos": self.session["memory"]["todos"]},
            ensure_ascii=False,
            indent=2,
        )

    def tool_git_diff(self, args: dict[str, Any]) -> str:
        base = self.path(args.get("path", "."))
        staged = self.as_bool(args.get("staged"), False)
        stat_cmd = ["git", "diff"]
        if staged:
            stat_cmd.append("--cached")
        stat_cmd.extend(["--stat", "--", str(base)])
        stat_result = subprocess.run(
            stat_cmd, cwd=self.workdir, capture_output=True, text=True,
            timeout=15, check=False,
        )
        diff_cmd = ["git", "diff"]
        if staged:
            diff_cmd.append("--cached")
        diff_cmd.extend(["--", str(base)])
        diff_result = subprocess.run(
            diff_cmd, cwd=self.workdir, capture_output=True, text=True,
            timeout=15, check=False,
        )
        summary = stat_result.stdout.strip()
        diff_text = diff_result.stdout.strip()
        if not diff_text and not summary:
            return "(no changes)"
        parts = []
        if summary:
            parts.append(f"Summary:\n{summary}")
        if diff_text:
            parts.append(f"Diff:\n{clip(diff_text, MAX_TOOL_OUTPUT)}")
        return "\n\n".join(parts)

    def tool_test_runner(self, args: dict[str, Any]) -> str:
        """Run tests with auto-framework detection and structured result parsing."""
        import re as _re

        path = self.path(args.get("path", "."))
        test_file = args.get("test_file", "")
        framework = args.get("framework", "auto")

        # Auto-detect framework
        if framework == "auto":
            framework = self._detect_test_framework(path)

        # Build command based on framework
        if framework == "pytest":
            cmd = ["python", "-m", "pytest", "-v", "--tb=short"]
            if test_file:
                cmd.append(str(path / test_file))
            else:
                cmd.append(str(path))
        elif framework == "unittest":
            cmd = ["python", "-m", "unittest", "discover", "-s", str(path)]
            if test_file:
                cmd = ["python", "-m", "unittest", str(path / test_file)]
        elif framework == "npm":
            cmd = ["npm", "test", "--", "--no-watch"]
            if test_file:
                cmd.extend(["--", test_file])
        elif framework == "go":
            cmd = ["go", "test", "-v", "./..."]
            if test_file:
                cmd = ["go", "test", "-v", test_file]
        elif framework == "maven":
            cmd = ["mvn", "test", "-q"]
            if test_file:
                cmd = ["mvn", "test", "-Dtest=" + test_file, "-q"]
        else:
            return f"error: unsupported framework '{framework}'"

        # Run the test command
        try:
            result = subprocess.run(
                cmd,
                cwd=str(self.workdir),
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return "error: test execution timed out after 120 seconds"
        except FileNotFoundError:
            return f"error: command '{cmd[0]}' not found. Is the framework installed?"

        stdout = result.stdout.strip()
        stderr = result.stderr.strip()
        output = stdout or stderr

        # Parse results based on framework
        summary = self._parse_test_output(output, framework)

        # Include failure details if any
        if result.returncode != 0:
            # Extract failure snippets (last 50 lines of output)
            lines = output.split("\n")
            failure_snippet = "\n".join(lines[-50:]) if len(lines) > 50 else output
            return f"{summary}\n\nFailed tests details:\n{clip(failure_snippet, 3000)}"

        return summary

    def tool_code_graph(self, args: dict[str, Any]) -> str:
        """Query code structure: import graph, references, dependencies, error location."""
        from .codegraph import build_graph, find_dependencies, find_references, load_graph, locate_error, save_graph

        action = args.get("action", "")
        target = args.get("target", "")
        project_path = self.workspace.cwd
        graph_path = project_path / ".moyun-agent" / "code_graph.json"

        if action == "scan":
            graph = build_graph(project_path)
            node_count = len(graph.get("files", {}))
            edge_count = sum(len(v.get("imports", [])) for v in graph["files"].values())
            save_graph(graph, graph_path)
            return f"Code graph built: {node_count} files, {edge_count} import edges. Saved to .moyun-agent/code_graph.json"

        # For refs/deps/locate, load existing graph
        graph = load_graph(graph_path)
        if not graph:
            return "No code graph found. Run CodeGraph with action='scan' first."

        if action == "refs":
            refs = find_references(graph, target)
            if not refs:
                return f"No files found that import '{target}'."
            return f"Files that import '{target}':\n" + "\n".join(f"  - {r}" for r in refs)

        if action == "deps":
            deps = find_dependencies(graph, target)
            if not deps:
                return f"No dependencies found for '{target}'."
            return f"Dependencies of '{target}':\n" + "\n".join(f"  - {d}" for d in deps)

        if action == "locate":
            results = locate_error(target, graph, project_path)
            if not results:
                return f"Could not locate files related to error: {target}"
            return f"Files related to error:\n" + "\n".join(f"  - {r}" for r in results)

        if action == "symbols":
            target_file = target
            file_info = graph.get("files", {}).get(target_file, {})
            symbols = file_info.get("symbols", [])
            if not symbols:
                return f"No symbols found in '{target_file}'."
            lines = [f"Symbols in '{target_file}':"]
            for s in symbols:
                lines.append(f"  - {s['type']} {s['name']} (line {s['line']})")
            return "\n".join(lines)

        if action == "calls":
            target_file = target
            file_info = graph.get("files", {}).get(target_file, {})
            calls = file_info.get("calls", {})
            if not calls:
                return f"No call graph found in '{target_file}'."
            lines = [f"Call graph in '{target_file}':"]
            for caller, callees in calls.items():
                lines.append(f"  {caller}() -> {', '.join(callees)}")
            return "\n".join(lines)

        return f"Unknown action: {action}. Use 'scan', 'refs', 'deps', 'locate', 'symbols', or 'calls'."

    def tool_doc_search(self, args: dict[str, Any]) -> str:
        """Search uploaded documents using RAG (vector+keyword hybrid retrieval)."""
        if self.doc_manager is None:
            return "No document manager available. Documents must be uploaded first."

        query = args.get("query", "").strip()
        top_k = args.get("top_k", 5)

        results = self.doc_manager.search(query, top_k=top_k)
        if not results:
            # Provide context about available documents so the agent can
            # decide on a fallback strategy (e.g. Read the file directly)
            docs = self.doc_manager.list_documents()
            if not docs:
                return f"No documents uploaded. Cannot search for: '{query}'"
            doc_info = []
            has_parse_errors = False
            for d in docs:
                status = d.get("status", "unknown")
                line = f"  - {d['filename']} (status={status}, chunks={d.get('chunk_count', 0)})"
                if d.get("parse_error"):
                    line += f" [parse error: {d['parse_error'][:80]}]"
                    has_parse_errors = True
                doc_info.append(line)
            msg = f"No relevant content found for query: '{query}'\n"
            msg += f"Available documents:\n" + "\n".join(doc_info)
            if has_parse_errors or any(d.get("chunk_count", 0) == 0 for d in docs):
                msg += "\nSome documents failed to parse or have no chunks. Try using the Read tool to read the file directly."
            return msg

        parts = []
        for r in results:
            page_info = f", page {r['page']}" if "page" in r else ""
            header = f"[{r['filename']} (chunk {r['chunk_idx']}{page_info}, score {r['score']:.2f})]"
            parts.append(f"{header}\n{r['text']}")
        return "\n\n---\n\n".join(parts)

    def _detect_test_framework(self, path: Path) -> str:
        """Auto-detect test framework from project files."""
        # Check for Python frameworks
        if (path / "pytest.ini").exists() or (path / "pyproject.toml").exists():
            # Check if pyproject.toml has pytest config
            if (path / "pyproject.toml").exists():
                try:
                    content = (path / "pyproject.toml").read_text(encoding="utf-8")
                    if "[tool.pytest" in content:
                        return "pytest"
                except Exception:
                    pass
            return "pytest"
        if (path / "setup.cfg").exists():
            try:
                content = (path / "setup.cfg").read_text(encoding="utf-8")
                if "[tool:pytest]" in content:
                    return "pytest"
            except Exception:
                pass
        # Check for test files
        test_files = list(path.rglob("test_*.py")) + list(path.rglob("*_test.py"))
        if test_files:
            return "pytest"

        # Check for Node.js
        if (path / "package.json").exists():
            try:
                pkg = json.loads((path / "package.json").read_text(encoding="utf-8"))
                if "scripts" in pkg and "test" in pkg["scripts"]:
                    return "npm"
            except Exception:
                pass

        # Check for Go
        if (path / "go.mod").exists():
            return "go"

        # Check for Java/Maven
        if (path / "pom.xml").exists():
            return "maven"

        return "pytest"  # Default fallback

    def _parse_test_output(self, output: str, framework: str) -> str:
        """Parse test output and return a structured summary."""
        import re as _re

        lines = output.split("\n")
        summary_lines = []

        if framework == "pytest":
            # Look for pytest summary line like "3 passed, 1 failed in 2.34s"
            for line in reversed(lines):
                if "passed" in line or "failed" in line or "error" in line:
                    summary_lines.append(line.strip())
                    break
            # Also get the header line
            for line in lines:
                if "test session starts" in line.lower() or "=====" in line:
                    summary_lines.insert(0, line.strip())
                    break

        elif framework == "unittest":
            # Look for unittest summary like "Ran 5 tests in 0.123s"
            for line in reversed(lines):
                if line.startswith("Ran ") or "OK" in line or "FAILED" in line:
                    summary_lines.append(line.strip())

        elif framework == "npm":
            # npm test output varies, look for pass/fail counts
            for line in lines:
                if "Tests:" in line or "Test Suites:" in line or "passed" in line.lower():
                    summary_lines.append(line.strip())

        elif framework == "go":
            # Go test output: "ok  package  0.123s" or "FAIL  package  0.123s"
            for line in lines:
                if line.startswith("ok") or line.startswith("FAIL") or "--- PASS" in line or "--- FAIL" in line:
                    summary_lines.append(line.strip())

        elif framework == "maven":
            # Maven: "Tests run: X, Failures: Y, Errors: Z"
            for line in lines:
                if "Tests run:" in line or "BUILD SUCCESS" in line or "BUILD FAILURE" in line:
                    summary_lines.append(line.strip())

        if not summary_lines:
            # Fallback: return last 5 lines
            summary_lines = lines[-5:] if len(lines) > 5 else lines

        return "\n".join(summary_lines)

    # ------------------------------------------------------------------
    # Static utility methods
    # ------------------------------------------------------------------
    _stream_tag_buffer: str = ""

    @classmethod
    def _reset_stream_filter(cls):
        """Reset tag-filter state before each model response."""
        cls._stream_tag_buffer = ""

    @classmethod
    def _filter_stream_text(cls, text: str) -> str:
        """Remove <tool>...</tool> and <final>...</final> tags from streaming deltas.
        Call _reset_stream_filter() before each new model response."""
        if cls._stream_tag_buffer:
            combined = cls._stream_tag_buffer + text
            cls._stream_tag_buffer = ""
        else:
            combined = text

        result: list[str] = []
        i = 0
        while i < len(combined):
            if combined[i] == '<':
                rest = combined[i:]
                for prefix in ('<thinking', '<tool', '<final', '</thinking', '</tool', '</final'):
                    if rest.startswith(prefix):
                        # Buffer from '<' onward -- likely a control tag
                        cls._stream_tag_buffer = combined[i:]
                        return ''.join(result)
                # Not a control tag, pass '<' through
                result.append('<')
                i += 1
            else:
                result.append(combined[i])
                i += 1
        return ''.join(result)

    _stream_tag_state: str = ""   # "", "thinking", "tool", "final"
    _stream_thinking_buf: str = ""

    @classmethod
    def _reset_stream_state(cls):
        """Reset all tag-parsing state before each model response."""
        cls._stream_tag_buffer = ""
        cls._stream_tag_state = ""
        cls._stream_thinking_buf = ""

    @classmethod
    def _parse_stream_chunk(cls, text: str):
        """Parse a streaming content chunk, yielding (event_type, content) tuples.
        Routes <thinking>...</thinking> content as 'thinking_delta' and
        non-tag content as 'text_delta'. Strips <tool>...</tool> and <final>...</final>."""
        if cls._stream_tag_buffer:
            combined = cls._stream_tag_buffer + text
            cls._stream_tag_buffer = ""
        else:
            combined = text

        i = 0
        out: list[str] = []
        while i < len(combined):
            if combined[i] == '<':
                rest = combined[i:]
                # Detect tag boundaries (complete or partial)
                tag_name = ""
                is_close = False
                for prefix, name in [('<thinking', 'thinking'), ('</thinking', 'thinking'),
                                      ('<tool', 'tool'), ('</tool', 'tool'),
                                      ('<final', 'final'), ('</final', 'final')]:
                    if rest.startswith(prefix):
                        tag_name = name
                        is_close = prefix.startswith('</')
                        break
                    # Partial match: prefix starts with our incomplete text
                    # e.g. "<th" matches "'<thinking'.startswith('<th')"
                    if prefix.startswith(rest):
                        cls._stream_tag_buffer = combined[i:]
                        if out:
                            yield ('text_delta' if cls._stream_tag_state != 'thinking' else 'thinking_delta', ''.join(out))
                        return

                if tag_name:
                    # Find end of this tag '>'
                    gt = rest.find('>')
                    if gt == -1:
                        # Incomplete tag - buffer and finish
                        cls._stream_tag_buffer = combined[i:]
                        if out:
                            yield ('text_delta' if cls._stream_tag_state != 'thinking' else 'thinking_delta', ''.join(out))
                        return

                    # Flush accumulated output before switching state
                    if out:
                        emit_type = 'thinking_delta' if cls._stream_tag_state == 'thinking' else 'text_delta'
                        yield (emit_type, ''.join(out))
                        out.clear()

                    if tag_name == 'thinking':
                        if is_close and cls._stream_tag_state == 'thinking':
                            cls._stream_tag_state = ""
                            if cls._stream_thinking_buf:
                                yield ('thinking_delta', cls._stream_thinking_buf)
                                cls._stream_thinking_buf = ""
                        elif not is_close:
                            cls._stream_tag_state = 'thinking'
                    elif tag_name == 'tool':
                        cls._stream_tag_state = 'tool' if not is_close else ''
                    elif tag_name == 'final':
                        cls._stream_tag_state = 'final' if not is_close else ''

                    i += gt + 1
                else:
                    # Not a control tag
                    ch = combined[i]
                    if cls._stream_tag_state == 'thinking':
                        cls._stream_thinking_buf += ch
                    elif cls._stream_tag_state not in ('tool', 'final'):
                        out.append(ch)
                    i += 1
            else:
                ch = combined[i]
                if cls._stream_tag_state == 'thinking':
                    cls._stream_thinking_buf += ch
                elif cls._stream_tag_state not in ('tool', 'final'):
                    out.append(ch)
                i += 1

        if out:
            emit_type = 'thinking_delta' if cls._stream_tag_state == 'thinking' else 'text_delta'
            yield (emit_type, ''.join(out))

    @classmethod
    def _flush_stream_parse(cls):
        """Flush any remaining buffered content at end of stream."""
        if cls._stream_tag_state == 'thinking' and cls._stream_thinking_buf:
            yield ('thinking_delta', cls._stream_thinking_buf)
            cls._stream_thinking_buf = ""
        cls._stream_tag_state = ""
        cls._stream_tag_buffer = "" 

    @staticmethod
    def as_int(value: Any, default: int) -> int:
        if value is None or value == "":
            return default
        return int(value)

    @staticmethod
    def as_bool(value: Any, default: bool = False) -> bool:
        if value is None:
            return default
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return bool(value)
        return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}

    @staticmethod
    def normalize_domains(values: Any) -> list[str]:
        if not values:
            return []
        if isinstance(values, str):
            values = [part.strip() for part in values.split(",")]
        return [str(value).strip().lower() for value in values if str(value).strip()]

    @staticmethod
    def host_matches_domain(hostname: str, domain: str) -> bool:
        hostname = hostname.lower()
        domain = domain.lower()
        return hostname == domain or hostname.endswith("." + domain)

    @staticmethod
    def make_request(
        url: str, timeout: int = DEFAULT_WEB_TIMEOUT
    ) -> tuple[str, int, str, bytes, str]:
        req = urllib_request.Request(
            url,
            headers={
                "User-Agent": NETWORK_USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
        )
        try:
            with urllib_request.urlopen(req, timeout=timeout) as response:
                body = response.read(MAX_WEB_BYTES + 1)
                if len(body) > MAX_WEB_BYTES:
                    body = body[:MAX_WEB_BYTES]
                status = getattr(response, "status", response.getcode())
                reason = getattr(response, "reason", "") or ""
                content_type = response.headers.get("Content-Type", "")
                return (
                    response.geturl(),
                    int(status),
                    str(reason),
                    body,
                    content_type,
                )
        except urllib_error.HTTPError as exc:
            body = exc.read(MAX_WEB_BYTES + 1)[:MAX_WEB_BYTES]
            return (
                exc.geturl(),
                int(exc.code),
                str(exc.reason or ""),
                body,
                exc.headers.get("Content-Type", ""),
            )
        except urllib_error.URLError as exc:
            return (url, 0, str(exc.reason or "connection failed"), b"", "")
        except Exception as exc:
            return (url, 0, str(exc)[:200], b"", "")

    @staticmethod
    def decode_body(body: bytes, content_type: str) -> str:
        charset_match = re.search(
            r"charset=([A-Za-z0-9._-]+)", content_type, re.I
        )
        encoding = charset_match.group(1) if charset_match else "utf-8"
        try:
            return body.decode(encoding, errors="replace")
        except LookupError:
            return body.decode("utf-8", errors="replace")

    @staticmethod
    def html_to_text(raw_html: str) -> str:
        text = re.sub(r"(?is)<script.*?>.*?</script>", " ", raw_html)
        text = re.sub(r"(?is)<style.*?>.*?</style>", " ", text)
        text = re.sub(r"(?is)<!--.*?-->", " ", text)
        text = re.sub(r"(?i)<br\s*/?>", "\n", text)
        text = re.sub(r"(?i)</(p|div|li|section|article|h[1-6]|tr)>", "\n", text)
        text = re.sub(r"(?s)<[^>]+>", " ", text)
        text = html.unescape(text)
        text = re.sub(r"\r", "", text)
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n\s*\n+", "\n\n", text)
        return clip(text.strip(), MAX_WEB_TEXT)

    @staticmethod
    def html_title(raw_html: str) -> str:
        match = re.search(r"(?is)<title[^>]*>(.*?)</title>", raw_html)
        if not match:
            return ""
        return re.sub(r"\s+", " ", html.unescape(match.group(1))).strip()

    @staticmethod
    def resolve_search_href(href: str) -> str:
        href = href.strip()
        if href.startswith("//"):
            href = "https:" + href
        elif href.startswith("/"):
            href = "https://duckduckgo.com" + href
        parsed = urllib_parse.urlparse(href)
        if parsed.netloc.endswith("duckduckgo.com"):
            uddg = urllib_parse.parse_qs(parsed.query).get("uddg")
            if uddg:
                return urllib_parse.unquote(uddg[0])
        return href

    @staticmethod
    def parse_search_results(
        raw_html: str,
        allowed_domains: list[str],
        blocked_domains: list[str],
    ) -> list[dict[str, str]]:
        results: list[dict[str, str]] = []
        seen: set[str] = set()
        patterns = [
            re.compile(
                r'<a[^>]+class="[^"]*result__a[^"]*"[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
                re.I | re.S,
            ),
            re.compile(
                r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', re.I | re.S
            ),
        ]
        for pattern in patterns:
            for href, title_html in pattern.findall(raw_html):
                url = MoyunAgent.resolve_search_href(href)
                parsed = urllib_parse.urlparse(url)
                if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                    continue
                hostname = parsed.hostname or ""
                if blocked_domains and any(
                    MoyunAgent.host_matches_domain(hostname, domain)
                    for domain in blocked_domains
                ):
                    continue
                if allowed_domains and not any(
                    MoyunAgent.host_matches_domain(hostname, domain)
                    for domain in allowed_domains
                ):
                    continue
                title = re.sub(r"(?s)<[^>]+>", " ", title_html)
                title = re.sub(r"\s+", " ", html.unescape(title)).strip()
                if not title or url in seen:
                    continue
                seen.add(url)
                results.append({"title": title, "url": url})
                if len(results) >= 8:
                    return results
            if results:
                return results
        return results

    # ==================================================================
    # Context compression
    # ==================================================================
    def history_text(self) -> str:
        history = self.session["history"]
        if not history:
            return "- empty"
        lines: list[str] = []
        seen_reads: set[str] = set()
        seen_writes: set[str] = set()
        recent_start = max(0, len(history) - 8)
        for index, item in enumerate(history):
            recent = index >= recent_start
            if item["role"] == "tool" and item["name"] in {"Write", "Edit"}:
                path = str(item["args"].get("file_path", ""))
                if path:
                    seen_reads.discard(path)
                    seen_writes.add(path)
            if item["role"] == "tool" and item["name"] == "Read":
                path = str(item["args"].get("file_path", ""))
                if not recent and path in seen_reads:
                    continue
                if not recent and path in seen_writes:
                    continue
                seen_reads.add(path)
            if item["role"] == "tool":
                content = item["content"]
                cap = 1200 if recent else 250
                if len(str(content)) > 2000:
                    content = str(content)[:2000] + f"\n...[truncated {len(str(content))-2000} chars]"
                lines.append(
                    f"[tool:{item['name']}] "
                    + json.dumps(item["args"], ensure_ascii=False, sort_keys=True)
                )
                lines.append(clip(content, cap))
            else:
                cap = 1200 if recent else 300
                lines.append(
                    f"[{item['role']}] "
                    + clip(item["content"], cap)
                )
        return clip("\n".join(lines), MAX_HISTORY)

    # ==================================================================
    # Session & memory
    # ==================================================================
    @classmethod
    def from_session(
        cls,
        model_client: DashScopeModelClient,
        workspace: WorkspaceContext,
        session_store: SessionStore,
        session_id: str,
        **kwargs,
    ) -> "MoyunAgent":
        return cls(
            model_client=model_client,
            workspace=workspace,
            session_store=session_store,
            session=session_store.load(session_id),
            **kwargs,
        )

    @staticmethod
    def remember(bucket: list[str], item: str, limit: int) -> None:
        if not item:
            return
        if item in bucket:
            bucket.remove(item)
        bucket.append(item)
        del bucket[:-limit]

    @staticmethod
    def now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def memory_text(self) -> str:
        memory = self.session["memory"]
        todos = memory.get("todos", [])
        todo_text = (
            "\n".join(
                f"- [{item['status']}] {item['content']} ({item['activeForm']})"
                for item in todos
            )
            if todos
            else "- none"
        )
        notes = "\n".join(f"- {item}" for item in memory["notes"]) or "- none"
        files = ", ".join(memory["files"]) or "-"

        # Rolling task state: structured progress tracking
        task_state = memory.get("task_state", {})
        completed = task_state.get("completed", [])
        errors = task_state.get("errors", [])
        completed_text = "\n".join(f"  - {item}" for item in completed[-10:]) if completed else "  - none"
        errors_text = "\n".join(f"  - {item}" for item in errors[-5:]) if errors else "  - none"

        return "\n".join(
            [
                "Working memory:",
                f"- task: {memory['task'] or '-'}",
                f"- files: {files}",
                "- todos:",
                todo_text,
                "- notes:",
                notes,
                "- task progress:",
                completed_text,
                "- task errors:",
                errors_text,
            ]
        )

    def record(self, item: dict[str, Any]) -> None:
        # Truncate tool results to save storage and reduce history size
        if item.get("role") == "tool" and "content" in item:
            content = item["content"]
            if isinstance(content, str) and len(content) > MAX_STORED_RESULT:
                item = dict(item)  # copy to avoid mutating caller's dict
                item["content"] = clip(content, MAX_STORED_RESULT) + "\n... [truncated]"
        self.session["history"].append(item)
        self.session_path = self.session_store.save(self.session)

    @staticmethod
    def _estimate_tokens(text: str) -> int:
        return len(text) // 3

    def _compressed_context_text(self) -> str:
        ctx = self.session["memory"].get("compressed_context", "")
        if not ctx:
            return ""
        return (
            "Session context (summarized from earlier conversation):\n"
            + "-" * 40 + "\n"
            + ctx + "\n"
            + "-" * 40 + "\n"
            "Use this context to stay consistent with earlier decisions and findings.\n"
        )
    def _total_history_tokens(self) -> int:
        total = 0
        for item in self.session["history"]:
            content = str(item.get("content", ""))
            total += self._estimate_tokens(content)
            if item["role"] == "tool":
                total += self._estimate_tokens(json.dumps(item.get("args", {})))
        return total

    def _maybe_compress(self) -> None:
        tokens = self._total_history_tokens()
        if tokens < COMPRESS_TOKEN_THRESHOLD:
            return
        history = self.session["history"]
        if len(history) <= KEEP_RECENT_ENTRIES + 4:
            return
        self._summarize_history()

    def _summarize_history(self) -> None:
        """Summarize older history entries into compressed context."""
        history = self.session["history"]
        keep_count = KEEP_RECENT_ENTRIES
        old_entries = history[:-keep_count] if len(history) > keep_count else []
        if not old_entries:
            return

        transcript_parts = []
        for item in old_entries:
            if item["role"] == "tool":
                transcript_parts.append(
                    f'[tool:{item.get("name","?")}] '
                    + json.dumps(item.get("args", {}), ensure_ascii=False)
                    + " -> " + clip(str(item.get("content", "")), 200)
                )
            elif item["role"] == "user":
                transcript_parts.append(f'[user] {clip(str(item.get("content","")), 300)}')
            elif item["role"] == "assistant":
                transcript_parts.append(f'[assistant] {clip(str(item.get("content","")), 300)}')

        transcript = "\n".join(transcript_parts)
        if not transcript.strip():
            return

        existing_ctx = self.session["memory"].get("compressed_context", "")

        summary_prompt = (
            "You are a context compressor. Summarize the conversation transcript below into a "
            "structured context block (in Chinese). Keep it under 500 characters. Focus on:\n"
            "- Key decisions made and why\n"
            "- Important files created or modified\n"
            "- User preferences or constraints discovered\n"
            "- Unfinished tasks or open questions\n"
            "- Any errors encountered and their resolutions\n\n"
        )
        if existing_ctx:
            summary_prompt += (
                "Previous context (already summarized from even earlier):\n"
                + existing_ctx[:1000] + "\n\n"
            )
        summary_prompt += "New transcript to summarize:\n" + transcript[:3000]

        try:
            text, _ = self.model_client.complete(
                [{"role": "user", "content": summary_prompt}],
                max_new_tokens=400,
            )
            compressed = text.strip()
        except Exception:
            return

        if not compressed:
            return

        self.session["memory"]["compressed_context"] = clip(compressed, MAX_COMPRESSED_CONTEXT)
        self.session["history"] = history[-keep_count:]
        self.session_store.save(self.session)

    def note_tool(self, name: str, args: dict[str, Any], result: str) -> None:
        memory = self.session["memory"]
        path = args.get("file_path")
        if name in {"Read", "Write", "Edit"} and path:
            self.remember(memory["files"], str(path), 8)
        # Include full error info for failed tools so the model learns
        is_error = result.startswith("error:")
        note = f"{name}: {clip(result.replace(chr(10), ' '), 800)}"
        if is_error:
            note = f"FAILED {note}"
        self.remember(memory["notes"], note, 20)

        # Update rolling task state
        task_state = memory.setdefault("task_state", {"completed": [], "errors": []})
        if is_error:
            err_summary = clip(result.replace("\n", " "), 200)
            self.remember(task_state["errors"], f"{name}: {err_summary}", 10)
        else:
            # Build a concise completion entry
            detail = ""
            if name == "Read" and path:
                detail = f"read {path}"
            elif name == "Write" and path:
                detail = f"wrote {path}"
            elif name == "Edit" and path:
                detail = f"edited {path}"
            elif name == "Bash":
                cmd = args.get("command", "")
                detail = f"ran {clip(cmd, 100)}"
            elif name == "TestRunner":
                detail = f"tests: {clip(result.replace(chr(10), ' '), 150)}"
            elif name == "CodeGraph":
                detail = f"codegraph({args.get('action','')}): {clip(result.replace(chr(10), ' '), 150)}"
            elif name == "DocSearch":
                detail = f"search('{clip(args.get('query',''), 50)}'): {clip(result.replace(chr(10), ' '), 120)}"
            else:
                detail = f"{name}({clip(json.dumps(args, ensure_ascii=False), 80)})"
            self.remember(task_state["completed"], detail, 20)

    def _accumulate_stats(self, usage: dict[str, Any]) -> None:
        stats = self.session_stats
        input_tokens = usage.get("prompt_tokens", 0)
        output_tokens = usage.get("completion_tokens", 0)
        stats["input_tokens"] += input_tokens
        stats["output_tokens"] += output_tokens
        stats["cached_tokens"] += usage.get("cached_tokens", 0)
        stats["api_calls"] += 1
        # Track latest prompt size as current context window usage
        stats["context_tokens"] = input_tokens
        total_input = stats["input_tokens"]
        cached = stats["cached_tokens"]
        stats["cache_hit_rate"] = (cached / total_input) if total_input > 0 else 0.0
        # Calculate cost based on model pricing (with cache-read discount)
        model_name = getattr(self.model_client, "model", "unknown")
        this_cached = usage.get("cached_tokens", 0)
        stats["total_cost"] += estimate_cost(model_name, input_tokens, output_tokens, this_cached)
        self.event_callback({"type": "stats", **stats})

    # ==================================================================
    # Main loop
    # ==================================================================
    def ask(self, user_message: str) -> str:
        memory = self.session["memory"]
        if not memory["task"]:
            memory["task"] = clip(user_message, 300)
        # Set session title to first user message
        if not self.session.get("task"):
            self.session["task"] = clip(user_message, 80)
            self.session_store.save(self.session)
        # Broadcast initial memory state so the right sidebar updates
        self.event_callback({"type": "memory", **memory})
        self.record(
            {"role": "user", "content": user_message, "created_at": self.now()}
        )

        attempts = 0
        tool_steps = 0
        max_attempts = max(self.max_steps * 3, self.max_steps + 4)
        skills_emitted = False
        # Tool call dedup cache: (name, args_json) -> result
        _tool_cache: dict[str, str] = {}
        # Turn-level thinking dedup: accumulate across all streaming calls
        # to detect cross-call repetition (model re-thinks the same thing
        # after each tool result)
        _turn_thinking_buf = ""
        # Per-tool failure counter: tool_name -> count
        _tool_failure_count: dict[str, int] = {}
        # Overall tool-call progress tracking: count total calls and failures
        # (hard errors + soft failures like "No relevant content found").
        # When failure rate exceeds 60% after 4+ calls, the agent is clearly
        # stuck — break the loop instead of burning more steps. This catches
        # cases where the agent switches between tools (DocSearch, Glob,
        # ListDir…) but none make progress, which a consecutive-counter
        # would miss because "successful" empty-result calls reset it.
        _tool_calls_total = 0
        _tool_calls_failed = 0
        # Fundamental fix: after first tool executes, suppress all thinking
        # and inject force-action directive. This prevents the model from
        # re-analyzing the same problem after each tool result (the root cause
        # of thinking loops with models like glm-4.5-air).
        _has_acted = False

        while tool_steps < self.max_steps and attempts < max_attempts:
            if self.aborted:
                return "任务已被用户中止。"
            attempts += 1
            # Commentary: tell user what step we are on
            if attempts == 1:
                self.event_callback({
                    "type": "commentary",
                    "content": "正在分析您的请求...",
                })

            # Reset tag filter state for each new model response
            MoyunAgent._reset_stream_state()

            # Stream model response, emitting deltas in real-time
            content_chunks: list[str] = []
            usage: dict[str, Any] = {}
            _thinking_chars = 0
            _thinking_buf = ""
            # After first tool execution, completely suppress thinking to prevent
            # the model from re-analyzing the same problem (root cause of loops)
            _thinking_stopped = _has_acted
            _MAX_THINKING = 1500  # hard cap on thinking chars (first call only)
            for reasoning, content in self.model_client.stream(
                self.prompt(user_message, force_action=_has_acted), self.max_new_tokens
            ):
                if self.aborted:
                    break
                if reasoning == '__usage__':
                    usage = content
                    continue
                if reasoning and not _thinking_stopped:
                    _thinking_chars += len(reasoning)
                    _thinking_buf += reasoning
                    # Hard limit: stop emitting thinking beyond cap
                    if _thinking_chars > _MAX_THINKING:
                        _thinking_stopped = True
                        continue
                    # Fuzzy repetition detection: compare bigram overlap between
                    # the last chunk and ALL prior thinking (within this call
                    # AND across previous calls in the same turn).
                    combined_buf = _turn_thinking_buf + _thinking_buf
                    if len(combined_buf) > 300:
                        chunk_size = 200
                        last_chunk = combined_buf[-chunk_size:]
                        earlier = combined_buf[:-chunk_size]
                        def _bigrams(s):
                            return set(s[i:i+2] for i in range(len(s)-1))
                        last_bg = _bigrams(last_chunk)
                        if last_bg:
                            best_overlap = 0.0
                            step = 100
                            for start in range(0, max(1, len(earlier) - chunk_size + 1), step):
                                window = earlier[start:start + chunk_size]
                                win_bg = _bigrams(window)
                                if not win_bg:
                                    continue
                                overlap = len(last_bg & win_bg) / max(len(last_bg), len(win_bg))
                                if overlap > best_overlap:
                                    best_overlap = overlap
                            if best_overlap > 0.6:
                                _thinking_stopped = True
                                continue
                    self.event_callback({
                        "type": "thinking_delta",
                        "content": reasoning,
                    })
                if content:
                    content_chunks.append(content)
                    for etype, econtent in MoyunAgent._parse_stream_chunk(content):
                        if econtent.strip():
                            self.event_callback({
                                "type": etype,
                                "content": econtent,
                            })

            # Accumulate this call's thinking into turn-level buffer
            if _thinking_buf:
                _turn_thinking_buf += _thinking_buf

            # Flush remaining buffered content from tag parser
            for etype, econtent in MoyunAgent._flush_stream_parse():
                if econtent.strip():
                    self.event_callback({
                        "type": etype,
                        "content": econtent,
                    })

            # Emit matched skills event once, after first prompt() call
            if not skills_emitted and self._matched_skills:
                self.event_callback({
                    "type": "skills_loaded",
                    "skills": self._matched_skills,
                })
                # Record in session for statistics
                self.session["skills_invoked"] = self._matched_skills
                self.session_store.save(self.session)
                skills_emitted = True

            self._accumulate_stats(usage)
            raw = "".join(content_chunks)
            if self.aborted:
                return "任务已被用户中止。"
            kind, payload = self.parse(raw)

            # Handle "tools" (multiple) and "tool" (single backward compat)
            tool_payloads = []
            if kind == "tools":
                tool_payloads = payload
            elif kind == "tool":
                tool_payloads = [payload]

            if tool_payloads:
                for p in tool_payloads:
                    name = p.get("name", "")
                    args = p.get("args", {})
                    canonical = self.resolve_tool_name(name)
                    # Dedup: skip identical repeat tool calls
                    cache_key = f"{canonical}:{json.dumps(args, sort_keys=True)}"
                    if cache_key in _tool_cache:
                        cached_result = _tool_cache[cache_key]
                        dedup_msg = (
                            f"[ALREADY EXECUTED] {canonical} was already called with these arguments. "
                            f"Do NOT call it again. Result from the previous call:\n"
                            f"{cached_result[:600] if isinstance(cached_result, str) else str(cached_result)[:600]}"
                        )
                        self.event_callback({
                            "type": "tool_result",
                            "name": canonical,
                            "result": dedup_msg[:800],
                            "step": tool_steps,
                        })
                        self.record(
                            {
                                "role": "tool",
                                "name": canonical,
                                "args": args,
                                "content": dedup_msg,
                                "created_at": self.now(),
                            }
                        )
                        continue
                    # Block tools that have failed 3+ times in this session
                    if _tool_failure_count.get(canonical, 0) >= 3:
                        result = f"error: tool '{canonical}' has failed 3 times in this conversation. Do NOT call it again. Use a different approach or present what you have as a final answer."
                        self.event_callback({
                            "type": "tool_result",
                            "name": canonical,
                            "result": result[:800],
                            "step": tool_steps,
                        })
                        self.record({
                            "role": "tool",
                            "name": canonical,
                            "args": args,
                            "content": result,
                            "created_at": self.now(),
                        })
                        continue
                    tool_steps += 1
                    _has_acted = True  # suppress thinking on next LLM call
                    # Commentary: tell user which tool is running
                    self.event_callback({
                        "type": "commentary",
                        "content": f"正在执行 {canonical} (step {tool_steps}/{self.max_steps})...",
                    })
                    # Track tool limits per step
                    if tool_steps > self.max_steps:
                        break
                    result = self.run_tool(name, args)
                    _tool_cache[cache_key] = result
                    # Classify result: hard error, soft failure, or success
                    _is_hard_error = isinstance(result, str) and result.startswith("error:")
                    _is_soft_failure = (
                        isinstance(result, str)
                        and not _is_hard_error
                        and (
                            "No relevant content found" in result
                            or "No document manager available" in result
                        )
                    )
                    # Per-tool failure counter (hard errors + soft failures)
                    if _is_hard_error or _is_soft_failure:
                        _tool_failure_count[canonical] = _tool_failure_count.get(canonical, 0) + 1
                    # Overall progress tracking
                    _tool_calls_total += 1
                    if _is_hard_error or _is_soft_failure:
                        _tool_calls_failed += 1
                    self.event_callback({
                        "type": "tool_result",
                        "name": canonical,
                        "result": result[:800] if isinstance(result, str) else str(result)[:800],
                        "step": tool_steps,
                    })
                    # Commentary: tool completed
                    self.event_callback({
                        "type": "commentary",
                        "content": f"✅ {canonical} 完成" if not (_is_hard_error or _is_soft_failure) else f"❌ {canonical} 失败",
                    })
                    # Global circuit breaker: if >60% of all tool calls in this
                    # turn have failed (after at least 4 calls), the agent is
                    # stuck — stop before burning more steps. This catches
                    # cases where the agent switches between tools (DocSearch,
                    # Glob, ListDir…) but none make progress.
                    if _tool_calls_total >= 4 and _tool_calls_failed / _tool_calls_total > 0.6:
                        stop_msg = (
                            f"Stopped: {_tool_calls_failed} of {_tool_calls_total} tool calls "
                            "failed or returned no useful results. The available "
                            "tools cannot complete this task. Please try a "
                            "different approach or provide additional context."
                        )
                        self.record(
                            {
                                "role": "assistant",
                                "content": stop_msg,
                                "created_at": self.now(),
                            }
                        )
                        self.record({"role": "user", "content": stop_msg, "created_at": self.now()})
                        return stop_msg
                    self.record(
                        {
                            "role": "tool",
                            "name": canonical,
                            "args": args,
                            "content": result,
                            "created_at": self.now(),
                        }
                    )
                    self.note_tool(canonical, args, result)
                # Broadcast updated memory so right sidebar refreshes
                self.event_callback({"type": "memory", **self.session["memory"]})
                continue

            if kind == "retry":
                self.record(
                    {
                        "role": "assistant",
                        "content": self.strip_thinking(payload),
                        "created_at": self.now(),
                    }
                )
                continue

            final = (payload or raw).strip()
            # Strip <thinking> blocks before storing — they bloat history
            # and cause the model to re-enter thinking loops on the next turn
            self.record(
                {"role": "assistant", "content": self.strip_thinking(final), "created_at": self.now()}
            )
            self.remember(memory["notes"], clip(final, 220), 5)
            self._maybe_compress()
            return final

        final = (
            "Stopped after too many malformed model responses without a valid tool call or final answer."
            if attempts >= max_attempts and tool_steps < self.max_steps
            else "Stopped after reaching the step limit without a final answer."
        )
        self.record(
            {"role": "assistant", "content": final, "created_at": self.now()}
        )
        return final

    def reset(self) -> None:
        self.session["history"] = []
        self.session["memory"] = {"task": "", "files": [], "notes": [], "todos": []}
        self.session_path = self.session_store.save(self.session)

    # ==================================================================
    # Sub-agent delegation
    # ==================================================================
    def tool_agent(self, args: dict[str, Any]) -> str:
        if self.depth >= self.max_depth:
            raise ValueError("delegate depth exceeded")
        child = MoyunAgent(
            model_client=self.model_client,
            workspace=self.workspace,
            session_store=self.session_store,
            approval_policy="never",
            max_steps=self.as_int(args.get("max_steps"), 10),
            max_new_tokens=self.max_new_tokens,
            depth=self.depth + 1,
            max_depth=self.max_depth,
            read_only=True,
        )
        child.session["memory"]["task"] = clip(str(args["description"]), 300)
        child.session["memory"]["notes"] = [clip(self.history_text(), 400)]
        result = "agent_result:\n" + child.ask(str(args["prompt"]))
        for key in ("input_tokens", "output_tokens", "cached_tokens", "api_calls"):
            self.session_stats[key] += child.session_stats.get(key, 0)
        total_input = self.session_stats["input_tokens"]
        cached = self.session_stats["cached_tokens"]
        self.session_stats["cache_hit_rate"] = (cached / total_input) if total_input > 0 else 0.0
        self.event_callback({"type": "stats", **self.session_stats})
        return result
