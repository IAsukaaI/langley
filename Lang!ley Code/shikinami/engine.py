from __future__ import annotations

import asyncio
import copy
import ctypes
import hashlib
import json
import os
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Optional

from .art import VideoArtCache
from .classifier import (
    PLATFORM_GROUPS,
    classify_video_app_id,
    detect_video_from_window_titles,
    identify_browser_video_service,
)
from .models import VideoItem, VideoSnapshot, now_ms

_SMTC_AVAILABLE = False
if os.name == "nt":
    try:
        from winrt.windows.media.control import (
            GlobalSystemMediaTransportControlsSessionManager as SessionManager,
            GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlaybackStatus,
        )
        from winrt.windows.storage.streams import DataReader

        _SMTC_AVAILABLE = True
    except Exception:
        _SMTC_AVAILABLE = False


def _default_data_dir() -> Path:
    env_dir = os.environ.get("SHIKINAMI_DATA_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    appdata = os.environ.get("APPDATA", "").strip()
    if appdata:
        return Path(appdata) / "Lang!ley"
    return Path.home() / ".langley"


def _enum_visible_window_titles() -> list[str]:
    if os.name != "nt":
        return []
    titles: list[str] = []
    try:
        user32 = ctypes.windll.user32
        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def _cb(hwnd: int, _lparam: int) -> bool:
            try:
                if not user32.IsWindowVisible(hwnd):
                    return True
                length = user32.GetWindowTextLengthW(hwnd)
                if length <= 0 or length > 512:
                    return True
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                val = buf.value.strip()
                if val:
                    titles.append(val)
            except Exception:
                pass
            return True

        user32.EnumWindows(WNDENUMPROC(_cb), 0)
    except Exception:
        return []
    return titles


async def _read_thumbnail_bytes(thumb_ref: Any) -> Optional[bytes]:
    if thumb_ref is None or not _SMTC_AVAILABLE:
        return None
    try:
        stream = await thumb_ref.open_read_async()
        size = int(stream.size)
        if size <= 0 or size > 6 * 1024 * 1024:
            return None
        reader = DataReader(stream.get_input_stream_at(0))
        await reader.load_async(size)
        buf = bytearray(size)
        reader.read_bytes(buf)
        return bytes(buf)
    except Exception:
        return None


def _make_uid(service: str, title: str, creator: str) -> str:
    raw = f"{service.lower()}::{title.lower()}::{creator.lower()}"
    digest = hashlib.sha1(raw.encode("utf-8", errors="ignore")).hexdigest()[:16]
    return f"video:{digest}"


def _clean_display_title(raw_title: str, service: str) -> str:
    t = (raw_title or "").strip()
    for suf in (
        f" - {service}",
        f" | {service}",
        " - YouTube",
        " - Netflix",
        " - Twitch",
        " - Crunchyroll",
        " - Disney+",
        " - Prime Video",
    ):
        if t.lower().endswith(suf.lower()):
            t = t[: -len(suf)].strip()
            break
    return t or raw_title.strip()


def build_watching_payload(
    snap: VideoSnapshot,
    at_ms: Optional[int] = None,
    show_paused: bool = False,
) -> Optional[dict[str, Any]]:
    item = snap.item
    if item is None or not item.title or item.blacklisted:
        return None
    if not snap.rpc_enabled:
        return None
    if not snap.is_playing and not show_paused:
        return None

    ref_ms = now_ms() if at_ms is None else int(at_ms)
    service = item.service or "Video"
    details = item.title.strip()[:128]
    if len(details) < 2:
        details = details.ljust(2)

    if not snap.is_playing:
        state_str = "⏸ Paused"
    elif item.is_live:
        state_str = f"Live on {service}" if not item.creator else f"Live · {item.creator}"
    elif item.creator:
        state_str = f"by {item.creator}"
    else:
        state_str = f"Watching on {service}"
    state_str = state_str[:128]
    if len(state_str) < 2:
        state_str = state_str.ljust(2)

    large_img = item.art_url.strip() if item.art_url and item.art_url.startswith(("http://", "https://")) else "asukaa_logo"
    payload: dict[str, Any] = {
        "type": 3,  # Watching
        "name": f"{service} with Lang!ley"[:128],
        "status_display_type": 0,
        "details": details,
        "state": state_str,
        "assets": {
            "large_image": large_img,
            "large_text": f"{item.title} • {service}"[:128],
            "small_image": "asukaa_logo",
            "small_text": "Lang!ley by Asukaa (asukaa.de)",
        },
    }

    if snap.is_playing:
        dur_ms = snap.duration_ms or item.duration_ms
        if dur_ms > 0 and not item.is_live:
            pos_ms = snap.estimated_position_ms(ref_ms)
            start_ms = ref_ms - pos_ms
            payload["timestamps"] = {"start": start_ms, "end": start_ms + dur_ms}
        elif snap.started_ts > 0:
            payload["timestamps"] = {"start": int(snap.started_ts) * 1000}

    return payload


class ShikinamiConfig:
    def __init__(self, data_dir: Optional[Path] = None):
        self.data_dir = Path(data_dir) if data_dir is not None else _default_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.data_dir / "shikinami.json"
        self._lock = threading.RLock()
        self._data: dict[str, Any] = self._defaults()
        self._load()

    @staticmethod
    def _defaults() -> dict[str, Any]:
        return {
            "rpc_enabled": True,
            "show_paused_rpc": False,
            "platforms": {grp: True for grp, _lbl, _desc in PLATFORM_GROUPS},
            "blacklist": [],
        }

    def _load(self) -> None:
        if not self.path.is_file():
            return
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                self._data["rpc_enabled"] = bool(loaded.get("rpc_enabled", True))
                self._data["show_paused_rpc"] = bool(loaded.get("show_paused_rpc", False))
                plats = dict(self._data["platforms"])
                if isinstance(loaded.get("platforms"), dict):
                    for k in plats:
                        if k in loaded["platforms"]:
                            plats[k] = bool(loaded["platforms"][k])
                self._data["platforms"] = plats
                if isinstance(loaded.get("blacklist"), list):
                    self._data["blacklist"] = [str(x).strip() for x in loaded["blacklist"] if str(x).strip()]
        except Exception:
            pass

    def _save(self) -> None:
        try:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)
        except Exception:
            pass

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return copy.deepcopy(self._data.get(key, default))

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            self._data[key] = value
            self._save()

    def is_platform_enabled(self, group: str) -> bool:
        with self._lock:
            plats = self._data.get("platforms") or {}
            return bool(plats.get(group, True))

    def set_platform_enabled(self, group: str, enabled: bool) -> None:
        with self._lock:
            plats = dict(self._data.get("platforms") or {})
            plats[group] = bool(enabled)
            self._data["platforms"] = plats
            self._save()

    def is_blacklisted(self, title: str, creator: str = "") -> bool:
        hay = f"{title} {creator}".lower()
        with self._lock:
            terms = list(self._data.get("blacklist") or [])
        return any(t.lower() in hay for t in terms if t)


class ShikinamiEngine:

    def __init__(
        self,
        data_dir: Optional[Path] = None,
        *,
        on_send_activity: Optional[Callable[[Optional[dict[str, Any]]], None]] = None,
        on_state_changed: Optional[Callable[[VideoSnapshot], None]] = None,
        get_rpc_status: Optional[Callable[[], tuple[bool, str]]] = None,
        get_rpc_policy: Optional[Callable[[], dict[str, bool]]] = None,
    ):
        self.config = ShikinamiConfig(data_dir=data_dir)
        self.art = VideoArtCache(self.config.data_dir)
        self._on_send_activity = on_send_activity
        self._on_state_changed = on_state_changed
        self._get_rpc_status = get_rpc_status
        self._get_rpc_policy = get_rpc_policy

        self._lock = threading.RLock()
        self._snap = VideoSnapshot(rpc_enabled=bool(self.config.get("rpc_enabled", True)))
        self._history: deque[dict[str, Any]] = deque(maxlen=30)
        self._art_inflight: set[str] = set()
        self._confirmed_browser_service: dict[str, tuple[str, str]] = {}
        self._active_session: Any = None
        self._last_sig: Any = None
        self._last_emitted_sig: Any = None
        self._last_sent_sig: Any = None
        self._had_presence = False
        self._republish_requested = False

        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="shikinami-io")
        self._stop = threading.Event()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._bg_thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._bg_thread is not None and self._bg_thread.is_alive():
            return
        self._stop.clear()
        self._bg_thread = threading.Thread(target=self._run_async, name="shikinami-engine", daemon=True)
        self._bg_thread.start()

    def shutdown(self) -> None:
        self._stop.set()
        self._pool.shutdown(wait=False)

    def snapshot(self) -> VideoSnapshot:
        with self._lock:
            return copy.deepcopy(self._snap)

    def history(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._history)

    def clear_history(self) -> None:
        with self._lock:
            self._history.clear()

    def has_active_watching_candidate(self) -> bool:
        with self._lock:
            it = self._snap.item
            if it is None or not it.title or it.blacklisted or not self._snap.rpc_enabled:
                return False
            if not self.config.is_platform_enabled(it.platform_group):
                return False
            return bool(self._snap.is_playing or self.config.get("show_paused_rpc", False))

    def force_republish_presence(self) -> None:
        with self._lock:
            self._republish_requested = True

    def notify_rpc_settings_changed(self) -> None:
        self.force_republish_presence()

    def set_rpc_enabled(self, enabled: bool) -> None:
        flag = bool(enabled)
        self.config.set("rpc_enabled", flag)
        with self._lock:
            self._snap.rpc_enabled = flag
            self._republish_requested = True

    def set_platform_enabled(self, group: str, enabled: bool) -> None:
        self.config.set_platform_enabled(group, enabled)
        with self._lock:
            if self._snap.item and self._snap.item.platform_group == group and not enabled:
                self._snap.item = None
                self._snap.is_playing = False
                self._snap.position_ms = 0
                self._snap.duration_ms = 0
            self._republish_requested = True

    def add_blacklist(self, term: str) -> None:
        clean = (term or "").strip()
        if not clean:
            return
        terms = list(self.config.get("blacklist", []))
        if clean.lower() not in [t.lower() for t in terms]:
            terms.append(clean)
            self.config.set("blacklist", terms)
        with self._lock:
            if self._snap.item is not None:
                self._snap.item.blacklisted = self.config.is_blacklisted(
                    self._snap.item.title, self._snap.item.creator
                )
            self._republish_requested = True

    def remove_blacklist(self, term: str) -> None:
        terms = [t for t in self.config.get("blacklist", []) if t != term]
        self.config.set("blacklist", terms)
        with self._lock:
            if self._snap.item is not None:
                self._snap.item.blacklisted = self.config.is_blacklisted(
                    self._snap.item.title, self._snap.item.creator
                )
            self._republish_requested = True

    def _send_smtc_cmd(self, action: str) -> bool:
        if self._active_session is None or self._loop is None:
            return False
        asyncio.run_coroutine_threadsafe(self._exec_smtc_cmd(action), self._loop)
        return True

    async def _exec_smtc_cmd(self, action: str) -> None:
        session = self._active_session
        if session is None:
            return
        try:
            if action == "toggle":
                await session.try_toggle_play_pause_async()
            elif action == "next":
                await session.try_skip_next_async()
            elif action == "prev":
                await session.try_skip_previous_async()
        except Exception:
            pass

    def control_play_pause(self) -> bool:
        return self._send_smtc_cmd("toggle")

    def control_next(self) -> bool:
        return self._send_smtc_cmd("next")

    def control_prev(self) -> bool:
        return self._send_smtc_cmd("prev")

    def _schedule_art_lookup(self, uid: str, service: str, title: str, creator: str, video_url: str) -> None:
        with self._lock:
            if uid in self._art_inflight:
                return
            self._art_inflight.add(uid)

        def _worker() -> None:
            try:
                url = self.art.resolve_art_url(service, title, creator=creator, video_url=video_url)
                if url:
                    with self._lock:
                        if self._snap.item and self._snap.item.uid == uid and not self._snap.item.art_url:
                            self._snap.item.art_url = url
                            self._republish_requested = True
            finally:
                with self._lock:
                    self._art_inflight.discard(uid)

        self._pool.submit(_worker)

    def _record_history_locked(self, item: VideoItem) -> None:
        if self._history and self._history[0].get("uid") == item.uid:
            return
        self._history.appendleft({
            "uid": item.uid,
            "title": item.title,
            "creator": item.creator,
            "service": item.service,
            "ts": time.strftime("%H:%M"),
        })

    def _apply_video_state(
        self,
        item: Optional[VideoItem],
        is_playing: bool,
        pos_ms: int,
        dur_ms: int,
    ) -> None:
        t_now = now_ms()
        with self._lock:
            if item is None:
                self._snap.item = None
                self._snap.is_playing = False
                self._snap.position_ms = 0
                self._snap.position_at_ms = t_now
                self._snap.duration_ms = 0
                self._snap.started_ts = 0
            else:
                item.blacklisted = self.config.is_blacklisted(item.title, item.creator)
                prev_uid = self._snap.item.uid if self._snap.item else ""
                changed = prev_uid != item.uid
                if not changed and self._snap.item and self._snap.item.art_url and not item.art_url:
                    item.art_url = self._snap.item.art_url
                if not changed and self._snap.item and self._snap.item.thumb_bytes and not item.thumb_bytes:
                    item.thumb_bytes = self._snap.item.thumb_bytes
                self._snap.item = item
                self._snap.is_playing = bool(is_playing)
                self._snap.position_ms = max(0, int(pos_ms))
                self._snap.position_at_ms = t_now
                self._snap.duration_ms = max(0, int(dur_ms or item.duration_ms))
                if changed or not self._snap.started_ts:
                    self._snap.started_ts = int(time.time())
                if changed:
                    self._record_history_locked(item)
                    if not item.art_url:
                        self._schedule_art_lookup(
                            item.uid, item.service, item.title, item.creator, item.video_url
                        )

            if self._get_rpc_status is not None:
                try:
                    dc_ok, dc_user = self._get_rpc_status()
                    self._snap.discord_connected = bool(dc_ok)
                    self._snap.discord_user = str(dc_user or "")
                except Exception:
                    pass

            snap_copy = copy.deepcopy(self._snap)

        self._emit_state_if_changed(snap_copy)
        self._maybe_publish_rpc(snap_copy)

    def _emit_state_if_changed(self, snap: VideoSnapshot) -> None:
        if self._on_state_changed is None:
            return
        it = snap.item
        sig = (
            it.uid if it else "",
            it.title if it else "",
            it.creator if it else "",
            it.service if it else "",
            it.art_url if it else "",
            bool(it.blacklisted) if it else False,
            bool(snap.is_playing),
            int(snap.duration_ms),
            int(snap.estimated_position_ms() // 1000) if it else 0,
        )
        if sig == self._last_emitted_sig:
            return
        self._last_emitted_sig = sig
        try:
            self._on_state_changed(snap)
        except Exception:
            pass

    def _maybe_publish_rpc(self, snap: VideoSnapshot) -> None:
        if self._on_send_activity is None:
            return
        policy: dict[str, bool] = {}
        if self._get_rpc_policy is not None:
            try:
                policy = self._get_rpc_policy() or {}
            except Exception:
                policy = {}

        with self._lock:
            force = self._republish_requested
            self._republish_requested = False

        if not policy.get("rpc_active", True) or policy.get("in_game", False):
            self._last_sent_sig = None
            return
        if not policy.get("show_video_rpc", True):
            if self._had_presence or force:
                self._had_presence = False
                self._last_sent_sig = None
                try:
                    self._on_send_activity(None)
                except Exception:
                    pass
            return

        payload = build_watching_payload(
            snap,
            show_paused=bool(self.config.get("show_paused_rpc", False)),
        )
        if payload is None:
            if self._had_presence or force:
                self._had_presence = False
                self._last_sent_sig = None
                try:
                    self._on_send_activity(None)
                except Exception:
                    pass
            return

        sig = (
            payload.get("name"),
            payload.get("details"),
            payload.get("state"),
            (payload.get("assets") or {}).get("large_image"),
            bool(snap.is_playing),
        )
        if not force and sig == self._last_sent_sig:
            return
        self._last_sent_sig = sig
        self._had_presence = True
        try:
            self._on_send_activity(payload)
        except Exception:
            pass

    def _run_async(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._poll_loop())
        finally:
            try:
                loop.close()
            except Exception:
                pass
            self._loop = None

    async def _poll_loop(self) -> None:
        manager = None
        while not self._stop.is_set():
            try:
                win_titles = _enum_visible_window_titles()
                found_item: Optional[VideoItem] = None
                found_playing = False
                found_pos = 0
                found_dur = 0
                found_session: Any = None

                if _SMTC_AVAILABLE:
                    if manager is None:
                        try:
                            manager = await SessionManager.request_async()
                        except Exception:
                            manager = None
                    if manager is not None:
                        sessions = list(manager.get_sessions())
                        live_ids: set[str] = set()
                        candidates: list[tuple[int, int, Any, str, str, str, bool, str]] = []
                        for s in sessions:
                            aid = str(s.source_app_user_model_id or "")
                            aid_low = aid.lower()
                            live_ids.add(aid_low)
                            ok, kind, label, group = classify_video_app_id(aid)
                            if not ok:
                                continue
                            pb = s.get_playback_info()
                            is_playing = bool(pb and pb.playback_status == PlaybackStatus.PLAYING)
                            candidates.append((10 if is_playing else 1, 2 if kind == "video" else 0, s, kind, label, group, is_playing, aid_low))

                        for stale in list(self._confirmed_browser_service.keys()):
                            if stale not in live_ids:
                                self._confirmed_browser_service.pop(stale, None)

                        candidates.sort(key=lambda x: (x[0], x[1]), reverse=True)
                        for _ps, _db, cand_s, cand_kind, cand_label, cand_group, cand_playing, cand_aid in candidates:
                            props = await cand_s.try_get_media_properties_async()
                            r_title = str(props.title or "").strip() if props else ""
                            r_artist = str(props.artist or "").strip() if props else ""
                            r_album = str(props.album_title or "").strip() if props else ""
                            if not r_title:
                                continue
                            if cand_kind == "browser":
                                b_hint = cand_label.split("·", 1)[1].strip() if "·" in cand_label else ""
                                last_conf = self._confirmed_browser_service.get(cand_aid, ("", ""))
                                svc, grp = identify_browser_video_service(
                                    b_hint,
                                    r_title,
                                    r_artist,
                                    r_album,
                                    window_titles=win_titles,
                                    last_confirmed=last_conf,
                                )
                                if not svc:
                                    self._confirmed_browser_service.pop(cand_aid, None)
                                    continue
                                self._confirmed_browser_service[cand_aid] = (svc, grp)
                                src_label = f"Browser · {svc}"
                            else:
                                svc = cand_label
                                grp = cand_group
                                src_label = cand_label

                            if not self.config.is_platform_enabled(grp):
                                continue

                            tl = cand_s.get_timeline_properties()
                            pos_ms = 0
                            dur_ms = 0
                            if tl is not None:
                                try:
                                    pos_ms = max(0, int(tl.position.total_seconds() * 1000))
                                    dur_ms = max(0, int(tl.end_time.total_seconds() * 1000))
                                    last_upd = tl.last_updated_time
                                    if cand_playing and last_upd is not None:
                                        delta_s = time.time() - last_upd.timestamp()
                                        if 0.0 < delta_s < 600.0:
                                            pos_ms += int(delta_s * 1000)
                                    if dur_ms > 0:
                                        pos_ms = min(pos_ms, dur_ms)
                                except Exception:
                                    pass

                            disp_title = _clean_display_title(r_title, svc)
                            uid = _make_uid(svc, disp_title, r_artist)
                            sig = f"{uid}|{src_label}|{dur_ms}"
                            thumb_bytes = None
                            if sig != self._last_sig:
                                self._last_sig = sig
                                thumb_bytes = await _read_thumbnail_bytes(props.thumbnail if props else None)
                            found_item = VideoItem(
                                uid=uid,
                                title=disp_title,
                                creator=r_artist,
                                service=svc,
                                platform_group=grp,
                                source_label=src_label,
                                thumb_bytes=thumb_bytes,
                                duration_ms=dur_ms,
                                is_live=(svc in ("Twitch", "Kick") and dur_ms == 0),
                            )
                            found_playing = cand_playing
                            found_pos = pos_ms
                            found_dur = dur_ms
                            found_session = cand_s
                            break

                if found_item is None:
                    win_match = detect_video_from_window_titles(win_titles)
                    if win_match is not None:
                        w_title, w_creator, w_svc, w_grp = win_match
                        if self.config.is_platform_enabled(w_grp):
                            uid = _make_uid(w_svc, w_title, w_creator)
                            found_item = VideoItem(
                                uid=uid,
                                title=w_title,
                                creator=w_creator,
                                service=w_svc,
                                platform_group=w_grp,
                                source_label=w_svc,
                                is_live=(w_svc in ("Twitch", "Kick")),
                            )
                            found_playing = True
                            found_pos = 0
                            found_dur = 0
                            found_session = None

                self._active_session = found_session
                if found_item is None:
                    self._last_sig = None
                self._apply_video_state(found_item, found_playing, found_pos, found_dur)
            except Exception:
                pass

            await asyncio.sleep(1.0)

