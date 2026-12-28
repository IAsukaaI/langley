from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional


def now_ms() -> int:
    return int(time.time() * 1000)


@dataclass
class VideoItem:
    uid: str
    title: str
    creator: str = ""
    service: str = "Video"
    platform_group: str = "streaming"
    source_label: str = ""
    art_url: str = ""
    thumb_bytes: Optional[bytes] = None
    video_url: str = ""
    duration_ms: int = 0
    is_live: bool = False
    blacklisted: bool = False


@dataclass
class VideoSnapshot:
    item: Optional[VideoItem] = None
    is_playing: bool = False
    position_ms: int = 0
    position_at_ms: int = 0
    duration_ms: int = 0
    started_ts: int = 0
    rpc_enabled: bool = True
    discord_connected: bool = False
    discord_user: str = ""

    def estimated_position_ms(self, at_ms: Optional[int] = None) -> int:
        if self.item is None:
            return 0
        pos = max(0, int(self.position_ms))
        if self.is_playing and self.position_at_ms > 0:
            ref = now_ms() if at_ms is None else at_ms
            elapsed = max(0, min(600_000, ref - self.position_at_ms))
            pos += elapsed
        dur = self.duration_ms or self.item.duration_ms
        if dur > 0:
            pos = min(pos, dur)
        return pos

