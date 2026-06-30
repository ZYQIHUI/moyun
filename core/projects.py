"""Project persistence — save and switch between coding projects."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

log = logging.getLogger("projects")

_PROJECTS_FILE = ".moyun-agent/projects.json"


def _projects_path(workspace_root: str) -> Path:
    return Path(workspace_root) / _PROJECTS_FILE


def load_projects(workspace_root: str) -> dict[str, Any]:
    path = _projects_path(workspace_root)
    if not path.exists():
        return {"projects": [], "active_id": None}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data.get("projects"), list):
            data["projects"] = []
        return data
    except Exception as exc:
        log.warning("Failed to load projects: %s", exc)
        return {"projects": [], "active_id": None}


def save_projects(workspace_root: str, data: dict[str, Any]) -> None:
    path = _projects_path(workspace_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def add_project(workspace_root: str, name: str, path_str: str) -> dict[str, Any]:
    data = load_projects(workspace_root)
    # Safety: check if an active project with the same resolved path already exists
    resolved = str(Path(path_str).resolve())
    import os as _os
    for existing in data.get("projects", []):
        if existing.get("status") != "active":
            continue
        ep = existing.get("path", "")
        if _os.name == "nt":
            match = ep.lower() == resolved.lower()
        else:
            match = ep == resolved
        if match:
            # Return existing project instead of creating a duplicate
            log.info("Project already exists at %s, returning existing: %s", resolved, existing["id"])
            return existing
    now = datetime.now(timezone.utc).isoformat()
    project = {
        "id": uuid.uuid4().hex[:12],
        "name": name.strip(),
        "path": resolved,
        "created_at": now,
        "last_opened": now,
        "status": "active",
    }
    data["projects"].append(project)
    if not data.get("active_id"):
        data["active_id"] = project["id"]
    save_projects(workspace_root, data)
    log.info("Added project: %s (%s)", name, project["id"])
    return project


def trash_project(workspace_root: str, project_id: str) -> bool:
    data = load_projects(workspace_root)
    for p in data["projects"]:
        if p["id"] == project_id:
            p["status"] = "trash"
            if data.get("active_id") == project_id:
                data["active_id"] = None
            save_projects(workspace_root, data)
            return True
    return False


def restore_project(workspace_root: str, project_id: str) -> bool:
    data = load_projects(workspace_root)
    for p in data["projects"]:
        if p["id"] == project_id and p["status"] == "trash":
            p["status"] = "active"
            save_projects(workspace_root, data)
            return True
    return False


def delete_project_permanently(workspace_root: str, project_id: str) -> bool:
    data = load_projects(workspace_root)
    before = len(data["projects"])
    data["projects"] = [p for p in data["projects"] if p["id"] != project_id or p["status"] != "trash"]
    if data.get("active_id") == project_id:
        data["active_id"] = None
    save_projects(workspace_root, data)
    return len(data["projects"]) < before


def set_active_project(workspace_root: str, project_id: str) -> bool:
    data = load_projects(workspace_root)
    for p in data["projects"]:
        if p["id"] == project_id:
            p["last_opened"] = datetime.now(timezone.utc).isoformat()
            data["active_id"] = project_id
            save_projects(workspace_root, data)
            return True
    return False


def get_active_project(workspace_root: str) -> dict[str, Any] | None:
    data = load_projects(workspace_root)
    active_id = data.get("active_id")
    if not active_id:
        return None
    for p in data["projects"]:
        if p["id"] == active_id:
            return p
    return None


def list_by_status(workspace_root: str, status: str) -> list[dict[str, Any]]:
    data = load_projects(workspace_root)
    return [p for p in data["projects"] if p.get("status", "active") == status]
