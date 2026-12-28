from __future__ import annotations

import bisect
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from .art import build_fallback_track_url
from .config import DEFAULT_INSTRUMENTAL
from .lyrics import instrumental_gaps, join_lines
from .models import Gap, Lyrics, PlaybackSnapshot

TITLE_SENTINEL = "\x00title"
GAP_SENTINEL = "\x00gap"

RATE_CALLS = 5
RATE_WINDOW_S = 20.0
MAX_STATE = 128
PLAN_HORIZON_MS = 30000.0
EXTRA_LINE_COST = 50.0
MISSED_LINE_COST = 1000.0
GAP_WEIGHT = 0.5
TITLE_WEIGHT = 1.0
MAX_GROUP = 6
BEAM = 8
GAP_TAIL_MS = 1000.0
_NEG = -1e18

PLAN_DRIFT_MS = 1500.0
CALIBRATION_S = 1.5
KNOWN_SETTLE_S = 0.4
RESUME_SETTLE_S = 0.3
PAUSE_HOLD_S = 1.5
PAUSE_RESERVE = 1
BAR_TOLERANCE_S = 1.5
BAR_SETTLE_S = 2.0
BURST_WINDOW_S = 3.0
SEEK_BURST_S = 2.0
SEEK_SETTLE_S = 0.5
SEEK_BAR_S = 1.0

STATUS_DISPLAY_NAME = 0
STATUS_DISPLAY_DETAILS = 2
PAUSED_TEXT = "⏸ Paused"


class UnitKind(Enum):
    LINE = "line"
    GAP = "gap"
    TITLE = "title"
    BLANK = "blank"


@dataclass(frozen=True)
class Unit:
    kind: UnitKind
    start: int
    end: int
    text: str
    idx: Optional[int] = None


@dataclass(frozen=True)
class Publish:
    t: float
    kind: UnitKind
    lines: tuple[str, ...]
    start: int
    end: int
    first: Optional[int] = None
    last: Optional[int] = None


@dataclass
class Limits:
    calls: int = RATE_CALLS
    window_ms: float = RATE_WINDOW_S * 1000.0
    max_state: int = MAX_STATE
    horizon_ms: float = PLAN_HORIZON_MS


@dataclass
class PresenceSettings:
    enabled: bool = True
    show_paused: bool = False
    status_shows_song: bool = True
    link_track: bool = True
    listen_button: bool = True
    custom_image: str = ""
    instrumental_text: str = DEFAULT_INSTRUMENTAL
    offset_ms: int = 0
    show_music: bool = True
    show_lyrics: bool = True


def shown_for(p: Publish) -> tuple[str, ...]:
    if p.kind == UnitKind.LINE:
        return tuple(sorted(set(p.lines)))
    if p.kind == UnitKind.GAP:
        return (GAP_SENTINEL,)
    return (TITLE_SENTINEL,)


def build_units(lyrics: Lyrics, duration_ms: int, gaps: list[Gap]) -> list[Unit]:
    dur = max(0, duration_ms)
    units: list[Unit] = []
    if lyrics.mode == "synced" and lyrics.synced:
        s = lyrics.synced
        for i, entry in enumerate(s):
            end = s[i + 1].start_ms if i + 1 < len(s) else max(dur, entry.start_ms + 5000)
            kind = UnitKind.LINE if entry.words else UnitKind.BLANK
            units.append(Unit(kind=kind, start=entry.start_ms, end=end, text=entry.words, idx=i))
        if units[0].start > 0:
            units.insert(0, Unit(kind=UnitKind.TITLE, start=0, end=units[0].start, text=TITLE_SENTINEL))
    elif lyrics.mode == "plain" and lyrics.plain and dur > 0:
        n = len(lyrics.plain)
        for i, words in enumerate(lyrics.plain):
            kind = UnitKind.LINE if words else UnitKind.BLANK
            units.append(Unit(kind=kind, start=(i * dur) // n, end=((i + 1) * dur) // n, text=words, idx=i))
    else:
        return [Unit(kind=UnitKind.TITLE, start=0, end=dur if dur > 0 else 10**12, text=TITLE_SENTINEL)]

    for g in sorted(gaps, key=lambda x: x.start_ms):
        a, b = g.start_ms, g.end_ms
        out: list[Unit] = []
        for u in units:
            if u.end <= a or u.start >= b:
                out.append(u)
                continue
            if u.start < a:
                out.append(Unit(kind=u.kind, start=u.start, end=a, text=u.text, idx=u.idx))
            if u.end > b:
                out.append(Unit(kind=u.kind, start=b, end=u.end, text=u.text, idx=u.idx))
        out.append(Unit(kind=UnitKind.GAP, start=a, end=b, text=GAP_SENTINEL))
        out.sort(key=lambda u: u.start)
        units = out

    return [u for u in units if u.end > u.start]


@dataclass
class _Node:
    prev: Optional["_Node"]
    ev: Publish


@dataclass
class _State:
    cost: float
    h: tuple[float, ...]
    d: frozenset[int]
    back: Optional[_Node]


def _le_all(a: tuple[float, ...], b: tuple[float, ...]) -> bool:
    return all(x <= y for x, y in zip(a, b))


def plan_updates(
    units: list[Unit],
    pos_ms: float,
    history_ms: list[float],
    shown: list[str] | tuple[str, ...],
    gate_ms: float,
    lim: Optional[Limits] = None,
) -> list[Publish]:
    lim = lim or Limits()
    u0 = 0
    while u0 < len(units) and units[u0].end <= pos_ms:
        u0 += 1
    horizon_end = pos_ms + lim.horizon_ms
    n = u0
    while n < len(units) and units[n].start < horizon_end:
        n += 1
    if u0 >= n:
        return []

    name_to_id: dict[str, int] = {}
    tids: list[int] = []
    for u in units[:n]:
        tid = name_to_id.get(u.text)
        if tid is None:
            tid = len(name_to_id)
            name_to_id[u.text] = tid
        tids.append(tid)

    starts = [max(float(u.start), pos_ms) for u in units[:n]]
    ends = [float(u.end) for u in units[:n]]
    kinds = [u.kind for u in units[:n]]
    tlens = [len(u.text) for u in units[:n]]
    seps = [0] * n
    for i in range(1, n):
        prev_txt = units[i - 1].text
        seps[i] = 1 if prev_txt and prev_txt[-1] in ".!?;," else 2

    ahead: list[frozenset[int]] = [frozenset()] * (n + 1)
    acc: set[int] = set()
    for i in range(n - 1, u0 - 1, -1):
        if kinds[i] != UnitKind.BLANK:
            acc.add(tids[i])
        ahead[i] = frozenset(acc)

    hist = sorted(history_ms)[-lim.calls:]
    h0 = tuple([_NEG] * (lim.calls - len(hist)) + hist)
    d0 = frozenset(name_to_id[s] for s in shown if s in name_to_id)

    layers: list[dict[frozenset[int], list[_State]]] = [{} for _ in range(n + 1)]
    layers[u0][d0 & ahead[u0]] = [_State(cost=0.0, h=h0, d=d0, back=None)]

    def push(idx: int, st: _State) -> None:
        key = st.d & ahead[idx]
        bucket = layers[idx].get(key)
        if bucket is None:
            layers[idx][key] = [st]
            return
        for existing in bucket:
            if existing.cost <= st.cost and _le_all(existing.h, st.h):
                return
        bucket[:] = [o for o in bucket if not (st.cost <= o.cost and _le_all(st.h, o.h))]
        bucket.append(st)
        if len(bucket) > BEAM:
            bucket.sort(key=lambda s: s.cost)
            del bucket[BEAM:]

    for u in range(u0, n):
        layer = layers[u]
        if not layer:
            continue
        layers[u] = {}
        k, su, eu = kinds[u], starts[u], ends[u]
        tu = tids[u]
        for bucket in layer.values():
            for st in bucket:
                on = tu in st.d
                if k == UnitKind.BLANK or on:
                    stay = 0.0
                elif k == UnitKind.LINE:
                    stay = (eu - su) + MISSED_LINE_COST
                elif k == UnitKind.GAP:
                    stay = GAP_WEIGHT * min(eu - su, 8000.0)
                else:
                    stay = TITLE_WEIGHT * (eu - su)
                push(u + 1, _State(cost=st.cost + stay, h=st.h, d=st.d, back=st.back))

                if k == UnitKind.BLANK:
                    continue

                t = max(su, st.h[0] + lim.window_ms, st.h[-1], gate_ms)
                tail = GAP_TAIL_MS if k == UnitKind.GAP else 0.0
                if t >= eu - tail:
                    continue

                h2 = st.h[1:] + (t,)
                if k != UnitKind.LINE:
                    w = GAP_WEIGHT if k == UnitKind.GAP else TITLE_WEIGHT
                    ev = Publish(t=t, kind=k, lines=(), start=units[u].start, end=units[u].end)
                    push(u + 1, _State(cost=st.cost + w * (t - su), h=h2, d=frozenset((tu,)), back=_Node(st.back, ev)))
                    continue

                late = 0.0 if on else (t - su)
                length = -seps[u]
                group: list[str] = []
                gids: set[int] = set()
                limit_b = min(n, u + MAX_GROUP)
                for b in range(u + 1, limit_b + 1):
                    j = b - 1
                    if kinds[j] != UnitKind.LINE:
                        break
                    length += tlens[j] + seps[j]
                    if length > lim.max_state:
                        break
                    group.append(units[j].text)
                    gids.add(tids[j])
                    ev = Publish(
                        t=t,
                        kind=UnitKind.LINE,
                        lines=tuple(group),
                        start=units[u].start,
                        end=units[j].end,
                        first=units[u].idx,
                        last=units[j].idx,
                    )
                    cost = st.cost + late + EXTRA_LINE_COST * (b - u - 1)
                    push(b, _State(cost=cost, h=h2, d=frozenset(gids), back=_Node(st.back, ev)))

    final_layer = layers[n]
    if not final_layer:
        return []
    best: Optional[_State] = None
    for bucket in final_layer.values():
        for st in bucket:
            if best is None or st.cost < best.cost:
                best = st
    out: list[Publish] = []
    node = best.back if best else None
    while node is not None:
        out.append(node.ev)
        node = node.prev
    out.reverse()
    return out


def _cut(text: str, n: int) -> str:
    return text[:n]


def infer_track_url(
    uri: str,
    explicit_url: str = "",
    *,
    artist: str = "",
    title: str = "",
    source_label: str = "",
) -> Optional[str]:
    if explicit_url and explicit_url.startswith(("http://", "https://")) and len(explicit_url) <= 256:
        return explicit_url
    if uri.startswith("spotify:track:"):
        return f"https://open.spotify.com/track/{uri.split(':', 2)[2]}"
    if uri.startswith("ytmusic:track:"):
        return f"https://music.youtube.com/watch?v={uri.split(':', 2)[2]}"
    if title or artist:
        fb = build_fallback_track_url(artist, title, source_label=source_label, uri=uri)
        if fb:
            return fb
    return None


def listen_button_label(uri: str, source_label: str = "", url: str = "") -> str:
    url_low = str(url or "").lower()
    if "open.spotify.com" in url_low:
        return "Listen on Spotify"
    if "music.youtube.com" in url_low:
        return "Listen on YouTube Music"
    if "youtube.com" in url_low or "youtu.be" in url_low:
        return "Listen on YouTube"
    if "music.apple.com" in url_low or "itunes.apple.com" in url_low:
        return "Listen on Apple Music"
    if "deezer.com" in url_low:
        return "Listen on Deezer"
    if "soundcloud.com" in url_low:
        return "Listen on SoundCloud"
    low = f"{uri} {source_label}".lower()
    if "youtube" in low or "ytmusic" in low:
        return "Listen on YouTube Music"
    if "soundcloud" in low:
        return "Listen on SoundCloud"
    if "spotify" in low:
        return "Listen on Spotify"
    return "Open Song"


_GENERIC_SOURCE_LABELS = {
    "",
    "windows media",
    "media",
    "smtc",
    "browser",
}


def listening_app_name(uri: str, source_label: str = "", url: str = "") -> str:
    src_low = str(source_label or "").lower()
    uri_low = str(uri or "").lower()
    url_low = str(url or "").lower()
    for haystack in (src_low, uri_low, url_low):
        if "spotify" in haystack:
            return "Spotify with Lang!ley"
        if "youtube music" in haystack or "music.youtube.com" in haystack or "ytmusic" in haystack:
            return "YouTube Music with Lang!ley"
        if "youtube" in haystack or "www.youtube.com" in haystack or "youtu.be" in haystack:
            return "YouTube with Lang!ley"
        if "apple" in haystack or "itunes" in haystack:
            return "Apple Music with Lang!ley"
        if "soundcloud" in haystack:
            return "SoundCloud with Lang!ley"
        if "tidal" in haystack:
            return "TIDAL with Lang!ley"
        if "deezer" in haystack:
            return "Deezer with Lang!ley"
        if "amazon" in haystack:
            return "Amazon Music with Lang!ley"
        if "twitch" in haystack:
            return "Twitch with Lang!ley"
        if "vlc" in haystack:
            return "VLC with Lang!ley"
    clean = str(source_label or "").strip()
    if clean.lower().startswith("browser · "):
        clean = clean[len("browser · "):].strip()
    if clean.lower() in _GENERIC_SOURCE_LABELS:
        clean = "Music"
    return _cut(f"{clean} with Lang!ley", 128)


def build_activity_payload(
    *,
    title: str,
    artist: str,
    album: str,
    art: str,
    uri: str,
    track_url: str,
    source_label: str,
    lines: list[str],
    timing: Optional[tuple[int, int]],
    settings: PresenceSettings,
    now_ms: int,
) -> dict[str, Any]:
    clean_lines = [ln for ln in lines if ln]

    if not settings.show_music and settings.show_lyrics:
        state_str = _cut(join_lines(clean_lines), MAX_STATE) if clean_lines else "♪ "
        if len(state_str) < 2:
            state_str = state_str.ljust(2)
        return {
            "type": 2,  # Listening
            "name": "Sor!yu Lyrics with Lang!ley",
            "details": "♪ Synced Lyrics",
            "state": state_str,
            "status_display_type": STATUS_DISPLAY_NAME,
            "assets": {
                "large_image": settings.custom_image.strip() or "asukaa_logo",
                "large_text": "Sor!yu Lyrics",
                "small_image": "asukaa_logo",
                "small_text": "Lang!ley by Asukaa (asukaa.de)",
            },
        }

    label = _cut(f"{title} — {artist}" if artist else title, 128)
    hover = next((x.strip() for x in (album, artist, label) if len(x.strip()) >= 2), label)
    picture = settings.custom_image.strip() or art.strip() or "asukaa_logo"
    page = infer_track_url(uri, track_url, artist=artist, title=title, source_label=source_label)

    if settings.show_music and not settings.show_lyrics and not clean_lines:
        details_str = _cut(title or artist or "Listening", 128)
        state_str = _cut(
            f"by {artist}" if artist else (album or source_label or "Listening"),
            MAX_STATE,
        )
    else:
        details_str = label
        state_str = _cut(join_lines(clean_lines), MAX_STATE) if clean_lines else "— "

    if len(details_str) < 2:
        details_str = details_str.ljust(2)
    if len(state_str) < 2:
        state_str = state_str.ljust(2)

    act: dict[str, Any] = {
        "type": 2,  # Listening
        "name": listening_app_name(uri, source_label, page or ""),
        "details": details_str,
        "state": state_str,
        "status_display_type": STATUS_DISPLAY_DETAILS if settings.status_shows_song else STATUS_DISPLAY_NAME,
        "assets": {
            "large_image": picture,
            "large_text": _cut(hover, 128),
            "small_image": "asukaa_logo",
            "small_text": "Lang!ley by Asukaa (asukaa.de)",
        },
    }

    if settings.link_track and page:
        act["details_url"] = page
        act["assets"]["large_url"] = page
    if settings.listen_button and page:
        act["buttons"] = [{"label": listen_button_label(uri, source_label, page), "url": page}]

    if timing is not None:
        pos_ms, dur_ms = timing
        if dur_ms > 0:
            start = now_ms - pos_ms
            act["timestamps"] = {"start": start, "end": start + dur_ms}

    return act


@dataclass
class PresenceEffect:
    kind: str
    value: Any = None


class PresenceController:

    def __init__(self, enabled: bool = True, now_s: float = 0.0):
        self.fresh = True
        self.rl: deque[float] = deque()
        self.last_uri: Optional[str] = None
        self.was_playing = False
        self.settle: Optional[tuple[float, str]] = None  # (since, "track"|"burst"|"resume")
        self.last_change: Optional[float] = None
        self.resume_uri: Optional[str] = None
        self.pause_since: Optional[tuple[float, float]] = None
        self.owed: Optional[str] = None  # "pause" | "off" | "blacklist"
        self.bar_behind_s = 0.0
        self.bar_fix_at: Optional[float] = None
        self.last_jump: Optional[float] = None
        self.seek_fix_at: Optional[float] = None
        self.bar_at: Optional[tuple[float, float]] = None
        self.hold_until: Optional[float] = None
        self.rpc_was_enabled = enabled
        self.shown: tuple[str, ...] = ()
        self.upcoming: Optional[list[Publish]] = None
        self.plan_src: Optional[tuple[Lyrics, int]] = None
        self.plan_anchor: tuple[float, float] = (0.0, now_s)
        self.units: list[Unit] = []
        self.cur_key: Optional[tuple[UnitKind, int]] = None
        self.cur_line: Optional[str] = None
        self.cur_seen = False
        self.rl_noted: Optional[tuple[Optional[str], Optional[tuple[UnitKind, int]]]] = None
        self.have_presence = False

    def restart(self, enabled: bool, now_s: float) -> None:
        rl = deque(self.rl)
        self.__init__(enabled=enabled, now_s=now_s)
        self.rl = rl

    def _reset_track_state(self) -> None:
        self.last_uri = None
        self.was_playing = False
        self.settle = None
        self.last_jump = None
        self.seek_fix_at = None
        self.hold_until = None
        self.pause_since = None
        self.bar_behind_s = 0.0
        self.bar_fix_at = None
        self.shown = ()
        self.upcoming = None
        self.cur_key = None

    def _prune(self, now_s: float) -> None:
        while self.rl and (now_s - self.rl[0]) >= RATE_WINDOW_S:
            self.rl.popleft()

    def free_slots(self, now_s: float) -> int:
        self._prune(now_s)
        return max(0, RATE_CALLS - len(self.rl))

    def has_slot(self, now_s: float) -> bool:
        return self.free_slots(now_s) > 0

    def _sent(self, now_s: float) -> None:
        self.rl.append(now_s)
        self.have_presence = True
        self.owed = None
        self.seek_fix_at = None
        self.bar_at = None
        self.bar_behind_s = 0.0
        self.bar_fix_at = None

    def record_external(self, now_s: float) -> None:
        self._sent(now_s)
        self.shown = ()
        self.upcoming = None

    def _gate_until(self, lyrics_known: bool) -> Optional[float]:
        settle_at: Optional[float] = None
        if self.settle is not None:
            since, kind = self.settle
            if kind == "track" and lyrics_known:
                wait = KNOWN_SETTLE_S
            elif kind == "resume" and lyrics_known:
                wait = RESUME_SETTLE_S
            else:
                wait = CALIBRATION_S
            settle_at = since + wait
        if settle_at is not None and self.hold_until is not None:
            return max(settle_at, self.hold_until)
        return settle_at if settle_at is not None else self.hold_until

    def _settle_owed(
        self,
        snap: PlaybackSnapshot,
        now_s: float,
        now_ms: int,
        settings: PresenceSettings,
        out: list[PresenceEffect],
    ) -> None:
        why = self.owed
        if not why:
            return
        indicator = why == "pause" and settings.show_paused and snap.track is not None and not snap.track.blacklisted
        if not indicator and not self.have_presence:
            self.owed = None
            if why == "pause":
                out.append(PresenceEffect("line", ""))
            return
        keep = PAUSE_RESERVE if why == "pause" else 0
        if self.free_slots(now_s) <= keep:
            return
        self.owed = None
        self.rl.append(now_s)
        if indicator and snap.track is not None:
            t = snap.track
            payload = build_activity_payload(
                title=t.title,
                artist=t.artist,
                album=t.album,
                art=t.album_art,
                uri=t.uri,
                track_url=t.track_url,
                source_label=t.source_label,
                lines=[PAUSED_TEXT],
                timing=None,
                settings=settings,
                now_ms=now_ms,
            )
            out.append(PresenceEffect("send", payload))
            self.have_presence = True
            out.append(PresenceEffect("log", "Discord RPC set to Paused"))
        else:
            out.append(PresenceEffect("send", None))
            self.have_presence = False
            out.append(PresenceEffect("log", "Discord RPC cleared"))
        if why == "pause":
            out.append(PresenceEffect("line", ""))

    def _unit_at(self, pos_ms: float) -> Optional[Unit]:
        if not self.units:
            return None
        starts = [u.start for u in self.units]
        i = bisect.bisect_right(starts, pos_ms) - 1
        if i < 0:
            return None
        u = self.units[i]
        return u if pos_ms < u.end else None

    def tick(
        self,
        snap: PlaybackSnapshot,
        now_s: float,
        now_ms: int,
        settings: PresenceSettings,
    ) -> list[PresenceEffect]:
        out: list[PresenceEffect] = []
        if not snap.discord_connected:
            if not self.fresh:
                self.restart(settings.enabled, now_s)
            return out
        self.fresh = False

        if not settings.enabled or (not settings.show_music and not settings.show_lyrics):
            if self.rpc_was_enabled:
                self.rpc_was_enabled = False
                self._reset_track_state()
                self.resume_uri = None
                self.owed = "off"
                out.append(PresenceEffect("line", ""))
                out.append(PresenceEffect("log", "Discord RPC paused by toggle"))
            self._settle_owed(snap, now_s, now_ms, settings, out)
            return out

        if not self.rpc_was_enabled:
            self._reset_track_state()
            self.rpc_was_enabled = True
            if snap.is_playing:
                self.owed = None
            out.append(PresenceEffect("log", "Discord RPC enabled"))

        if not snap.is_playing:
            if self.was_playing:
                self.was_playing = False
                self.resume_uri = self.last_uri
                self.pause_since = (now_s, float(snap.estimated_position_ms(now_ms) + settings.offset_ms))
            if self.pause_since is not None and (now_s - self.pause_since[0]) >= PAUSE_HOLD_S:
                self.pause_since = None
                self._reset_track_state()
                self.owed = "pause"
            self._settle_owed(snap, now_s, now_ms, settings, out)
            return out

        self.was_playing = True
        track = snap.track
        if track is None or not track.title:
            return out

        paused = self.pause_since
        self.pause_since = None
        resume_uri = self.resume_uri
        self.resume_uri = None
        if paused is not None:
            away = max(0.0, now_s - paused[0])
            if away >= PAUSE_HOLD_S:
                self._reset_track_state()
            elif self.last_uri == track.uri:
                moved_s = max(0.0, ((snap.estimated_position_ms(now_ms) + settings.offset_ms) - paused[1]) / 1000.0)
                if self.have_presence:
                    self.bar_behind_s += max(0.0, away - moved_s)
                    self.bar_fix_at = (now_s + BAR_SETTLE_S) if self.bar_behind_s > BAR_TOLERANCE_S else None
                else:
                    self.settle = (now_s, "resume")
                    self.upcoming = None

        if track.blacklisted:
            if self.last_uri != track.uri:
                self.last_uri = track.uri
                self.shown = ()
                self.upcoming = None
                self.owed = "blacklist"
                out.append(PresenceEffect("line", "— blacklisted —"))
            self._settle_owed(snap, now_s, now_ms, settings, out)
            return out

        self.owed = None
        if self.last_uri != track.uri:
            resumed = resume_uri == track.uri
            self.last_uri = track.uri
            self.shown = ()
            self.upcoming = None
            self.cur_key = None
            self.last_jump = None
            self.seek_fix_at = None
            self.hold_until = None
            self.bar_behind_s = 0.0
            self.bar_fix_at = None
            if resumed:
                kind = "resume"
            else:
                burst = self.last_change is not None and (now_s - self.last_change) < BURST_WINDOW_S
                self.last_change = now_s
                kind = "burst" if burst else "track"
            self.settle = (now_s, kind)

        eff_lyrics = snap.lyrics if settings.show_lyrics else Lyrics(mode="none")
        known = not eff_lyrics.is_none
        if not settings.show_music and settings.show_lyrics and eff_lyrics.is_none:
            if self.have_presence:
                self.have_presence = False
                self.shown = ()
                self.upcoming = None
                out.append(PresenceEffect("send", None))
                out.append(PresenceEffect("line", ""))
                out.append(PresenceEffect("log", "Discord RPC cleared (no lyrics in lyrics-only mode)"))
            return out
        if self.bar_fix_at is not None and now_s >= self.bar_fix_at:
            self.bar_fix_at = None
            self.shown = ()
            self.upcoming = None
        if self.seek_fix_at is not None and now_s >= self.seek_fix_at:
            self.seek_fix_at = None
            self.shown = ()
            self.upcoming = None

        pos = float(snap.estimated_position_ms(now_ms) + settings.offset_ms)
        since_anchor = max(0.0, (now_s - self.plan_anchor[1]) * 1000.0)
        jumped = self.plan_src is not None and abs(pos - self.plan_anchor[0] - since_anchor) > PLAN_DRIFT_MS
        if jumped:
            self.cur_key = None
            drag = self.last_jump is not None and (now_s - self.last_jump) < SEEK_BURST_S
            self.last_jump = now_s
            paused_ms = self.bar_behind_s * 1000.0
            if self.bar_at is not None:
                off = pos - self.bar_at[0] - max(0.0, (now_s - self.bar_at[1]) * 1000.0) + paused_ms
                self.seek_fix_at = (now_s + SEEK_BAR_S) if abs(off) > PLAN_DRIFT_MS else None
            if drag:
                self.hold_until = now_s + SEEK_SETTLE_S

        src_key = (
            eff_lyrics,
            snap.duration_ms,
            settings.show_music,
            settings.show_lyrics,
            track.album_art,
            track.track_url,
        )
        src_changed = self.plan_src is None or self.plan_src != src_key
        if self.upcoming is None or jumped or src_changed or pos >= self.plan_anchor[0] + PLAN_HORIZON_MS / 2.0:
            self._prune(now_s)
            if src_changed:
                self.shown = ()
                self.upcoming = None
                gaps = instrumental_gaps(eff_lyrics.synced, snap.duration_ms) if eff_lyrics.mode == "synced" else []
                self.units = build_units(eff_lyrics, snap.duration_ms, gaps)
                self.plan_src = (
                    Lyrics(
                        mode=eff_lyrics.mode,
                        synced=list(eff_lyrics.synced),
                        plain=list(eff_lyrics.plain),
                        source=eff_lyrics.source,
                    ),
                    snap.duration_ms,
                    settings.show_music,
                    settings.show_lyrics,
                    track.album_art,
                    track.track_url,
                )
            hist = [pos - max(0.0, (now_s - x) * 1000.0) for x in self.rl]
            gate = self._gate_until(known)
            wait_ms = max(0.0, (gate - now_s) * 1000.0) if gate is not None else 0.0
            self.upcoming = plan_updates(self.units, pos, hist, self.shown, pos + wait_ms)
            self.plan_anchor = (pos, now_s)

        u = self._unit_at(pos)
        key = (u.kind, u.start) if u is not None else None
        if key != self.cur_key:
            if self.cur_key is not None and not self.cur_seen and self.cur_line:
                out.append(PresenceEffect("dropped", None))
                out.append(PresenceEffect("log", f"Dropped · {_cut(self.cur_line, 40)}"))
            self.cur_key = key
            self.cur_seen = False
            self.cur_line = u.text if (u is not None and u.kind == UnitKind.LINE) else None
        if self.cur_line is not None and self.cur_line in self.shown:
            self.cur_seen = True

        if not self.upcoming:
            return out
        ev = self.upcoming[0]
        if pos >= ev.end:
            self.upcoming = None
            return out
        if pos < ev.t:
            gate = self._gate_until(known)
            calibrated = gate is None or now_s >= gate
            noted = (self.last_uri, key)
            if self.cur_line is not None and not self.cur_seen and calibrated and self.rl_noted != noted:
                self.rl_noted = noted
                w = (ev.t - pos) / 1000.0
                out.append(PresenceEffect("log", f"Rate limited · {w:.1f}s"))
                out.append(PresenceEffect("rate_limited", w))
            return out
        if not self.has_slot(now_s):
            return out

        timing = (snap.estimated_position_ms(now_ms), snap.duration_ms)
        if ev.kind == UnitKind.LINE:
            lines = list(ev.lines)
            payload = build_activity_payload(
                title=track.title,
                artist=track.artist,
                album=track.album,
                art=track.album_art,
                uri=track.uri,
                track_url=track.track_url,
                source_label=track.source_label,
                lines=lines,
                timing=timing,
                settings=settings,
                now_ms=now_ms,
            )
            display = join_lines(lines)
            out.append(PresenceEffect("send", payload))
            out.append(PresenceEffect("log", f"RPC ({len(lines)}L) · {_cut(display, 55)}"))
            out.append(PresenceEffect("line", display))
        elif ev.kind == UnitKind.GAP:
            payload = build_activity_payload(
                title=track.title,
                artist=track.artist,
                album=track.album,
                art=track.album_art,
                uri=track.uri,
                track_url=track.track_url,
                source_label=track.source_label,
                lines=[settings.instrumental_text],
                timing=timing,
                settings=settings,
                now_ms=now_ms,
            )
            out.append(PresenceEffect("send", payload))
            out.append(PresenceEffect("log", f"RPC instrumental ({(ev.end - ev.start) / 1000.0:.1f}s)"))
            out.append(PresenceEffect("line", settings.instrumental_text))
        else:
            if not settings.show_music and settings.show_lyrics:
                return out
            payload = build_activity_payload(
                title=track.title,
                artist=track.artist,
                album=track.album,
                art=track.album_art,
                uri=track.uri,
                track_url=track.track_url,
                source_label=track.source_label,
                lines=[],
                timing=timing,
                settings=settings,
                now_ms=now_ms,
            )
            out.append(PresenceEffect("send", payload))
            out.append(PresenceEffect("log", f"RPC title-only · {track.artist} — {track.title}"))
            out.append(PresenceEffect("line", ""))

        self._sent(now_s)
        self.bar_at = (pos, now_s)
        self.shown = shown_for(ev)
        if self.cur_line is not None and self.cur_line in self.shown:
            self.cur_seen = True
        self.upcoming = None
        return out

