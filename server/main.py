"""FastAPI application entry point for the Moyun Coding Agent GUI backend."""

from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

# ---- Logging ----
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("server")

# Add project root to sys.path so core is importable
_frozen_root = os.environ.get("_FROZEN_PROJECT_ROOT")
PROJECT_ROOT = Path(_frozen_root).resolve() if _frozen_root else Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
log.info("Project root: %s", PROJECT_ROOT)

from core.config import DEFAULT_BASE_URL, DEFAULT_MODEL, supports_thinking
from core.model_client import DashScopeModelClient
from core.session import SessionStore
from core.utils import init_env
from core.workspace import WorkspaceContext

# Load .env
init_env()

# ---- Config persistence ----
_CONFIG_DIR = PROJECT_ROOT / ".moyun-agent"
_CONFIG_FILE = _CONFIG_DIR / "config.json"

def _ensure_config_dir():
    _CONFIG_DIR.mkdir(parents=True, exist_ok=True)

def _load_persisted_config() -> dict:
    """Load saved config from disk, falling back to defaults."""
    if _CONFIG_FILE.exists():
        try:
            saved = json.loads(_CONFIG_FILE.read_text(encoding="utf-8"))
            log.info("[config] Loaded persisted config from %s", _CONFIG_FILE)
            return saved
        except Exception as exc:
            log.warning("[config] Failed to load persisted config: %s", exc)
    return {}

def _save_config():
    """Persist current config to disk."""
    try:
        _ensure_config_dir()
        _CONFIG_FILE.write_text(
            json.dumps(config, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception as exc:
        log.warning("[config] Failed to save config: %s", exc)

# ---- App ----
app = FastAPI(title="Moyun Coding Agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---- Core objects ----
workspace = WorkspaceContext.build(str(PROJECT_ROOT))
session_store = SessionStore(
    Path(workspace.repo_root) / ".moyun-agent" / "sessions"
)

api_key = os.getenv("DASHSCOPE_API_KEY", "")
persisted = _load_persisted_config()
config = {
    "model": persisted.get("model", DEFAULT_MODEL),
    "base_url": persisted.get("base_url", DEFAULT_BASE_URL),
    "api_key": api_key,
    "temperature": persisted.get("temperature", 0.2),
    "top_p": persisted.get("top_p", 0.9),
    "context_window": persisted.get("context_window", 200000),
    "font_size": persisted.get("font_size", 14),
    "theme": persisted.get("theme", "system"),
    "reply_preference": persisted.get("reply_preference", ""),
}

# If an active provider exists, override config with its credentials
# so the model_client uses the same key as "test connection"
from core.providers import get_active_provider

active_provider = get_active_provider(str(PROJECT_ROOT))
if active_provider:
    config["base_url"] = active_provider["base_url"]
    if active_provider.get("api_key"):
        config["api_key"] = active_provider["api_key"]
    if active_provider.get("models"):
        config["model"] = active_provider["models"][0]
    log.info("[config] Using active provider: %s (%s)", active_provider["name"], active_provider["id"])

log.info("[config] Active model: %s", config["model"])

model_client = DashScopeModelClient(
    model=config["model"],
    api_key=config["api_key"] or None,
    base_url=config["base_url"],
    temperature=config["temperature"],
    top_p=config["top_p"],
    timeout=300,
    enable_thinking=supports_thinking(config["model"]),
)

# Startup health check: verify the model client can actually connect
if config["api_key"]:
    try:
        model_client.client.models.list()
        log.info("[config] ✅ Model client connection verified")
    except Exception as exc:
        err_msg = str(exc)
        if "401" in err_msg or "Unauthorized" in err_msg or "invalid" in err_msg.lower():
            log.warning(
                "[config] ⚠️ API Key 验证失败！模型: %s, Base URL: %s\n"
                "  请在设置 → Provider 中检查 API Key 是否正确或已过期。\n"
                "  原始错误: %s",
                config["model"], config["base_url"], err_msg[:200]
            )
        else:
            log.warning("[config] ⚠️ Model client health check failed: %s", err_msg[:200])
else:
    log.warning(
        "[config] ⚠️ 未配置 API Key！\n"
        "  请在设置 → Provider 中添加 Provider 并填入 API Key，\n"
        "  或设置环境变量 DASHSCOPE_API_KEY。"
    )

from core.agent import MoyunAgent

agent = MoyunAgent(
    model_client=model_client,
    workspace=workspace,
    session_store=session_store,
    approval_policy="auto",
    max_steps=100,
    max_new_tokens=8192,
)
agent.reply_preference = config.get("reply_preference", "")

# ---- WebSocket manager & runner ----
from api import router as api_router
from runner import AgentRunner
from ws import WebSocketManager

ws_manager = WebSocketManager()
agent_runner = AgentRunner(agent, ws_manager)

# Inject references into the api module
import api as api_module

api_module.config = config
api_module.session_store = session_store
api_module.agent = agent
api_module.runner = agent_runner
api_module.workspace_root = str(PROJECT_ROOT)
api_module.save_config = _save_config

# Document manager
from documents import DocumentManager

doc_manager = DocumentManager(str(PROJECT_ROOT / "data"), model_client=model_client)
api_module.doc_manager = doc_manager
agent.set_doc_manager(doc_manager)  # Enable DocSearch tool for the agent

# ---- Routes ----
app.include_router(api_router)


# ---- Diagnostic endpoint ----
@app.get("/api/ping")
async def ping_model():
    """Quick test: call the model with a tiny prompt and return the result."""
    import time
    log.info("[ping] Testing model connectivity...")
    t0 = time.time()
    try:
        import asyncio as _asyncio
        loop = _asyncio.get_running_loop()
        # Use streaming since some models only support stream mode
        def _ping_stream():
            chunks = []
            usage = {}
            for reasoning, content in model_client.stream(
                [{"role": "user", "content": "say hi"}],
                max_new_tokens=20,
            ):
                if reasoning == '__usage__':
                    usage = content
                elif content:
                    chunks.append(content)
                    if len(''.join(chunks)) >= 50:
                        break
            return ''.join(chunks), usage

        result, usage = await loop.run_in_executor(None, _ping_stream)
        elapsed = time.time() - t0
        log.info("[ping] Model responded in %.1fs: %s", elapsed, result[:80])
        return {"status": "ok", "model": config["model"], "elapsed_s": round(elapsed, 1), "reply": result[:200], "usage": usage}
    except Exception as exc:
        elapsed = time.time() - t0
        log.error("[ping] Model FAILED after %.1fs: %s", elapsed, exc)
        return {"status": "error", "elapsed_s": round(elapsed, 1), "detail": str(exc)}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await ws_manager.connect(websocket)
    log.info("[WS] Client connected. Total clients: %d", len(ws_manager.connections))
    try:
        while True:
            data = await websocket.receive_text()
            log.debug("[WS] Received from client: %s", data[:100])
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
        log.info("[WS] Client disconnected. Total clients: %d", len(ws_manager.connections))


# ---- Task execution endpoint (needs async context) ----
# NOTE: Must be registered BEFORE the static file mount below,
# because app.mount("/", ...) greedily matches all paths and
# StaticFiles only supports GET/HEAD (POST would get 405).


@app.post("/api/execute")
async def execute_task(body: dict):
    """Start agent execution with the given task."""
    import asyncio

    task = body.get("task", "")
    project_id = body.get("projectId")  # optional: associate session with a project
    session_id = body.get("sessionId")  # optional: load existing session into agent
    log.info("[execute] Received task: %s", task[:100] if task else "(empty)")
    if not task:
        return {"status": "error", "message": "empty task"}
    if agent_runner.running:
        log.warning("[execute] Agent already running, rejecting request")
        await ws_manager.broadcast({"type": "error", "message": "Agent 正在处理上一个任务，请等待完成"})
        return {"status": "error", "message": "agent is already running"}

    # Fire and forget - run in background, with error callback
    async def _safe_run():
        try:
            # Ensure workspace matches the current project
            if api_module.current_project and agent:
                try:
                    agent.set_workspace(api_module.current_project)
                except Exception as exc:
                    log.warning("[execute] Failed to sync workspace: %s", exc)
            # Load existing session into agent so history/memory are restored
            if session_id and session_store and agent:
                loaded = session_store.load(session_id)
                if loaded:
                    agent.session = loaded
                    agent.session_path = session_store.save(loaded)
                    agent.prefix = agent.build_prefix()
                    log.info("[execute] Loaded session %s into agent", session_id)
                    # Fallback: if current_project is not set, resolve the
                    # correct workspace from the session's project_id or
                    # workspace_root. Old sessions may have stale workspace_root
                    # pointing to the agent's source dir, so prefer project_id.
                    if not api_module.current_project:
                        target_path = None
                        sess_proj_id = loaded.get("project_id")
                        if sess_proj_id:
                            try:
                                from core.projects import load_projects
                                pdata = load_projects(api_module.workspace_root)
                                for proj in pdata.get("projects", []):
                                    if proj["id"] == sess_proj_id and proj.get("status") != "trash":
                                        target_path = proj["path"]
                                        break
                            except Exception:
                                pass
                        if not target_path:
                            ws_root = loaded.get("workspace_root", "")
                            if ws_root:
                                target_path = ws_root
                        if target_path and agent.workdir.resolve() != Path(target_path).resolve():
                            try:
                                agent.set_workspace(target_path)
                                api_module.current_project = target_path
                                log.info("[execute] Workspace resolved from session: %s", target_path)
                            except Exception as exc:
                                log.warning("[execute] Failed to set workspace from session: %s", exc)
            await agent_runner.run(task, project_id=project_id)
        except Exception as exc:
            log.error("[execute] Agent run failed: %s", exc, exc_info=True)
            await ws_manager.broadcast({"type": "error", "message": str(exc)})
            await ws_manager.broadcast({"type": "done", "status": "error"})

    asyncio.create_task(_safe_run())
    log.info("[execute] Background task created")
    return {"status": "started", "task": task}


# ---- Serve web static files (production build) ----
frontend_dist = PROJECT_ROOT / "web" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="static")
