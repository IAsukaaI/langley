from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import json
import os
import re
import threading
import time
from typing import Any, Optional
from urllib.parse import parse_qs, urlsplit

import requests

from ..art import _fold_text, _sanitize_track_url, _strict_meta_match, extract_youtube_vid
from ..lyrics import clean_artist

_HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/html;q=0.9",
}

_BROWSER_NAMES = (
    "chrome",
    "edge",
    "firefox",
    "brave",
    "opera",
    "vivaldi",
    "arc",
    "zen",
    "floorp",
    "waterfox",
)
_NON_MUSIC_WIN_MARKERS = (
    "discord",
    "twitch",
    "reddit",
    "x.com",
    "/ x",
    "twitter",
    "tiktok",
    "instagram",
    "facebook",
    "netflix",
    "disney+",
    "prime video",
    "crunchyroll",
    "hulu",
    "max.com",
)
_MUSIC_WIN_MARKERS = (
    "spotify",
    "youtube music",
    "- youtube",
    "soundcloud",
    "apple music",
    "deezer",
    "tidal",
)

_SOUNDCLOUD_RESERVED = frozenset({
    "discover",
    "feed",
    "search",
    "you",
    "stream",
    "settings",
    "notifications",
    "messages",
    "upload",
    "charts",
    "pages",
    "signin",
    "terms-of-use",
    "people",
    "stations",
})

_SPOTIFY_URL_RE = re.compile(
    r"open\.spotify\.com/(?:intl-[a-z-]+/)?(track|playlist|album|artist)/([A-Za-z0-9]{22})",
    re.IGNORECASE,
)
_SPOTIFY_NEXT_DATA_RE = re.compile(
    r'<script[^>]+id="__NEXT_DATA__"[^>]*>(.+?)</script>',
    re.DOTALL,
)
_DEEZER_TRACK_RE = re.compile(r"deezer\.com/(?:[a-z-]+/)?track/(\d+)", re.IGNORECASE)
_APPLE_SONG_RE = re.compile(r"music\.apple\.com/.+/song/[^/?#]+/(\d+)", re.IGNORECASE)

_URL_READ_CACHE_TTL_S = 2.0
_TRACKLIST_CACHE_TTL_S = 600.0
_MAX_META_CACHE = 200
_MAX_TRACKLIST_CACHE = 40

_cache_lock = threading.Lock()
_url_read_cache: dict[tuple[str, str, str], tuple[float, tuple[str, bool]]] = {}
_meta_cache: dict[str, dict[str, Any]] = {}
_tracklist_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wt.DWORD),
        ("Data2", wt.WORD),
        ("Data3", wt.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_str(cls, s: str) -> "_GUID":
        s = s.strip("{}").replace("-", "")
        return cls(
            int(s[0:8], 16),
            int(s[8:12], 16),
            int(s[12:16], 16),
            (ctypes.c_ubyte * 8)(*[int(s[16 + i * 2 : 18 + i * 2], 16) for i in range(8)]),
        )


class _VARIANT(ctypes.Structure):
    _fields_ = [
        ("vt", wt.WORD),
        ("r1", wt.WORD),
        ("r2", wt.WORD),
        ("r3", wt.WORD),
        ("val", ctypes.c_longlong),
        ("pad", ctypes.c_longlong),
    ]


_CLSID_CUIA = _GUID.from_str("{FF48DBA4-60EF-4201-AA87-54103EEF594E}")
_IID_IUIA = _GUID.from_str("{30CBE57D-D9D0-452A-AB13-7AC5AC4825EE}")
_UIA_CONTROL_TYPE_PROP = 30003
_UIA_EDIT_CONTROL_TYPE = 50004
_UIA_VALUE_VALUE_PROP = 30045
_TREE_SCOPE_DESCENDANTS = 4
_VT_I4 = 3
_VT_BSTR = 8
_COINIT_MULTITHREADED = 0x0
_CLSCTX_INPROC_SERVER = 0x1


def _vcall(obj_ptr: ctypes.c_void_p, index: int, restype: Any, *argtypes: Any) -> Any:
    vtbl = ctypes.cast(obj_ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtbl[index])


def _safe_release(ptr: ctypes.c_void_p) -> None:
    if ptr and ptr.value:
        try:
            _vcall(ptr, 2, ctypes.c_ulong)(ptr)
        except Exception:
            pass


def classify_music_url(raw_url: str) -> tuple[str, bool]:
    u = str(raw_url or "").strip()
    if not u or " " in u or "." not in u:
        return "", False
    if not u.startswith(("http://", "https://")):
        u = f"https://{u}"
    try:
        parts = urlsplit(u)
    except Exception:
        return "", False

    host = (parts.hostname or "").lower()
    path = parts.path or ""
    query = parts.query or ""

    if host == "open.spotify.com":
        m = _SPOTIFY_URL_RE.search(u)
        if m:
            kind, sid = m.group(1).lower(), m.group(2)
            canon = f"https://open.spotify.com/{kind}/{sid}"
            return canon, (kind == "track")
        return "", False

    if host in ("music.youtube.com", "www.youtube.com", "youtube.com", "m.youtube.com", "youtu.be"):
        vid = extract_youtube_vid("", u)
        if vid:
            if host == "music.youtube.com":
                return f"https://music.youtube.com/watch?v={vid}", True
            return f"https://www.youtube.com/watch?v={vid}", True
        return "", False

    if host in ("soundcloud.com", "www.soundcloud.com", "m.soundcloud.com"):
        segs = [s for s in path.split("/") if s]
        if len(segs) == 2 and segs[0].lower() not in _SOUNDCLOUD_RESERVED:
            canon = _sanitize_track_url(f"https://soundcloud.com/{segs[0]}/{segs[1]}")
            return canon, bool(canon)
        return "", False

    if host in ("deezer.com", "www.deezer.com"):
        m = _DEEZER_TRACK_RE.search(u)
        if m:
            return f"https://www.deezer.com/track/{m.group(1)}", True
        return "", False

    if host == "music.apple.com":
        qs = parse_qs(query)
        song_id = (qs.get("i") or [""])[0].strip()
        if not song_id:
            m = _APPLE_SONG_RE.search(u)
            if m:
                song_id = m.group(1)
        if song_id and song_id.isdigit():
            canon = _sanitize_track_url(u)
            return canon, bool(canon)
        return "", False

    return "", False


def _score_browser_window(
    win_title: str,
    browser_hint: str,
    title: str,
    artist: str,
) -> int:
    w_low = win_title.lower()
    if any(nm in w_low for nm in _NON_MUSIC_WIN_MARKERS):
        return 0

    hint_low = (browser_hint or "").strip().lower()
    is_browser = any(b in w_low for b in _BROWSER_NAMES)
    is_music_win = any(m in w_low for m in _MUSIC_WIN_MARKERS) or (" • " in win_title) or (" · " in win_title)
    if not is_browser and not is_music_win:
        return 0

    t_fold = _fold_text(title)
    a_fold = _fold_text(artist)
    w_fold = _fold_text(win_title)
    t_probe = " ".join(t_fold.split()[:4]).strip()
    a_primary = a_fold
    for sep in (",", "&", " and ", "/"):
        if sep in a_primary:
            a_primary = a_primary.split(sep, 1)[0].strip()
    a_probe = " ".join(a_primary.split()[:2]).strip()

    score = 0
    if t_probe and len(t_probe) >= 3 and t_probe in w_fold:
        score += 10
    if a_probe and len(a_probe) >= 2 and a_probe in w_fold:
        score += 5
    if is_music_win:
        score += 4
    if hint_low and hint_low in w_low:
        score += 3
    if (" • " in win_title or " · " in win_title) and score >= 10:
        score += 6
    if score < 7 and not (is_browser and is_music_win):
        return 0
    return score


def _read_window_urls_uia(hwnd: int) -> list[str]:
    ole32 = ctypes.windll.ole32
    oleaut32 = ctypes.windll.oleaut32
    hr_com = ole32.CoInitializeEx(None, _COINIT_MULTITHREADED)
    need_uninit = (hr_com in (0, 1))
    uia = ctypes.c_void_p()
    cond = ctypes.c_void_p()
    elem = ctypes.c_void_p()
    arr = ctypes.c_void_p()
    urls: list[str] = []
    try:
        hr = ole32.CoCreateInstance(
            ctypes.byref(_CLSID_CUIA),
            None,
            _CLSCTX_INPROC_SERVER,
            ctypes.byref(_IID_IUIA),
            ctypes.byref(uia),
        )
        if hr != 0 or not uia.value:
            return []

        element_from_handle = _vcall(uia, 6, ctypes.c_long, wt.HWND, ctypes.POINTER(ctypes.c_void_p))
        create_prop_cond = _vcall(uia, 23, ctypes.c_long, ctypes.c_int, _VARIANT, ctypes.POINTER(ctypes.c_void_p))

        v_edit = _VARIANT(vt=_VT_I4, val=_UIA_EDIT_CONTROL_TYPE)
        if create_prop_cond(uia, _UIA_CONTROL_TYPE_PROP, v_edit, ctypes.byref(cond)) != 0 or not cond.value:
            return []

        if element_from_handle(uia, wt.HWND(hwnd), ctypes.byref(elem)) != 0 or not elem.value:
            return []

        find_all = _vcall(elem, 6, ctypes.c_long, ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
        if find_all(elem, _TREE_SCOPE_DESCENDANTS, cond, ctypes.byref(arr)) != 0 or not arr.value:
            return []

        get_length = _vcall(arr, 3, ctypes.c_long, ctypes.POINTER(ctypes.c_int))
        get_element = _vcall(arr, 4, ctypes.c_long, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))
        cnt = ctypes.c_int(0)
        if get_length(arr, ctypes.byref(cnt)) != 0:
            return []

        for i in range(min(max(0, cnt.value), 10)):
            el = ctypes.c_void_p()
            try:
                if get_element(arr, i, ctypes.byref(el)) != 0 or not el.value:
                    continue
                get_prop = _vcall(el, 10, ctypes.c_long, ctypes.c_int, ctypes.POINTER(_VARIANT))
                var = _VARIANT()
                if get_prop(el, _UIA_VALUE_VALUE_PROP, ctypes.byref(var)) == 0 and var.vt == _VT_BSTR and var.val:
                    try:
                        val = ctypes.wstring_at(var.val).strip()
                        if val and ("." in val or "://" in val):
                            urls.append(val)
                    finally:
                        oleaut32.SysFreeString(ctypes.c_void_p(var.val))
            finally:
                _safe_release(el)
    except Exception:
        return []
    finally:
        _safe_release(arr)
        _safe_release(elem)
        _safe_release(cond)
        _safe_release(uia)
        if need_uninit:
            try:
                ole32.CoUninitialize()
            except Exception:
                pass
    return urls


def get_browser_music_url(
    browser_hint: str,
    title: str,
    artist: str,
    album: str = "",
) -> tuple[str, bool]:
    if os.name != "nt":
        return "", False

    cache_key = ((browser_hint or "").strip().lower(), (title or "").strip().lower(), (artist or "").strip().lower())
    now = time.monotonic()
    with _cache_lock:
        cached = _url_read_cache.get(cache_key)
        if cached and (now - cached[0]) < _URL_READ_CACHE_TTL_S:
            return cached[1]

    candidates: list[tuple[int, int]] = []
    try:
        user32 = ctypes.windll.user32
        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)

        def _enum_cb(hwnd: int, _lparam: int) -> bool:
            try:
                if not user32.IsWindowVisible(hwnd):
                    return True
                length = user32.GetWindowTextLengthW(hwnd)
                if length <= 0 or length > 512:
                    return True
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                win_title = buf.value.strip()
                if not win_title:
                    return True
                sc = _score_browser_window(win_title, browser_hint, title, artist)
                if sc > 0:
                    candidates.append((sc, int(hwnd)))
            except Exception:
                pass
            return True

        user32.EnumWindows(WNDENUMPROC(_enum_cb), 0)
    except Exception:
        return "", False

    candidates.sort(key=lambda x: x[0], reverse=True)
    result: tuple[str, bool] = ("", False)
    fallback_ctx: tuple[str, bool] = ("", False)

    for _sc, hwnd in candidates[:2]:
        for raw_u in _read_window_urls_uia(hwnd):
            clean_u, is_direct = classify_music_url(raw_u)
            if not clean_u:
                continue
            if is_direct:
                result = (clean_u, True)
                break
            if not fallback_ctx[0]:
                fallback_ctx = (clean_u, False)
        if result[1]:
            break

    if not result[0]:
        result = fallback_ctx

    with _cache_lock:
        if len(_url_read_cache) > 64:
            _url_read_cache.clear()
        _url_read_cache[cache_key] = (now, result)
    return result


def _parse_spotify_next_data(html: str) -> Optional[dict[str, Any]]:
    m = _SPOTIFY_NEXT_DATA_RE.search(html or "")
    if not m:
        return None
    try:
        data = json.loads(m.group(1))
        ent = (
            ((data.get("props") or {}).get("pageProps") or {})
            .get("state", {})
            .get("data", {})
            .get("entity")
        )
        return ent if isinstance(ent, dict) else None
    except Exception:
        return None


def _best_spotify_embed_image(entity: dict[str, Any]) -> str:
    imgs = (entity.get("visualIdentity") or {}).get("image") or []
    best_url = ""
    best_w = -1
    if isinstance(imgs, list):
        for item in imgs:
            if not isinstance(item, dict):
                continue
            u = str(item.get("url") or "").strip()
            if not u.startswith(("http://", "https://")):
                continue
            w = int(item.get("maxWidth") or item.get("width") or 0)
            if w >= best_w:
                best_w = w
                best_url = u
    return best_url


def _cache_put_meta(key: str, val: dict[str, Any]) -> None:
    with _cache_lock:
        if len(_meta_cache) >= _MAX_META_CACHE:
            _meta_cache.pop(next(iter(_meta_cache)), None)
        _meta_cache[key] = dict(val)


def _extract_spotify_track(tid: str) -> Optional[dict[str, Any]]:
    canon_url = f"https://open.spotify.com/track/{tid}"
    with _cache_lock:
        cached = _meta_cache.get(canon_url)
        if cached:
            return dict(cached)

    title = ""
    artist = ""
    album_art = ""
    duration_ms = 0

    try:
        r = requests.get(
            f"https://open.spotify.com/embed/track/{tid}",
            headers=_HTTP_HEADERS,
            timeout=3.5,
        )
        if r.ok and r.text:
            ent = _parse_spotify_next_data(r.text)
            if ent:
                title = str(ent.get("name") or "").strip()
                arts = ent.get("artists") or []
                artist = ", ".join(
                    str(a.get("name") or "").strip()
                    for a in arts
                    if isinstance(a, dict) and str(a.get("name") or "").strip()
                )
                try:
                    duration_ms = max(0, int(ent.get("duration") or 0))
                except (TypeError, ValueError):
                    duration_ms = 0
                album_art = _best_spotify_embed_image(ent)
    except Exception:
        pass

    if not album_art or not title:
        try:
            ro = requests.get(
                "https://open.spotify.com/oembed",
                params={"url": canon_url},
                headers=_HTTP_HEADERS,
                timeout=3.5,
            )
            if ro.ok:
                j = ro.json() or {}
                if not title:
                    title = str(j.get("title") or "").strip()
                if not album_art:
                    thumb = str(j.get("thumbnail_url") or "").strip()
                    if thumb.startswith(("http://", "https://")):
                        album_art = thumb
        except Exception:
            pass

    if not title and not album_art:
        return None

    meta = {
        "track_uri": f"spotify:track:{tid}",
        "track_url": canon_url,
        "title": title,
        "artist": artist,
        "album": "",
        "album_art": album_art,
        "duration_ms": duration_ms,
        "source_kind": "spotify",
        "source_label": "Spotify",
        "authoritative": bool(title and artist),
    }
    _cache_put_meta(canon_url, meta)
    return dict(meta)


def _fetch_spotify_tracklist(kind: str, sid: str) -> list[dict[str, Any]]:
    cache_key = f"{kind}:{sid}"
    now = time.monotonic()
    with _cache_lock:
        hit = _tracklist_cache.get(cache_key)
        if hit and (now - hit[0]) < _TRACKLIST_CACHE_TTL_S:
            return hit[1]

    tlist: list[dict[str, Any]] = []
    try:
        r = requests.get(
            f"https://open.spotify.com/embed/{kind}/{sid}",
            headers=_HTTP_HEADERS,
            timeout=3.5,
        )
        if r.ok and r.text:
            ent = _parse_spotify_next_data(r.text)
            raw_tl = (ent or {}).get("trackList") or []
            if isinstance(raw_tl, list):
                tlist = [item for item in raw_tl if isinstance(item, dict)]
    except Exception:
        return []

    if tlist:
        with _cache_lock:
            if len(_tracklist_cache) >= _MAX_TRACKLIST_CACHE:
                _tracklist_cache.pop(next(iter(_tracklist_cache)), None)
            _tracklist_cache[cache_key] = (now, tlist)
    return tlist


def _match_tracklist_entry(
    tlist: list[dict[str, Any]],
    hint_title: str,
    hint_artist: str,
) -> str:
    if not tlist or not hint_title:
        return ""
    ht_fold = _fold_text(hint_title)
    ha_fold = _fold_text(hint_artist)
    best_score = -1
    best_tid = ""
    for item in tlist:
        uri = str(item.get("uri") or "")
        if not uri.startswith("spotify:track:"):
            continue
        tid = uri.split(":", 2)[2].strip()
        if not re.fullmatch(r"[A-Za-z0-9]{22}", tid):
            continue
        it_title = str(item.get("title") or "").replace("\xa0", " ").strip()
        it_sub = str(item.get("subtitle") or "").replace("\xa0", " ").strip()
        if not it_title:
            continue
        if _fold_text(it_title) == ht_fold and (not ha_fold or _fold_text(it_sub) == ha_fold):
            return tid
        ok, score = _strict_meta_match(hint_artist, hint_title, it_sub, it_title)
        if ok and score > best_score:
            best_score = score
            best_tid = tid
    return best_tid


def _extract_youtube_meta(url: str, hint_source_label: str = "") -> Optional[dict[str, Any]]:
    vid = extract_youtube_vid("", url)
    if not vid:
        return None
    is_ytm = ("music.youtube.com" in url.lower()) or ("youtube music" in (hint_source_label or "").lower())
    canon_url = f"https://music.youtube.com/watch?v={vid}" if is_ytm else f"https://www.youtube.com/watch?v={vid}"
    with _cache_lock:
        cached = _meta_cache.get(canon_url)
        if cached:
            return dict(cached)

    title = ""
    artist = ""
    thumb = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
    try:
        r = requests.get(
            "https://www.youtube.com/oembed",
            params={"url": f"https://www.youtube.com/watch?v={vid}", "format": "json"},
            headers=_HTTP_HEADERS,
            timeout=3.5,
        )
        if r.ok:
            j = r.json() or {}
            title = str(j.get("title") or "").strip()
            author = str(j.get("author_name") or "").strip()
            if author.lower().endswith(" - topic"):
                author = author[:-8].strip()
            artist = clean_artist(author) or author
            if " - " in title:
                left, right = title.split(" - ", 1)
                if left.strip() and right.strip():
                    l_low = _fold_text(left)
                    a_low = _fold_text(artist)
                    if not a_low or l_low in a_low or a_low.endswith("vevo"):
                        artist = left.strip()
                        title = right.strip()
            cand_thumb = str(j.get("thumbnail_url") or "").strip()
            if cand_thumb.startswith(("http://", "https://")):
                thumb = cand_thumb
    except Exception:
        pass

    meta = {
        "track_uri": f"ytmusic:track:{vid}",
        "track_url": canon_url,
        "title": title,
        "artist": artist,
        "album": "",
        "album_art": thumb,
        "duration_ms": 0,
        "source_kind": "ytmusic",
        "source_label": "YouTube Music" if is_ytm else "YouTube",
        "authoritative": False,
    }
    _cache_put_meta(canon_url, meta)
    return dict(meta)


def _extract_soundcloud_meta(url: str) -> Optional[dict[str, Any]]:
    canon_url = _sanitize_track_url(url)
    if not canon_url:
        return None
    with _cache_lock:
        cached = _meta_cache.get(canon_url)
        if cached:
            return dict(cached)
    try:
        r = requests.get(
            "https://soundcloud.com/oembed",
            params={"format": "json", "url": canon_url},
            headers=_HTTP_HEADERS,
            timeout=3.5,
        )
        if not r.ok:
            return None
        j = r.json() or {}
        thumb = str(j.get("thumbnail_url") or "").strip()
        if not thumb.startswith(("http://", "https://")):
            thumb = ""
        title = str(j.get("title") or "").strip()
        artist = str(j.get("author_name") or "").strip()
        if not title and not thumb:
            return None
        meta = {
            "track_uri": "",
            "track_url": canon_url,
            "title": title,
            "artist": artist,
            "album": "",
            "album_art": thumb,
            "duration_ms": 0,
            "source_kind": "browser",
            "source_label": "SoundCloud",
            "authoritative": False,
        }
        _cache_put_meta(canon_url, meta)
        return dict(meta)
    except Exception:
        return None


def _extract_deezer_meta(track_id: str) -> Optional[dict[str, Any]]:
    canon_url = f"https://www.deezer.com/track/{track_id}"
    with _cache_lock:
        cached = _meta_cache.get(canon_url)
        if cached:
            return dict(cached)
    try:
        r = requests.get(f"https://api.deezer.com/track/{track_id}", headers=_HTTP_HEADERS, timeout=3.5)
        if not r.ok:
            return None
        j = r.json() or {}
        if j.get("error"):
            return None
        alb = j.get("album") or {}
        cover = str(alb.get("cover_xl") or alb.get("cover_big") or alb.get("cover_medium") or "").strip()
        title = str(j.get("title") or "").strip()
        artist = str((j.get("artist") or {}).get("name") or "").strip()
        link = _sanitize_track_url(str(j.get("link") or canon_url)) or canon_url
        dur_ms = max(0, int(j.get("duration") or 0) * 1000)
        if not title and not cover:
            return None
        meta = {
            "track_uri": f"deezer:track:{track_id}",
            "track_url": link,
            "title": title,
            "artist": artist,
            "album": str(alb.get("title") or "").strip(),
            "album_art": cover if cover.startswith(("http://", "https://")) else "",
            "duration_ms": dur_ms,
            "source_kind": "smtc",
            "source_label": "Deezer",
            "authoritative": bool(title and artist),
        }
        _cache_put_meta(canon_url, meta)
        return dict(meta)
    except Exception:
        return None


def _extract_apple_meta(song_id: str) -> Optional[dict[str, Any]]:
    cache_key = f"https://music.apple.com/song/{song_id}"
    with _cache_lock:
        cached = _meta_cache.get(cache_key)
        if cached:
            return dict(cached)
    try:
        r = requests.get(
            "https://itunes.apple.com/lookup",
            params={"id": song_id},
            headers=_HTTP_HEADERS,
            timeout=3.5,
        )
        if not r.ok:
            return None
        results = r.json().get("results") or []
        item = next(
            (x for x in results if isinstance(x, dict) and x.get("wrapperType") == "track"),
            results[0] if results and isinstance(results[0], dict) else None,
        )
        if not item:
            return None
        title = str(item.get("trackName") or "").strip()
        artist = str(item.get("artistName") or "").strip()
        album = str(item.get("collectionName") or "").strip()
        art100 = str(item.get("artworkUrl100") or "").strip()
        art = art100.replace("100x100bb", "512x512bb") if art100 else ""
        link = _sanitize_track_url(str(item.get("trackViewUrl") or "")) or cache_key
        dur_ms = max(0, int(item.get("trackTimeMillis") or 0))
        if not title and not art:
            return None
        meta = {
            "track_uri": f"apple:track:{song_id}",
            "track_url": link,
            "title": title,
            "artist": artist,
            "album": album,
            "album_art": art if art.startswith(("http://", "https://")) else "",
            "duration_ms": dur_ms,
            "source_kind": "smtc",
            "source_label": "Apple Music",
            "authoritative": bool(title and artist),
        }
        _cache_put_meta(cache_key, meta)
        return dict(meta)
    except Exception:
        return None


def extract_metadata_from_url(
    url: str,
    *,
    hint_title: str = "",
    hint_artist: str = "",
    hint_album: str = "",
    hint_source_label: str = "",
) -> Optional[dict[str, Any]]:
    raw = str(url or "").strip()
    if not raw:
        return None
    if not raw.startswith(("http://", "https://")):
        raw = f"https://{raw}"
    low = raw.lower()

    m_sp = _SPOTIFY_URL_RE.search(raw)
    if m_sp:
        kind, sid = m_sp.group(1).lower(), m_sp.group(2)
        if kind == "track":
            return _extract_spotify_track(sid)
        if kind in ("playlist", "album", "artist"):
            tlist = _fetch_spotify_tracklist(kind, sid)
            tid = _match_tracklist_entry(tlist, hint_title, hint_artist)
            if tid:
                return _extract_spotify_track(tid)
        return None

    if any(h in low for h in ("music.youtube.com", "youtube.com", "youtu.be")):
        return _extract_youtube_meta(raw, hint_source_label=hint_source_label)

    if "soundcloud.com" in low:
        clean_u, is_direct = classify_music_url(raw)
        if is_direct and clean_u:
            return _extract_soundcloud_meta(clean_u)
        return None

    m_dz = _DEEZER_TRACK_RE.search(raw)
    if m_dz:
        return _extract_deezer_meta(m_dz.group(1))

    if "music.apple.com" in low:
        try:
            qs = parse_qs(urlsplit(raw).query)
            song_id = (qs.get("i") or [""])[0].strip()
        except Exception:
            song_id = ""
        if not song_id:
            m_am = _APPLE_SONG_RE.search(raw)
            if m_am:
                song_id = m_am.group(1)
        if song_id and song_id.isdigit():
            return _extract_apple_meta(song_id)

    return None

