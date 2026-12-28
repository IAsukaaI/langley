from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Callable, Optional

try:
    import websockets
    from websockets.asyncio.server import ServerConnection, serve
    _WS_AVAILABLE = True
except ImportError:
    websockets = None  # type: ignore[assignment]
    ServerConnection = Any  # type: ignore[misc,assignment]
    serve = None  # type: ignore[assignment]
    _WS_AVAILABLE = False


class LocalBridgeServer:

    def __init__(
        self,
        port: int,
        on_event: Callable[[str, dict[str, Any]], None],
        on_status: Callable[[str, str, str], None],
        on_log: Callable[[str], None],
        is_enabled: Callable[[str], bool],
    ):
        self.port = port
        self._on_event = on_event
        self._on_status = on_status
        self._on_log = on_log
        self._is_enabled = is_enabled
        self._clients: dict[int, tuple[str, ServerConnection]] = {}
        self._next_id = 1
        self._server: Any = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def _refresh_statuses(self) -> None:
        has_browser = any(src == "browser_ext" for src, _ in self._clients.values())
        has_spotify = any(src == "spotify_bridge" for src, _ in self._clients.values())

        if self._is_enabled("browser_ext"):
            self._on_status(
                "browser_ext",
                "connected" if has_browser else "searching",
                "Extension connected" if has_browser else f"Listening on ws://127.0.0.1:{self.port}",
            )
        else:
            self._on_status("browser_ext", "off", "Disabled")

        if self._is_enabled("spotify_bridge"):
            self._on_status(
                "spotify_bridge",
                "connected" if has_spotify else "searching",
                "Spicetify bridge connected" if has_spotify else f"Listening on ws://127.0.0.1:{self.port}",
            )
        else:
            self._on_status("spotify_bridge", "off", "Disabled")

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        if not _WS_AVAILABLE:
            self._on_status("browser_ext", "off", "websockets not installed")
            self._on_status("spotify_bridge", "off", "websockets not installed")
            self._on_log("Local WebSocket hub disabled (websockets not installed)")
            return
        self._refresh_statuses()
        try:
            self._server = await serve(
                self._handle_connection,
                "127.0.0.1",
                self.port,
                ping_interval=10,
                ping_timeout=15,
            )
            self._on_log(f"Local WebSocket hub listening on ws://127.0.0.1:{self.port}")
        except OSError as exc:
            self._on_log(f"Could not bind port {self.port}: {exc}")
            self._on_status("browser_ext", "locked", f"Port {self.port} in use")
            self._on_status("spotify_bridge", "locked", f"Port {self.port} in use")

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
        self._clients.clear()

    def send_command(self, source_key: str, command: dict[str, Any]) -> bool:
        if self._loop is None:
            return False
        targets = [ws for src, ws in self._clients.values() if src == source_key]
        if not targets:
            return False
        ws = targets[-1]
        payload = json.dumps(command)
        asyncio.run_coroutine_threadsafe(self._safe_send(ws, payload), self._loop)
        return True

    async def _safe_send(self, ws: ServerConnection, payload: str) -> None:
        try:
            await asyncio.wait_for(ws.send(payload), timeout=3.0)
        except Exception:
            pass

    async def _handle_connection(self, ws: ServerConnection) -> None:
        cid = self._next_id
        self._next_id += 1
        source_key: Optional[str] = None
        try:
            asyncio.create_task(self._ask_state_soon(ws))
            async for raw in ws:
                if not isinstance(raw, str):
                    continue
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                if not isinstance(msg, dict):
                    continue

                if source_key is None:
                    declared = str(msg.get("client") or msg.get("source") or "").lower()
                    if declared in ("browser", "soryu-browser", "extension", "browser_ext"):
                        source_key = "browser_ext"
                    else:
                        source_key = "spotify_bridge"
                    self._clients[cid] = (source_key, ws)
                    self._on_log(f"Connected: {source_key} (#{cid})")
                    self._refresh_statuses()

                if not self._is_enabled(source_key):
                    continue
                msg.setdefault("_received_at", time.monotonic())
                self._on_event(source_key, msg)
        except Exception:
            pass
        finally:
            if cid in self._clients:
                src, _ = self._clients.pop(cid)
                self._on_log(f"Disconnected: {src} (#{cid})")
                self._refresh_statuses()
                if not any(s == src for s, _ in self._clients.values()):
                    self._on_event(src, {"type": "disconnected"})

    async def _ask_state_soon(self, ws: ServerConnection) -> None:
        await asyncio.sleep(0.3)
        await self._safe_send(ws, json.dumps({"type": "request_state"}))

