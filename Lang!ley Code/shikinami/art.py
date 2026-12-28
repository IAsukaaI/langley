from __future__ import annotations

import hashlib
import io
import re
import threading
from pathlib import Path
from typing import Optional

import requests
from PIL import Image

from soryu.art import extract_youtube_vid, search_youtube_video_id

_HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/html, image/*;q=0.8",
}

_EPISODE_NOISE_RE = re.compile(
    r"(?i)(?:\s*[-–—|:]\s*(?:season|s)\s*\d+.*|\s+s\d+\s*e\d+.*|\s+ep(?:isode)?\.?\s*\d+.*|\s*[\(\[]\s*(?:19|20)\d{2}\s*[\)\]].*|\.(?:mkv|mp4|avi|mov|webm|m4v)$)"
)
_QUALITY_NOISE_RE = re.compile(
    r"(?i)\b(?:1080p|720p|2160p|4k|uhd|hdr|bluray|bdrip|web-?dl|webrip|h\.?264|h\.?265|x264|x265|hevc|aac|flac|dual\s*audio)\b"
)


def _clean_show_query(title: str) -> str:
    q = (title or "").strip()
    q = re.sub(r"^(?:watch|watching)\s+", "", q, flags=re.I)
    q = _EPISODE_NOISE_RE.sub("", q)
    q = _QUALITY_NOISE_RE.sub("", q)
    q = q.replace(".", " ").replace("_", " ")
    q = re.sub(r"\s{2,}", " ", q).strip(" -–—|:")
    return q


class VideoArtCache:
    def __init__(self, data_dir: Path):
        self.cache_dir = data_dir / ".shikinami_art"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._url_cache: dict[str, str] = {}
        self._lock = threading.Lock()

    def _path_for(self, key: str) -> Path:
        digest = hashlib.sha256(key.encode("utf-8", errors="ignore")).hexdigest()[:24]
        return self.cache_dir / f"{digest}.png"

    def _fetch_tvmaze_art(self, query: str) -> str:
        if not query:
            return ""
        try:
            resp = requests.get(
                "https://api.tvmaze.com/singlesearch/shows",
                params={"q": query},
                headers=_HTTP_HEADERS,
                timeout=4.0,
            )
            if resp.ok:
                img = (resp.json() or {}).get("image") or {}
                url = str(img.get("original") or img.get("medium") or "").strip()
                if url.startswith("https://"):
                    return url
                if url.startswith("http://"):
                    return "https://" + url[7:]
        except Exception:
            pass
        return ""

    def _fetch_itunes_media_art(self, query: str, media: str) -> str:
        if not query:
            return ""
        try:
            resp = requests.get(
                "https://itunes.apple.com/search",
                params={"term": query, "media": media, "limit": 3},
                headers=_HTTP_HEADERS,
                timeout=4.0,
            )
            if resp.ok:
                results = (resp.json() or {}).get("results") or []
                if results:
                    art100 = str(results[0].get("artworkUrl100") or "").strip()
                    if art100.startswith("https://"):
                        return art100.replace("100x100bb", "512x512bb")
        except Exception:
            pass
        return ""

    def resolve_art_url(
        self,
        service: str,
        title: str,
        creator: str = "",
        video_url: str = "",
    ) -> str:
        svc_low = (service or "").lower()
        t_clean = (title or "").strip()
        if not t_clean:
            return ""
        key = f"{svc_low}::{video_url}::{t_clean.lower()}::{(creator or '').lower()}"
        with self._lock:
            cached = self._url_cache.get(key)
            if cached:
                return cached

        url = ""
        if "youtube" in svc_low:
            vid = extract_youtube_vid("", video_url)
            if not vid:
                vid = search_youtube_video_id(f"{t_clean} {creator}".strip())
            if vid:
                url = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
        elif svc_low not in ("twitch", "kick"):
            q = _clean_show_query(t_clean)
            if q:
                url = self._fetch_tvmaze_art(q)
                if not url:
                    url = self._fetch_itunes_media_art(q, "tvShow")
                if not url:
                    url = self._fetch_itunes_media_art(q, "movie")

        if url:
            with self._lock:
                self._url_cache[key] = url
        return url

    def load_image(
        self,
        *,
        url: str = "",
        raw_bytes: Optional[bytes] = None,
        size: tuple[int, int] = (112, 64),
    ) -> Optional[Image.Image]:
        img: Optional[Image.Image] = None
        if raw_bytes:
            try:
                img = Image.open(io.BytesIO(raw_bytes)).convert("RGBA")
            except Exception:
                img = None

        if img is None and url and url.startswith(("http://", "https://")):
            path = self._path_for(url)
            if path.exists():
                try:
                    img = Image.open(path).convert("RGBA")
                except Exception:
                    img = None
            if img is None:
                try:
                    resp = requests.get(url, headers=_HTTP_HEADERS, timeout=5.0)
                    if resp.ok and resp.content:
                        raw = Image.open(io.BytesIO(resp.content)).convert("RGBA")
                        raw.thumbnail((512, 512), Image.Resampling.LANCZOS)
                        try:
                            raw.save(path, format="PNG")
                        except Exception:
                            pass
                        img = raw
                except Exception:
                    return None

        if img is None:
            return None

        tw, th = size
        sw, sh = img.size
        if sw > 0 and sh > 0:
            target_ratio = tw / float(th)
            src_ratio = sw / float(sh)
            if src_ratio > target_ratio:
                nw = max(1, int(sh * target_ratio))
                x0 = (sw - nw) // 2
                img = img.crop((x0, 0, x0 + nw, sh))
            elif src_ratio < target_ratio:
                nh = max(1, int(sw / target_ratio))
                y0 = (sh - nh) // 2
                img = img.crop((0, y0, sw, y0 + nh))
        return img.resize((tw, th), Image.Resampling.LANCZOS)

