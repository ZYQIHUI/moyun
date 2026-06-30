"""Provider management — persist multiple API providers and switch between them."""

from __future__ import annotations

import json
import logging
import uuid
from pathlib import Path
from typing import Any

log = logging.getLogger("providers")

_PROVIDERS_FILE = ".moyun-agent/providers.json"


def _providers_path(workspace_root: str) -> Path:
    return Path(workspace_root) / _PROVIDERS_FILE


def load_providers(workspace_root: str) -> dict[str, Any]:
    """Load providers from disk. Returns {'providers': [...], 'active_id': str|None}."""
    path = _providers_path(workspace_root)
    if not path.exists():
        return {"providers": [], "active_id": None}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        # Ensure structure
        if not isinstance(data.get("providers"), list):
            data["providers"] = []
        return data
    except Exception as exc:
        log.warning("Failed to load providers: %s", exc)
        return {"providers": [], "active_id": None}


def save_providers(workspace_root: str, data: dict[str, Any]) -> None:
    """Persist providers to disk."""
    path = _providers_path(workspace_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def add_provider(workspace_root: str, name: str, base_url: str, api_key: str,
                 models: list[str] | None = None) -> dict[str, Any]:
    """Add a new provider and return it."""
    data = load_providers(workspace_root)
    provider = {
        "id": uuid.uuid4().hex[:12],
        "name": name,
        "base_url": base_url.rstrip("/"),
        "api_key": api_key,
        "models": models or [],
    }
    data["providers"].append(provider)
    # If this is the first provider, make it active
    if not data.get("active_id"):
        data["active_id"] = provider["id"]
    save_providers(workspace_root, data)
    log.info("Added provider: %s (%s)", name, provider["id"])
    return provider


def delete_provider(workspace_root: str, provider_id: str) -> bool:
    """Delete a provider by ID. Returns True if found and deleted."""
    data = load_providers(workspace_root)
    before = len(data["providers"])
    data["providers"] = [p for p in data["providers"] if p["id"] != provider_id]
    if len(data["providers"]) == before:
        return False
    # Clear active if it was the deleted one
    if data.get("active_id") == provider_id:
        data["active_id"] = data["providers"][0]["id"] if data["providers"] else None
    save_providers(workspace_root, data)
    log.info("Deleted provider: %s", provider_id)
    return True


def set_active_provider(workspace_root: str, provider_id: str) -> bool:
    """Set the active provider. Returns True if found."""
    data = load_providers(workspace_root)
    found = any(p["id"] == provider_id for p in data["providers"])
    if not found:
        return False
    data["active_id"] = provider_id
    save_providers(workspace_root, data)
    log.info("Active provider set to: %s", provider_id)
    return True


def get_active_provider(workspace_root: str) -> dict[str, Any] | None:
    """Return the active provider config, or None."""
    data = load_providers(workspace_root)
    active_id = data.get("active_id")
    if not active_id:
        return None
    for p in data["providers"]:
        if p["id"] == active_id:
            return p
    return None


def update_provider(workspace_root: str, provider_id: str,
                    name: str | None = None,
                    base_url: str | None = None,
                    api_key: str | None = None,
                    models: list[str] | None = None) -> dict[str, Any] | None:
    data = load_providers(workspace_root)
    for p in data["providers"]:
        if p["id"] == provider_id:
            if name is not None:
                p["name"] = name.strip()
            if base_url is not None:
                p["base_url"] = base_url.rstrip("/")
            if api_key is not None and api_key.strip():
                p["api_key"] = api_key.strip()
            if models is not None:
                p["models"] = models
            save_providers(workspace_root, data)
            log.info("Updated provider: %s (%s)", p.get("name"), provider_id)
            return p
    return None


def mask_api_key(key: str) -> str:
    """Mask an API key for display: show first 6 and last 4 chars."""
    if not key or len(key) <= 12:
        return "****"
    return key[:6] + "****" + key[-4:]


def toggle_provider(workspace_root: str, provider_id: str) -> bool | None:
    """Toggle the 'enabled' field of a provider. Returns new enabled state, or None if not found."""
    data = load_providers(workspace_root)
    for p in data["providers"]:
        if p["id"] == provider_id:
            current = p.get("enabled", True)
            p["enabled"] = not current
            save_providers(workspace_root, data)
            log.info("Toggled provider %s: enabled=%s", provider_id, p["enabled"])
            return p["enabled"]
    return None
