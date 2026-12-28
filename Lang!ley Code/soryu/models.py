from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional


def now_ms() -> int:
    return int(time.time() * 1000)


@dataclass(frozen=True)
class LyricLine:
    start_ms: int
    words: str


@dataclass(frozen=True)
class Gap:
    start_ms: int
    end_ms: int
    gap_ms: int
    key: int


@dataclass
class Lyrics:
    mode: str = "none"  # "synced" | "plain" | "none"
    synced: list[LyricLine] = field(default_factory=list)
    plain: list[str] = field(default_factory=list)
    source: str = ""

    @property
    def is_none(self) -> bool:
        return self.mode == "none"

    @property
    def line_count(self) -> int:
        return len(self.synced) if self.synced else len(self.plain)


@dataclass
class Track:
    uri: str = ""
    title: str = ""
    artist: str = ""
    album: str = ""
    album_art: str = ""
    album_art_bytes: Optional[bytes] = None
    track_url: str = ""
    page_url: str = ""
    duration_ms: int = 0
    source_kind: str = ""     # "spotify" | "ytmusic" | "browser" | "smtc"
    source_label: str = ""
    raw_title: str = ""
    raw_artist: str = ""
    blacklisted: bool = False


@dataclass
class PlayerControls:
    volume: float = 1.0
    shuffle: bool = False
    repeat: int = 0  # 0 off, 1 all, 2 one
    liked: bool = False
    can_seek: bool = True
    can_volume: bool = False


@dataclass
class SourceStatus:
    key: str
    name: str
    status: str = "off"
    detail: str = ""
    auth_code: str = ""


@dataclass
class PlaybackSnapshot:
    track: Optional[Track] = None
    lyrics: Lyrics = field(default_factory=Lyrics)
    position_ms: int = 0
    position_at_ms: int = 0
    duration_ms: int = 0
    is_playing: bool = False
    controls: PlayerControls = field(default_factory=PlayerControls)
    active_source: str = ""
    active_source_label: str = ""
    discord_connected: bool = False
    discord_user: str = ""
    discord_error: str = ""
    discord_line: str = ""
    rpc_enabled: bool = True
    dropped_lines: int = 0
    rate_limited_s: float = 0.0
    rate_limited_at_ms: int = 0
    sources: dict[str, SourceStatus] = field(default_factory=dict)
    sleep_timer_end_ms: int = 0
    sleep_after_track: bool = False

    def estimated_position_ms(self, current_ms: Optional[int] = None) -> int:
        if current_ms is None:
            current_ms = now_ms()
        pos = self.position_ms
        if self.is_playing and self.position_at_ms > 0:
            pos += max(0, current_ms - self.position_at_ms)
        if self.duration_ms > 0:
            pos = min(pos, self.duration_ms)
        return max(0, pos)

