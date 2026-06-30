"""Persistent session store that saves/loads agent state to disk."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class SessionStore:
    """JSON file backend for persisting agent sessions."""

    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, session_id: str) -> Path:
        return self.root / f"{session_id}.json"

    def save(self, session: dict[str, Any]) -> Path:
        # Ensure every session has a status field (default: active)
        session.setdefault("status", "active")
        path = self.path(session["id"])
        path.write_text(
            json.dumps(session, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return path

    def load(self, session_id: str) -> dict[str, Any]:
        return json.loads(self.path(session_id).read_text(encoding="utf-8"))

    def exists(self, session_id: str) -> bool:
        return self.path(session_id).exists()

    def delete(self, session_id: str) -> bool:
        """Permanently delete a session file."""
        p = self.path(session_id)
        if p.exists():
            p.unlink()
            return True
        return False

    def update_status(self, session_id: str, status: str) -> bool:
        """Set the status field of a session (active / archived / trash)."""
        if not self.exists(session_id):
            return False
        session = self.load(session_id)
        session["status"] = status
        self.save(session)
        return True

    def update_session(self, session_id: str, updates: dict) -> bool:
        """Update session fields: task (→ memory.task), pinned, group."""
        if not self.exists(session_id):
            return False
        session = self.load(session_id)
        for key, value in updates.items():
            if key == "task":
                session.setdefault("memory", {})["task"] = value
            elif key in ("pinned", "group"):
                session[key] = value
        self.save(session)
        return True

    def list_by_status(
        self, status: str, limit: int = 50, project_id: str | None = None
    ) -> list[dict[str, Any]]:
        """Return sessions filtered by status (and optionally project_id).
        Sorted: pinned first → grouped together → by mtime descending."""
        results = []
        for f in self.root.glob("*.json"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            if data.get("status", "active") != status:
                continue
            if project_id is not None and data.get("project_id") != project_id:
                continue
            results.append({
                "id": data["id"],
                "modified": f.stat().st_mtime,
                "status": data.get("status", "active"),
                "task": data.get("memory", {}).get("task", ""),
                "project_id": data.get("project_id"),
                "pinned": data.get("pinned", False),
                "group": data.get("group", ""),
            })
        # Sort: pinned first, then by group (empty group last), then by modified desc
        results.sort(key=lambda x: (
            not x["pinned"],          # pinned=True → False (sorts first)
            x["group"] or "\uffff",    # empty group → sorts last
            -x["modified"],            # newer first
        ))
        return results[:limit]

    def latest(self) -> str | None:
        """Return the session id of the most recently modified active session."""
        active = self.list_by_status("active", limit=1)
        return active[0]["id"] if active else None
