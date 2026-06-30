"""REST API endpoints for the Moyun Coding Agent GUI."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core.config import supports_thinking

router = APIRouter(prefix="/api")

# ---- References injected by main.py after startup ----
config: dict = {}
session_store = None
agent = None
runner = None
workspace_root: str = ""
doc_manager = None
save_config = None

# Current project workspace path
current_project: str | None = None


class ConfigUpdate(BaseModel):
    model: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    temperature: float | None = None
    top_p: float | None = None
    context_window: int | None = None
    font_size: int | None = None
    theme: str | None = None
    reply_preference: str | None = None


class TaskSubmit(BaseModel):
    task: str


class ProviderCreate(BaseModel):
    name: str
    base_url: str
    api_key: str
    models: list[str] | None = None


@router.get("/config")
def get_config():
    """Return current model configuration (API key masked)."""
    result = {
        "model": config.get("model", ""),
        "base_url": config.get("base_url", ""),
        "temperature": config.get("temperature", 0.2),
        "top_p": config.get("top_p", 0.9),
        "api_key_set": bool(config.get("api_key")),
        "context_window": config.get("context_window", 200000),
        "font_size": config.get("font_size", 14),
        "theme": config.get("theme", "system"),
        "reply_preference": config.get("reply_preference", ""),
    }
    # Include active provider info if available
    try:
        from core.providers import get_active_provider
        provider = get_active_provider(_ws_root())
        if provider:
            result["active_provider"] = {
                "id": provider["id"],
                "name": provider["name"],
                "model": config.get("model", ""),
            }
    except Exception:
        pass
    return result


@router.put("/config")
def update_config(update: ConfigUpdate):
    """Update model configuration and reinitialize the model client."""
    if update.model:
        config["model"] = update.model
    if update.base_url:
        config["base_url"] = update.base_url
    if update.api_key:
        config["api_key"] = update.api_key
    if update.temperature is not None:
        config["temperature"] = update.temperature
    if update.top_p is not None:
        config["top_p"] = update.top_p
    if update.context_window is not None:
        config["context_window"] = update.context_window
    if update.font_size is not None:
        config["font_size"] = update.font_size
    if update.theme is not None:
        config["theme"] = update.theme
    if update.reply_preference is not None:
        config["reply_preference"] = update.reply_preference
        # Update agent's reply preference and rebuild system prompt
        if agent is not None:
            agent.reply_preference = update.reply_preference
            agent.prefix = agent.build_prefix()

    # Reinitialize model client with new config (only when model/url/key changed)
    if update.model or update.base_url or update.api_key:
        from core.model_client import DashScopeModelClient

        new_client = DashScopeModelClient(
            model=config["model"],
            api_key=config["api_key"],
            base_url=config["base_url"],
            temperature=config["temperature"],
            top_p=config["top_p"],
            timeout=300,
            enable_thinking=supports_thinking(config["model"]),
        )
        agent.model_client = new_client
    # Persist config to disk
    if save_config:
        save_config()
    return {"status": "ok", "model": config["model"]}


@router.get("/sessions")
def list_sessions(filter: str = "active", project_id: str | None = None):
    """Return sessions filtered by status (active / archived / trash), optionally by project."""
    if filter not in ("active", "archived", "trash"):
        filter = "active"
    return session_store.list_by_status(filter, project_id=project_id)


@router.post("/sessions")
def create_session(body: dict = {}):
    """Create a brand-new session and reset the agent to use it."""
    from datetime import datetime
    import uuid

    new_id = (
        datetime.now().strftime("%Y%m%d-%H%M%S")
        + "-"
        + uuid.uuid4().hex[:6]
    )
    new_session = {
        "id": new_id,
        "created_at": datetime.now().isoformat(),
        "status": "active",
        "history": [],
        "memory": {"task": "", "files": [], "notes": [], "todos": []},
    }
    # Associate with project immediately if provided
    project_id = body.get("project_id") if body else None
    if project_id:
        new_session["project_id"] = project_id
    session_store.save(new_session)

    # Reset the agent to use the new session
    if agent is not None:
        agent.session = new_session
        agent.session_path = session_store.save(new_session)
        agent.reset()

    return {"id": new_id, "status": "ok"}


@router.get("/sessions/{session_id}")
def get_session(session_id: str):
    """Load full session data for restoring into the UI."""
    if not session_store.exists(session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    return session_store.load(session_id)


@router.post("/sessions/{session_id}/load")
def load_session_into_agent(session_id: str):
    """Load a session into the running agent so its history/memory are restored.

    Called by the frontend when the user clicks on an existing session in the
    sidebar. Without this, the agent keeps stale history from the previous
    session, which can mislead the model about workspace state.
    """
    if not session_store.exists(session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    data = session_store.load(session_id)
    if agent is not None:
        agent.session = data
        agent.session_path = session_store.save(data)
        agent.prefix = agent.build_prefix()
    return {"status": "ok", "id": session_id}


@router.put("/sessions/{session_id}/status")
def update_session_status(session_id: str, body: dict):
    """Change a session's status (active / archived / trash)."""
    status = body.get("status", "")
    if status not in ("active", "archived", "trash"):
        raise HTTPException(status_code=400, detail="Invalid status")
    if not session_store.update_status(session_id, status):
        raise HTTPException(status_code=404, detail="Session not found")
    return {"status": "ok"}


@router.delete("/sessions/{session_id}")
def delete_session(session_id: str):
    """Permanently delete a session (should only be used for trash items)."""
    if not session_store.exists(session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    # Only allow permanent delete for trashed sessions
    data = session_store.load(session_id)
    if data.get("status") != "trash":
        raise HTTPException(
            status_code=400,
            detail="Only trashed sessions can be permanently deleted",
        )
    session_store.delete(session_id)
    return {"status": "ok"}


@router.get("/sessions/{session_id}/export")
def export_session(session_id: str):
    """Export session conversation history as JSON."""
    if not session_store.exists(session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    data = session_store.load(session_id)
    return {
        "id": data["id"],
        "task": data.get("memory", {}).get("task", ""),
        "created_at": data.get("created_at"),
        "history": data.get("history", []),
    }


@router.patch("/sessions/{session_id}")
def patch_session(session_id: str, body: dict):
    """Update session fields: task (rename), pinned, group."""
    allowed = {"task", "pinned", "group"}
    updates = {k: v for k, v in body.items() if k in allowed}
    if not updates:
        raise HTTPException(status_code=400, detail="No valid fields to update")
    if not session_store.update_session(session_id, updates):
        raise HTTPException(status_code=404, detail="Session not found")
    return {"status": "ok"}


@router.post("/task")
async def submit_task(body: TaskSubmit):
    """Submit a task for the agent to execute."""
    if runner.running:
        raise HTTPException(status_code=409, detail="Agent is already running a task")
    return {"status": "started", "task": body.task}


@router.post("/stop")
def stop_agent():
    """Request the agent to stop its current task."""
    if runner:
        runner.stop()
    return {"status": "stopped"}


@router.get("/stats")
def get_stats():
    """Return current token/cost statistics."""
    return runner.stats if runner else {}


@router.get("/context")
def get_context():
    """Return current agent context for the right sidebar visualization."""
    ws = agent.workspace if agent else None
    tool_names = list(agent.tools.keys()) if agent else []
    return {
        "workdir": str(agent.workdir) if agent else "",
        "scope_root": str(agent.scope_root) if agent else "",
        "is_git_repo": ws.is_git_repository if ws else False,
        "branch": ws.branch if ws else "",
        "tools": tool_names,
        "tool_count": len(tool_names),
    }


@router.get("/diff")
def get_diff(path: str = ".", staged: bool = False):
    """Return the full git diff for the current workspace. Used by DiffViewer."""
    import subprocess

    workdir = current_project or (str(agent.workdir) if agent else None)
    if not workdir:
        return {"diff": "", "error": "No project workspace selected"}

    try:
        cmd = ["git", "diff"]
        if staged:
            cmd.append("--cached")
        cmd.extend(["--", path])
        result = subprocess.run(
            cmd, capture_output=True, text=True, cwd=workdir, timeout=10
        )
        diff_text = result.stdout
        if not diff_text:
            # Also get stat summary
            stat_cmd = ["git", "diff"]
            if staged:
                stat_cmd.append("--cached")
            stat_cmd.extend(["--stat", "--", path])
            stat_result = subprocess.run(
                stat_cmd, capture_output=True, text=True, cwd=workdir, timeout=10
            )
            if stat_result.stdout.strip():
                diff_text = f"Summary:\n{stat_result.stdout.strip()}\n\n(No detailed diff — changes may be binary or untracked)"
            else:
                diff_text = ""
        return {"diff": diff_text}
    except FileNotFoundError:
        return {"diff": "", "error": "Git not found"}
    except subprocess.TimeoutExpired:
        return {"diff": "", "error": "Git diff timed out"}
    except Exception as exc:
        return {"diff": "", "error": str(exc)[:200]}


@router.get("/checkpoints")
def list_checkpoints():
    """Return all checkpoints for the current session."""
    if not agent:
        return {"checkpoints": []}
    return {"checkpoints": agent.get_checkpoints()}


@router.post("/checkpoints/rollback")
def rollback_checkpoint(body: dict):
    """Rollback to a specific checkpoint. Body: {id: int}."""
    if not agent:
        raise HTTPException(status_code=400, detail="No agent available")
    cp_id = body.get("id")
    if cp_id is None:
        raise HTTPException(status_code=400, detail="Checkpoint id is required")
    result = agent.rollback_checkpoint(int(cp_id))
    return result


@router.get("/memory")
def get_memory():
    """Return the agent's current working memory."""
    return agent.session.get("memory", {}) if agent else {}


@router.get("/browse")
def browse_dirs(path: str = ""):
    """List directories at the given path for the project folder browser.
    On Windows, no path or 'drives' lists all available drive letters."""
    import platform

    is_windows = platform.system() == "Windows"

    # Show all drives on Windows when no path or special "drives" marker
    if not path or path == "drives":
        if is_windows:
            drives = []
            for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
                drive_path = f"{letter}:\\"
                if os.path.exists(drive_path):
                    # Get volume label if available
                    import ctypes
                    buf = ctypes.create_unicode_buffer(256)
                    ctypes.windll.kernel32.GetVolumeInformationW(
                        drive_path, buf, 256, None, None, None, None, 0
                    )
                    label = buf.value or "本地磁盘"
                    drives.append({
                        "name": f"{label} ({letter}:)",
                        "path": drive_path,
                    })
            return {"current": "drives", "parent": None, "dirs": drives}
        else:
            # Linux/macOS: default to home
            path = str(Path.home())

    target = Path(path).resolve()
    if not target.exists() or not target.is_dir():
        raise HTTPException(status_code=404, detail="Directory not found")

    # Determine parent: on Windows drive root, go back to drive list
    if is_windows and target.parent == target:
        parent = "drives"
    else:
        parent = str(target.parent)

    try:
        dirs = []
        for item in sorted(target.iterdir(), key=lambda p: p.name.lower()):
            if item.is_dir() and not item.name.startswith("."):
                dirs.append({
                    "name": item.name,
                    "path": str(item),
                })
        return {
            "current": str(target),
            "parent": parent,
            "dirs": dirs,
        }
    except PermissionError:
        raise HTTPException(status_code=403, detail="Permission denied")


@router.get("/project")
def get_project():
    """Return the currently selected project path."""
    return {"project": current_project}


@router.post("/project")
def set_project(body: dict):
    """Set or clear the current project workspace. Optionally create the directory."""
    global current_project
    path = body.get("path")
    project_id = None
    if path:
        p = Path(path).resolve()
        if body.get("create"):
            p.mkdir(parents=True, exist_ok=True)
        if not p.exists() or not p.is_dir():
            raise HTTPException(status_code=404, detail="Directory not found")
        current_project = str(p)
        # Look up project record by path to return its ID
        try:
            from core.projects import load_projects, save_projects, add_project, set_active_project
            import os as _os
            data = load_projects(_ws_root())
            for proj in data.get("projects", []):
                stored_path = proj.get("path", "")
                # Case-insensitive comparison on Windows
                if _os.name == "nt":
                    match = stored_path.lower() == current_project.lower()
                else:
                    match = stored_path == current_project
                if match:
                    project_id = proj["id"]
                    # If trashed, restore it
                    if proj.get("status") == "trash":
                        proj["status"] = "active"
                        save_projects(_ws_root(), data)
                    set_active_project(_ws_root(), project_id)
                    break
            # Auto-create project record if not found
            if not project_id:
                folder_name = p.name or str(p)
                project = add_project(_ws_root(), folder_name, current_project)
                project_id = project["id"]
                set_active_project(_ws_root(), project_id)
        except Exception:
            pass
        # Update the agent's working directory so file operations target
        # the user's selected project folder instead of the server root.
        if agent:
            try:
                agent.set_workspace(current_project)
                import logging
                logging.getLogger("server").info("[project] Workspace set (POST) to: %s", current_project)
            except Exception as exc:
                # Non-fatal: agent still usable with its original workdir
                import logging
                logging.getLogger("server").warning(
                    "Failed to switch agent workspace: %s", exc
                )
    else:
        current_project = None
    return {"status": "ok", "project": current_project, "project_id": project_id}


# ---- Project management (sidebar projects list) ----

@router.get("/projects")
def list_projects():
    from core.projects import load_projects, list_by_status
    active_id = load_projects(_ws_root()).get("active_id")
    active_list = list_by_status(_ws_root(), "active")
    return {"projects": active_list, "active_id": active_id}


@router.post("/projects/sync")
def sync_projects_from_sessions():
    """Scan sessions for project_ids missing from projects.json and auto-create them."""
    from core.projects import load_projects, save_projects
    from datetime import timezone
    import os as _os

    ws_root = _ws_root()
    data = load_projects(ws_root)
    existing_ids = {p["id"] for p in data.get("projects", [])}

    # Build a path→id map of existing projects for dedup (case-insensitive on Windows)
    existing_by_path: dict[str, str] = {}
    for proj in data.get("projects", []):
        pp = proj.get("path", "")
        key = pp.lower() if _os.name == "nt" else pp
        if key:
            existing_by_path[key] = proj["id"]

    # Scan all session files for project_ids not in projects.json
    seen_missing = {}  # project_id -> workspace_root (best found)
    if session_store is not None:
        for f in session_store.root.glob("*.json"):
            try:
                sess = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                continue
            pid = sess.get("project_id")
            if not pid or pid in existing_ids:
                continue
            wr = sess.get("workspace_root")
            if pid not in seen_missing:
                seen_missing[pid] = wr  # may be None
            elif wr and not seen_missing[pid]:
                # Upgrade: found a session with workspace_root for this project
                seen_missing[pid] = wr

    created = []
    if seen_missing:
        # Reload in case of concurrent changes
        data = load_projects(ws_root)
        existing_ids = {p["id"] for p in data.get("projects", [])}
        # Refresh existing_by_path after reload
        existing_by_path = {}
        for proj in data.get("projects", []):
            pp = proj.get("path", "")
            key = pp.lower() if _os.name == "nt" else pp
            if key:
                existing_by_path[key] = proj["id"]

        # Deduplicate orphans:
        # 1. If orphan's path matches an existing project → remap to it
        # 2. If multiple orphans share the same path → keep one, remap others
        path_to_pid: dict[str, str] = {}  # resolved_path -> kept project_id
        remap = {}  # old_pid -> new_pid

        for pid, wr in seen_missing.items():
            # Resolve path for comparison
            resolved = ""
            if wr:
                try:
                    resolved = str(Path(wr).resolve())
                except Exception:
                    resolved = wr
            cmp_key = resolved.lower() if _os.name == "nt" else resolved

            # Check if an existing project already covers this path
            if cmp_key and cmp_key in existing_by_path:
                remap[pid] = existing_by_path[cmp_key]
                continue

            # Orphan-to-orphan dedup: same path → keep first, remap rest
            if cmp_key:
                if cmp_key in path_to_pid:
                    remap[pid] = path_to_pid[cmp_key]
                else:
                    path_to_pid[cmp_key] = pid
            # If cmp_key is empty (wr is None), this orphan will be handled
            # in the creation loop with ws_root as fallback path

        # Remap sessions that reference duplicate/merged project_ids
        if remap:
            for f in session_store.root.glob("*.json"):
                try:
                    sess = json.loads(f.read_text(encoding="utf-8"))
                except Exception:
                    continue
                old_pid = sess.get("project_id")
                if old_pid in remap:
                    sess["project_id"] = remap[old_pid]
                    f.write_text(
                        json.dumps(sess, ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )

        # Create project records only for non-remapped IDs
        for pid, wr in seen_missing.items():
            if pid in remap:
                continue
            if pid in existing_ids:
                continue
            if wr:
                p = Path(wr)
                name = p.name if p.exists() and p.is_dir() else f"项目-{pid[:6]}"
                path_str = str(p.resolve()) if p.exists() else wr
            else:
                name = f"项目-{pid[:6]}"
                path_str = ws_root
            # Final safety: don't create if path already matches an existing project
            final_key = path_str.lower() if _os.name == "nt" else path_str
            if final_key and final_key in existing_by_path:
                # Remap this orphan's sessions to the existing project
                existing_pid = existing_by_path[final_key]
                for f in session_store.root.glob("*.json"):
                    try:
                        sess = json.loads(f.read_text(encoding="utf-8"))
                    except Exception:
                        continue
                    if sess.get("project_id") == pid:
                        sess["project_id"] = existing_pid
                        f.write_text(
                            json.dumps(sess, ensure_ascii=False, indent=2),
                            encoding="utf-8",
                        )
                continue
            now = datetime.now(timezone.utc).isoformat()
            project = {
                "id": pid,
                "name": name,
                "path": path_str,
                "created_at": now,
                "last_opened": now,
                "status": "active",
            }
            data["projects"].append(project)
            existing_by_path[final_key] = pid  # prevent further duplicates in this loop
            if not data.get("active_id"):
                data["active_id"] = pid
            created.append(pid)
        if created:
            save_projects(ws_root, data)

    return {"synced": len(created), "project_ids": created}


@router.get("/projects/recent")
def recent_projects():
    """Return projects that have active sessions, sorted by most recent activity."""
    from core.projects import load_projects

    ws_root = _ws_root()
    projects_data = load_projects(ws_root)
    projects_by_id = {p["id"]: p for p in projects_data.get("projects", [])}

    # Scan sessions to find project_ids with active sessions and their latest modified time
    project_latest = {}  # project_id -> latest session modified timestamp
    if session_store is not None:
        for f in session_store.root.glob("*.json"):
            try:
                sess = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                continue
            if sess.get("status", "active") != "active":
                continue
            pid = sess.get("project_id")
            if pid and pid in projects_by_id:
                mtime = f.stat().st_mtime
                if pid not in project_latest or mtime > project_latest[pid]:
                    project_latest[pid] = mtime

    # Build result: project info + last_active timestamp, sorted by most recent
    result = []
    for pid, mtime in sorted(project_latest.items(), key=lambda x: -x[1]):
        p = projects_by_id[pid]
        result.append({
            "id": p["id"],
            "name": p["name"],
            "path": p["path"],
            "last_active": mtime,
        })

    return {"projects": result}


@router.post("/projects")
def create_project(body: dict):
    name = body.get("name", "").strip()
    path_str = body.get("path", "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="name is required")
    if not path_str:
        raise HTTPException(status_code=400, detail="path is required")
    p = Path(path_str)
    if not p.exists():
        if body.get("create"):
            p.mkdir(parents=True, exist_ok=True)
        else:
            raise HTTPException(status_code=404, detail="Directory not found")
    from core.projects import add_project
    project = add_project(_ws_root(), name, str(p.resolve()))
    return {"status": "ok", "project": project}


@router.put("/projects/{project_id}/open")
def open_project(project_id: str):
    global current_project
    from core.projects import load_projects, set_active_project
    data = load_projects(_ws_root())
    project = next((p for p in data["projects"] if p["id"] == project_id), None)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    set_active_project(_ws_root(), project_id)
    current_project = project["path"]
    if agent:
        try:
            agent.set_workspace(current_project)
        except Exception as exc:
            import logging
            logging.getLogger("server").warning("Failed to switch workspace: %s", exc)
    return {"status": "ok", "project": current_project}


@router.put("/projects/{project_id}/trash")
def trash_project(project_id: str):
    from core.projects import trash_project as _trash
    if not _trash(_ws_root(), project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    return {"status": "ok"}


@router.put("/projects/{project_id}/restore")
def restore_project(project_id: str):
    from core.projects import restore_project as _restore
    if not _restore(_ws_root(), project_id):
        raise HTTPException(status_code=404, detail="Project not found or not in trash")
    return {"status": "ok"}


@router.delete("/projects/{project_id}")
def delete_project_permanently(project_id: str):
    from core.projects import delete_project_permanently as _del
    if not _del(_ws_root(), project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    return {"status": "ok"}


@router.get("/projects/trash")
def list_trashed_projects():
    from core.projects import list_by_status
    return {"projects": list_by_status(_ws_root(), "trash")}


# ---- Provider management ----

def _ws_root() -> str:
    """Return the fixed workspace root (global, not per-project)."""
    return workspace_root


@router.get("/providers")
def list_providers():
    """List all providers (API keys masked for display)."""
    from core.providers import load_providers, mask_api_key
    data = load_providers(_ws_root())
    safe = []
    for p in data["providers"]:
        safe.append({
            "id": p["id"],
            "name": p["name"],
            "base_url": p["base_url"],
            "api_key_masked": mask_api_key(p.get("api_key", "")),
            "models": p.get("models", []),
            "enabled": p.get("enabled", True),
        })
    return {"providers": safe, "active_id": data.get("active_id")}


@router.post("/providers")
def add_provider(body: ProviderCreate):
    """Add a new API provider."""
    from core.providers import add_provider as _add
    provider = _add(
        _ws_root(),
        name=body.name,
        base_url=body.base_url,
        api_key=body.api_key,
        models=body.models,
    )
    return {"status": "ok", "provider_id": provider["id"]}


@router.delete("/providers/{provider_id}")
def delete_provider(provider_id: str):
    """Delete a provider."""
    from core.providers import delete_provider as _del
    ok = _del(_ws_root(), provider_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Provider not found")
    return {"status": "ok"}


@router.put("/providers/active")
def set_active_provider(body: dict):
    """Switch the active provider and update the model client."""
    from core.providers import set_active_provider as _set, get_active_provider
    provider_id = body.get("id", "")
    requested_model = body.get("model")  # optional: frontend can specify which model to use
    if not _set(_ws_root(), provider_id):
        raise HTTPException(status_code=404, detail="Provider not found")

    # Update model client with the active provider's config
    provider = get_active_provider(_ws_root())
    if provider and agent:
        from core.model_client import DashScopeModelClient
        config["base_url"] = provider["base_url"]
        config["api_key"] = provider["api_key"]
        if requested_model:
            config["model"] = requested_model
        elif provider.get("models"):
            config["model"] = provider["models"][0]
        new_client = DashScopeModelClient(
            model=config["model"],
            api_key=config["api_key"],
            base_url=config["base_url"],
            temperature=config["temperature"],
            top_p=config["top_p"],
            timeout=300,
            enable_thinking=supports_thinking(config["model"]),
        )
        agent.model_client = new_client
    if save_config:
        save_config()
    return {"status": "ok", "model": config.get("model", "")}


@router.put("/providers/{provider_id}")
def update_provider(provider_id: str, body: dict):
    from core.providers import update_provider as _upd, load_providers
    name = body.get("name")
    base_url = body.get("base_url")
    api_key = body.get("api_key")
    models = body.get("models")
    result = _upd(_ws_root(), provider_id, name=name, base_url=base_url,
                  api_key=api_key, models=models)
    if not result:
        raise HTTPException(status_code=404, detail="Provider not found")
    if provider_id == (load_providers(_ws_root()).get("active_id")):
        from core.providers import get_active_provider
        provider = get_active_provider(_ws_root())
        if provider and agent:
            from core.model_client import DashScopeModelClient
            config["base_url"] = provider["base_url"]
            config["api_key"] = provider["api_key"]
            if provider.get("models"):
                config["model"] = provider["models"][0]
            new_client = DashScopeModelClient(
                model=config["model"], api_key=config["api_key"],
                base_url=config["base_url"],
                temperature=config["temperature"], top_p=config["top_p"], timeout=300,
                enable_thinking=supports_thinking(config["model"]),
            )
            agent.model_client = new_client
            if save_config:
                save_config()
    return {"status": "ok"}


@router.put("/providers/{provider_id}/toggle")
def toggle_provider(provider_id: str):
    """Toggle the enabled state of a provider."""
    from core.providers import toggle_provider as _toggle
    result = _toggle(_ws_root(), provider_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Provider not found")
    return {"status": "ok", "enabled": result}


# ---- Skill management ----

import yaml

SKILLS_DIR_NAME = "skills"


def _skills_dir() -> Path:
    """Return the skills data directory, creating it if needed."""
    root = current_project or workspace_root
    d = Path(root) / "data" / SKILLS_DIR_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def _parse_skill_frontmatter(content: str) -> dict:
    """Extract YAML frontmatter from a SKILL.md string."""
    if not content.startswith("---"):
        return {}
    parts = content.split("---", 2)
    if len(parts) < 3:
        return {}
    try:
        fm = yaml.safe_load(parts[1])
        return fm if isinstance(fm, dict) else {}
    except Exception:
        return {}


def _skill_path(name: str) -> Path:
    """Return the file path for a skill."""
    return _skills_dir() / name / "SKILL.md"


def _read_skill(name: str) -> dict | None:
    """Read a skill file. Returns dict with content + frontmatter, or None."""
    p = _skill_path(name)
    if not p.exists():
        return None
    content = p.read_text(encoding="utf-8")
    fm = _parse_skill_frontmatter(content)
    return {
        "name": name,
        "content": content,
        "description": fm.get("description", ""),
    }


@router.get("/skills")
def list_skills():
    """List all installed skills (name + description only)."""
    skills_dir = _skills_dir()
    items = []
    if skills_dir.exists():
        for d in sorted(skills_dir.iterdir()):
            if d.is_dir():
                md = d / "SKILL.md"
                if md.exists():
                    content = md.read_text(encoding="utf-8")
                    fm = _parse_skill_frontmatter(content)
                    items.append({
                        "name": d.name,
                        "description": fm.get("description", ""),
                    })
    return {"skills": items}


@router.get("/skills/stats")
def skill_usage_stats():
    """Aggregate skill usage statistics across all sessions.

    Returns a dict of skill_name -> { count, last_used, descriptions }.
    """
    stats: dict[str, dict] = {}
    sessions_dir = session_store.root
    if not sessions_dir.exists():
        return {"stats": stats, "total_sessions": 0}

    total_sessions = 0
    for f in sessions_dir.glob("*.json"):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        total_sessions += 1
        skills_used = data.get("skills_invoked", [])
        for skill in skills_used:
            name = skill.get("name", "")
            if not name:
                continue
            if name not in stats:
                stats[name] = {
                    "count": 0,
                    "last_used": "",
                    "description": skill.get("description", ""),
                }
            stats[name]["count"] += 1
            modified = f.stat().st_mtime
            ts = datetime.fromtimestamp(modified).isoformat() if modified else ""
            if ts > stats[name]["last_used"]:
                stats[name]["last_used"] = ts

    # Sort by count descending
    sorted_stats = dict(sorted(stats.items(), key=lambda x: x[1]["count"], reverse=True))
    return {"stats": sorted_stats, "total_sessions": total_sessions}


@router.get("/skills/{skill_name:path}")
def get_skill(skill_name: str):
    """Get a single skill's full content and parsed frontmatter."""
    skill = _read_skill(skill_name)
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found")
    return skill


@router.post("/skills")
def create_skill(body: dict):
    """Create a new skill. Body: {name, description?, content}."""
    name = body.get("name", "").strip()
    content = body.get("content", "")

    if not name:
        raise HTTPException(status_code=400, detail="name is required")
    if not content:
        raise HTTPException(status_code=400, detail="content is required")

    p = _skill_path(name)
    if p.exists():
        raise HTTPException(status_code=409, detail="Skill already exists")

    # Inject frontmatter if missing
    if not content.startswith("---"):
        desc = body.get("description", "")
        fm_block = f"---\nname: {name}\n"
        if desc:
            fm_block += f"description: {desc!r}\n"
        fm_block += "---\n\n"
        content = fm_block + content

    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return {"status": "ok", "name": name}


@router.put("/skills/{skill_name:path}")
def update_skill(skill_name: str, body: dict):
    """Update a skill's content. Body: {content?, description?}."""
    skill = _read_skill(skill_name)
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found")

    new_content = body.get("content")
    if not new_content:
        raise HTTPException(status_code=400, detail="content is required")

    # Preserve frontmatter if new content lacks it; otherwise update description
    if not new_content.startswith("---"):
        desc = body.get("description", skill.get("description", ""))
        fm_block = f"---\nname: {skill_name}\n"
        if desc:
            fm_block += f"description: {desc!r}\n"
        fm_block += "---\n\n"
        new_content = fm_block + new_content
    elif body.get("description"):
        # Replace description in existing frontmatter
        old_fm = _parse_skill_frontmatter(skill["content"])
        if old_fm and old_fm.get("description") != body["description"]:
            import re
            new_content = re.sub(
                r"^(---\n.*?description:).*?(\n.*?---)",
                rf"\1 {body['description']!r}\2",
                new_content,
                count=1,
                flags=re.DOTALL,
            )

    p = _skill_path(skill_name)
    p.write_text(new_content, encoding="utf-8")
    return {"status": "ok", "name": skill_name}


@router.delete("/skills/{skill_name:path}")
def delete_skill(skill_name: str):
    """Delete a skill and its directory."""
    p = _skill_path(skill_name)
    if not p.exists():
        raise HTTPException(status_code=404, detail="Skill not found")

    import shutil
    shutil.rmtree(p.parent)
    return {"status": "ok"}


@router.post("/skills/test")
def test_skill_matching(body: dict):
    """Test which skills match a given query text.

    Body: { "query": "help me with git commit" }
    Returns matched skills with their names and descriptions.
    """
    query = body.get("query", "")
    if not query:
        return {"matched": [], "query": ""}

    from core.agent import MoyunAgent
    # Use the agent's skill matching logic
    _, matched_meta = agent._load_matching_skills(query)
    return {"matched": matched_meta, "query": query, "count": len(matched_meta)}


@router.post("/providers/test")
def test_provider(body: dict):
    """Test a provider connection with a minimal API call.
    Accepts either a provider_id (looks up stored key) or raw base_url/api_key/model."""
    import time
    from openai import OpenAI
    from core.providers import get_active_provider, load_providers

    base_url = body.get("base_url", "").rstrip("/")
    api_key = body.get("api_key", "")
    model = body.get("model", "")
    provider_id = body.get("provider_id")

    # If provider_id is given, look up the real credentials
    if provider_id:
        data = load_providers(_ws_root())
        for p in data["providers"]:
            if p["id"] == provider_id:
                base_url = p["base_url"]
                api_key = p.get("api_key", "")
                model = model or (p.get("models", [""])[0] if p.get("models") else "")
                break

    if not base_url or not api_key:
        raise HTTPException(status_code=400, detail="base_url and api_key required")

    t0 = time.time()
    try:
        client = OpenAI(api_key=api_key, base_url=base_url, timeout=15)
        resp = client.chat.completions.create(
            model=model or "gpt-3.5-turbo",
            messages=[{"role": "user", "content": "hi"}],
            max_tokens=20,
            stream=True,
        )
        reply = ""
        for chunk in resp:
            if chunk.choices and chunk.choices[0].delta.content:
                reply += chunk.choices[0].delta.content
                if len(reply) >= 50:
                    break
        elapsed = time.time() - t0
        return {
            "status": "ok",
            "elapsed_s": round(elapsed, 1),
            "reply": reply[:100],
        }
    except Exception as exc:
        elapsed = time.time() - t0
        return {
            "status": "error",
            "elapsed_s": round(elapsed, 1),
            "detail": str(exc)[:300],
        }


# ---- Document management ----

from fastapi import UploadFile, File


@router.get("/documents")
def list_documents():
    """List all uploaded documents."""
    if not doc_manager:
        return {"documents": []}
    return {"documents": doc_manager.list_documents()}


@router.post("/documents/upload")
async def upload_document(file: UploadFile = File(...)):
    """Upload a document file. Parses text content automatically."""
    if not doc_manager:
        raise HTTPException(status_code=500, detail="Document manager not initialized")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(content) > 50 * 1024 * 1024:  # 50MB limit
        raise HTTPException(status_code=400, detail="File too large (max 50MB)")
    doc = doc_manager.save_upload(file.filename or "unknown", content)
    return {"status": "ok", "document": doc}


@router.get("/documents/{doc_id}")
def get_document(doc_id: str):
    """Get a single document's full details including chunks."""
    if not doc_manager:
        raise HTTPException(status_code=500, detail="Document manager not initialized")
    doc = doc_manager.get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: str):
    """Delete a document."""
    if not doc_manager:
        raise HTTPException(status_code=500, detail="Document manager not initialized")
    if not doc_manager.delete_document(doc_id):
        raise HTTPException(status_code=404, detail="Document not found")
    return {"status": "ok"}


@router.post("/documents/search")
def search_documents(body: dict):
    """Search across all documents by keyword.
    Body: {query: str, top_k?: int}"""
    if not doc_manager:
        raise HTTPException(status_code=500, detail="Document manager not initialized")
    query = body.get("query", "").strip()
    if not query:
        raise HTTPException(status_code=400, detail="query is required")
    top_k = body.get("top_k", 5)
    results = doc_manager.search(query, top_k=top_k)
    return {"results": results, "total": len(results)}


@router.post("/documents/qa")
async def document_qa(body: dict):
    """Answer a question using document context.
    Body: {query: str}"""
    if not doc_manager or not agent:
        raise HTTPException(status_code=500, detail="Services not initialized")
    query = body.get("query", "").strip()
    if not query:
        raise HTTPException(status_code=400, detail="query is required")

    # Build context from document search
    context = doc_manager.build_context(query)
    if not context:
        return {"answer": "没有找到相关文档内容。", "sources": [], "context_used": False}

    # Call LLM with document context
    prompt = f"""基于以下文档内容回答问题。如果文档内容不足以回答，请说明。

文档内容：
{context}

问题：{query}

回答："""
    try:
        import asyncio
        loop = asyncio.get_running_loop()

        def _qa_stream():
            chunks = []
            usage = {}
            for reasoning, content in agent.model_client.stream(
                [{"role": "user", "content": prompt}],
                max_new_tokens=1024,
            ):
                if reasoning == '__usage__':
                    usage = content
                elif content:
                    chunks.append(content)
            return ''.join(chunks), usage

        answer, usage = await loop.run_in_executor(None, _qa_stream)
        # Extract source references
        results = doc_manager.search(query, top_k=5)
        sources = [{"filename": r["filename"], "chunk_idx": r["chunk_idx"], "score": round(r["score"], 2)} for r in results]
        return {"answer": answer, "sources": sources, "context_used": True, "usage": usage}
    except Exception as exc:
        return {"answer": f"LLM 调用失败: {exc}", "sources": [], "context_used": False}


@router.post("/documents/{doc_id}/wiki")
def generate_wiki(doc_id: str):
    """Generate a structured wiki-style summary card for a document using LLM."""
    if not doc_manager:
        raise HTTPException(status_code=500, detail="Services not initialized")
    summary = doc_manager.generate_summary(doc_id)
    if "error" in summary:
        raise HTTPException(status_code=400, detail=summary["error"])
    return summary
