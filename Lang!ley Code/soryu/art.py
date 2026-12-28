from __future__ import annotations

import hashlib
import io
import json
import re
import threading
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote, quote_plus, urlsplit, urlunsplit

import requests
from PIL import Image

from .lyrics import clean_artist, clean_title, extract_song_candidates, is_likely_uploader_channel, split_artists

_YT_ID_PATTERNS = (
    re.compile(r"[?&]v=([A-Za-z0-9_-]{11})"),
    re.compile(r"youtu\.be/([A-Za-z0-9_-]{11})"),
    re.compile(r"/shorts/([A-Za-z0-9_-]{11})"),
)
_SPOTIFY_URI_RE = re.compile(r"spotify:track:([A-Za-z0-9]{22})")
_SPOTIFY_URL_RE = re.compile(r"open\.spotify\.com/track/([A-Za-z0-9]{22})")
_YT_SEARCH_VID_RE = re.compile(r'"videoId"\s*:\s*"([A-Za-z0-9_-]{11})"')
_GENIUS_SKIP_ARTISTS = (
    "genius romanizations",
    "genius translations",
    "genius english translations",
)
_MAX_RESOLVED_CACHE = 500
_MAX_DISCORD_URL_LEN = 256
_HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/html, image/*;q=0.8",
}
_YT_CONSENT_COOKIES = {
    "CONSENT": "PENDING+987",
    "SOCS": "CAI",
}


def is_spotify_art_url(url: str) -> bool:
    if not url or not url.startswith(("http://", "https://")):
        return False
    low = url.lower()
    return ("i.scdn.co" in low) or ("spotifycdn.com" in low)


def is_youtube_art_url(url: str) -> bool:
    if not url or not url.startswith(("http://", "https://")):
        return False
    low = url.lower()
    return ("ytimg.com" in low) or ("yt3.ggpht.com" in low) or ("googleusercontent.com" in low)


def _is_usable_genius_art(url: str) -> bool:
    if not url or not url.startswith("https://"):
        return False
    low = url.lower()
    if "default_cover_image" in low or "default_avatar" in low:
        return False
    return True


def _sanitize_track_url(url: str) -> str:
    u = str(url or "").strip()
    if not u or not u.startswith(("http://", "https://")):
        return ""
    if len(u) <= _MAX_DISCORD_URL_LEN:
        return u
    try:
        parts = urlsplit(u)
        stripped = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
        if len(stripped) <= _MAX_DISCORD_URL_LEN:
            return stripped
    except Exception:
        pass
    return ""


def build_fallback_track_url(
    artist: str,
    title: str,
    source_label: str = "",
    uri: str = "",
) -> str:
    t = clean_title(title) or str(title or "").strip()
    a = clean_artist(artist) or str(artist or "").strip()
    q = f"{a} {t}".strip() if (a and t) else (t or a)
    if not q:
        return ""
    src_low = f"{uri} {source_label}".lower()
    if "youtube music" in src_low or "ytmusic" in src_low:
        url = f"https://music.youtube.com/search?q={quote_plus(q)}"
    elif "youtube" in src_low:
        url = f"https://www.youtube.com/results?search_query={quote_plus(q)}"
    elif "apple" in src_low or "itunes" in src_low:
        url = f"https://music.apple.com/search?term={quote_plus(q)}"
    elif "soundcloud" in src_low:
        url = f"https://soundcloud.com/search?q={quote_plus(q)}"
    elif "deezer" in src_low:
        url = f"https://www.deezer.com/search/{quote(q, safe='')}"
    else:
        url = f"https://open.spotify.com/search/{quote(q, safe='')}"
    return _sanitize_track_url(url)


def _fold_text(text: str) -> str:
    s = str(text or "")
    if not s:
        return ""
    s = (
        s.replace("\u2019", "'")
        .replace("\u2018", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2013", "-")
        .replace("\u2014", "-")
        .replace("\u00df", "ss")
        .replace("\u1e9e", "ss")
        .replace("&", " and ")
    )
    decomposed = unicodedata.normalize("NFKD", s)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", stripped).strip().lower()


def _extract_spotify_url(uri: str = "", track_url: str = "") -> str:
    if uri:
        m = _SPOTIFY_URI_RE.search(uri)
        if m:
            return f"https://open.spotify.com/track/{m.group(1)}"
    if track_url:
        m = _SPOTIFY_URL_RE.search(track_url)
        if m:
            return f"https://open.spotify.com/track/{m.group(1)}"
    return ""


def _image_signature(img: Image.Image) -> tuple[int, tuple[int, ...]]:
    rgb = img.convert("RGB")
    w, h = rgb.size
    if w != h and w > 0 and h > 0:
        side = min(w, h)
        x0 = (w - side) // 2
        y0 = (h - side) // 2
        rgb = rgb.crop((x0, y0, x0 + side, y0 + side))

    gray = rgb.resize((9, 8), Image.Resampling.BILINEAR).convert("L")
    px = list(gray.getdata())
    bits = 0
    for y in range(8):
        row_off = y * 9
        for x in range(8):
            bits = (bits << 1) | (1 if px[row_off + x] > px[row_off + x + 1] else 0)

    small_rgb = rgb.resize((4, 4), Image.Resampling.BILINEAR)
    means: list[int] = []
    for r, g, b in small_rgb.getdata():
        means.extend((r, g, b))
    return bits, tuple(means)


def _visual_distance(sig_a: tuple[int, tuple[int, ...]], sig_b: tuple[int, tuple[int, ...]]) -> float:
    hamming = (sig_a[0] ^ sig_b[0]).bit_count()
    rgb_norm = (sum(abs(a - b) for a, b in zip(sig_a[1], sig_b[1])) / max(1, len(sig_a[1]))) / 255.0
    weighted = 0.55 * (hamming / 64.0) + 0.45 * rgb_norm
    return max(rgb_norm, weighted)


def _safe_phrase_match(a: str, b: str) -> bool:
    if not a or not b:
        return False
    if a == b:
        return True
    short, long = (a, b) if len(a) <= len(b) else (b, a)
    if len(short) < 4:
        return False
    if (len(short) / len(long)) < 0.45:
        return False
    return bool(re.search(rf"(?<!\w){re.escape(short)}(?!\w)", long))


def _strict_meta_match(
    exp_artist: str,
    exp_title: str,
    cand_artist: str,
    cand_title: str,
) -> tuple[bool, int]:
    ct_low = _fold_text(clean_title(exp_title))
    pt_low = _fold_text(clean_title(cand_title))
    ct_toks = _art_tokens(exp_title)
    pt_toks = _art_tokens(cand_title)

    title_sub = _safe_phrase_match(ct_low, pt_low)
    title_ov = (len(ct_toks & pt_toks) / len(ct_toks)) if ct_toks else 0.0
    rev_ov = (len(ct_toks & pt_toks) / len(pt_toks)) if pt_toks else 0.0
    if not title_sub and not (title_ov >= 0.6 and rev_ov >= 0.5):
        return False, 0

    score = 4 if (ct_low and ct_low == pt_low) else (3 if title_sub else 2)
    clean_exp_art = clean_artist(exp_artist)
    if clean_exp_art and not is_likely_uploader_channel(clean_exp_art):
        exp_parts = split_artists(clean_exp_art)
        ca_low = _fold_text(cand_artist)
        ca_toks = _art_tokens(cand_artist)
        art_hit = False
        for part in exp_parts:
            p_low = _fold_text(part)
            p_toks = _art_tokens(part)
            if p_low and (p_low == ca_low or _safe_phrase_match(p_low, ca_low)):
                art_hit = True
                break
            if p_toks and (len(p_toks & ca_toks) / len(p_toks)) >= 0.5:
                art_hit = True
                break
        if not art_hit:
            return False, 0
        score += 3
    return True, score


def _art_tokens(text: str) -> set[str]:
    clean = _fold_text(clean_title(text))
    toks = {tok for tok in re.findall(r"\w+", clean) if len(tok) >= 2}
    if not toks:
        toks = set(re.findall(r"\w+", clean))
    return toks


def extract_youtube_vid(uri: str = "", track_url: str = "") -> str:
    if uri and uri.startswith("ytmusic:track:"):
        cand = uri.split(":", 2)[2].strip()
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", cand):
            return cand
    if track_url:
        for pat in _YT_ID_PATTERNS:
            m = pat.search(track_url)
            if m:
                return m.group(1)
    return ""


def _youtube_watch_url(vid: str, source_label: str = "", uri: str = "") -> str:
    if not vid:
        return ""
    src_low = f"{uri} {source_label}".lower()
    if "youtube music" in src_low or "ytmusic" in src_low:
        return f"https://music.youtube.com/watch?v={vid}"
    return f"https://www.youtube.com/watch?v={vid}"


def search_youtube_video_id(query: str) -> str:
    q = (query or "").strip()
    if not q:
        return ""
    try:
        resp = requests.get(
            "https://www.youtube.com/results",
            params={"search_query": q},
            headers=_HTTP_HEADERS,
            cookies=_YT_CONSENT_COOKIES,
            timeout=3.2,
        )
        if resp.ok and resp.text:
            m = _YT_SEARCH_VID_RE.search(resp.text)
            if m:
                return m.group(1)
    except Exception:
        pass
    return ""


def _pick_source_track_url(
    source_label: str,
    uri: str,
    *,
    explicit_url: str = "",
    sp_url: str = "",
    yt_url: str = "",
    dz_url: str = "",
    it_url: str = "",
    sc_url: str = "",
) -> str:
    src_low = f"{uri} {source_label}".lower()
    if "spotify" in src_low:
        order = (sp_url, explicit_url, dz_url, it_url, yt_url, sc_url)
    elif "youtube" in src_low or "ytmusic" in src_low:
        order = (yt_url, explicit_url, sp_url, dz_url, it_url, sc_url)
    elif "apple" in src_low or "itunes" in src_low:
        order = (it_url, explicit_url, sp_url, dz_url, yt_url, sc_url)
    elif "deezer" in src_low:
        order = (dz_url, explicit_url, sp_url, it_url, yt_url, sc_url)
    elif "soundcloud" in src_low:
        order = (sc_url, explicit_url, sp_url, yt_url, dz_url, it_url)
    else:
        order = (explicit_url, sp_url, yt_url, dz_url, it_url, sc_url)
    for cand in order:
        clean = _sanitize_track_url(cand)
        if clean:
            return clean
    return ""


def _meta_cache_key(
    artist: str,
    title: str,
    album: str = "",
    uri: str = "",
    source_label: str = "",
) -> str:
    src_bucket = ""
    src_low = f"{uri} {source_label}".lower()
    if "spotify" in src_low:
        src_bucket = "spotify"
    elif "youtube music" in src_low or "ytmusic" in src_low:
        src_bucket = "ytmusic"
    elif "youtube" in src_low:
        src_bucket = "youtube"
    elif "apple" in src_low or "itunes" in src_low:
        src_bucket = "apple"
    elif "deezer" in src_low:
        src_bucket = "deezer"
    elif "soundcloud" in src_low:
        src_bucket = "soundcloud"
    return (
        f"{src_bucket}::{_fold_text(artist)}::{_fold_text(title)}::{_fold_text(album)}"
        f"::{uri if uri.startswith(('spotify:track:', 'ytmusic:track:')) else ''}"
    )


class ArtCache:
    def __init__(self, data_dir: Path):
        self.cache_dir = data_dir / ".artcache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._resolved_path = self.cache_dir / "resolved_art.json"
        self._resolved_cache: dict[str, tuple[str, str]] = {}
        self._lock = threading.Lock()
        self._load_resolved_cache()

    def _load_resolved_cache(self) -> None:
        if not self._resolved_path.is_file():
            return
        try:
            data = json.loads(self._resolved_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                loaded: dict[str, tuple[str, str]] = {}
                for k, v in data.items():
                    if isinstance(k, str) and isinstance(v, (list, tuple)) and len(v) >= 2:
                        art_u = str(v[0] or "").strip()
                        trk_u = _sanitize_track_url(str(v[1] or ""))
                        if art_u.startswith(("http://", "https://")):
                            loaded[k] = (art_u, trk_u)
                self._resolved_cache = loaded
        except Exception:
            self._resolved_cache = {}

    def _save_resolved_cache_locked(self) -> None:
        try:
            if len(self._resolved_cache) > _MAX_RESOLVED_CACHE:
                excess = len(self._resolved_cache) - _MAX_RESOLVED_CACHE
                for old_k in list(self._resolved_cache.keys())[:excess]:
                    self._resolved_cache.pop(old_k, None)
            payload = {k: [v[0], v[1]] for k, v in self._resolved_cache.items()}
            self._resolved_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def get_cached_art_and_url(
        self,
        artist: str,
        title: str,
        *,
        album: str = "",
        uri: str = "",
        source_label: str = "",
    ) -> tuple[str, str]:
        if not title and not artist:
            return "", ""
        key = _meta_cache_key(artist, title, album=album, uri=uri, source_label=source_label)
        with self._lock:
            hit = self._resolved_cache.get(key)
            return hit if hit else ("", "")

    def _store_resolved(self, key: str, art_url: str, track_url: str) -> None:
        if not art_url:
            return
        clean_url = _sanitize_track_url(track_url)
        with self._lock:
            self._resolved_cache.pop(key, None)
            self._resolved_cache[key] = (art_url, clean_url)
            self._save_resolved_cache_locked()

    def _path_for(self, key: str) -> Path:
        digest = hashlib.sha256(key.encode("utf-8", errors="ignore")).hexdigest()[:24]
        return self.cache_dir / f"{digest}.png"

    def _local_path_for(self, track_uri: str) -> Path:
        digest = hashlib.sha256(track_uri.encode("utf-8", errors="ignore")).hexdigest()[:24]
        return self.cache_dir / f"local_{digest}.png"

    def save_local_cover(self, track_uri: str, raw_bytes: Optional[bytes]) -> Optional[Path]:
        if not track_uri or not raw_bytes:
            return None
        try:
            raw = Image.open(io.BytesIO(raw_bytes)).convert("RGBA")
            raw.thumbnail((512, 512), Image.Resampling.LANCZOS)
            path = self._local_path_for(track_uri)
            raw.save(path, format="PNG")
            return path
        except Exception:
            return None

    def load_local_cover(self, track_uri: str) -> Optional[Image.Image]:
        if not track_uri:
            return None
        path = self._local_path_for(track_uri)
        if not path.is_file():
            return None
        try:
            return Image.open(path).convert("RGBA")
        except Exception:
            return None

    def _fetch_thumb_image(self, url: str) -> Optional[Image.Image]:
        return self._load_url_image(url)

    def _fetch_oembed_thumb(self, endpoint: str, params: dict[str, str]) -> str:
        try:
            resp = requests.get(endpoint, params=params, headers=_HTTP_HEADERS, timeout=3.0)
            if resp.ok:
                thumb = str((resp.json() or {}).get("thumbnail_url") or "").strip()
                if thumb.startswith(("http://", "https://")):
                    return thumb
        except Exception:
            pass
        return ""

    def _fetch_itunes_art(
        self,
        artist: str,
        title: str,
        album: str = "",
    ) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
        clean_a = clean_artist(artist)
        clean_t = clean_title(title)
        parts = split_artists(clean_a)
        primary = parts[0] if parts else clean_a
        queries: list[str] = []

        def _add_q(term: str) -> None:
            t = term.strip()
            if t and t.lower() not in {q.lower() for q in queries}:
                queries.append(t)

        _add_q(f"{primary} {title}")
        _add_q(f"{clean_a} {title}")
        if len(parts) > 1:
            _add_q(f"{parts[1]} {title}")
        if album:
            _add_q(f"{clean_t or title} {album}")
        if not queries:
            return [], []

        alb_low = _fold_text(album)
        strict_scored: list[tuple[tuple[int, int], str, str]] = []
        relaxed_pairs: list[tuple[str, str]] = []
        seen_art: set[str] = set()

        for term in queries[:3]:
            try:
                resp = requests.get(
                    "https://itunes.apple.com/search",
                    params={"term": term, "entity": "song", "limit": 6},
                    headers=_HTTP_HEADERS,
                    timeout=3.0,
                )
                if not resp.ok:
                    continue
                results = resp.json().get("results") or []
                for item in results:
                    art100 = str(item.get("artworkUrl100") or "").strip()
                    if not art100:
                        continue
                    art_url = art100.replace("100x100bb", "512x512bb")
                    link_url = _sanitize_track_url(str(item.get("trackViewUrl") or ""))
                    ok, score = _strict_meta_match(
                        artist,
                        title,
                        str(item.get("artistName") or ""),
                        str(item.get("trackName") or ""),
                    )
                    if ok:
                        c_name = _fold_text(str(item.get("collectionName") or ""))
                        s_alb = 1 if (alb_low and (alb_low in c_name or c_name in alb_low)) else 0
                        strict_scored.append(((s_alb, score), art_url, link_url))
                    elif art_url not in seen_art and len(relaxed_pairs) < 3:
                        seen_art.add(art_url)
                        relaxed_pairs.append((art_url, link_url))
                if any(rank[0] == 1 for rank, _a, _l in strict_scored):
                    break
            except Exception:
                continue

        if not strict_scored and album:
            alb_q = f"{primary} {album}".strip() if primary else album.strip()
            try:
                resp = requests.get(
                    "https://itunes.apple.com/search",
                    params={"term": alb_q, "entity": "album", "limit": 4},
                    headers=_HTTP_HEADERS,
                    timeout=3.0,
                )
                if resp.ok:
                    for item in resp.json().get("results") or []:
                        art100 = str(item.get("artworkUrl100") or "").strip()
                        if not art100:
                            continue
                        art_url = art100.replace("100x100bb", "512x512bb")
                        link_url = _sanitize_track_url(str(item.get("collectionViewUrl") or ""))
                        c_name = _fold_text(str(item.get("collectionName") or ""))
                        if alb_low and (alb_low == c_name or alb_low in c_name or c_name in alb_low):
                            strict_scored.append(((1, 3), art_url, link_url))
                        elif art_url not in seen_art and len(relaxed_pairs) < 3:
                            seen_art.add(art_url)
                            relaxed_pairs.append((art_url, link_url))
            except Exception:
                pass

        strict_scored.sort(key=lambda x: x[0], reverse=True)
        strict_pairs: list[tuple[str, str]] = []
        strict_seen: set[str] = set()
        for _rank, art_url, link_url in strict_scored:
            if art_url not in strict_seen:
                strict_seen.add(art_url)
                strict_pairs.append((art_url, link_url))
        return strict_pairs[:3], relaxed_pairs[:3]

    def _fetch_deezer_art(
        self,
        artist: str,
        title: str,
        album: str = "",
    ) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
        clean_a = clean_artist(artist)
        clean_t = clean_title(title)
        parts = split_artists(clean_a)
        primary = parts[0] if parts else clean_a
        queries: list[str] = []

        def _add_q(q: str) -> None:
            qq = q.strip()
            if qq and qq.lower() not in {x.lower() for x in queries}:
                queries.append(qq)

        if primary and clean_t:
            _add_q(f'artist:"{primary}" track:"{clean_t}"')
            _add_q(f"{primary} {clean_t}")
        elif clean_t:
            _add_q(clean_t)
        if len(parts) > 1 and clean_t:
            _add_q(f"{parts[1]} {clean_t}")
        if album and clean_t:
            _add_q(f"{clean_t} {album}")

        alb_low = _fold_text(album)
        strict_scored: list[tuple[tuple[int, int], str, str]] = []
        relaxed_pairs: list[tuple[str, str]] = []
        seen_art: set[str] = set()

        for q in queries[:3]:
            try:
                resp = requests.get(
                    "https://api.deezer.com/search",
                    params={"q": q, "limit": 6},
                    headers=_HTTP_HEADERS,
                    timeout=3.0,
                )
                if not resp.ok:
                    continue
                for item in resp.json().get("data") or []:
                    cand_a = str((item.get("artist") or {}).get("name") or "")
                    cand_t = str(item.get("title") or "")
                    alb = item.get("album") or {}
                    cand_url = str(
                        alb.get("cover_xl")
                        or alb.get("cover_big")
                        or alb.get("cover_medium")
                        or ""
                    ).strip()
                    if not cand_url.startswith("https://"):
                        continue
                    link_url = _sanitize_track_url(str(item.get("link") or ""))
                    ok, score = _strict_meta_match(artist, title, cand_a, cand_t)
                    if ok:
                        alb_title = _fold_text(str(alb.get("title") or ""))
                        s_alb = 1 if (alb_low and (alb_low in alb_title or alb_title in alb_low)) else 0
                        strict_scored.append(((s_alb, score), cand_url, link_url))
                    elif cand_url not in seen_art and len(relaxed_pairs) < 3:
                        seen_art.add(cand_url)
                        relaxed_pairs.append((cand_url, link_url))
                if strict_scored:
                    break
            except Exception:
                continue

        strict_scored.sort(key=lambda x: x[0], reverse=True)
        strict_pairs: list[tuple[str, str]] = []
        strict_seen: set[str] = set()
        for _rank, art_url, link_url in strict_scored:
            if art_url not in strict_seen:
                strict_seen.add(art_url)
                strict_pairs.append((art_url, link_url))
        return strict_pairs[:3], relaxed_pairs[:3]

    def _fetch_spotify_art(
        self,
        artist: str,
        title: str,
        *,
        uri: str = "",
        track_url: str = "",
        raw_title: str = "",
        raw_artist: str = "",
    ) -> dict[str, Any]:
        out: dict[str, Any] = {
            "spotify_art": "",
            "spotify_url": "",
            "genius_art": "",
            "media_urls": {"youtube": "", "soundcloud": ""},
        }

        sp_url = _extract_spotify_url(uri, track_url)
        if sp_url:
            out["spotify_url"] = sp_url
            url = self._fetch_oembed_thumb("https://open.spotify.com/oembed", {"url": sp_url})
            if url:
                out["spotify_art"] = url
                return out

        cands = extract_song_candidates(artist, title, raw_title=raw_title, raw_artist=raw_artist)
        parts = split_artists(clean_artist(artist))
        if parts and clean_title(title):
            prim_pair = (parts[0], clean_title(title))
            if (prim_pair[0].lower(), prim_pair[1].lower()) not in {
                (a.lower(), t.lower()) for a, t in cands
            }:
                cands.insert(0, prim_pair)
        if not cands:
            ca, ct = clean_artist(artist), clean_title(title)
            if ct:
                cands = [(ca, ct)]

        seen_song_ids: set[int] = set()
        best_genius_score = -1
        for ca, ct in cands[:3]:
            query = f"{ca} {ct}".strip()
            if not query:
                continue
            try:
                resp = requests.get(
                    "https://genius.com/api/search/song",
                    params={"per_page": 5, "q": query},
                    headers=_HTTP_HEADERS,
                    timeout=3.0,
                )
                if not resp.ok:
                    continue
                hits = ((resp.json().get("response") or {}).get("sections") or [{}])[0].get("hits") or []
            except Exception:
                continue

            scored: list[tuple[int, int, str]] = []
            for h in hits:
                res = h.get("result") or {}
                sid = res.get("id")
                if not isinstance(sid, int) or sid in seen_song_ids:
                    continue
                pa = str((res.get("primary_artist") or {}).get("name") or res.get("artist_names") or "")
                a_names = str(res.get("artist_names") or "")
                pa_low = f"{pa} {a_names}".lower()
                if any(skip in pa_low for skip in _GENIUS_SKIP_ARTISTS):
                    continue
                pt = str(res.get("title") or "")
                ok, score = _strict_meta_match(ca, ct, pa_low, pt)
                if not ok:
                    continue
                g_art = str(
                    res.get("song_art_image_thumbnail_url")
                    or res.get("song_art_image_url")
                    or ""
                ).strip()
                scored.append((score, sid, g_art))
                if _is_usable_genius_art(g_art) and score > best_genius_score:
                    best_genius_score = score
                    out["genius_art"] = g_art

            scored.sort(key=lambda x: x[0], reverse=True)
            for _score, sid, _g_art in scored[:2]:
                seen_song_ids.add(sid)
                try:
                    sr = requests.get(
                        f"https://genius.com/api/songs/{sid}",
                        headers=_HTTP_HEADERS,
                        timeout=3.0,
                    )
                    if not sr.ok:
                        continue
                    song = (sr.json().get("response") or {}).get("song") or {}
                    song_art = str(
                        song.get("song_art_image_thumbnail_url")
                        or song.get("song_art_image_url")
                        or ""
                    ).strip()
                    if not out["genius_art"] and _is_usable_genius_art(song_art):
                        out["genius_art"] = song_art

                    sp_ref = str(song.get("spotify_uuid") or "").strip()
                    for media in song.get("media") or []:
                        prov = str(media.get("provider") or "").lower()
                        m_url = str(media.get("url") or "").strip()
                        if not m_url:
                            continue
                        if prov == "spotify" and not sp_ref:
                            sp_ref = m_url
                        elif prov == "youtube" and not out["media_urls"]["youtube"]:
                            out["media_urls"]["youtube"] = m_url
                        elif prov == "soundcloud" and not out["media_urls"]["soundcloud"]:
                            out["media_urls"]["soundcloud"] = m_url

                    if sp_ref:
                        cand_sp_url = (
                            sp_ref
                            if sp_ref.startswith(("http://", "https://"))
                            else f"https://open.spotify.com/track/{sp_ref}"
                        )
                        cand_sp_url = _extract_spotify_url(track_url=cand_sp_url) or _sanitize_track_url(cand_sp_url)
                        if cand_sp_url and not out["spotify_url"]:
                            out["spotify_url"] = cand_sp_url
                        if cand_sp_url:
                            thumb = self._fetch_oembed_thumb(
                                "https://open.spotify.com/oembed", {"url": cand_sp_url}
                            )
                            if thumb:
                                out["spotify_art"] = thumb
                                return out
                except Exception:
                    continue
        return out

    def resolve_public_art_and_url(
        self,
        artist: str,
        title: str,
        *,
        album: str = "",
        uri: str = "",
        track_url: str = "",
        source_label: str = "",
        raw_title: str = "",
        raw_artist: str = "",
        existing_art: str = "",
        album_art_bytes: Optional[bytes] = None,
    ) -> tuple[str, str]:
        direct_sp = _extract_spotify_url(uri, track_url)
        if is_spotify_art_url(existing_art):
            if direct_sp:
                return existing_art, direct_sp
            if track_url:
                return existing_art, _sanitize_track_url(track_url)

        if direct_sp:
            url = self._fetch_oembed_thumb("https://open.spotify.com/oembed", {"url": direct_sp})
            if url:
                return url, direct_sp

        cache_key = _meta_cache_key(artist, title, album=album, uri=uri, source_label=source_label)
        with self._lock:
            cached = self._resolved_cache.get(cache_key)
        if cached and cached[0]:
            cached_art, cached_url = cached
            best_u = _sanitize_track_url(track_url or direct_sp or cached_url)
            if is_spotify_art_url(cached_art) or (not existing_art or existing_art == cached_art):
                if cached_url or not (title or artist):
                    return cached_art, best_u

        local_sig: Optional[tuple[int, tuple[int, ...]]] = None
        if album_art_bytes:
            try:
                local_img = Image.open(io.BytesIO(album_art_bytes))
                local_sig = _image_signature(local_img)
            except Exception:
                local_sig = None

        a = clean_artist(artist)
        t = clean_title(title)
        src_low = f"{uri} {source_label} {track_url}".lower()
        is_soundcloud = "soundcloud.com" in src_low

        sp_res: dict[str, Any] = {
            "spotify_art": "",
            "spotify_url": direct_sp,
            "genius_art": "",
            "media_urls": {"youtube": "", "soundcloud": ""},
        }
        dz_strict: list[tuple[str, str]] = []
        dz_relaxed: list[tuple[str, str]] = []
        it_strict: list[tuple[str, str]] = []
        it_relaxed: list[tuple[str, str]] = []

        with ThreadPoolExecutor(max_workers=3) as pool:
            f_sp = pool.submit(
                self._fetch_spotify_art,
                artist,
                title,
                uri=uri,
                track_url=track_url,
                raw_title=raw_title,
                raw_artist=raw_artist,
            )
            f_dz = pool.submit(self._fetch_deezer_art, a, t, album=album)
            f_it = pool.submit(self._fetch_itunes_art, a, t, album=album)
            try:
                sp_res = f_sp.result(timeout=8.0) or sp_res
            except Exception:
                pass
            try:
                dz_strict, dz_relaxed = f_dz.result(timeout=7.0)
            except Exception:
                pass
            try:
                it_strict, it_relaxed = f_it.result(timeout=7.0)
            except Exception:
                pass

        sp_art = str(sp_res.get("spotify_art") or "")
        sp_url = str(sp_res.get("spotify_url") or direct_sp or "")
        genius_art = str(sp_res.get("genius_art") or "")
        media_urls = sp_res.get("media_urls") or {}
        genius_yt_url = str(media_urls.get("youtube") or "")
        genius_sc_url = str(media_urls.get("soundcloud") or "")

        dz_url = next((lnk for _art, lnk in dz_strict if lnk), "")
        it_url = next((lnk for _art, lnk in it_strict if lnk), "")
        yt_vid = extract_youtube_vid(uri, track_url) or extract_youtube_vid("", genius_yt_url)
        yt_watch_url = _youtube_watch_url(yt_vid, source_label, uri) if yt_vid else ""
        sc_url = track_url if (is_soundcloud and track_url) else genius_sc_url

        accepted_urls: dict[str, str] = {}
        cand_url_map: dict[str, tuple[str, str]] = {}

        def _finalize(art_url: str, *, provider_key: str = "", provider_url: str = "") -> tuple[str, str]:
            if provider_key and provider_url:
                accepted_urls[provider_key] = provider_url
            chosen_url = _pick_source_track_url(
                source_label,
                uri,
                explicit_url=track_url or direct_sp,
                sp_url=accepted_urls.get("spotify", ""),
                yt_url=accepted_urls.get("youtube", ""),
                dz_url=accepted_urls.get("deezer", ""),
                it_url=accepted_urls.get("itunes", ""),
                sc_url=accepted_urls.get("soundcloud", ""),
            )
            if art_url:
                self._store_resolved(cache_key, art_url, chosen_url)
            return art_url, chosen_url

        scored_cands: list[tuple[float, str]] = []
        meta_cands: list[str] = []
        seen_cands: set[str] = set()

        def _consider(
            cand_url: str,
            threshold: float = 0.24,
            *,
            allow_unverified: bool = True,
            provider_key: str = "",
            provider_url: str = "",
        ) -> Optional[str]:
            if not cand_url or cand_url in seen_cands:
                return None
            seen_cands.add(cand_url)
            if provider_key and provider_url:
                cand_url_map[cand_url] = (provider_key, provider_url)
            if allow_unverified:
                meta_cands.append(cand_url)
            if local_sig is None:
                return cand_url if allow_unverified else None
            im = self._fetch_thumb_image(cand_url)
            if im is None:
                return None
            dist = _visual_distance(local_sig, _image_signature(im))
            if allow_unverified:
                scored_cands.append((dist, cand_url))
            if dist <= threshold:
                return cand_url
            return None

        hit = _consider(sp_art, provider_key="spotify", provider_url=sp_url)
        if hit:
            return _finalize(hit, provider_key="spotify", provider_url=sp_url)

        for art_u, lnk_u in dz_strict:
            hit = _consider(art_u, provider_key="deezer", provider_url=lnk_u or dz_url)
            if hit:
                return _finalize(hit, provider_key="deezer", provider_url=lnk_u or dz_url)

        for art_u, lnk_u in it_strict:
            hit = _consider(art_u, provider_key="itunes", provider_url=lnk_u or it_url)
            if hit:
                return _finalize(hit, provider_key="itunes", provider_url=lnk_u or it_url)

        if local_sig is not None:
            for art_u, lnk_u in dz_relaxed:
                hit = _consider(art_u, threshold=0.22, allow_unverified=False, provider_key="deezer", provider_url=lnk_u)
                if hit:
                    return _finalize(hit, provider_key="deezer", provider_url=lnk_u)
            for art_u, lnk_u in it_relaxed:
                hit = _consider(art_u, threshold=0.22, allow_unverified=False, provider_key="itunes", provider_url=lnk_u)
                if hit:
                    return _finalize(hit, provider_key="itunes", provider_url=lnk_u)

        hit = _consider(genius_art)
        if hit:
            return _finalize(hit)

        yt_art = existing_art if is_youtube_art_url(existing_art) else ""
        if not yt_art and yt_vid:
            yt_art = f"https://i.ytimg.com/vi/{yt_vid}/hqdefault.jpg"
        if not yt_art and (raw_title or title):
            yt_q = f"{raw_title or title} {raw_artist or artist}".strip()
            found_vid = search_youtube_video_id(yt_q)
            if found_vid:
                yt_vid = found_vid
                yt_watch_url = _youtube_watch_url(yt_vid, source_label, uri)
                yt_art = f"https://i.ytimg.com/vi/{yt_vid}/hqdefault.jpg"
        hit = _consider(yt_art, provider_key="youtube", provider_url=yt_watch_url)
        if hit:
            return _finalize(hit, provider_key="youtube", provider_url=yt_watch_url)

        sc_target = sc_url or (track_url if is_soundcloud else "")
        if sc_target:
            sc_art = self._fetch_oembed_thumb(
                "https://soundcloud.com/oembed", {"format": "json", "url": sc_target}
            )
            hit = _consider(sc_art, provider_key="soundcloud", provider_url=sc_target)
            if hit:
                return _finalize(hit, provider_key="soundcloud", provider_url=sc_target)

        best_art = ""
        if local_sig is not None:
            if scored_cands:
                best_dist, best_url = min(scored_cands, key=lambda x: x[0])
                if best_dist <= 0.36:
                    best_art = best_url
        elif meta_cands:
            best_art = meta_cands[0]
        if not best_art and existing_art.startswith(("http://", "https://")) and local_sig is None:
            best_art = existing_art

        if best_art and best_art in cand_url_map:
            pk, pu = cand_url_map[best_art]
            return _finalize(best_art, provider_key=pk, provider_url=pu)
        return _finalize(best_art)

    def resolve_public_art_url(
        self,
        artist: str,
        title: str,
        *,
        album: str = "",
        uri: str = "",
        track_url: str = "",
        source_label: str = "",
        raw_title: str = "",
        raw_artist: str = "",
        existing_art: str = "",
        album_art_bytes: Optional[bytes] = None,
    ) -> str:
        art_url, _track_url = self.resolve_public_art_and_url(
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
        return art_url

    def _load_url_image(self, url: str) -> Optional[Image.Image]:
        if not url or not url.startswith(("http://", "https://")):
            return None
        path = self._path_for(url)
        if path.exists():
            try:
                return Image.open(path).convert("RGBA")
            except Exception:
                pass
        try:
            resp = requests.get(url, headers=_HTTP_HEADERS, timeout=5.0)
            if resp.ok and resp.content:
                raw = Image.open(io.BytesIO(resp.content)).convert("RGBA")
                raw.thumbnail((512, 512), Image.Resampling.LANCZOS)
                try:
                    raw.save(path, format="PNG")
                except Exception:
                    pass
                return raw
        except Exception:
            return None
        return None

    def load_image(
        self,
        *,
        url: str = "",
        raw_bytes: Optional[bytes] = None,
        size: tuple[int, int] = (96, 96),
        track_uri: str = "",
    ) -> Optional[Image.Image]:
        img: Optional[Image.Image] = None
        if raw_bytes:
            try:
                img = Image.open(io.BytesIO(raw_bytes)).convert("RGBA")
            except Exception:
                img = None

        if img is None and track_uri:
            img = self.load_local_cover(track_uri)

        if img is None:
            img = self._load_url_image(url)

        if img is None:
            return None
        return img.resize(size, Image.Resampling.LANCZOS)

