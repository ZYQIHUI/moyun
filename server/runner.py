"""AgentRunner: runs MoyunAgent in a background thread and emits events via WebSocket."""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from typing import Any

from ws import WebSocketManager

logger = logging.getLogger("agent-runner")


class AgentRunner:
    """Wraps MoyunAgent to run tasks in a background thread, broadcasting events."""

    def __init__(self, agent, ws_manager: WebSocketManager):
        self.agent = agent
        self.ws_manager = ws_manager
        self.thread: threading.Thread | None = None
        self.running = False
        self._loop: asyncio.AbstractEventLoop | None = None
        self.stats: dict[str, Any] = {
            "input_tokens": 0,
            "output_tokens": 0,
            "total_cost": 0.0,
            "steps": 0,
        }
        self.result: str | None = None

    async def run(self, task: str, project_id: str | None = None):
        """Run the agent task in a background thread."""
        self.running = True
        self.result = None
        self.stats["steps"] = 0
        # Reset aborted flag from any previous stop() call
        if self.agent:
            self.agent.aborted = False

        # Associate session with project if provided
        if project_id and self.agent and self.agent.session:
            self.agent.session["project_id"] = project_id
            # Persist immediately so it's saved even if the task is short
            self.agent.session_path = self.agent.session_store.save(self.agent.session)

        # Capture the FastAPI event loop for cross-thread broadcasting
        self._loop = asyncio.get_running_loop()

        # Inject event callback
        self.agent.event_callback = self._emit_event

        main_loop = self._loop
        logger.info("[run] Task received: %s", task[:100])
        logger.info("[run] Main loop captured: %s", main_loop)

        def _run():
            logger.info("[thread] Agent thread started, calling agent.ask()...")
            t0 = time.time()
            try:
                self.result = self.agent.ask(task)
                elapsed = time.time() - t0
                logger.info(
                    "[thread] agent.ask() returned after %.1fs, result length: %d",
                    elapsed,
                    len(self.result) if self.result else 0,
                )
            except Exception as exc:
                elapsed = time.time() - t0
                logger.error("[thread] agent.ask() FAILED after %.1fs: %s", elapsed, exc)
                self.result = ""  # Ensure 'done' event fires to clear frontend thinking state
                self._emit_event({"type": "error", "message": str(exc)})

        self.thread = threading.Thread(target=_run, daemon=True)
        self.thread.start()
        logger.info("[run] Background thread started: %s", self.thread.name)

        # Wait for completion
        await main_loop.run_in_executor(None, self.thread.join)
        self.running = False
        logger.info("[run] Thread finished, result present: %s", bool(self.result))

        if self.result:
            # Send the final answer as a 'final' event so frontend displays it
            await self.ws_manager.broadcast(
                {"type": "final", "content": self.result}
            )
            await self.ws_manager.broadcast(
                {"type": "done", "status": "completed"}
            )
        else:
            await self.ws_manager.broadcast(
                {"type": "done", "status": "error"}
            )

    def _emit_event(self, event: dict):
        """Synchronous callback invoked from the agent thread."""
        etype = event.get("type", "?")
        logger.info("[emit] Event: %s | keys: %s", etype, list(event.keys()))

        if etype == "tool_start":
            self.stats["steps"] = self.stats.get("steps", 0) + 1
            logger.info("[emit] Tool: %s | args: %s",
                        event.get("name"), event.get("args"))
        elif etype in ("thinking_delta", "text_delta"):
            content = event.get("content", "")
            logger.debug("[emit] %s | content preview: %.80s", etype, content)
        elif etype == "stats":
            self.stats.update(event)

        if self._loop is None or self._loop.is_closed():
            logger.warning("[emit] Loop is None or closed, dropping event!")
            return
        try:
            future = asyncio.run_coroutine_threadsafe(
                self.ws_manager.broadcast(event), self._loop
            )
            # Don't block, but log if it fails
            future.add_done_callback(
                lambda f: logger.warning("[emit] Broadcast failed: %s", f.exception())
                if f.exception() else None
            )
        except Exception as exc:
            logger.error("[emit] run_coroutine_threadsafe failed: %s", exc)

    def stop(self):
        """Request the agent to stop (best-effort)."""
        self.running = False
        self.agent.aborted = True
        logger.info("[stop] Stop requested")
