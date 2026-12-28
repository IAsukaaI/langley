from __future__ import annotations

import bisect
import re
import time
from typing import Optional

import requests

from . import APP_NAME, APP_VERSION
from .models import Gap, LyricLine, Lyrics

LRCLIB_SEARCH_URL = "https://lrclib.net/api/search"
LRCLIB_GET_URL = "https://lrclib.net/api/get"
LRCLIB_DURATION_TOLERANCE_S = 5.0
_JUNK_TITLE_RE = re.compile(r"(?i)[\(\[]\s*(paused|karaoke|sped\s*up|slowed|nightcore|instrumental)\s*[\)\]]")

_LRC_TAG = re.compile(r"\[(\d+):(\d+)(?:[.:](\d+))?\]")
_FEAT_RE = re.compile(r"(?i)\s*[\(\[](feat\.?|ft\.?|with)\s[^\)\]]*[\)\]]")
_SUFFIX_RE = re.compile(
    r"(?i)\s*[-–—]\s*.*(remaster(ed)?|version|edit|mix|live|mono|stereo|official\s+(music\s+|lyric\s+)?(video|mv|audio)|lyric\s+video|music\s+video|audio|tv\s*size|full\s*ver).*$"
)
_BRACKET_NOISE_RE = re.compile(
    r"(?i)\s*[\(\[【〖「『]\s*(?:"
    r"official\s*(?:music\s*|lyric\s*|visualizer\s*)?(?:video|mv|pv|audio|visualizer)|"
    r"music\s*video|lyric\s*video|lyrics?|audio|visualizer|mv|amv|gmv|mmv|mad|mep|pv|"
    r"4k|8k|60\s*fps|hd|uhd|hq|remaster(?:ed)?|upgrade|4k\s*upgrade|hd\s*remaster|"
    r"full\s*(?:ver\.?|version)|tv\s*size|short\s*ver\.?|anime\s*ver\.?|"
    r"op\d*|ed\d*|opening\s*\d*|ending\s*\d*|ost|theme\s*song|"
    r"(?:eng(?:lish)?\s*)?sub(?:s|bed)?|romaji|kanji|cc|prod\.?\s*by[^\)\]]*|"
    r"explicit|clean|slowed(?:\s*\+\s*reverb)?|reverb|nightcore|bass\s*boosted|live|acoustic|edit"
    r")\s*[\)\]】〗」』]"
)
_INLINE_NOISE_RE = re.compile(
    r"(?i)\b(?:official\s+(?:music\s+|lyric\s+)?(?:video|mv|audio)|music\s+video|lyric\s+video|amv|gmv|mmv|4k\s+upgrade|60\s*fps|eng(?:lish)?\s+sub(?:s|bed)?)\b"
)
_QUOTED_TITLE_RE = re.compile(r"([^\s「『\"'][^「『\"']{0,60}?)\s*[「『\"']([^」』\"']{1,80})[」』\"']")
_SEP_SPLIT_RE = re.compile(r"\s+(?:-|–|—|\||//|~)\s+")
_UPLOADER_HINTS = (
    "amv", "gmv", "edits", "editz", "lyrics", "lyric", "nightcore", "vevo",
    "official", "crunchyroll", "records", "entertainment", "music", "clips",
    "archive", "channel", "tv", "radio", "studio", "anime",
)
_HTTP_UA = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/html;q=0.8",
}
_YT_ATTR_ROW_RE = re.compile(
    r'"infoRowRenderer"\s*:\s*\{\s*"title"\s*:\s*\{\s*"simpleText"\s*:\s*"(SONG|ARTIST)"\s*\}\s*,\s*"defaultMetadata"\s*:\s*\{(?:"simpleText"\s*:\s*"([^"]+)"|"runs"\s*:\s*\[\s*\{\s*"text"\s*:\s*"([^"]+)")',
    re.I,
)
_YT_ID_PATTERNS = (
    re.compile(r"[?&]v=([A-Za-z0-9_-]{11})"),
    re.compile(r"youtu\.be/([A-Za-z0-9_-]{11})"),
    re.compile(r"/shorts/([A-Za-z0-9_-]{11})"),
)


def parse_lrc(text: str) -> list[LyricLine]:
    out: list[LyricLine] = []
    if not text:
        return out
    for raw in text.splitlines():
        matches = list(_LRC_TAG.finditer(raw))
        if not matches or matches[0].start() != 0:
            continue
        words = raw[matches[-1].end():].strip()
        for m in matches:
            mins = int(m.group(1))
            secs = int(m.group(2))
            frac = (m.group(3) or "0").ljust(3, "0")[:3]
            ms = (mins * 60 + secs) * 1000 + int(frac)
            out.append(LyricLine(start_ms=ms, words=words))
    out.sort(key=lambda item: item.start_ms)
    return out


def format_lrc(lines: list[LyricLine]) -> str:
    rows: list[str] = []
    for ln in lines:
        total_ms = max(0, ln.start_ms)
        mins = total_ms // 60000
        secs = (total_ms % 60000) // 1000
        cs = (total_ms % 1000) // 10
        rows.append(f"[{mins:02d}:{secs:02d}.{cs:02d}] {ln.words}")
    return "\n".join(rows)


def clean_title(title: str) -> str:
    t = title or ""
    for _ in range(4):
        nxt = _BRACKET_NOISE_RE.sub("", t)
        if nxt == t:
            break
        t = nxt
    t = _FEAT_RE.sub("", t)
    t = _SUFFIX_RE.sub("", t)
    t = _INLINE_NOISE_RE.sub("", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" -–—|/~")
    return t.strip()


def clean_artist(artist: str) -> str:
    a = (artist or "").strip()
    if a.lower().endswith(" - topic"):
        a = a[:-8].strip()
    return a


def is_likely_uploader_channel(artist: str) -> bool:
    low = (artist or "").strip().lower()
    if not low:
        return True
    tokens = set(re.split(r"[^a-z0-9]+", low))
    return any(h in tokens for h in _UPLOADER_HINTS) or any(
        s in low for s in ("vevo", " - topic", "amv", "gmv", "edits", "editz", "lyrics", "nightcore", "crunchyroll")
    )


def split_artists(artist: str) -> list[str]:
    raw = clean_artist(artist)
    if not raw:
        return []
    parts = re.split(r"\s*(?:,|&|/|;|\bfeat\.?|\bft\.?|\bwith\b|×|\sx\s)\s*", raw, flags=re.I)
    out: list[str] = []
    seen: set[str] = set()
    for p in parts:
        c = p.strip()
        if c and c.lower() not in seen:
            seen.add(c.lower())
            out.append(c)
    return out


def _title_matches(expected: str, candidate: str) -> bool:
    exp_c = clean_title(expected).lower()
    cand_c = clean_title(candidate).lower()
    if not exp_c or not cand_c:
        return False
    if exp_c == cand_c or exp_c in cand_c or cand_c in exp_c:
        return True
    e_toks = _norm_tokens(expected)
    c_toks = _norm_tokens(candidate)
    if not e_toks or not c_toks:
        return False
    overlap = e_toks & c_toks
    return (len(overlap) / max(1, min(len(e_toks), len(c_toks)))) >= 0.6


def _artist_matches(expected: str, candidate: str) -> bool:
    exp_parts = split_artists(expected)
    if not exp_parts:
        return True
    cand_low = clean_artist(candidate).lower()
    cand_toks = _norm_tokens(cand_low)
    for part in exp_parts:
        p_low = part.lower()
        p_toks = _norm_tokens(part)
        if p_low and (p_low in cand_low or (cand_low and cand_low in p_low)):
            return True
        if p_toks and (len(p_toks & cand_toks) / len(p_toks)) >= 0.5:
            return True
    return False


def _is_junk_lrclib_title(cand_title: str, expected_title: str) -> bool:
    m = _JUNK_TITLE_RE.search(cand_title or "")
    if not m:
        return False
    tag = m.group(1).lower()
    return tag not in (expected_title or "").lower()


def _norm_tokens(text: str) -> set[str]:
    clean = clean_title(text).lower()
    return {tok for tok in re.findall(r"\w+", clean) if len(tok) >= 2}


def extract_song_candidates(
    artist: str,
    title: str,
    raw_title: str = "",
    raw_artist: str = "",
) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def _add(a: str, t: str) -> None:
        ca = clean_artist(a)
        ct = clean_title(t)
        if not ct or len(ct) < 1:
            return
        if is_likely_uploader_channel(ca):
            ca_key = ""
        else:
            ca_key = ca
        pair = (ca_key, ct)
        key = (ca_key.lower(), ct.lower())
        if key not in seen:
            seen.add(key)
            out.append(pair)

    c_art = clean_artist(artist or raw_artist)
    c_tit = clean_title(title or raw_title)

    if c_art and c_tit and not is_likely_uploader_channel(c_art):
        _add(c_art, c_tit)

    for src in (raw_title, title):
        if not src:
            continue
        m = _QUOTED_TITLE_RE.search(src)
        if m:
            left = clean_artist(clean_title(m.group(1)))
            inner = clean_title(m.group(2))
            if inner:
                if left and not is_likely_uploader_channel(left):
                    _add(left, inner)
                _add("", inner)

    for src in (raw_title, title):
        if not src:
            continue
        cleaned_src = _BRACKET_NOISE_RE.sub(" ", src)
        cleaned_src = _INLINE_NOISE_RE.sub(" ", cleaned_src)
        parts = [clean_title(p) for p in _SEP_SPLIT_RE.split(cleaned_src)]
        parts = [p for p in parts if p and len(p) >= 2]
        if len(parts) >= 2:
            _add(parts[0], parts[1])
            _add(parts[1], parts[0])
            for seg in parts:
                _add("", seg)
            if len(parts) >= 3:
                _add(parts[1], parts[2])
                _add(parts[0], parts[2])

    if c_tit:
        _add("", c_tit)
    if raw_title:
        rt_clean = clean_title(raw_title)
        if rt_clean:
            _add("", rt_clean)

    return out


def _extract_yt_vid_for_lyrics(uri: str = "", track_url: str = "") -> str:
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


def _fetch_youtube_music_attribution(youtube_vid: str) -> list[tuple[str, str]]:
    if not youtube_vid:
        return []
    try:
        resp = requests.get(
            f"https://www.youtube.com/watch?v={youtube_vid}",
            headers=_HTTP_UA,
            timeout=4.0,
        )
        if not resp.ok or not resp.text:
            return []
        song = ""
        art = ""
        for m in _YT_ATTR_ROW_RE.finditer(resp.text):
            kind = m.group(1).upper()
            val = (m.group(2) or m.group(3) or "").strip()
            if kind == "SONG" and val and not song:
                song = val
            elif kind == "ARTIST" and val and not art:
                art = val
        if song:
            return [(art, song)]
    except Exception:
        pass
    return []


def resolve_canonical_song(
    query_candidates: list[tuple[str, str]],
    *,
    youtube_vid: str = "",
) -> list[tuple[str, str]]:
    resolved: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def _add(a: str, t: str) -> None:
        ca, ct = a.strip(), t.strip()
        if not ct:
            return
        k = (ca.lower(), ct.lower())
        if k not in seen:
            seen.add(k)
            resolved.append((ca, ct))

    for a, t in _fetch_youtube_music_attribution(youtube_vid):
        _add(a, t)

    terms: list[str] = []
    for a, t in query_candidates[:4]:
        q = f"{a} {t}".strip()
        if q and q.lower() not in {x.lower() for x in terms}:
            terms.append(q)

    for term in terms[:3]:
        try:
            resp = requests.get(
                "https://itunes.apple.com/search",
                params={"term": term, "entity": "song", "limit": 5},
                headers=_HTTP_UA,
                timeout=4.0,
            )
            if resp.ok:
                for item in resp.json().get("results") or []:
                    _add(str(item.get("artistName") or ""), str(item.get("trackName") or ""))
        except Exception:
            pass

        try:
            resp = requests.get(
                "https://api.deezer.com/search",
                params={"q": term, "limit": 5},
                headers=_HTTP_UA,
                timeout=4.0,
            )
            if resp.ok:
                for item in resp.json().get("data") or []:
                    art_obj = item.get("artist") or {}
                    _add(str(art_obj.get("name") or ""), str(item.get("title") or ""))
        except Exception:
            pass

    return resolved[:8]


def join_lines(lines: list[str]) -> str:
    out = ""
    for i, ln in enumerate(lines):
        if i > 0:
            sep = " " if out and out[-1] in ".!?;," else ", "
            out += sep
        out += ln
    return out


def pick_lrclib(
    results: list[dict],
    duration_ms: int,
    *,
    expected_title: str = "",
    expected_artist: str = "",
    relaxed: bool = False,
    strict_artist: bool = False,
) -> Optional[Lyrics]:
    if not isinstance(results, list):
        return None
    best_rank: Optional[tuple] = None
    best_lyrics: Optional[Lyrics] = None
    target_s = duration_ms / 1000.0 if duration_ms > 0 else 0.0

    for item in results:
        if not isinstance(item, dict) or item.get("instrumental"):
            continue
        cand_title = str(item.get("trackName") or item.get("name") or "")
        cand_artist = str(item.get("artistName") or "")

        if expected_title and not _title_matches(expected_title, cand_title):
            continue

        art_match = _artist_matches(expected_artist, cand_artist) if expected_artist else True
        if strict_artist and expected_artist and not art_match:
            continue

        raw_dur = item.get("duration")
        try:
            dur_s = float(raw_dur) if raw_dur not in (None, "", False) else 0.0
        except (TypeError, ValueError):
            dur_s = 0.0
        diff = abs(dur_s - target_s) if duration_ms > 0 and dur_s > 0 else 0.0

        if not relaxed:
            if duration_ms > 0 and dur_s > 0 and diff > LRCLIB_DURATION_TOLERANCE_S:
                continue

        synced = parse_lrc(item.get("syncedLyrics") or "")
        plain = [ln for ln in (item.get("plainLyrics") or "").splitlines()]
        if not synced and not any(ln.strip() for ln in plain):
            continue

        junk_pen = 1 if _is_junk_lrclib_title(cand_title, expected_title) else 0
        art_miss = 0 if art_match else 1
        rank: tuple = (junk_pen, art_miss, 0 if synced else 1, diff)

        lyr = (
            Lyrics(mode="synced", synced=synced, plain=[], source="LRCLIB")
            if synced
            else Lyrics(mode="plain", synced=[], plain=plain, source="LRCLIB")
        )
        if best_rank is None or rank < best_rank:
            best_rank = rank
            best_lyrics = lyr

    return best_lyrics


def lrclib_get(
    artist: str,
    title: str,
    album: str = "",
    duration_ms: int = 0,
    timeout: float = 6.0,
) -> Optional[dict]:
    a = clean_artist(artist)
    t = clean_title(title)
    if not a or not t:
        return None
    params: dict[str, str | int] = {"artist_name": a, "track_name": t}
    if album and album.strip():
        params["album_name"] = album.strip()
    if duration_ms > 0:
        params["duration"] = max(1, int(round(duration_ms / 1000.0)))
    try:
        resp = requests.get(
            LRCLIB_GET_URL,
            params=params,
            headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"},
            timeout=timeout,
        )
        if resp.ok:
            data = resp.json()
            if isinstance(data, dict) and (data.get("syncedLyrics") or data.get("plainLyrics")):
                return data
    except Exception:
        pass
    return None


def lrclib_search(query: str = "", artist: str = "", title: str = "", timeout: float = 8.0) -> list[dict]:
    headers = {"User-Agent": f"{APP_NAME}/{APP_VERSION}"}
    params: dict[str, str] = {}
    if query.strip():
        params["q"] = query.strip()
    else:
        if title.strip():
            params["track_name"] = clean_title(title)
        if artist.strip():
            params["artist_name"] = clean_artist(artist)
    if not params:
        return []

    last_err: Optional[Exception] = None
    for attempt in range(1, 4):
        try:
            resp = requests.get(LRCLIB_SEARCH_URL, params=params, headers=headers, timeout=timeout)
            if resp.status_code >= 500:
                last_err = RuntimeError(f"HTTP {resp.status_code}")
                if attempt < 3:
                    time.sleep(attempt * 1.5)
                    continue
                raise last_err
            if not resp.ok:
                return []
            data = resp.json()
            return data if isinstance(data, list) else []
        except Exception as exc:
            last_err = exc
            if attempt < 3:
                time.sleep(attempt * 1.5)
    if last_err:
        raise last_err
    return []


def fetch_lrclib_best(
    artist: str,
    title: str,
    duration_ms: int,
    *,
    album: str = "",
    raw_title: str = "",
    raw_artist: str = "",
    source_label: str = "",
    uri: str = "",
    track_url: str = "",
) -> Optional[Lyrics]:
    base_art = clean_artist(artist)
    base_tit = clean_title(title)
    has_real_artist = bool(base_art and not is_likely_uploader_channel(base_art))
    artists_to_try: list[str] = []
    if has_real_artist:
        for a in [base_art] + split_artists(base_art):
            if a and a.lower() not in {x.lower() for x in artists_to_try}:
                artists_to_try.append(a)
    primary_artist = split_artists(base_art)[0] if has_real_artist and split_artists(base_art) else base_art

    if has_real_artist and base_tit:
        for a_var in artists_to_try[:2]:
            rec = lrclib_get(a_var, base_tit, album=album, duration_ms=duration_ms)
            if rec:
                picked = pick_lrclib(
                    [rec],
                    duration_ms,
                    expected_title=base_tit,
                    expected_artist=base_art,
                    strict_artist=True,
                )
                if picked:
                    return picked
                picked = pick_lrclib(
                    [rec],
                    duration_ms,
                    expected_title=base_tit,
                    expected_artist=base_art,
                    relaxed=True,
                    strict_artist=True,
                )
                if picked:
                    return picked

    collected: list[dict] = []
    if has_real_artist and base_tit:
        search_pairs: list[tuple[str, str]] = []
        for a_var in (base_art, primary_artist):
            if a_var and (a_var.lower(), base_tit.lower()) not in {(x.lower(), y.lower()) for x, y in search_pairs}:
                search_pairs.append((a_var, base_tit))
        for c_art, c_tit in search_pairs:
            res = lrclib_search(artist=c_art, title=c_tit)
            collected.extend(res)
            picked = pick_lrclib(
                res,
                duration_ms,
                expected_title=c_tit,
                expected_artist=base_art,
                strict_artist=True,
            )
            if picked:
                return picked
        if primary_artist:
            res_q = lrclib_search(query=f"{primary_artist} {base_tit}")
            collected.extend(res_q)
            picked = pick_lrclib(
                res_q,
                duration_ms,
                expected_title=base_tit,
                expected_artist=base_art,
                strict_artist=True,
            )
            if picked:
                return picked

        if collected:
            picked = pick_lrclib(
                collected,
                duration_ms,
                expected_title=base_tit,
                expected_artist=base_art,
                relaxed=True,
                strict_artist=True,
            )
            if picked:
                return picked

    direct_candidates = extract_song_candidates(artist, title, raw_title=raw_title, raw_artist=raw_artist)
    yt_vid = _extract_yt_vid_for_lyrics(uri, track_url)
    canonical = resolve_canonical_song(direct_candidates, youtube_vid=yt_vid)

    if has_real_artist:
        filtered_canonical = [
            (ca, ct) for ca, ct in canonical if _artist_matches(base_art, ca)
        ]
        for c_art, c_tit in filtered_canonical:
            res = lrclib_search(artist=c_art, title=c_tit)
            picked = pick_lrclib(
                res,
                duration_ms,
                expected_title=c_tit,
                expected_artist=base_art,
                relaxed=True,
                strict_artist=True,
            )
            if picked:
                return picked
        return None

    for c_art, c_tit in direct_candidates[:4]:
        res = lrclib_search(artist=c_art, title=c_tit) if c_art else lrclib_search(query=c_tit)
        picked = pick_lrclib(
            res,
            duration_ms,
            expected_title=c_tit,
            expected_artist=c_art,
            strict_artist=bool(c_art),
        )
        if picked:
            return picked

    for c_art, c_tit in canonical:
        res = lrclib_search(artist=c_art, title=c_tit) if c_art else lrclib_search(query=c_tit)
        picked = pick_lrclib(
            res,
            duration_ms,
            expected_title=c_tit,
            expected_artist=c_art,
            strict_artist=bool(c_art),
        )
        if picked:
            return picked

    for c_art, c_tit in canonical + direct_candidates[:3]:
        res = lrclib_search(artist=c_art, title=c_tit) if c_art else lrclib_search(query=c_tit)
        picked = pick_lrclib(
            res,
            duration_ms,
            expected_title=c_tit,
            expected_artist=c_art,
            relaxed=True,
            strict_artist=bool(c_art),
        )
        if picked:
            return picked

    return None


def current_index(synced: list[LyricLine], pos_ms: int) -> Optional[int]:
    if not synced:
        return None
    starts = [ln.start_ms for ln in synced]
    idx = bisect.bisect_right(starts, pos_ms) - 1
    return idx if idx >= 0 else None


def select_line(lyrics: Lyrics, pos_ms: int, duration_ms: int) -> tuple[str, str]:
    if lyrics.mode == "synced" and lyrics.synced:
        idx = current_index(lyrics.synced, pos_ms)
        if idx is None:
            return "", lyrics.synced[0].words if lyrics.synced else ""
        cur = lyrics.synced[idx].words
        nxt = ""
        for item in lyrics.synced[idx + 1:]:
            if item.words and item.words != cur:
                nxt = item.words
                break
        return cur, nxt
    if lyrics.mode == "plain" and lyrics.plain and duration_ms > 0:
        ratio = max(0.0, min(1.0, pos_ms / float(duration_ms)))
        n = len(lyrics.plain)
        idx = min(n - 1, int(ratio * n))
        nxt = lyrics.plain[min(n - 1, idx + 1)] if idx + 1 < n else ""
        return lyrics.plain[idx], nxt
    return "", ""


def instrumental_gaps(synced: list[LyricLine], duration_ms: int) -> list[Gap]:
    if not synced or duration_ms <= 0:
        return []
    n = len(synced)
    spans = [synced[i + 1].start_ms - synced[i].start_ms for i in range(n - 1)]
    if synced[0].start_ms > 0:
        spans.append(synced[0].start_ms)
    spans.append(max(0, duration_ms - synced[-1].start_ms))
    spans.sort()
    mid = len(spans) // 2
    median = (spans[mid - 1] + spans[mid]) / 2.0 if len(spans) % 2 == 0 else float(spans[mid])

    mult = 2.0
    abs_min = 8000
    gaps: list[Gap] = []

    intro = synced[0].start_ms
    if intro >= abs_min and intro >= median * mult:
        gaps.append(Gap(start_ms=0, end_ms=intro, gap_ms=intro, key=-2))

    for i in range(n - 1):
        cur = synced[i].start_ms
        nxt = synced[i + 1].start_ms
        g = nxt - cur
        if g < abs_min or g < median * mult:
            continue
        sung_end = cur + min(int(median), g - 1000)
        if nxt - sung_end < 4000:
            continue
        start = cur + 3000
        if start < nxt:
            gaps.append(Gap(start_ms=start, end_ms=nxt, gap_ms=g, key=i))

    last = synced[-1].start_ms
    outro = duration_ms - last
    if outro >= abs_min and outro >= median * mult:
        start = last + min(int(median), outro - 1000)
        if start < duration_ms:
            gaps.append(Gap(start_ms=start, end_ms=duration_ms, gap_ms=outro, key=-3))

    gaps.sort(key=lambda item: item.start_ms)
    return gaps


_HANGUL_INITIAL = [
    "g", "kk", "n", "d", "tt", "r", "m", "b", "pp", "s",
    "ss", "", "j", "jj", "ch", "k", "t", "p", "h",
]
_HANGUL_MEDIAL = [
    "a", "ae", "ya", "yae", "eo", "e", "yeo", "ye", "o", "wa",
    "wae", "oe", "yo", "u", "wo", "we", "wi", "yu", "eu", "ui", "i",
]
_HANGUL_FINAL = [
    "", "k", "k", "k", "n", "n", "n", "t", "l", "l", "l", "l",
    "l", "l", "l", "l", "m", "p", "p", "t", "t", "ng", "t", "t", "k", "t", "p", "t",
]

_CYRILLIC_MAP = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "zh",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}
_GREEK_MAP = {
    "α": "a", "β": "v", "γ": "g", "δ": "d", "ε": "e", "ζ": "z", "η": "i", "θ": "th",
    "ι": "i", "κ": "k", "λ": "l", "μ": "m", "ν": "n", "ξ": "x", "ο": "o", "π": "p",
    "ρ": "r", "σ": "s", "ς": "s", "τ": "t", "υ": "y", "φ": "f", "χ": "ch", "ψ": "ps", "ω": "o",
}


def has_non_latin(text: str) -> bool:
    return any(ord(ch) > 0x024F and ch.isalpha() for ch in text)


def romanise_offline(text: str) -> Optional[str]:
    if not text or not has_non_latin(text):
        return None
    out: list[str] = []
    converted = False
    for ch in text:
        code = ord(ch)
        if 0xAC00 <= code <= 0xD7A3:
            s_idx = code - 0xAC00
            out.append(
                _HANGUL_INITIAL[s_idx // 588]
                + _HANGUL_MEDIAL[(s_idx % 588) // 28]
                + _HANGUL_FINAL[s_idx % 28]
            )
            converted = True
        elif ch.lower() in _CYRILLIC_MAP:
            rep = _CYRILLIC_MAP[ch.lower()]
            out.append(rep.capitalize() if ch.isupper() else rep)
            converted = True
        elif ch.lower() in _GREEK_MAP:
            rep = _GREEK_MAP[ch.lower()]
            out.append(rep.capitalize() if ch.isupper() else rep)
            converted = True
        elif code > 0x024F and ch.isalpha():
            return None
        else:
            out.append(ch)
    return "".join(out) if converted else None


def google_translate_line(text: str, target_lang: str = "en") -> tuple[str, str]:
    if not text.strip():
        return "", ""
    try:
        resp = requests.get(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "gtx", "sl": "auto", "tl": target_lang, "dt": ["t", "rm"], "q": text},
            timeout=5.0,
        )
        if not resp.ok:
            return "", ""
        data = resp.json()
        translated = ""
        romanised = ""
        if isinstance(data, list) and data and isinstance(data[0], list):
            parts = []
            for seg in data[0]:
                if isinstance(seg, list):
                    if seg[0]:
                        parts.append(str(seg[0]))
                    if len(seg) >= 4 and seg[3]:
                        romanised = str(seg[3])
            translated = "".join(parts).strip()
        return translated, romanised.strip()
    except Exception:
        return "", ""

