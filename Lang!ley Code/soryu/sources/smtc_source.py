from __future__ import annotations

import asyncio
import ctypes
import hashlib
import os
import time
from typing import Any, Callable, Optional

from shikinami.classifier import is_youtube_music_video
from .browser_url import get_browser_music_url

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

SMTC_AVAILABLE = _SMTC_AVAILABLE


_BROWSER_HINTS: dict[str, str] = {
    "chrome": "Chrome",
    "msedge": "Edge",
    "firefox": "Firefox",
    "brave": "Brave",
    "opera": "Opera",
    "vivaldi": "Vivaldi",
    "arc": "Arc",
    "zen": "Zen",
    "chromium": "Browser",
    "waterfox": "Firefox",
    "floorp": "Floorp",
}

_KNOWN_MUSIC_APPS: dict[str, tuple[str, str]] = {
    "spotify": ("spotify", "Spotify Desktop"),
    "applemusic": ("smtc", "Apple Music"),
    "apple inc.applemusic": ("smtc", "Apple Music"),
    "tidal": ("smtc", "TIDAL"),
    "deezer": ("smtc", "Deezer"),
    "amazonmusic": ("smtc", "Amazon Music"),
    "youtube music": ("ytmusic", "YouTube Music"),
    "pear": ("ytmusic", "YouTube Music"),
    "ytmdesktop": ("ytmusic", "YouTube Music"),
    "soundcloud": ("smtc", "SoundCloud"),
    "foobar2000": ("smtc", "foobar2000"),
    "musicbee": ("smtc", "MusicBee"),
    "aimp": ("smtc", "AIMP"),
    "winamp": ("smtc", "Winamp"),
    "cider": ("smtc", "Apple Music"),
    "qobuz": ("smtc", "Qobuz"),
}


def classify_app_id(app_id: str) -> tuple[bool, str, str]:
    low = (app_id or "").lower()
    for key, (kind, label) in _KNOWN_MUSIC_APPS.items():
        if key in low:
            return True, kind, label
    for key, browser_name in _BROWSER_HINTS.items():
        if key in low:
            return True, "browser", f"Browser · {browser_name}"
    return False, "smtc", app_id.split("!")[-1].replace(".exe", "") or "Media"


_WINDOW_TITLES_CACHE: tuple[float, list[str]] = (0.0, [])

_MUSIC_SERVICE_MARKERS: tuple[tuple[str, str, str], ...] = (
    ("youtube music", "ytmusic", "YouTube Music"),
    ("- youtube", "ytmusic", "YouTube"),
    ("spotify", "spotify", "Spotify"),
    ("soundcloud", "browser", "SoundCloud"),
    ("apple music", "smtc", "Apple Music"),
    ("tidal", "smtc", "TIDAL"),
    ("deezer", "smtc", "Deezer"),
    ("amazon music", "smtc", "Amazon Music"),
    ("bandcamp", "browser", "Bandcamp"),
    ("qobuz", "smtc", "Qobuz"),
    ("pandora", "browser", "Pandora"),
    ("audiomack", "browser", "Audiomack"),
)

_NON_MUSIC_SITE_MARKERS: tuple[str, ...] = (
    "twitch",
    "reddit",
    "x.com",
    "/ x",
    "twitter",
    "tiktok",
    "instagram",
    "facebook",
    "discord",
    "netflix",
    "disney+",
    "prime video",
    "crunchyroll",
    "kick",
    "bilibili",
    "vimeo",
    "dailymotion",
    "hulu",
    "max.com",
)

_METADATA_SUFFIXES: tuple[tuple[str, str, str], ...] = (
    (" - YouTube Music", "ytmusic", "YouTube Music"),
    (" - YouTube", "ytmusic", "YouTube"),
    (" | Spotify", "spotify", "Spotify"),
    (" - Spotify", "spotify", "Spotify"),
    (" on SoundCloud", "browser", "SoundCloud"),
    (" - Apple Music", "smtc", "Apple Music"),
    (" - TIDAL", "smtc", "TIDAL"),
    (" - Deezer", "smtc", "Deezer"),
    (" - Amazon Music", "smtc", "Amazon Music"),
    (" | Bandcamp", "browser", "Bandcamp"),
)

_EXACT_MUSIC_ARTISTS: dict[str, tuple[str, str]] = {
    "spotify": ("spotify", "Spotify"),
    "youtube music": ("ytmusic", "YouTube Music"),
    "youtube": ("ytmusic", "YouTube"),
    "soundcloud": ("browser", "SoundCloud"),
}


def _enum_visible_window_titles() -> list[str]:
    global _WINDOW_TITLES_CACHE
    now = time.monotonic()
    cached_ts, cached_titles = _WINDOW_TITLES_CACHE
    if (now - cached_ts) < 1.5:
        return cached_titles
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
    _WINDOW_TITLES_CACHE = (now, titles)
    return titles


def identify_browser_music_service(
    browser_hint: str,
    raw_title: str,
    raw_artist: str,
    raw_album: str = "",
    *,
    last_confirmed: tuple[str, str] = ("", ""),
) -> tuple[str, str]:
    t_str = (raw_title or "").strip()
    a_str = (raw_artist or "").strip()
    alb_str = (raw_album or "").strip()
    t_low = t_str.lower()
    a_low = a_str.lower()
    alb_low = alb_str.lower()

    if a_low and any(nm in a_low for nm in _NON_MUSIC_SITE_MARKERS):
        return "", ""

    if a_low.endswith(" - topic"):
        return "ytmusic", "YouTube Music"
    if a_low.replace(" ", "").endswith("vevo"):
        return "ytmusic", "YouTube"
    if t_str.endswith(" - YouTube"):
        clean_yt = t_str[: -len(" - YouTube")].strip()
        if is_youtube_music_video(clean_yt, a_str, alb_str):
            return "ytmusic", "YouTube"
        return "", ""
    for suffix, kind, service in _METADATA_SUFFIXES:
        if suffix == " - YouTube":
            continue
        if t_str.endswith(suffix):
            return kind, service
    if a_low == "youtube":
        if is_youtube_music_video(t_str, "", alb_str):
            return "ytmusic", "YouTube"
        return "", ""
    if a_low in _EXACT_MUSIC_ARTISTS:
        return _EXACT_MUSIC_ARTISTS[a_low]

    titles = _enum_visible_window_titles()
    hint_low = (browser_hint or "").lower()
    browser_names = ("chrome", "edge", "firefox", "brave", "opera", "vivaldi", "arc", "zen", "waterfox", "floorp")

    title_probe = " ".join(t_low.split()[:4]).strip()
    artist_probe = " ".join(a_low.split()[:2]).strip()
    primary_artist = a_low
    for sep in (",", "&", "/"):
        if sep in primary_artist:
            primary_artist = primary_artist.split(sep, 1)[0]
    first_artist_probe = " ".join(primary_artist.split()[:2]).strip()

    matched_title_music: tuple[str, str] | None = None
    matched_title_nonmusic = False
    matched_artist_music: tuple[str, str] | None = None
    any_hint_music: tuple[str, str] | None = None

    for win_t in titles:
        w_low = win_t.lower()
        nonmusic_hit = any(nm in w_low for nm in _NON_MUSIC_SITE_MARKERS)

        if (" • " in win_t or " · " in win_t) and not nonmusic_hit:
            title_hit_bullet = bool(
                t_low
                and (
                    f"{t_low} •" in w_low
                    or f"{t_low} ·" in w_low
                    or (len(title_probe) >= 3 and title_probe in w_low)
                )
            )
            artist_hit_bullet = bool(
                (first_artist_probe and first_artist_probe in w_low)
                or (artist_probe and artist_probe in w_low)
                or alb_str
            )
            if title_hit_bullet and artist_hit_bullet:
                matched_title_music = ("spotify", "Spotify")
                break

        is_browser_win = any(b in w_low for b in browser_names)
        hint_hit = bool(hint_low and hint_low in w_low)
        if not hint_hit and not is_browser_win:
            continue

        music_hit: tuple[str, str] | None = None
        for marker, kind, service in _MUSIC_SERVICE_MARKERS:
            if marker in w_low:
                music_hit = (kind, service)
                break

        if title_probe and len(title_probe) >= 3 and title_probe in w_low:
            if music_hit is not None and not nonmusic_hit:
                if music_hit == ("ytmusic", "YouTube") and not is_youtube_music_video(t_str, a_str, alb_str):
                    matched_title_nonmusic = True
                    continue
                matched_title_music = music_hit
                break
            matched_title_nonmusic = True
            continue

        if artist_probe and len(artist_probe) >= 3 and artist_probe in w_low and music_hit is not None and not nonmusic_hit:
            if matched_artist_music is None or hint_hit:
                matched_artist_music = music_hit

        if hint_hit and music_hit is not None and not nonmusic_hit and any_hint_music is None:
            any_hint_music = music_hit

    if matched_title_music is not None:
        return matched_title_music
    if matched_title_nonmusic:
        return "", ""
    if matched_artist_music is not None:
        if matched_artist_music == ("ytmusic", "YouTube") and not is_youtube_music_video(t_str, a_str, alb_str):
            return "", ""
        return matched_artist_music
    if last_confirmed[1] and a_str:
        if last_confirmed == ("ytmusic", "YouTube") and not is_youtube_music_video(t_str, a_str, alb_str):
            return "", ""
        return last_confirmed
    if any_hint_music is not None and a_str:
        if any_hint_music == ("ytmusic", "YouTube") and not is_youtube_music_video(t_str, a_str, alb_str):
            return "", ""
        return any_hint_music
    if (
        alb_str
        and a_str
        and not any(nm in alb_low for nm in _NON_MUSIC_SITE_MARKERS)
        and not any(tok in alb_low for tok in (".com", ".tv", ".net", ".org", "http"))
    ):
        return "browser", "Music"
    return "", ""


def refine_browser_track(
    title: str, artist: str, album: str, base_label: str
) -> tuple[str, str, str, str]:
    t = (title or "").strip()
    a = (artist or "").strip()
    alb = (album or "").strip()
    label = base_label
    is_browser = "browser" in label.lower()

    if a.lower().endswith(" - topic"):
        a = a[:-8].strip()
        if is_browser:
            label = "Browser · YouTube Music"

    for suffix, _kind, service in _METADATA_SUFFIXES:
        if t.endswith(suffix):
            t = t[: -len(suffix)].strip()
            if is_browser:
                label = f"Browser · {service}"
            break

    if " - " in t:
        left, right = t.split(" - ", 1)
        l_clean, r_clean = left.strip(), right.strip()
        if l_clean and r_clean:
            a_norm = a.lower().replace(" ", "")
            l_norm = l_clean.lower().replace(" ", "")
            if (
                not a
                or a.lower() in ("youtube", "youtube music", "spotify", "soundcloud")
                or a_norm.endswith("vevo")
                or (l_norm and l_norm in a_norm)
            ):
                a, t = l_clean, r_clean

    return t, a, alb, label


def make_smtc_uri(kind: str, artist: str, title: str) -> str:
    digest = hashlib.sha1(f"{artist.lower()}::{title.lower()}".encode("utf-8", errors="ignore")).hexdigest()[:16]
    return f"{kind}:smtc:{digest}"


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


class WindowsSMTCSource:

    SOURCE_KEY = "smtc"

    def __init__(
        self,
        on_event: Callable[[str, dict[str, Any]], None],
        on_status: Callable[[str, str, str], None],
        on_log: Callable[[str], None],
        is_enabled: Callable[[], bool],
        allow_all_media: Callable[[], bool],
    ):
        self._on_event = on_event
        self._on_status = on_status
        self._on_log = on_log
        self._is_enabled = is_enabled
        self._allow_all_media = allow_all_media
        self._stop = False
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._active_session: Any = None
        self._last_sig: str = ""
        self._last_playing: Optional[bool] = None
        self._detected_apps: list[str] = []
        self._confirmed_browser_service: dict[str, tuple[str, str]] = {}
        self._last_browser_context_url: dict[str, str] = {}

    @property
    def detected_apps(self) -> list[str]:
        return list(self._detected_apps)

    def send_command(self, m: dict[str, Any]) -> bool:
        if self._active_session is None or self._loop is None:
            return False
        asyncio.run_coroutine_threadsafe(self._exec_command(m), self._loop)
        return True

    async def _exec_command(self, m: dict[str, Any]) -> None:
        session = self._active_session
        if session is None:
            return
        try:
            t = m.get("type")
            if t == "seek":
                pos_ms = max(0, int(m.get("position_ms", 0)))
                await session.try_change_playback_position_async(pos_ms * 10_000)
            elif t == "player":
                act = str(m.get("action") or "")
                if act == "toggle":
                    await session.try_toggle_play_pause_async()
                elif act == "play":
                    await session.try_play_async()
                elif act == "pause":
                    await session.try_pause_async()
                elif act == "next":
                    await session.try_skip_next_async()
                elif act == "prev":
                    await session.try_skip_previous_async()
        except Exception:
            pass

    async def run(self) -> None:
        self._loop = asyncio.get_running_loop()
        if not _SMTC_AVAILABLE:
            self._on_status(self.SOURCE_KEY, "off", "Windows SMTC unavailable on this platform")
            return

        manager = None
        while not self._stop:
            if not self._is_enabled():
                self._active_session = None
                self._last_sig = ""
                self._on_status(self.SOURCE_KEY, "off", "Disabled")
                await asyncio.sleep(0.8)
                continue

            if manager is None:
                try:
                    manager = await SessionManager.request_async()
                except Exception as exc:
                    self._on_status(self.SOURCE_KEY, "searching", f"SMTC init failed: {exc}")
                    await asyncio.sleep(3.0)
                    continue

            try:
                sessions = list(manager.get_sessions())
                allow_all = self._allow_all_media()
                candidates: list[tuple[int, int, Any, str, str, bool, str]] = []
                detected: list[str] = []
                live_app_ids: set[str] = set()

                for s in sessions:
                    app_id = str(s.source_app_user_model_id or "")
                    app_id_low = app_id.lower()
                    live_app_ids.add(app_id_low)
                    supported, kind, label = classify_app_id(app_id)
                    if not supported and not allow_all:
                        continue
                    pb = s.get_playback_info()
                    is_playing = bool(pb and pb.playback_status == PlaybackStatus.PLAYING)
                    detected.append(f"{label}{' (playing)' if is_playing else ''}")
                    play_score = 10 if is_playing else 1
                    desktop_bonus = 0 if kind == "browser" else 2
                    candidates.append((play_score, desktop_bonus, s, kind, label, is_playing, app_id_low))

                for stale_id in list(self._confirmed_browser_service.keys()):
                    if stale_id not in live_app_ids:
                        self._confirmed_browser_service.pop(stale_id, None)
                for stale_id in list(self._last_browser_context_url.keys()):
                    if stale_id not in live_app_ids:
                        self._last_browser_context_url.pop(stale_id, None)

                self._detected_apps = detected

                candidates.sort(key=lambda x: (x[0], x[1]), reverse=True)
                selected = None
                for _ps, _db, cand_s, cand_kind, cand_label, cand_playing, cand_app_id in candidates:
                    cand_props = await cand_s.try_get_media_properties_async()
                    r_title = str(cand_props.title or "").strip() if cand_props else ""
                    r_artist = str(cand_props.artist or "").strip() if cand_props else ""
                    r_album = str(cand_props.album_title or "").strip() if cand_props else ""
                    if not r_title:
                        continue
                    if cand_kind == "browser" and not allow_all:
                        b_hint = cand_label.split("·", 1)[1].strip() if "·" in cand_label else ""
                        last_conf = self._confirmed_browser_service.get(cand_app_id, ("", ""))
                        svc_kind, svc_name = identify_browser_music_service(
                            b_hint, r_title, r_artist, r_album, last_confirmed=last_conf
                        )
                        if not svc_name:
                            self._confirmed_browser_service.pop(cand_app_id, None)
                            continue
                        self._confirmed_browser_service[cand_app_id] = (svc_kind, svc_name)
                        cand_kind = svc_kind
                        cand_label = f"Browser · {svc_name}"
                    selected = (cand_s, cand_props, cand_kind, cand_label, cand_playing, r_title, r_artist, r_album, cand_app_id)
                    break

                if selected is None:
                    if self._last_sig:
                        self._last_sig = ""
                        self._active_session = None
                        self._on_event(self.SOURCE_KEY, {"type": "disconnected"})
                    self._on_status(
                        self.SOURCE_KEY,
                        "searching",
                        "Play music on Spotify, YouTube, YT Music, SoundCloud, or Apple Music",
                    )
                    await asyncio.sleep(0.8)
                    continue

                session, props, kind, base_label, is_playing, raw_title, raw_artist, raw_album, sel_app_id = selected
                self._active_session = session

                title, artist, album, label = refine_browser_track(raw_title, raw_artist, raw_album, base_label)
                lbl_low = label.lower()
                if "spotify" in lbl_low:
                    kind = "spotify"
                elif "youtube" in lbl_low:
                    kind = "ytmusic"
                tl = session.get_timeline_properties()
                pos_ms = 0
                dur_ms = 0
                if tl is not None:
                    try:
                        pos_td = tl.position
                        end_td = tl.end_time
                        pos_ms = max(0, int(pos_td.total_seconds() * 1000))
                        dur_ms = max(0, int(end_td.total_seconds() * 1000))
                        last_upd = tl.last_updated_time
                        if is_playing and last_upd is not None:
                            delta_s = time.time() - last_upd.timestamp()
                            if 0.0 < delta_s < 600.0:
                                pos_ms += int(delta_s * 1000)
                        if dur_ms > 0:
                            pos_ms = min(pos_ms, dur_ms)
                    except Exception:
                        pass

                uri = make_smtc_uri(kind, artist, title)
                sig = f"{uri}|{label}|{dur_ms}"
                self._on_status(self.SOURCE_KEY, "connected", f"{label} · {'Playing' if is_playing else 'Paused'}")

                if sig != self._last_sig:
                    self._last_sig = sig
                    self._last_playing = is_playing
                    thumb_bytes = await _read_thumbnail_bytes(props.thumbnail if props else None)
                    page_url = ""
                    direct_url = ""
                    if "browser" in lbl_low:
                        b_hint = base_label.split("·", 1)[1].strip() if "·" in base_label else ""
                        if b_hint in ("Spotify", "YouTube Music", "YouTube", "SoundCloud", "Apple Music", "Deezer"):
                            b_hint = ""
                        try:
                            page_url, is_direct = await asyncio.to_thread(
                                get_browser_music_url, b_hint, raw_title, raw_artist, raw_album
                            )
                        except Exception:
                            page_url, is_direct = "", False
                        if page_url and any(seg in page_url.lower() for seg in ("/playlist/", "/album/", "/artist/")):
                            self._last_browser_context_url[sel_app_id] = page_url
                        if not page_url and "spotify" in lbl_low:
                            page_url = self._last_browser_context_url.get(sel_app_id, "")
                        if is_direct and page_url:
                            direct_url = page_url
                    self._on_event(
                        self.SOURCE_KEY,
                        {
                            "type": "track_change",
                            "track_uri": uri,
                            "artist": artist,
                            "title": title,
                            "raw_title": raw_title,
                            "raw_artist": raw_artist,
                            "album": album,
                            "album_art": "",
                            "album_art_bytes": thumb_bytes,
                            "track_url": direct_url,
                            "page_url": page_url,
                            "duration_ms": dur_ms,
                            "source_kind": kind,
                            "source_label": label,
                        },
                    )
                    self._on_event(
                        self.SOURCE_KEY,
                        {
                            "type": "position",
                            "position_ms": pos_ms,
                            "duration_ms": dur_ms,
                            "is_playing": is_playing,
                        },
                    )
                else:
                    self._last_playing = is_playing
                    self._on_event(
                        self.SOURCE_KEY,
                        {
                            "type": "position",
                            "position_ms": pos_ms,
                            "duration_ms": dur_ms,
                            "is_playing": is_playing,
                        },
                    )

            except Exception:
                await asyncio.sleep(1.0)
                continue

            await asyncio.sleep(0.5)

    def stop(self) -> None:
        self._stop = True

