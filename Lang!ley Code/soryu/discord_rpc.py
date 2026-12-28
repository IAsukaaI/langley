from __future__ import annotations

import json
import os
import queue
import socket
import struct
import threading
import time
from typing import Any, Callable, Optional

from . import DISCORD_APP_ID

OP_HANDSHAKE = 0
OP_FRAME = 1
OP_CLOSE = 2
OP_PING = 3
OP_PONG = 4


def encode_frame(op: int, payload: dict[str, Any]) -> bytes:
    body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return struct.pack("<II", op, len(body)) + body


class _PipeHandle:

    def __init__(self, handle: Any, is_windows: bool):
        self._h = handle
        self._win = is_windows
        self._closed = False

    def write_all(self, data: bytes) -> None:
        if self._win:
            self._h.write(data)
            self._h.flush()
        else:
            self._h.sendall(data)

    def read_exact(self, n: int) -> bytes:
        chunks: list[bytes] = []
        remaining = n
        while remaining > 0:
            if self._win:
                chunk = self._h.read(remaining)
            else:
                chunk = self._h.recv(remaining)
            if not chunk:
                raise ConnectionError("Discord IPC closed")
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def read_frame(self) -> tuple[int, dict[str, Any]]:
        header = self.read_exact(8)
        op, length = struct.unpack("<II", header)
        if length > 4 * 1024 * 1024:
            raise ValueError(f"Frame too large: {length}")
        raw = self.read_exact(length)
        return op, json.loads(raw.decode("utf-8"))

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._h.close()
        except Exception:
            pass


def _open_discord_pipe() -> Optional[_PipeHandle]:
    if os.name == "nt":
        for i in range(10):
            path = rf"\\.\pipe\discord-ipc-{i}"
            try:
                f = open(path, "r+b", buffering=0)
                return _PipeHandle(f, is_windows=True)
            except OSError:
                continue
        return None

    roots = [
        os.environ.get("XDG_RUNTIME_DIR", ""),
        os.environ.get("TMPDIR", ""),
        os.environ.get("TMP", ""),
        os.environ.get("TEMP", ""),
        "/tmp",
    ]
    seen: set[str] = set()
    for base in roots:
        if not base or base in seen:
            continue
        seen.add(base)
        for sub in ("", "app/com.discordapp.Discord", "snap.discord"):
            folder = os.path.join(base, sub) if sub else base
            for i in range(10):
                sock_path = os.path.join(folder, f"discord-ipc-{i}")
                if not os.path.exists(sock_path):
                    continue
                try:
                    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                    s.settimeout(5.0)
                    s.connect(sock_path)
                    return _PipeHandle(s, is_windows=False)
                except OSError:
                    continue
    return None


class DiscordIPCClient:

    def __init__(
        self,
        on_status: Callable[[bool, str, str], None],
        on_log: Callable[[str], None],
    ):
        self._on_status = on_status
        self._on_log = on_log
        self._app_id = DISCORD_APP_ID
        self._lock = threading.Lock()
        self._queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._stop = threading.Event()
        self._reconnect = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._nonce = 0

    def start(self, _app_id: str = DISCORD_APP_ID) -> None:
        with self._lock:
            self._app_id = DISCORD_APP_ID
        if self._thread is not None and self._thread.is_alive():
            self._reconnect.set()
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="soryu-discord-ipc", daemon=True)
        self._thread.start()

    def request_reconnect(self) -> None:
        self._reconnect.set()

    def send_activity(self, activity: Optional[dict[str, Any]]) -> None:
        try:
            while True:
                self._queue.get_nowait()
        except queue.Empty:
            pass
        self._queue.put(("activity", activity))

    def stop(self) -> None:
        self._stop.set()
        self._reconnect.set()
        self._queue.put(("stop", None))

    def _run(self) -> None:
        attempt = 0
        last_error_logged = 0.0

        while not self._stop.is_set():
            self._reconnect.clear()
            app_id = DISCORD_APP_ID

            pipe = _open_discord_pipe()
            if pipe is None:
                self._on_status(False, "", "Discord desktop app not detected")
                now = time.monotonic()
                if now - last_error_logged > 30.0:
                    self._on_log("Waiting for Discord desktop app...")
                    last_error_logged = now
                delay = min(2.0, 0.35 * (2 ** min(attempt, 4)))
                attempt += 1
                self._reconnect.wait(timeout=delay)
                continue

            connected_at = 0.0
            try:
                pipe.write_all(encode_frame(OP_HANDSHAKE, {"v": 1, "client_id": app_id}))
                _, reply = pipe.read_frame()
                if reply.get("evt") != "READY":
                    msg = (reply.get("data") or {}).get("message") or "Handshake rejected"
                    raise ConnectionError(str(msg))

                user = ((reply.get("data") or {}).get("user") or {}).get("username") or "Discord User"
                connected_at = time.monotonic()
                attempt = 0
                self._on_status(True, str(user), "")
                self._on_log(f"Discord RPC connected · {user}")

                try:
                    while True:
                        self._queue.get_nowait()
                except queue.Empty:
                    pass

                while not self._stop.is_set() and not self._reconnect.is_set():
                    try:
                        kind, payload = self._queue.get(timeout=0.35)
                    except queue.Empty:
                        continue
                    if kind == "stop":
                        break
                    self._nonce += 1
                    msg = {
                        "cmd": "SET_ACTIVITY",
                        "args": {"pid": os.getpid(), "activity": payload},
                        "nonce": str(self._nonce),
                    }
                    pipe.write_all(encode_frame(OP_FRAME, msg))
                    op, ack = pipe.read_frame()
                    if op == OP_CLOSE:
                        raise ConnectionError("Discord closed IPC")
                    if ack.get("evt") == "ERROR":
                        err_msg = (ack.get("data") or {}).get("message", "Unknown RPC error")
                        self._on_log(f"Discord RPC error: {err_msg}")

            except Exception as exc:
                now = time.monotonic()
                err_str = str(exc) or "Pipe error"
                self._on_status(False, "", err_str)
                if now - last_error_logged > 15.0:
                    self._on_log(f"Discord RPC disconnected: {err_str}")
                    last_error_logged = now
                if connected_at and (now - connected_at) > 10.0:
                    attempt = 0
                else:
                    attempt += 1
            finally:
                pipe.close()
                self._on_status(False, "", "")

            if not self._stop.is_set() and not self._reconnect.is_set():
                delay = min(5.0, 0.5 * (2 ** min(attempt, 4)))
                self._reconnect.wait(timeout=delay)

