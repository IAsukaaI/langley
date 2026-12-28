from __future__ import annotations

import asyncio
import copy
import threading
import time
import webbrowser
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any, Callable, Optional

from shikinami.classifier import is_youtube_music_video
from . import DISCORD_APP_ID
from .art import ArtCache, is_spotify_art_url, is_youtube_art_url
from .config import ConfigStore, DEFAULT_INSTRUMENTAL
from .database import HistoryStore
from .discord_rpc import DiscordIPCClient
from .lyrics import (
    fetch_lrclib_best,
    google_translate_line,
    has_non_latin,
    lrclib_search,
    parse_lrc,
    romanise_offline,
)
from .models import (
    LyricLine,
    Lyrics,
    PlaybackSnapshot,
    PlayerControls,
    SourceStatus,
    Track,
    now_ms,
)
from .planner import PresenceController, PresenceSettings, infer_track_url
from .sources.smtc_source import WindowsSMTCSource
from .sources.browser_url import extract_metadata_from_url
from .sources.ws_bridge import LocalBridgeServer
from .sources.ytmusic_source import PearDesktopSource, YTMDSource

SOURCE_PRIORITY: dict[str, int] = {
    "spotify_bridge": 40,
    "browser_ext": 35,
    "ytmusic_ytmd": 30,
    "ytmusic_pear": 30,
    "smtc": 10,
}

HISTORY_COMMIT_MS = 20_000


class SoryuEngine:

    def __init__(
        self,
        config: Optional[ConfigStore] = None,
        *,
        start_network: bool = True,
        external_rpc: bool = False,
        on_send_activity: Optional[Callable[[Optional[dict[str, Any]]], None]] = None,
        on_state_changed: Optional[Callable[[PlaybackSnapshot], None]] = None,
        get_rpc_status: Optional[Callable[[], tuple[bool, str]]] = None,
        get_rpc_policy: Optional[Callable[[], dict[str, bool]]] = None,
        on_reconnect_rpc: Optional[Callable[[], None]] = None,
    ):
        self.config = config or ConfigStore()
        self._external_rpc = bool(external_rpc)
        self._on_send_activity = on_send_activity
        self._on_state_changed = on_state_changed
        self._get_rpc_status = get_rpc_status
        self._get_rpc_policy = get_rpc_policy
        self._on_reconnect_rpc = on_reconnect_rpc
        self._republish_requested = False
        self._was_in_game = False
        self._last_emitted_sig: Any = None
        self.db = HistoryStore(self.config.data_dir)
        self.db.enabled = bool(self.config.get("save_history", True))
        if not self.config.get("_migrated_lyrics_cache_v2", False):
            try:
                self.db.clear_cached_lyrics()
            except Exception:
                pass
            self.config.set("_migrated_lyrics_cache_v2", True)
        self.art = ArtCache(self.config.data_dir)

        self._lock = threading.RLock()
        self._snap = PlaybackSnapshot(
            rpc_enabled=bool(self.config.get("rpc_enabled", True)),
            sources={
                "smtc": SourceStatus("smtc", "Browser & Windows Media (SMTC)"),
                "browser_ext": SourceStatus("browser_ext", "Browser Companion Extension"),
                "ytmusic_pear": SourceStatus("ytmusic_pear", "YouTube Music · Pear Desktop"),
                "ytmusic_ytmd": SourceStatus("ytmusic_ytmd", "YouTube Music · ytmdesktop"),
                "spotify_bridge": SourceStatus("spotify_bridge", "Spotify Desktop Bridge"),
            },
        )
        self._source_tracks: dict[str, Track] = {}
        self._source_pos: dict[str, tuple[int, int, int, bool]] = {}  # pos_ms, at_ms, dur_ms, is_playing
        self._source_controls: dict[str, PlayerControls] = {}
        self._source_lyrics: dict[str, Lyrics] = {}

        self._logs: deque[str] = deque(maxlen=300)
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="soryu-io")
        self._lrclib_inflight: set[str] = set()
        self._art_inflight: set[str] = set()
        self._sublines_cache: dict[tuple[str, str], dict[str, tuple[str, str]]] = {}

        self._play_uri = ""
        self._play_accum_ms = 0
        self._play_last_tick_ms = 0
        self._play_committed_id = 0

        self._presence = PresenceController(enabled=self._snap.rpc_enabled, now_s=time.monotonic())
        self._discord = DiscordIPCClient(
            on_status=self._on_discord_status,
            on_log=self.log,
        )

        ws_port = int(self.config.get("ws_port", 8765) or 8765)
        self._ws_bridge = LocalBridgeServer(
            port=ws_port,
            on_event=self._on_source_event,
            on_status=self._on_source_status_3,
            on_log=self.log,
            is_enabled=lambda k: bool(
                self.config.get(
                    "source_browser_ws_enabled" if k == "browser_ext" else "source_spotify_ws_enabled",
                    True,
                )
            ),
        )
        self._pear = PearDesktopSource(
            on_event=self._on_source_event,
            on_status=self._on_source_status_4,
            on_log=self.log,
            is_enabled=lambda: bool(self.config.get("source_ytmusic_pear_enabled", True)),
        )
        self._ytmd = YTMDSource(
            on_event=self._on_source_event,
            on_status=self._on_source_status_4,
            on_log=self.log,
            is_enabled=lambda: bool(self.config.get("source_ytmusic_ytmd_enabled", True)),
            get_token=lambda: str(self.config.get("ytmd_token", "") or ""),
            set_token=lambda tok: self.config.set("ytmd_token", tok),
        )
        self._smtc = WindowsSMTCSource(
            on_event=self._on_source_event,
            on_status=self._on_source_status_3,
            on_log=self.log,
            is_enabled=lambda: bool(self.config.get("source_smtc_enabled", True)),
            allow_all_media=lambda: bool(self.config.get("smtc_allow_all_media", False)),
        )

        self._stop = threading.Event()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._bg_thread: Optional[threading.Thread] = None

        if start_network:
            self.start()

    def start(self) -> None:
        if self._bg_thread is not None and self._bg_thread.is_alive():
            return
        self._stop.clear()
        self.log("Starting Sor!yu engine...")
        if not self._external_rpc:
            self._discord.start(DISCORD_APP_ID)
        self._bg_thread = threading.Thread(target=self._run_async_loop, name="soryu-engine", daemon=True)
        self._bg_thread.start()

    def shutdown(self) -> None:
        self._stop.set()
        self._pear.stop()
        self._ytmd.stop()
        self._smtc.stop()
        if not self._external_rpc:
            try:
                self._discord.send_activity(None)
                time.sleep(0.08)
            except Exception:
                pass
            self._discord.stop()
        if self._loop is not None and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(self._ws_bridge.stop(), self._loop)
        self._pool.shutdown(wait=False)
        self.db.close()

    def log(self, message: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        with self._lock:
            self._logs.append(f"[{ts}] {message}")

    def logs(self) -> list[str]:
        with self._lock:
            return list(self._logs)

    def snapshot(self) -> PlaybackSnapshot:
        with self._lock:
            return copy.deepcopy(self._snap)

    def detected_smtc_apps(self) -> list[str]:
        return self._smtc.detected_apps

    def _on_discord_status(self, connected: bool, user: str, error: str) -> None:
        with self._lock:
            self._snap.discord_connected = connected
            self._snap.discord_user = user
            if error or connected:
                self._snap.discord_error = "" if connected else error

    def _on_source_status_3(self, key: str, status: str, detail: str) -> None:
        self._on_source_status_4(key, status, detail, "")

    def _on_source_status_4(self, key: str, status: str, detail: str, code: str) -> None:
        with self._lock:
            st = self._snap.sources.get(key)
            if st is None:
                st = SourceStatus(key=key, name=key)
                self._snap.sources[key] = st
            st.status = status
            st.detail = detail
            st.auth_code = code

    def _pick_active_source(self, trigger_source: str, became_playing: bool) -> str:
        cur = self._snap.active_source
        if trigger_source not in self._source_tracks:
            playing = [
                k for k, pos in self._source_pos.items() if k in self._source_tracks and pos[3]
            ]
            if playing:
                playing.sort(key=lambda k: SOURCE_PRIORITY.get(k, 0), reverse=True)
                return playing[0]
            avail = list(self._source_tracks.keys())
            if avail:
                avail.sort(key=lambda k: SOURCE_PRIORITY.get(k, 0), reverse=True)
                return avail[0]
            return ""

        if not cur or cur not in self._source_tracks:
            return trigger_source
        if cur == trigger_source:
            cur_playing = self._source_pos.get(cur, (0, 0, 0, False))[3]
            if not cur_playing:
                others = [
                    k for k, pos in self._source_pos.items()
                    if k != cur and k in self._source_tracks and pos[3]
                ]
                if others:
                    others.sort(key=lambda k: SOURCE_PRIORITY.get(k, 0), reverse=True)
                    return others[0]
            return cur

        cur_playing = self._source_pos.get(cur, (0, 0, 0, False))[3]
        trig_playing = self._source_pos.get(trigger_source, (0, 0, 0, False))[3]
        cur_prio = SOURCE_PRIORITY.get(cur, 0)
        trig_prio = SOURCE_PRIORITY.get(trigger_source, 0)

        if trig_playing and trig_prio > cur_prio:
            return trigger_source
        if cur_playing and cur_prio > trig_prio:
            return cur
        if became_playing or (trig_playing and not cur_playing):
            return trigger_source
        return cur

    def _apply_active_source_locked(self, source_key: str) -> None:
        self._snap.active_source = source_key
        if not source_key or source_key not in self._source_tracks:
            self._snap.track = None
            self._snap.lyrics = Lyrics()
            self._snap.is_playing = False
            self._snap.position_ms = 0
            self._snap.duration_ms = 0
            self._snap.active_source_label = ""
            return

        track = self._source_tracks[source_key]
        track.blacklisted = self.config.is_blacklisted(track.artist, track.title)
        prev_uri = self._snap.track.uri if self._snap.track else ""
        track_changed = prev_uri != track.uri

        self._snap.track = track
        self._snap.active_source_label = track.source_label or source_key
        pos_ms, at_ms, dur_ms, is_playing = self._source_pos.get(source_key, (0, now_ms(), track.duration_ms, False))
        self._snap.position_ms = pos_ms
        self._snap.position_at_ms = at_ms
        self._snap.duration_ms = dur_ms or track.duration_ms
        self._snap.is_playing = is_playing
        self._snap.controls = self._source_controls.get(source_key, PlayerControls())

        if track_changed and self._snap.sleep_after_track and prev_uri:
            self._snap.sleep_after_track = False
            self.log("Sleep timer: track finished — pausing playback")
            self.send_command({"type": "player", "action": "pause"})

        if track_changed:
            if track.album_art_bytes:
                self.art.save_local_cover(track.uri, track.album_art_bytes)
            cached_art, cached_url = self.art.get_cached_art_and_url(
                track.artist,
                track.title,
                album=track.album,
                uri=track.uri,
                source_label=track.source_label,
            )
            if cached_art and (
                not track.album_art
                or (is_spotify_art_url(cached_art) and not is_spotify_art_url(track.album_art))
            ):
                track.album_art = cached_art
            if cached_url and not track.track_url:
                track.track_url = cached_url
            self._reset_play_counter_locked(track.uri)
            self._load_lyrics_for_track_locked(track, source_key)
            if track.title and (
                track.page_url
                or track.track_url
                or not is_spotify_art_url(track.album_art)
            ):
                if not (is_spotify_art_url(track.album_art) and "open.spotify.com/track/" in (track.track_url or "")):
                    self._schedule_art_lookup(
                        track.uri,
                        track.artist,
                        track.title,
                        album=track.album,
                        track_url=track.track_url,
                        page_url=track.page_url,
                        source_label=track.source_label,
                        raw_title=track.raw_title,
                        raw_artist=track.raw_artist,
                        existing_art=track.album_art,
                        album_art_bytes=track.album_art_bytes,
                    )

    def current_track_url(self) -> str:
        with self._lock:
            tr = self._snap.track
            if tr is None or not tr.title:
                return ""
            return (
                infer_track_url(
                    tr.uri,
                    tr.track_url,
                    artist=tr.artist,
                    title=tr.title,
                    source_label=tr.source_label,
                )
                or ""
            )

    def open_current_track(self) -> str:
        url = self.current_track_url()
        if url:
            try:
                webbrowser.open(url)
            except Exception:
                return ""
        return url

    def _reset_play_counter_locked(self, uri: str) -> None:
        self._play_uri = uri
        self._play_accum_ms = 0
        self._play_last_tick_ms = now_ms()
        self._play_committed_id = 0
        self.db.clear_current()

    def _load_lyrics_for_track_locked(self, track: Track, source_key: str) -> None:
        pinned = self.db.get_pinned_lyrics(track.uri)
        if pinned:
            self._snap.lyrics = pinned
            return
        cached = self.db.get_cached_lyrics(track.uri)
        if cached:
            self._snap.lyrics = cached
            return
        src_lyr = self._source_lyrics.get(source_key)
        if src_lyr and not src_lyr.is_none:
            self._snap.lyrics = src_lyr
            self.db.cache_lyrics(track.uri, src_lyr)
            return
        self._snap.lyrics = Lyrics()
        if bool(self.config.get("lrclib_fallback", True)):
            self._schedule_lrclib(
                track.uri,
                track.artist,
                track.title,
                track.duration_ms,
                album=track.album,
                raw_title=track.raw_title,
                raw_artist=track.raw_artist,
                source_label=track.source_label,
                track_url=track.track_url,
            )

    def _schedule_lrclib(
        self,
        uri: str,
        artist: str,
        title: str,
        duration_ms: int,
        *,
        album: str = "",
        raw_title: str = "",
        raw_artist: str = "",
        source_label: str = "",
        track_url: str = "",
    ) -> None:
        if not uri or not title:
            return
        with self._lock:
            if uri in self._lrclib_inflight:
                return
            self._lrclib_inflight.add(uri)

        def _worker() -> None:
            try:
                lyr = fetch_lrclib_best(
                    artist,
                    title,
                    duration_ms,
                    album=album,
                    raw_title=raw_title,
                    raw_artist=raw_artist,
                    source_label=source_label,
                    uri=uri,
                    track_url=track_url,
                )
                if lyr is not None:
                    self.db.cache_lyrics(uri, lyr)
                    with self._lock:
                        if self._snap.track and self._snap.track.uri == uri:
                            if not self.db.get_pinned_lyrics(uri) and self._snap.lyrics.is_none:
                                self._snap.lyrics = lyr
                    self.log(f"Lyrics loaded ({lyr.mode}, {lyr.line_count} lines) · {title}")
                else:
                    self.log(f"No LRCLIB match · {artist} — {title}")
            except Exception as exc:
                self.log(f"LRCLIB lookup failed: {exc}")
            finally:
                with self._lock:
                    self._lrclib_inflight.discard(uri)

        self._pool.submit(_worker)

    def _schedule_art_lookup(
        self,
        uri: str,
        artist: str,
        title: str,
        *,
        album: str = "",
        track_url: str = "",
        page_url: str = "",
        source_label: str = "",
        raw_title: str = "",
        raw_artist: str = "",
        existing_art: str = "",
        album_art_bytes: Optional[bytes] = None,
    ) -> None:
        with self._lock:
            if uri in self._art_inflight:
                return
            self._art_inflight.add(uri)

        def _worker() -> None:
            try:
                url_hint = track_url or page_url
                if url_hint:
                    meta = extract_metadata_from_url(
                        url_hint,
                        hint_title=title,
                        hint_artist=artist,
                        hint_album=album,
                        hint_source_label=source_label,
                    )
                    if meta and (meta.get("album_art") or meta.get("track_url")):
                        m_art = str(meta.get("album_art") or "").strip()
                        m_url = str(meta.get("track_url") or "").strip()
                        m_title = str(meta.get("title") or "").strip()
                        m_artist = str(meta.get("artist") or "").strip()
                        m_album = str(meta.get("album") or "").strip()
                        m_dur = int(meta.get("duration_ms") or 0)
                        is_auth = bool(meta.get("authoritative", False))
                        need_lyrics_retry = False
                        new_lyr_title = title
                        new_lyr_artist = artist
                        new_lyr_album = album
                        new_lyr_dur = 0

                        with self._lock:
                            snap_tr = self._snap.track
                            changed = False
                            if snap_tr and snap_tr.uri == uri:
                                if m_art and m_art != snap_tr.album_art:
                                    snap_tr.album_art = m_art
                                    changed = True
                                if m_url and m_url != snap_tr.track_url:
                                    snap_tr.track_url = m_url
                                    changed = True
                                if is_auth:
                                    if m_title and m_title != snap_tr.title:
                                        snap_tr.title = m_title
                                        new_lyr_title = m_title
                                        changed = True
                                        need_lyrics_retry = True
                                    if m_artist and m_artist != snap_tr.artist:
                                        snap_tr.artist = m_artist
                                        new_lyr_artist = m_artist
                                        changed = True
                                        need_lyrics_retry = True
                                    if m_album and not snap_tr.album:
                                        snap_tr.album = m_album
                                        new_lyr_album = m_album
                                    if m_dur > 0 and snap_tr.duration_ms <= 0:
                                        snap_tr.duration_ms = m_dur
                                        new_lyr_dur = m_dur
                                        if self._snap.duration_ms <= 0:
                                            self._snap.duration_ms = m_dur
                            if changed:
                                self._republish_requested = True
                            for tr in self._source_tracks.values():
                                if tr.uri == uri:
                                    if m_art:
                                        tr.album_art = m_art
                                    if m_url:
                                        tr.track_url = m_url
                                    if is_auth:
                                        if m_title:
                                            tr.title = m_title
                                        if m_artist:
                                            tr.artist = m_artist
                                        if m_album and not tr.album:
                                            tr.album = m_album
                                        if m_dur > 0 and tr.duration_ms <= 0:
                                            tr.duration_ms = m_dur
                            should_refetch_lyr = (
                                need_lyrics_retry
                                and bool(self.config.get("lrclib_fallback", True))
                                and snap_tr is not None
                                and snap_tr.uri == uri
                                and self._snap.lyrics.is_none
                            )

                        if m_art:
                            from .art import _meta_cache_key
                            ck = _meta_cache_key(
                                new_lyr_artist or artist,
                                new_lyr_title or title,
                                album=new_lyr_album or album,
                                uri=uri,
                                source_label=source_label,
                            )
                            self.art._store_resolved(ck, m_art, m_url)
                        if should_refetch_lyr:
                            self._schedule_lrclib(
                                uri,
                                new_lyr_artist,
                                new_lyr_title,
                                new_lyr_dur,
                                album=new_lyr_album,
                                raw_title=raw_title,
                                raw_artist=raw_artist,
                                source_label=source_label,
                                track_url=m_url,
                            )
                        if m_art and m_url:
                            return

                art_url, resolved_track_url = self.art.resolve_public_art_and_url(
                    artist,
                    title,
                    album=album,
                    uri=uri,
                    track_url=track_url,
                    source_label=source_label,
                    raw_title=raw_title,
                    raw_artist=raw_artist,
                    existing_art=existing_art,
                    album_art_bytes=album_art_bytes,
                )
                if art_url or resolved_track_url:
                    is_sp = is_spotify_art_url(art_url) if art_url else False
                    src_low = f"{uri} {source_label}".lower()

                    def _should_upgrade_art(cur: str) -> bool:
                        if not art_url:
                            return False
                        if not cur:
                            return True
                        if is_sp and cur != art_url:
                            return True
                        if is_youtube_art_url(cur) and not is_youtube_art_url(art_url) and cur != art_url:
                            return True
                        return False

                    def _should_upgrade_url(cur: str) -> bool:
                        if not resolved_track_url or cur == resolved_track_url:
                            return False
                        if not cur:
                            return True
                        if "spotify" in src_low and "open.spotify.com/track/" in resolved_track_url and "open.spotify.com/track/" not in cur:
                            return True
                        if ("youtube music" in src_low or "ytmusic" in src_low) and "music.youtube.com/watch?v=" in resolved_track_url and "music.youtube.com/watch?v=" not in cur:
                            return True
                        return False

                    with self._lock:
                        snap_tr = self._snap.track
                        changed = False
                        if snap_tr and snap_tr.uri == uri:
                            if _should_upgrade_art(snap_tr.album_art):
                                snap_tr.album_art = art_url
                                changed = True
                            if _should_upgrade_url(snap_tr.track_url):
                                snap_tr.track_url = resolved_track_url
                                changed = True
                        if changed:
                            self._republish_requested = True
                        for tr in self._source_tracks.values():
                            if tr.uri == uri:
                                if _should_upgrade_art(tr.album_art):
                                    tr.album_art = art_url
                                if _should_upgrade_url(tr.track_url):
                                    tr.track_url = resolved_track_url
            finally:
                with self._lock:
                    self._art_inflight.discard(uri)

        self._pool.submit(_worker)

    def _on_source_event(self, source_key: str, msg: dict[str, Any]) -> None:
        kind = str(msg.get("type") or "")
        t_now = now_ms()
        with self._lock:
            if kind == "disconnected":
                self._source_tracks.pop(source_key, None)
                self._source_pos.pop(source_key, None)
                self._source_controls.pop(source_key, None)
                self._source_lyrics.pop(source_key, None)
                if self._snap.active_source == source_key:
                    nxt = self._pick_active_source(source_key, False)
                    self._apply_active_source_locked(nxt)
                return

            if kind == "track_change":
                uri = str(msg.get("track_uri") or "").strip()
                title = str(msg.get("title") or "").strip()
                if not title:
                    return
                if not uri:
                    uri = f"{source_key}:{title.lower()}"
                default_labels = {
                    "spotify_bridge": "Spotify Desktop",
                    "browser_ext": "Browser Extension",
                    "ytmusic_pear": "YouTube Music · Pear",
                    "ytmusic_ytmd": "YouTube Music · ytmd",
                    "smtc": "Windows Media",
                }
                src_label = str(msg.get("source_label") or default_labels.get(source_key, source_key))
                raw_t = str(msg.get("raw_title") or title).strip()
                raw_a = str(msg.get("raw_artist") or msg.get("artist") or "").strip()
                alb = str(msg.get("album") or "").strip()
                if src_label.strip().lower() == "browser · youtube" and not is_youtube_music_video(raw_t, raw_a, alb):
                    self._source_tracks.pop(source_key, None)
                    self._source_pos.pop(source_key, None)
                    self._source_controls.pop(source_key, None)
                    self._source_lyrics.pop(source_key, None)
                    if self._snap.active_source == source_key:
                        nxt = self._pick_active_source(source_key, False)
                        self._apply_active_source_locked(nxt)
                    return
                prev_tr = self._source_tracks.get(source_key)
                in_art = str(msg.get("album_art") or "").strip()
                in_bytes = msg.get("album_art_bytes")
                in_url = str(msg.get("track_url") or "").strip()
                in_page_url = str(msg.get("page_url") or "").strip()
                newly_got_bytes = False
                if prev_tr is not None and prev_tr.uri == uri:
                    if not in_art or (is_spotify_art_url(prev_tr.album_art) and not is_spotify_art_url(in_art)):
                        in_art = prev_tr.album_art
                    if not in_url:
                        in_url = prev_tr.track_url
                    if not in_page_url:
                        in_page_url = prev_tr.page_url
                    if in_bytes is None and prev_tr.album_art_bytes is not None:
                        in_bytes = prev_tr.album_art_bytes
                    elif in_bytes is not None and prev_tr.album_art_bytes is None:
                        newly_got_bytes = True
                tr = Track(
                    uri=uri,
                    title=title,
                    artist=str(msg.get("artist") or "").strip(),
                    album=alb,
                    album_art=in_art,
                    album_art_bytes=in_bytes,
                    track_url=in_url,
                    page_url=in_page_url,
                    duration_ms=int(msg.get("duration_ms") or 0),
                    source_kind=str(msg.get("source_kind") or source_key),
                    source_label=src_label,
                    raw_title=raw_t,
                    raw_artist=raw_a,
                )
                if prev_tr and prev_tr.uri != uri:
                    self._source_lyrics.pop(source_key, None)
                self._source_tracks[source_key] = tr
                old_pos = self._source_pos.get(source_key)
                if old_pos is None or (prev_tr and prev_tr.uri != uri):
                    self._source_pos[source_key] = (0, t_now, tr.duration_ms, bool(msg.get("is_playing", True)))
                active = self._pick_active_source(source_key, became_playing=False)
                self._apply_active_source_locked(active)
                if newly_got_bytes and tr.album_art_bytes:
                    self.art.save_local_cover(tr.uri, tr.album_art_bytes)
                    if tr.title and (not is_spotify_art_url(tr.album_art) or not tr.track_url):
                        self._schedule_art_lookup(
                            tr.uri,
                            tr.artist,
                            tr.title,
                            album=tr.album,
                            track_url=tr.track_url,
                            page_url=tr.page_url,
                            source_label=tr.source_label,
                            raw_title=tr.raw_title,
                            raw_artist=tr.raw_artist,
                            existing_art=tr.album_art,
                            album_art_bytes=tr.album_art_bytes,
                        )
                return

            if kind == "position":
                pos_ms = max(0, int(msg.get("position_ms") or 0))
                dur_ms = max(0, int(msg.get("duration_ms") or 0))
                is_playing = bool(msg.get("is_playing", True))
                was_playing = self._source_pos.get(source_key, (0, 0, 0, False))[3]
                if dur_ms == 0 and source_key in self._source_tracks:
                    dur_ms = self._source_tracks[source_key].duration_ms
                self._source_pos[source_key] = (pos_ms, t_now, dur_ms, is_playing)
                became_playing = is_playing and not was_playing
                active = self._pick_active_source(source_key, became_playing=became_playing)
                self._apply_active_source_locked(active)
                return

            if kind == "paused":
                cur_pos, _, dur_ms, _ = self._source_pos.get(source_key, (0, t_now, 0, False))
                self._source_pos[source_key] = (cur_pos, t_now, dur_ms, False)
                active = self._pick_active_source(source_key, became_playing=False)
                self._apply_active_source_locked(active)
                return

            if kind == "player_state":
                self._source_controls[source_key] = PlayerControls(
                    volume=float(msg.get("volume", 1.0)),
                    shuffle=bool(msg.get("shuffle", False)),
                    repeat=int(msg.get("repeat", 0)),
                    liked=bool(msg.get("liked", False)),
                    can_seek=True,
                    can_volume=source_key != "smtc",
                )
                if self._snap.active_source == source_key:
                    self._snap.controls = self._source_controls[source_key]
                return

            if kind == "lyrics":
                uri = str(msg.get("track_uri") or "")
                mode = str(msg.get("mode") or "none")
                synced_raw = msg.get("synced") or []
                plain_raw = msg.get("plain") or []
                synced = [
                    LyricLine(
                        start_ms=int(item.get("startMs", item.get("start_ms", 0))),
                        words=str(item.get("words", "")),
                    )
                    for item in synced_raw
                    if isinstance(item, dict)
                ]
                plain = [str(x) for x in plain_raw if isinstance(x, str)]
                lyr = Lyrics(mode=mode, synced=synced, plain=plain, source=str(msg.get("source") or "Bridge"))
                if not lyr.is_none:
                    self._source_lyrics[source_key] = lyr
                    if uri:
                        self.db.cache_lyrics(uri, lyr)
                    if self._snap.active_source == source_key and self._snap.track and self._snap.track.uri == uri:
                        if not self.db.get_pinned_lyrics(uri):
                            self._snap.lyrics = lyr
                elif bool(self.config.get("lrclib_fallback", True)):
                    tr = self._source_tracks.get(source_key)
                    if tr and tr.uri == uri and not self.db.get_effective_lyrics(uri):
                        self._schedule_lrclib(
                            tr.uri,
                            tr.artist,
                            tr.title,
                            tr.duration_ms,
                            raw_title=tr.raw_title,
                            raw_artist=tr.raw_artist,
                            source_label=tr.source_label,
                            track_url=tr.track_url,
                        )

    def send_command(self, cmd: dict[str, Any]) -> bool:
        with self._lock:
            active = self._snap.active_source
        if active in ("browser_ext", "spotify_bridge"):
            return self._ws_bridge.send_command(active, cmd)
        if active == "ytmusic_pear":
            return self._pear.send_command(cmd)
        if active == "ytmusic_ytmd":
            return self._ytmd.send_command(cmd)
        if active == "smtc":
            return self._smtc.send_command(cmd)
        return False

    def control_play_pause(self) -> bool:
        return self.send_command({"type": "player", "action": "toggle"})

    def control_next(self) -> bool:
        return self.send_command({"type": "player", "action": "next"})

    def control_prev(self) -> bool:
        return self.send_command({"type": "player", "action": "prev"})

    def force_republish_presence(self) -> None:
        with self._lock:
            self._republish_requested = True

    def notify_rpc_settings_changed(self) -> None:
        self.force_republish_presence()

    def has_active_listening_candidate(self) -> bool:
        with self._lock:
            tr = self._snap.track
            if tr is None or not tr.title or tr.blacklisted:
                return False
            return bool(self._snap.is_playing or self.config.get("show_paused_rpc", False))

    def set_rpc_enabled(self, enabled: bool) -> None:
        self.config.set("rpc_enabled", bool(enabled))
        with self._lock:
            self._snap.rpc_enabled = bool(enabled)
            self._republish_requested = True

    def reconnect_discord(self) -> None:
        self.log("Reconnecting Discord RPC...")
        if self._external_rpc and self._on_reconnect_rpc is not None:
            self._on_reconnect_rpc()
            return
        self._discord.request_reconnect()

    def adjust_offset_ms(self, delta_ms: int, *, global_scope: bool = False) -> int:
        if global_scope:
            cur = int(self.config.get("global_offset_ms", 0) or 0)
            nxt = max(-5000, min(5000, cur + delta_ms))
            self.config.set("global_offset_ms", nxt)
            return nxt
        with self._lock:
            uri = self._snap.track.uri if self._snap.track else ""
        if not uri:
            return int(self.config.get("global_offset_ms", 0) or 0)
        cur = self.config.offset_ms_for(uri)
        nxt = max(-5000, min(5000, cur + delta_ms))
        self.config.set_track_offset(uri, nxt)
        return nxt

    def current_offset_ms(self) -> int:
        with self._lock:
            uri = self._snap.track.uri if self._snap.track else ""
        return self.config.offset_ms_for(uri)

    def set_sleep_timer(self, minutes: int = 0, *, after_track: bool = False) -> None:
        with self._lock:
            self._snap.sleep_after_track = after_track
            self._snap.sleep_timer_end_ms = (now_ms() + minutes * 60_000) if minutes > 0 else 0
        if after_track:
            self.log("Sleep timer set: pause after current track")
        elif minutes > 0:
            self.log(f"Sleep timer set: {minutes} min")
        else:
            self.log("Sleep timer cleared")

    def search_lrclib_manual(self, query: str) -> list[dict[str, Any]]:
        return lrclib_search(query=query)

    def pin_lrclib_result(self, item: dict[str, Any]) -> bool:
        with self._lock:
            uri = self._snap.track.uri if self._snap.track else ""
        if not uri:
            return False
        synced = parse_lrc(str(item.get("syncedLyrics") or ""))
        plain = [ln for ln in str(item.get("plainLyrics") or "").splitlines()]
        if synced:
            lyr = Lyrics(mode="synced", synced=synced, plain=[], source="LRCLIB (Pinned)")
        elif any(ln.strip() for ln in plain):
            lyr = Lyrics(mode="plain", synced=[], plain=plain, source="LRCLIB (Pinned)")
        else:
            return False
        self.db.pin_lyrics(uri, lyr)
        with self._lock:
            if self._snap.track and self._snap.track.uri == uri:
                self._snap.lyrics = lyr
        self.log(f"Pinned LRCLIB lyrics ({lyr.mode}, {lyr.line_count} lines)")
        return True

    def refresh_current_lyrics(self) -> bool:
        with self._lock:
            tr = self._snap.track
            if tr is None or not tr.uri or not tr.title:
                return False
            if self.db.get_pinned_lyrics(tr.uri) is not None:
                return False
            self._lrclib_inflight.discard(tr.uri)
            self._snap.lyrics = Lyrics()
        try:
            self.db.delete_cached_lyrics(tr.uri)
        except Exception:
            pass
        self._schedule_lrclib(
            tr.uri,
            tr.artist,
            tr.title,
            tr.duration_ms,
            album=tr.album,
            raw_title=tr.raw_title,
            raw_artist=tr.raw_artist,
            source_label=tr.source_label,
            track_url=tr.track_url,
        )
        self.log(f"Retrying lyrics lookup · {tr.title}")
        return True

    def unpin_current_lyrics(self) -> None:
        with self._lock:
            tr = self._snap.track
        if not tr:
            return
        self.db.unpin_lyrics(tr.uri)
        cached = self.db.get_cached_lyrics(tr.uri)
        with self._lock:
            if self._snap.track and self._snap.track.uri == tr.uri:
                self._snap.lyrics = cached or Lyrics()
        if not cached:
            self._schedule_lrclib(
                tr.uri,
                tr.artist,
                tr.title,
                tr.duration_ms,
                raw_title=tr.raw_title,
                raw_artist=tr.raw_artist,
                source_label=tr.source_label,
                track_url=tr.track_url,
            )
        self.log("Removed pinned lyrics override")

    def get_subline(self, text: str) -> str:
        mode = str(self.config.get("subline_mode", "off") or "off")
        if mode == "off" or not text.strip():
            return ""
        lang = str(self.config.get("translate_lang", "en") or "en")

        if mode == "romanise":
            off = romanise_offline(text)
            if off:
                return off
            if not has_non_latin(text):
                return ""

        cached = self.db.get_translation(text, lang)
        if cached is not None:
            trans, rom = cached
            if mode == "romanise":
                return rom
            if mode == "translate":
                return trans if trans.lower() != text.strip().lower() else ""
            parts = [p for p in (rom, trans) if p and p.lower() != text.strip().lower()]
            return " · ".join(parts)

        cache_key = (text, lang)
        with self._lock:
            if cache_key in self._sublines_cache:
                return ""
            self._sublines_cache[cache_key] = {}

        def _worker() -> None:
            trans, rom = google_translate_line(text, lang)
            if trans or rom:
                self.db.save_translation(text, lang, trans, rom)

        self._pool.submit(_worker)
        return ""

    def refresh_blacklist(self) -> None:
        with self._lock:
            if self._snap.track is not None:
                self._snap.track.blacklisted = self.config.is_blacklisted(
                    self._snap.track.artist, self._snap.track.title
                )

    def _presence_settings_locked(self) -> PresenceSettings:
        uri = self._snap.track.uri if self._snap.track else ""
        inst = str(self.config.get("instrumental_text", DEFAULT_INSTRUMENTAL) or "").strip() or DEFAULT_INSTRUMENTAL
        return PresenceSettings(
            enabled=bool(self._snap.rpc_enabled),
            show_paused=bool(self.config.get("show_paused_rpc", False)),
            status_shows_song=bool(self.config.get("status_shows_song", True)),
            link_track=bool(self.config.get("link_track", True)),
            listen_button=bool(self.config.get("listen_button", True)),
            custom_image=str(self.config.get("custom_image", "") or "").strip(),
            instrumental_text=inst,
            offset_ms=self.config.offset_ms_for(uri),
        )

    def _tick_history_and_sleep(self, t_now_ms: int) -> None:
        with self._lock:
            if self._snap.sleep_timer_end_ms > 0 and t_now_ms >= self._snap.sleep_timer_end_ms:
                self._snap.sleep_timer_end_ms = 0
                self.log("Sleep timer expired — pausing playback")
                self.send_command({"type": "player", "action": "pause"})

            tr = self._snap.track
            if tr is None or not tr.title:
                return
            if self._play_uri != tr.uri:
                self._reset_play_counter_locked(tr.uri)
                return
            if self._snap.is_playing:
                delta = max(0, min(2000, t_now_ms - self._play_last_tick_ms))
                self._play_accum_ms += delta
            self._play_last_tick_ms = t_now_ms

            if self._play_accum_ms >= HISTORY_COMMIT_MS:
                self.db.enabled = bool(self.config.get("save_history", True))
                if self._play_committed_id == 0:
                    self._play_committed_id = self.db.record_play(
                        uri=tr.uri,
                        artist=tr.artist,
                        title=tr.title,
                        art=tr.album_art,
                        track_url=tr.track_url,
                        source_name=tr.source_label,
                    )
                if self._play_committed_id != 0 and (self._play_accum_ms % 5000) < 250:
                    self.db.set_listened(self._play_committed_id, self._play_accum_ms)

    def _emit_state_if_changed(self, snap: PlaybackSnapshot, force: bool = False) -> None:
        if self._on_state_changed is None:
            return
        tr = snap.track
        pos_sec = int(snap.estimated_position_ms() // 1000) if tr else 0
        sig = (
            tr.uri if tr else "",
            tr.title if tr else "",
            tr.artist if tr else "",
            tr.album_art if tr else "",
            tr.track_url if tr else "",
            bool(tr.blacklisted) if tr else False,
            bool(snap.is_playing),
            snap.active_source_label,
            int(snap.duration_ms),
            snap.discord_line,
            pos_sec,
        )
        if not force and sig == self._last_emitted_sig:
            return
        self._last_emitted_sig = sig
        try:
            self._on_state_changed(snap)
        except Exception:
            pass

    async def _presence_loop(self) -> None:
        while not self._stop.is_set():
            await asyncio.sleep(0.08)
            now_s = time.monotonic()
            t_now_ms = now_ms()
            self._tick_history_and_sleep(t_now_ms)

            in_game = False
            notify_langley = False
            if self._external_rpc:
                conn, user = (False, "")
                if self._get_rpc_status is not None:
                    try:
                        conn, user = self._get_rpc_status()
                    except Exception:
                        conn, user = (False, "")
                policy: dict[str, bool] = {}
                if self._get_rpc_policy is not None:
                    try:
                        policy = self._get_rpc_policy() or {}
                    except Exception:
                        policy = {}
                in_game = bool(policy.get("in_game", False))
                rpc_active = bool(policy.get("rpc_active", True))
                show_music = bool(policy.get("show_music_in_game_rpc" if in_game else "show_music_rpc", True))
                show_lyrics = bool(policy.get("show_lyrics_in_game_rpc" if in_game else "show_lyrics_rpc", True))

                with self._lock:
                    self._snap.discord_connected = bool(conn)
                    self._snap.discord_user = str(user or "")
                    self._snap.rpc_enabled = rpc_active and (show_music or show_lyrics)
                    snap = copy.deepcopy(self._snap)
                    settings = self._presence_settings_locked()
                    settings.enabled = rpc_active and (show_music or show_lyrics)
                    settings.show_music = show_music
                    settings.show_lyrics = show_lyrics
                    republish = self._republish_requested
                    self._republish_requested = False

                if self._was_in_game and not in_game:
                    self._presence.shown = ()
                    self._presence.upcoming = None
                    self._presence.last_uri = None
                    self._presence.settle = None
                    self._presence.have_presence = False
                elif republish:
                    self._presence.shown = ()
                    self._presence.upcoming = None
                    self._presence.settle = None
                self._was_in_game = in_game
            else:
                with self._lock:
                    snap = copy.deepcopy(self._snap)
                    settings = self._presence_settings_locked()

            effects = self._presence.tick(snap, now_s, t_now_ms, settings)
            for eff in effects:
                if eff.kind == "send":
                    if self._external_rpc:
                        if not in_game and self._on_send_activity is not None:
                            try:
                                self._on_send_activity(eff.value)
                            except Exception:
                                pass
                        elif in_game:
                            notify_langley = True
                    else:
                        self._discord.send_activity(eff.value)
                elif eff.kind == "line":
                    with self._lock:
                        self._snap.discord_line = str(eff.value or "")
                    snap.discord_line = str(eff.value or "")
                    notify_langley = True
                elif eff.kind == "dropped":
                    with self._lock:
                        self._snap.dropped_lines += 1
                elif eff.kind == "rate_limited":
                    with self._lock:
                        self._snap.rate_limited_s = float(eff.value or 0.0)
                        self._snap.rate_limited_at_ms = t_now_ms
                elif eff.kind == "log":
                    self.log(str(eff.value))

            if self._external_rpc:
                self._emit_state_if_changed(snap, force=notify_langley)

    def _run_async_loop(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        try:
            loop.run_until_complete(self._async_main())
        finally:
            pending = asyncio.all_tasks(loop)
            for task in pending:
                task.cancel()
            try:
                loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            except Exception:
                pass
            loop.close()

    async def _async_main(self) -> None:
        await self._ws_bridge.start()
        tasks = [
            asyncio.create_task(self._presence_loop()),
            asyncio.create_task(self._smtc.run()),
            asyncio.create_task(self._pear.run()),
            asyncio.create_task(self._ytmd.run()),
        ]
        while not self._stop.is_set():
            await asyncio.sleep(0.25)
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await self._ws_bridge.stop()

