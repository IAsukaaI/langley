from __future__ import annotations

import asyncio
import json
import math
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

import requests
try:
    import websockets
    _WS_AVAILABLE = True
except ImportError:
    websockets = None  # type: ignore[assignment]
    _WS_AVAILABLE = False

from .. import APP_NAME, APP_VERSION

PEAR_BASE = "127.0.0.1:26538"
YTMD_BASE = "127.0.0.1:9863"
YTMUSIC_URI_PREFIX = "ytmusic:track:"
YTMD_NAMESPACE = "/api/v1/realtime"

_LAG = (300.0, 640.0)
_LAG_EXACT = (0.0, 900.0)
_JUMP_MS = 1000.0
_STALL_S = 3.0


def split_yt_title(title: str, artist: str, media_type: str = "") -> tuple[str, str]:
    if " - " in title:
        left, right = title.split(" - ", 1)
        l, r = left.strip(), right.strip()
        if l and r:
            if l.lower() == artist.strip().lower():
                return r, artist
            if media_type == "USER_GENERATED_CONTENT":
                return r, l
    return title, artist


@dataclass
class _YTSong:
    video_id: str
    title: str
    artist: str
    album: str
    art: str
    duration_ms: int

    @property
    def uri(self) -> str:
        return f"{YTMUSIC_URI_PREFIX}{self.video_id}"

    @property
    def url(self) -> str:
        return f"https://music.youtube.com/watch?v={self.video_id}"

    @classmethod
    def from_payload(cls, v: Any) -> Optional["_YTSong"]:
        if not isinstance(v, dict):
            return None
        vid = str(v.get("videoId") or "").strip()
        if not vid:
            return None
        title, artist = split_yt_title(
            str(v.get("title") or ""),
            str(v.get("artist") or ""),
            str(v.get("mediaType") or ""),
        )
        try:
            dur_s = float(v.get("songDuration") or 0.0)
            if not math.isfinite(dur_s):
                dur_s = 0.0
        except (TypeError, ValueError):
            dur_s = 0.0
        return cls(
            video_id=vid,
            title=title,
            artist=artist,
            album=str(v.get("album") or ""),
            art=str(v.get("imageSrc") or ""),
            duration_ms=int(dur_s * 1000.0),
        )


class YTMusicTranslator:

    def __init__(self, now_s: float = 0.0, *, precise: bool = False):
        self.song: Optional[_YTSong] = None
        self.announced = False
        self.playing = False
        self.stalled = False
        self.anchor_ms = 0.0
        self.anchor_at = now_s
        self.exact = False
        self.last_report = now_s
        self.precise = precise
        self.volume = 1.0
        self.muted = False
        self.shuffle = False
        self.repeat = 0
        self.liked = False

    def running(self) -> bool:
        return self.playing and not self.stalled

    def position_ms(self, now_s: float) -> float:
        run = max(0.0, (now_s - self.anchor_at) * 1000.0) if self.running() else 0.0
        p = self.anchor_ms + run
        dur = self.song.duration_ms if self.song else 0
        return min(p, float(dur)) if dur > 0 else p

    def _correct(self, secs: float, now_s: float) -> None:
        ms = secs * 1000.0
        est = self.position_ms(now_s)
        lag = _LAG_EXACT if self.exact else _LAG
        frac = secs - math.floor(secs)
        if self.precise or frac > 0.001:
            self.exact = True
            p = ms
        elif abs(est - (ms + (_LAG[0] + _LAG[1]) / 2.0)) > _JUMP_MS:
            self.exact = False
            p = ms + (_LAG[0] + _LAG[1]) / 2.0
        else:
            p = max(ms + lag[0], min(ms + lag[1], est))
        self.anchor_ms = p
        self.anchor_at = now_s

    def _position_msg(self, now_s: float) -> dict[str, Any]:
        return {
            "type": "position",
            "position_ms": int(self.position_ms(now_s)),
            "duration_ms": self.song.duration_ms if self.song else 0,
            "is_playing": self.running(),
        }

    def player_state_msg(self) -> dict[str, Any]:
        return {
            "type": "player_state",
            "volume": 0.0 if self.muted else self.volume,
            "shuffle": self.shuffle,
            "repeat": self.repeat,
            "liked": self.liked,
        }

    def state_events(self, now_s: float) -> list[dict[str, Any]]:
        out = [self.player_state_msg()]
        if self.song and self.announced:
            out.append(
                {
                    "type": "track_change",
                    "track_uri": self.song.uri,
                    "track_url": self.song.url,
                    "artist": self.song.artist,
                    "title": self.song.title,
                    "album": self.song.album,
                    "album_art": self.song.art,
                    "duration_ms": self.song.duration_ms,
                    "source_label": "YouTube Music",
                }
            )
            out.append(self._position_msg(now_s))
            out.append({"type": "lyrics", "track_uri": self.song.uri, "mode": "none", "source": "YouTube Music"})
        return out

    def on_message(self, m: dict[str, Any], now_s: float) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        raw_pos = m.get("position")
        pos: Optional[float] = None
        if isinstance(raw_pos, (int, float)) and math.isfinite(raw_pos) and raw_pos >= 0:
            pos = float(raw_pos)

        opts = False
        if isinstance(m.get("volume"), (int, float)):
            self.volume = max(0.0, min(1.0, float(m["volume"]) / 100.0))
            opts = True
        if isinstance(m.get("muted"), bool):
            self.muted = m["muted"]
            opts = True
        if isinstance(m.get("shuffle"), bool):
            self.shuffle = m["shuffle"]
            opts = True
        if isinstance(m.get("repeat"), str):
            self.repeat = {"ALL": 1, "ONE": 2}.get(m["repeat"], 0)
            opts = True
        if opts:
            out.append(self.player_state_msg())

        kind = str(m.get("type") or "")
        if kind in ("PLAYER_INFO", "VIDEO_CHANGED"):
            song = _YTSong.from_payload(m.get("song"))
            if song is None:
                return out
            if self.song and self.song.video_id == song.video_id:
                if not self.announced:
                    self.song = song
                return out
            paused = bool((m.get("song") or {}).get("isPaused", False))
            playing = bool(m["isPlaying"]) if isinstance(m.get("isPlaying"), bool) else (not paused)
            if self.announced and self.running():
                out.append({"type": "paused"})
            self.song = song
            self.playing = playing
            self.stalled = False
            self.announced = False
            self.liked = False
            self.exact = False
            self.anchor_ms = (pos or 0.0) * 1000.0
            self.anchor_at = now_s
            self.last_report = now_s
            if not playing:
                self.announced = True
                out.extend(self.state_events(now_s))
        elif kind == "POSITION_CHANGED":
            if pos is None or self.song is None:
                return out
            self.last_report = now_s
            self._correct(pos, now_s)
            self.stalled = False
            if self.announced:
                out.append(self._position_msg(now_s))
            elif pos > 0.0:
                self.announced = True
                out.extend(self.state_events(now_s))
        elif kind == "PLAYER_STATE_CHANGED":
            playing = bool(m.get("isPlaying", False))
            est = self.position_ms(now_s)
            if pos is None:
                p = est
            else:
                ms = pos * 1000.0
                if self.precise or (pos - math.floor(pos)) > 0.001:
                    p = ms
                elif (ms - 50.0) <= est <= (ms + _JUMP_MS + 50.0):
                    p = est
                else:
                    p = ms + 500.0
            self.anchor_ms = p
            self.anchor_at = now_s
            self.playing = playing
            self.stalled = False
            self.last_report = now_s
            if self.announced:
                out.append(self._position_msg(now_s))
        return out

    def tick(self, now_s: float) -> list[dict[str, Any]]:
        if self.announced and self.running() and (now_s - self.last_report) >= _STALL_S:
            self.anchor_ms = self.position_ms(max(self.last_report, self.anchor_at))
            self.anchor_at = now_s
            self.stalled = True
            self.exact = False
            return [self._position_msg(now_s)]
        return []


def _pear_http_post(base: str, token: str, path: str, body: dict[str, Any]) -> bool:
    try:
        r = requests.post(
            f"http://{base}/api/v1/{path}",
            headers={"Authorization": f"Bearer {token}"},
            json=body,
            timeout=3.0,
        )
        return r.ok
    except Exception:
        return False


def _pear_auth_token(base: str) -> tuple[str, str]:
    try:
        r = requests.post(f"http://{base}/auth/{APP_NAME}", timeout=120.0)
        if r.status_code == 403:
            return "denied", ""
        if r.ok:
            tok = str(r.json().get("accessToken") or "")
            if tok:
                return "ok", tok
    except Exception:
        pass
    return "absent", ""


class PearDesktopSource:

    SOURCE_KEY = "ytmusic_pear"

    def __init__(
        self,
        on_event: Callable[[str, dict[str, Any]], None],
        on_status: Callable[[str, str, str, str], None],
        on_log: Callable[[str], None],
        is_enabled: Callable[[], bool],
        base: str = PEAR_BASE,
    ):
        self._on_event = on_event
        self._on_status = on_status
        self._on_log = on_log
        self._is_enabled = is_enabled
        self.base = base
        self._token = ""
        self._stop = False
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def send_command(self, cmd: dict[str, Any]) -> bool:
        if not self._token or self._loop is None:
            return False
        mapped = self._map_command(cmd)
        if mapped is None:
            return False
        path, body = mapped
        asyncio.run_coroutine_threadsafe(
            asyncio.to_thread(_pear_http_post, self.base, self._token, path, body),
            self._loop,
        )
        return True

    def _map_command(self, m: dict[str, Any]) -> Optional[tuple[str, dict[str, Any]]]:
        t = m.get("type")
        if t == "seek":
            return "seek-to", {"seconds": max(0.0, float(m.get("position_ms", 0)) / 1000.0)}
        if t == "volume":
            return "volume", {"volume": round(max(0.0, min(1.0, float(m.get("value", 1.0)))) * 100)}
        if t == "player":
            action = m.get("action")
            table = {
                "next": ("next", {}),
                "prev": ("previous", {}),
                "play": ("play", {}),
                "pause": ("pause", {}),
                "toggle": ("toggle-play", {}),
                "shuffle": ("shuffle", {}),
                "repeat": ("switch-repeat", {"iteration": 1}),
                "like": ("like", {}),
            }
            return table.get(str(action))
        return None

    async def run(self) -> None:
        self._loop = asyncio.get_running_loop()
        if not _WS_AVAILABLE:
            self._on_status(self.SOURCE_KEY, "off", "websockets not installed", "")
            return
        refused = False
        while not self._stop:
            if not self._is_enabled():
                refused = False
                self._token = ""
                self._on_status(self.SOURCE_KEY, "off", "Disabled", "")
                await asyncio.sleep(0.8)
                continue
            if refused:
                await asyncio.sleep(0.8)
                continue

            self._on_status(self.SOURCE_KEY, "searching", "Start Pear Desktop + API Server plugin", "")
            host, port_s = self.base.split(":")
            try:
                _, writer = await asyncio.wait_for(asyncio.open_connection(host, int(port_s)), timeout=1.5)
                writer.close()
                await writer.wait_closed()
            except Exception:
                self._on_status(self.SOURCE_KEY, "searching", "Start Pear Desktop + API Server plugin", "")
                await asyncio.sleep(4.0)
                continue

            self._on_status(self.SOURCE_KEY, "waiting", "Click Allow in Pear Desktop", "")
            state, token = await asyncio.to_thread(_pear_auth_token, self.base)
            if state == "denied":
                refused = True
                self._on_status(self.SOURCE_KEY, "denied", "Denied in Pear Desktop (toggle off/on to retry)", "")
                continue
            if state != "ok":
                self._on_status(self.SOURCE_KEY, "searching", "Pear Desktop API not ready", "")
                await asyncio.sleep(4.0)
                continue

            self._token = token
            try:
                async with websockets.connect(
                    f"ws://{self.base}/api/v1/ws?token={token}", open_timeout=5.0, ping_interval=15
                ) as ws:
                    self._on_status(self.SOURCE_KEY, "connected", "Connected to Pear Desktop", "")
                    self._on_log("YouTube Music (Pear Desktop) connected")
                    tr = YTMusicTranslator(time.monotonic())
                    while not self._stop and self._is_enabled():
                        try:
                            raw = await asyncio.wait_for(ws.recv(), timeout=0.5)
                            if isinstance(raw, str):
                                msg = json.loads(raw)
                                for ev in tr.on_message(msg, time.monotonic()):
                                    self._on_event(self.SOURCE_KEY, ev)
                        except asyncio.TimeoutError:
                            for ev in tr.tick(time.monotonic()):
                                self._on_event(self.SOURCE_KEY, ev)
            except Exception:
                pass
            finally:
                self._token = ""
                self._on_event(self.SOURCE_KEY, {"type": "disconnected"})
            await asyncio.sleep(3.0)

    def stop(self) -> None:
        self._stop = True


class YTMDState:

    def __init__(self, now_s: float = 0.0):
        self.t = YTMusicTranslator(now_s, precise=True)
        self._last_opts: Optional[dict[str, Any]] = None
        self._playing: Optional[bool] = None
        self._synced_at: Optional[float] = None
        self._raw_pos: float = float("nan")

    def on_state(self, s: dict[str, Any], now_s: float) -> list[dict[str, Any]]:
        p = s.get("player") or {}
        v = s.get("video") or {}
        out: list[dict[str, Any]] = []

        liked = v.get("likeStatus") == 2
        q = p.get("queue") or {}
        rep_map = {1: "ALL", 2: "ONE"}
        opts = {
            "volume": p.get("volume"),
            "muted": p.get("muted"),
            "shuffle": bool(q.get("shuffleEnabled", False)),
            "repeat": rep_map.get(q.get("repeatMode"), "NONE"),
        }
        if opts != self._last_opts or liked != self.t.liked:
            self.t.liked = liked
            out.extend(self.t.on_message(opts, now_s))
            self._last_opts = opts

        ad = bool(p.get("adPlaying", False))
        ts = p.get("trackState")
        if ad or ts == 0:
            playing: Optional[bool] = False
        elif ts == 1:
            playing = True
        else:
            playing = None

        vid = str(v.get("id") or "")
        title = str(v.get("title") or "")
        if vid and title:
            is_new = self.t.song is None or self.t.song.video_id != vid
            if is_new or not self.t.announced:
                thumbs = v.get("thumbnails") or []
                art = ""
                if isinstance(thumbs, list) and thumbs:
                    best = max(thumbs, key=lambda item: int(item.get("width", 0)) if isinstance(item, dict) else 0)
                    art = str(best.get("url") or "") if isinstance(best, dict) else ""
                out.extend(
                    self.t.on_message(
                        {
                            "type": "VIDEO_CHANGED",
                            "isPlaying": True,
                            "song": {
                                "videoId": vid,
                                "title": title,
                                "artist": v.get("author") or "",
                                "album": v.get("album") or "",
                                "imageSrc": art,
                                "songDuration": v.get("durationSeconds") or 0,
                            },
                        },
                        now_s,
                    )
                )
            if is_new:
                self._playing = None
                self._synced_at = None

        pos = float(p.get("videoProgress") or 0.0)
        old = (pos == self._raw_pos)
        self._raw_pos = pos

        if playing is None or self.t.song is None:
            return out

        if self._playing != playing:
            self._playing = playing
            self._synced_at = None
            out.extend(
                self.t.on_message(
                    {
                        "type": "PLAYER_STATE_CHANGED",
                        "isPlaying": playing,
                        "position": None if (ad or old) else pos,
                    },
                    now_s,
                )
            )

        if ad or old:
            return out

        if not self.t.announced and not playing and pos > 0.0:
            self.t.announced = True
            out.extend(self.t.state_events(now_s))

        off = abs(self.t.position_ms(now_s) - pos * 1000.0) > 150.0
        if off or (playing and (self._synced_at is None or (now_s - self._synced_at) >= 1.0)):
            self._synced_at = now_s
            out.extend(self.t.on_message({"type": "POSITION_CHANGED", "position": pos}, now_s))
        return out


def _ytmd_request_code(base: str) -> tuple[str, str]:
    try:
        r = requests.post(
            f"http://{base}/api/v1/auth/requestcode",
            json={"appId": "soryu", "appVersion": APP_VERSION, "appName": APP_NAME},
            timeout=5.0,
        )
        if r.status_code in (403, 429):
            return "locked", ""
        if r.ok:
            code = str(r.json().get("code") or "")
            if code:
                return "ok", code
    except Exception:
        pass
    return "absent", ""


def _ytmd_request_token(base: str, code: str) -> tuple[str, str]:
    try:
        r = requests.post(
            f"http://{base}/api/v1/auth/request",
            json={"appId": "soryu", "code": code},
            timeout=35.0,
        )
        if r.ok:
            tok = str(r.json().get("token") or "")
            if tok:
                return "ok", tok
        return "denied", ""
    except Exception:
        return "absent", ""


def _ytmd_command(base: str, token: str, body: dict[str, Any]) -> bool:
    try:
        r = requests.post(
            f"http://{base}/api/v1/command",
            headers={"Authorization": token},
            json=body,
            timeout=3.0,
        )
        return r.ok
    except Exception:
        return False


class YTMDSource:

    SOURCE_KEY = "ytmusic_ytmd"

    def __init__(
        self,
        on_event: Callable[[str, dict[str, Any]], None],
        on_status: Callable[[str, str, str, str], None],
        on_log: Callable[[str], None],
        is_enabled: Callable[[], bool],
        get_token: Callable[[], str],
        set_token: Callable[[str], None],
        base: str = YTMD_BASE,
    ):
        self._on_event = on_event
        self._on_status = on_status
        self._on_log = on_log
        self._is_enabled = is_enabled
        self._get_token = get_token
        self._set_token = set_token
        self.base = base
        self._stop = False
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._state = YTMDState()

    def send_command(self, m: dict[str, Any]) -> bool:
        token = self._get_token()
        if not token or self._loop is None:
            return False
        body: Optional[dict[str, Any]] = None
        t = m.get("type")
        if t == "seek":
            body = {"command": "seekTo", "data": max(0.0, float(m.get("position_ms", 0)) / 1000.0)}
        elif t == "volume":
            body = {"command": "setVolume", "data": round(max(0.0, min(1.0, float(m.get("value", 1.0)))) * 100)}
        elif t == "player":
            action = str(m.get("action") or "")
            mapping = {
                "next": {"command": "next"},
                "prev": {"command": "previous"},
                "play": {"command": "play"},
                "pause": {"command": "pause"},
                "toggle": {"command": "playPause"},
                "shuffle": {"command": "shuffle"},
                "like": {"command": "toggleLike"},
                "repeat": {"command": "repeatMode", "data": (self._state.t.repeat + 1) % 3},
            }
            body = mapping.get(action)
        if body is None:
            return False
        asyncio.run_coroutine_threadsafe(
            asyncio.to_thread(_ytmd_command, self.base, token, body),
            self._loop,
        )
        return True

    async def run(self) -> None:
        self._loop = asyncio.get_running_loop()
        if not _WS_AVAILABLE:
            self._on_status(self.SOURCE_KEY, "off", "websockets not installed", "")
            return
        refused = False
        while not self._stop:
            if not self._is_enabled():
                refused = False
                self._on_status(self.SOURCE_KEY, "off", "Disabled", "")
                await asyncio.sleep(0.8)
                continue
            if refused:
                await asyncio.sleep(0.8)
                continue

            self._on_status(self.SOURCE_KEY, "searching", "Enable Companion Server in ytmdesktop", "")
            host, port_s = self.base.split(":")
            try:
                _, writer = await asyncio.wait_for(asyncio.open_connection(host, int(port_s)), timeout=1.5)
                writer.close()
                await writer.wait_closed()
            except Exception:
                self._on_status(self.SOURCE_KEY, "searching", "Enable Companion Server in ytmdesktop", "")
                await asyncio.sleep(4.0)
                continue

            token = self._get_token().strip()
            if not token:
                st, code = await asyncio.to_thread(_ytmd_request_code, self.base)
                if st == "locked":
                    self._on_status(self.SOURCE_KEY, "locked", "Turn on Companion Authorization in ytmdesktop", "")
                    await asyncio.sleep(10.0)
                    continue
                if st != "ok":
                    self._on_status(self.SOURCE_KEY, "searching", "Companion server not ready", "")
                    await asyncio.sleep(5.0)
                    continue
                self._on_status(self.SOURCE_KEY, "waiting", f"Approve code {code} in ytmdesktop", code)
                tok_st, new_tok = await asyncio.to_thread(_ytmd_request_token, self.base, code)
                if tok_st == "denied":
                    refused = True
                    self._on_status(self.SOURCE_KEY, "denied", "Authorization declined", "")
                    continue
                if tok_st != "ok":
                    await asyncio.sleep(5.0)
                    continue
                self._set_token(new_tok)
                token = new_tok

            bad_token = False
            try:
                url = f"ws://{self.base}/socket.io/?EIO=4&transport=websocket"
                async with websockets.connect(url, open_timeout=5.0) as ws:
                    self._state = YTMDState(time.monotonic())
                    while not self._stop and self._is_enabled():
                        try:
                            raw = await asyncio.wait_for(ws.recv(), timeout=0.5)
                        except asyncio.TimeoutError:
                            for ev in self._state.t.tick(time.monotonic()):
                                self._on_event(self.SOURCE_KEY, ev)
                            continue
                        if not isinstance(raw, str):
                            continue
                        if raw == "2":
                            await ws.send("3")
                        elif raw.startswith("0"):
                            await ws.send(f'40{YTMD_NAMESPACE},{json.dumps({"token": token})}')
                        elif raw.startswith(f"40{YTMD_NAMESPACE}"):
                            self._on_status(self.SOURCE_KEY, "connected", "Connected to ytmdesktop", "")
                            self._on_log("YouTube Music (ytmdesktop) connected")
                            try:
                                r = await asyncio.to_thread(
                                    lambda: requests.get(
                                        f"http://{self.base}/api/v1/state",
                                        headers={"Authorization": token},
                                        timeout=3.0,
                                    )
                                )
                                if r.ok:
                                    for ev in self._state.on_state(r.json(), time.monotonic()):
                                        self._on_event(self.SOURCE_KEY, ev)
                            except Exception:
                                pass
                        elif raw.startswith(f"44{YTMD_NAMESPACE}"):
                            bad_token = True
                            break
                        elif raw.startswith(f"42{YTMD_NAMESPACE},"):
                            try:
                                arr = json.loads(raw[len(f"42{YTMD_NAMESPACE},"):])
                                if isinstance(arr, list) and len(arr) >= 2 and arr[0] == "state-update":
                                    for ev in self._state.on_state(arr[1], time.monotonic()):
                                        self._on_event(self.SOURCE_KEY, ev)
                            except Exception:
                                pass
            except Exception:
                pass
            finally:
                self._on_event(self.SOURCE_KEY, {"type": "disconnected"})

            if bad_token:
                self._set_token("")
                self._on_log("ytmdesktop token rejected — re-authorizing")
                await asyncio.sleep(1.0)
            else:
                await asyncio.sleep(3.0)

    def stop(self) -> None:
        self._stop = True

