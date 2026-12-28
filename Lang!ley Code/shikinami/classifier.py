from __future__ import annotations

import re
from typing import Optional

PLATFORM_GROUPS: tuple[tuple[str, str, str], ...] = (
    ("youtube", "YouTube Videos", "Normal videos, vlogs, podcasts & reviews"),
    ("netflix", "Netflix", "Movies, series & documentaries (App / Web)"),
    ("twitch", "Twitch & Kick", "Livestreams & VODs"),
    ("anime", "Anime Sites", "Crunchyroll, Bilibili, HiAnime, AniWatch, 9anime"),
    ("streaming", "Other Streaming", "Disney+, Prime Video, Hulu, Max, Apple TV+, Vimeo"),
    ("local", "Local Players", "VLC, MPV, MPC-HC/BE, PotPlayer, Plex, Jellyfin, Media Player"),
)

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

_DESKTOP_VIDEO_APPS: tuple[tuple[str, str, str], ...] = (
    ("netflix", "Netflix", "netflix"),
    ("disneyplus", "Disney+", "streaming"),
    ("disney+", "Disney+", "streaming"),
    ("primevideo", "Prime Video", "streaming"),
    ("amazonvideo", "Prime Video", "streaming"),
    ("crunchyroll", "Crunchyroll", "anime"),
    ("twitch", "Twitch", "twitch"),
    ("vlc", "VLC", "local"),
    ("mpv", "MPV", "local"),
    ("mpc-hc", "MPC-HC", "local"),
    ("mpc-be", "MPC-BE", "local"),
    ("potplayer", "PotPlayer", "local"),
    ("zunevideo", "Media Player", "local"),
    ("plex", "Plex", "local"),
    ("jellyfin", "Jellyfin", "local"),
    ("kodi", "Kodi", "local"),
)

_STRONG_NON_MUSIC_RE = re.compile(
    r"(?i)\b(?:"
    r"podcast|review|unboxing|tutorial|gameplay|playthrough|walkthrough|"
    r"react|reacts|reaction|trailer|teaser|interview|documentary|explained|"
    r"vlog|tier\s*list|speedrun|let'?s\s*play|challenge|"
    r"behind\s+the\s+scenes|making\s+of|breakdown|analysis"
    r")\b"
)

_MUSIC_CUE_RE = re.compile(
    r"(?i)(?:"
    r"\bofficial\s+(?:music\s+|lyric\s+)?video\b|"
    r"\bofficial\s+audio\b|"
    r"\blyric\s+video\b|"
    r"[\(\[【〖]\s*lyrics?\s*[\)\]】〗]|"
    r"\bmusic\s+video\b|"
    r"[\(\[【〖]\s*mv\s*[\)\]】〗]|"
    r"\b(?:amv|gmv|mmv|nightcore|visualizer|audio\s+only)\b|"
    r"\bslowed\s*\+\s*reverb\b|"
    r"\bfull\s+ver\.?\b|"
    r"\btv\s+size\b|"
    r"\bost\b|"
    r"\btheme\s+song\b|"
    r"\b(?:feat\.|ft\.|prod\.|remix)\b|"
    r"\bacoustic\s+ver\.?\b|"
    r"\blive\s+performance\b"
    r")"
)

_MUSIC_SERVICE_MARKERS: tuple[str, ...] = (
    "spotify",
    "youtube music",
    "soundcloud",
    "apple music",
    "tidal",
    "deezer",
    "amazon music",
    "bandcamp",
    "qobuz",
    "pandora",
    "audiomack",
)

_VIDEO_SITE_MARKERS: tuple[tuple[str, str, str], ...] = (
    ("netflix", "Netflix", "netflix"),
    ("crunchyroll", "Crunchyroll", "anime"),
    ("disney+", "Disney+", "streaming"),
    ("disney plus", "Disney+", "streaming"),
    ("prime video", "Prime Video", "streaming"),
    ("hulu", "Hulu", "streaming"),
    ("apple tv", "Apple TV+", "streaming"),
    ("paramount+", "Paramount+", "streaming"),
    ("peacock", "Peacock", "streaming"),
    ("bilibili", "Bilibili", "anime"),
    ("hianime", "HiAnime", "anime"),
    ("aniwatch", "AniWatch", "anime"),
    ("9anime", "9anime", "anime"),
    ("twitch", "Twitch", "twitch"),
    ("kick", "Kick", "twitch"),
    ("plex", "Plex", "local"),
    ("jellyfin", "Jellyfin", "local"),
    ("vimeo", "Vimeo", "streaming"),
    ("dailymotion", "Dailymotion", "streaming"),
    ("max.com", "Max", "streaming"),
    (" - max", "Max", "streaming"),
    ("- youtube", "YouTube", "youtube"),
)

_NOTIF_PREFIX_RE = re.compile(r"^\(\d+\)\s*")
_BROWSER_SUFFIX_RE = re.compile(
    r"\s+[-—–]\s+(?:Google Chrome|Microsoft\s*Edge|Mozilla Firefox|Brave|Opera(?: GX)?|Vivaldi|Arc|Zen(?: Browser)?|Waterfox|Floorp|Chromium)\s*$",
    re.I,
)
_SERVICE_SUFFIX_PATTERNS: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"\s+[-—–|]\s+Netflix\s*$", re.I), "Netflix", "netflix"),
    (re.compile(r"\s+[-—–|]\s+Crunchyroll\s*$", re.I), "Crunchyroll", "anime"),
    (re.compile(r"\s+[-—–|]\s+Disney\+\s*$", re.I), "Disney+", "streaming"),
    (re.compile(r"\s+[-—–|]\s+Disney Plus\s*$", re.I), "Disney+", "streaming"),
    (re.compile(r"\s+[-—–|]\s+Prime Video\s*$", re.I), "Prime Video", "streaming"),
    (re.compile(r"\s+[-—–|]\s+Twitch\s*$", re.I), "Twitch", "twitch"),
    (re.compile(r"\s+[-—–|]\s+Kick\s*$", re.I), "Kick", "twitch"),
    (re.compile(r"\s+[-—–|]\s+VLC media player\s*$", re.I), "VLC", "local"),
    (re.compile(r"\s+[-—–|]\s+mpv\s*$", re.I), "MPV", "local"),
    (re.compile(r"\s+[-—–|]\s+MPC-(?:HC|BE)\s*$", re.I), "MPC-HC", "local"),
    (re.compile(r"\s+[-—–|]\s+PotPlayer\s*$", re.I), "PotPlayer", "local"),
    (re.compile(r"\s+[-—–|]\s+Hulu\s*$", re.I), "Hulu", "streaming"),
    (re.compile(r"\s+[-—–|]\s+Max\s*$", re.I), "Max", "streaming"),
    (re.compile(r"\s+[-—–|]\s+Apple TV\+?\s*$", re.I), "Apple TV+", "streaming"),
    (re.compile(r"\s+[-—–|]\s+Paramount\+\s*$", re.I), "Paramount+", "streaming"),
    (re.compile(r"\s+[-—–|]\s+Peacock\s*$", re.I), "Peacock", "streaming"),
    (re.compile(r"\s+[-—–|]\s+Bilibili\s*$", re.I), "Bilibili", "anime"),
    (re.compile(r"\s+[-—–|]\s+HiAnime\s*$", re.I), "HiAnime", "anime"),
    (re.compile(r"\s+[-—–|]\s+AniWatch\s*$", re.I), "AniWatch", "anime"),
    (re.compile(r"\s+[-—–|]\s+9anime\s*$", re.I), "9anime", "anime"),
    (re.compile(r"\s+[-—–|]\s+Plex\s*$", re.I), "Plex", "local"),
    (re.compile(r"\s+[-—–|]\s+Jellyfin\s*$", re.I), "Jellyfin", "local"),
    (re.compile(r"\s+[-—–|]\s+Vimeo\s*$", re.I), "Vimeo", "streaming"),
    (re.compile(r"\s+[-—–|]\s+Dailymotion\s*$", re.I), "Dailymotion", "streaming"),
)

_IGNORED_TITLES = frozenset({
    "",
    "home",
    "browse",
    "netflix",
    "youtube",
    "youtube music",
    "twitch",
    "kick",
    "crunchyroll",
    "disney+",
    "disney plus",
    "prime video",
    "hulu",
    "max",
    "apple tv",
    "apple tv+",
    "paramount+",
    "peacock",
    "bilibili",
    "hianime",
    "aniwatch",
    "9anime",
    "plex",
    "jellyfin",
    "vimeo",
    "dailymotion",
    "vlc",
    "vlc media player",
    "mpv",
    "mpc-hc",
    "mpc-be",
    "potplayer",
    "search",
    "discover",
    "following",
    "directory",
    "my list",
    "watch",
    "videos",
    "new tab",
    "settings",
    "account",
    "profiles",
    "sign in",
    "login",
    "who's watching?",
})


def is_youtube_music_video(title: str, artist: str = "", album: str = "") -> bool:
    t = (title or "").strip()
    a = (artist or "").strip()
    alb = (album or "").strip()
    a_low = a.lower()

    if a_low.endswith(" - topic") or a_low.replace(" ", "").endswith("vevo"):
        return True
    if alb:
        return True
    if _STRONG_NON_MUSIC_RE.search(t):
        return False
    return bool(_MUSIC_CUE_RE.search(t))


def classify_video_app_id(app_id: str) -> tuple[bool, str, str, str]:
    low = (app_id or "").lower()
    for key, label, group in _DESKTOP_VIDEO_APPS:
        if key in low:
            return True, "video", label, group
    for key, browser_name in _BROWSER_HINTS.items():
        if key in low:
            return True, "browser", f"Browser · {browser_name}", "streaming"
    return False, "", "", ""


def _is_spotify_bullet_tab(win_t: str, t_low: str, a_low: str, alb_str: str) -> bool:
    if " • " not in win_t and " · " not in win_t:
        return False
    w_low = win_t.lower()
    if any(m in w_low for m in ("netflix", "twitch", "kick", "crunchyroll", "disney+", "prime video", "youtube")):
        return False
    title_probe = " ".join(t_low.split()[:4]).strip()
    primary_artist = a_low
    for sep in (",", "&", "/"):
        if sep in primary_artist:
            primary_artist = primary_artist.split(sep, 1)[0]
    first_artist = " ".join(primary_artist.split()[:2]).strip()
    title_hit = bool(
        t_low
        and (
            f"{t_low} •" in w_low
            or f"{t_low} ·" in w_low
            or (len(title_probe) >= 3 and title_probe in w_low)
        )
    )
    artist_hit = bool((first_artist and first_artist in w_low) or alb_str)
    return title_hit and artist_hit


def _match_video_marker(w_low: str) -> Optional[tuple[str, str]]:
    if "youtube music" in w_low:
        return None
    for marker, service, group in _VIDEO_SITE_MARKERS:
        if marker in w_low:
            if marker == "kick":
                if not re.search(r"\bkick(?:\.com|\s|$)", w_low):
                    continue
            return service, group
    return None


def _is_pure_music_marker(w_low: str) -> bool:
    return any(m in w_low for m in _MUSIC_SERVICE_MARKERS)


def identify_browser_video_service(
    browser_hint: str,
    raw_title: str,
    raw_artist: str,
    raw_album: str = "",
    *,
    window_titles: Optional[list[str]] = None,
    last_confirmed: tuple[str, str] = ("", ""),
) -> tuple[str, str]:
    t_str = (raw_title or "").strip()
    a_str = (raw_artist or "").strip()
    alb_str = (raw_album or "").strip()
    t_low = t_str.lower()
    a_low = a_str.lower()

    if a_low.endswith(" - topic") or a_low.replace(" ", "").endswith("vevo"):
        return "", ""
    if a_low in ("spotify", "youtube music", "soundcloud", "apple music", "tidal", "deezer"):
        return "", ""
    for suf in (" | Spotify", " - Spotify", " - YouTube Music", " on SoundCloud", " - Apple Music", " - TIDAL", " - Deezer", " | Bandcamp"):
        if t_str.endswith(suf):
            return "", ""

    if t_str.endswith(" - YouTube"):
        clean_t = t_str[: -len(" - YouTube")].strip()
        if is_youtube_music_video(clean_t, a_str, alb_str):
            return "", ""
        return "YouTube", "youtube"
    if a_low == "youtube":
        if is_youtube_music_video(t_str, "", alb_str):
            return "", ""
        return "YouTube", "youtube"
    if a_low == "twitch":
        return "Twitch", "twitch"
    if a_low == "netflix":
        return "Netflix", "netflix"
    if a_low == "crunchyroll":
        return "Crunchyroll", "anime"

    for pat, service, group in _SERVICE_SUFFIX_PATTERNS:
        if pat.search(t_str):
            return service, group

    titles = window_titles if window_titles is not None else []
    hint_low = (browser_hint or "").lower()
    browser_names = ("chrome", "edge", "firefox", "brave", "opera", "vivaldi", "arc", "zen", "waterfox", "floorp")
    title_probe = " ".join(t_low.split()[:4]).strip()
    artist_probe = " ".join(a_low.split()[:2]).strip()

    matched_title_video: Optional[tuple[str, str]] = None
    matched_title_rejected = False
    matched_artist_video: Optional[tuple[str, str]] = None
    any_hint_video: Optional[tuple[str, str]] = None

    for win_t in titles:
        w_low = win_t.lower()
        if _is_spotify_bullet_tab(win_t, t_low, a_low, alb_str):
            return "", ""

        is_browser_win = any(b in w_low for b in browser_names)
        hint_hit = bool(hint_low and hint_low in w_low)
        if not hint_hit and not is_browser_win:
            continue

        music_hit = _is_pure_music_marker(w_low)
        vid_hit = _match_video_marker(w_low)

        if title_probe and len(title_probe) >= 3 and title_probe in w_low:
            if vid_hit is not None and not music_hit:
                svc, grp = vid_hit
                if svc == "YouTube" and is_youtube_music_video(t_str, a_str, alb_str):
                    matched_title_rejected = True
                    continue
                matched_title_video = (svc, grp)
                break
            matched_title_rejected = True
            continue

        if (
            artist_probe
            and len(artist_probe) >= 3
            and artist_probe in w_low
            and vid_hit is not None
            and not music_hit
        ):
            if matched_artist_video is None or hint_hit:
                matched_artist_video = vid_hit

        if hint_hit and vid_hit is not None and not music_hit and any_hint_video is None:
            any_hint_video = vid_hit

    if matched_title_video is not None:
        return matched_title_video
    if matched_title_rejected:
        return "", ""
    if matched_artist_video is not None:
        svc, grp = matched_artist_video
        if svc == "YouTube" and is_youtube_music_video(t_str, a_str, alb_str):
            return "", ""
        return svc, grp
    if last_confirmed[0] and t_str:
        svc, grp = last_confirmed
        if svc == "YouTube" and is_youtube_music_video(t_str, a_str, alb_str):
            return "", ""
        return svc, grp
    if any_hint_video is not None and t_str:
        svc, grp = any_hint_video
        if svc == "YouTube" and is_youtube_music_video(t_str, a_str, alb_str):
            return "", ""
        return svc, grp
    return "", ""


def _strip_window_chrome(title: str) -> str:
    s = (title or "").strip()
    s = _NOTIF_PREFIX_RE.sub("", s).strip()
    s = _BROWSER_SUFFIX_RE.sub("", s).strip()
    return s


def _is_ignored_title(title: str) -> bool:
    low = (title or "").strip().lower()
    if low in _IGNORED_TITLES or len(low) < 2:
        return True
    if low.startswith(("watch ", "browse ", "search ", "home ")) and len(low) < 12:
        return True
    return False


def detect_video_from_window_titles(
    window_titles: list[str],
) -> Optional[tuple[str, str, str, str]]:
    for raw in window_titles:
        clean = _strip_window_chrome(raw)
        if not clean:
            continue
        low = clean.lower()
        if _is_pure_music_marker(low):
            continue
        for pat, service, group in _SERVICE_SUFFIX_PATTERNS:
            m = pat.search(clean)
            if not m:
                continue
            body = clean[: m.start()].strip()
            if _is_ignored_title(body):
                continue
            creator = ""
            if service == "Twitch":
                creator = body
                title = f"{body}'s Stream"
                return title, creator, service, group
            if service == "Crunchyroll" and " - Watch on Crunchyroll" in clean:
                body = clean.split(" - Watch on Crunchyroll", 1)[0].strip()
            if service == "Netflix" and body.lower().startswith("watch "):
                body = body[6:].strip()
            if _is_ignored_title(body):
                continue
            return body, creator, service, group

        if "watch on crunchyroll" in low:
            body = re.sub(r"(?i)\s*[-—–|]\s*watch on crunchyroll.*$", "", clean).strip()
            if not _is_ignored_title(body):
                return body, "", "Crunchyroll", "anime"

        if low.startswith("netflix - ") or low.startswith("netflix — "):
            body = clean.split(" ", 2)[2].strip()
            if not _is_ignored_title(body):
                return body, "", "Netflix", "netflix"

    return None

