from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from .models import LyricLine, Lyrics

SCHEMA = """
CREATE TABLE IF NOT EXISTS plays (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    track_uri   TEXT NOT NULL DEFAULT '',
    artist      TEXT NOT NULL DEFAULT '',
    title       TEXT NOT NULL DEFAULT '',
    album_art   TEXT NOT NULL DEFAULT '',
    track_url   TEXT NOT NULL DEFAULT '',
    source_name TEXT NOT NULL DEFAULT '',
    played_at   TEXT NOT NULL,
    listened_ms INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_plays_played_at ON plays(played_at);
CREATE TABLE IF NOT EXISTS lyrics (
    track_uri  TEXT PRIMARY KEY,
    mode       TEXT NOT NULL,
    synced     TEXT NOT NULL DEFAULT '[]',
    plain      TEXT NOT NULL DEFAULT '[]',
    source     TEXT NOT NULL DEFAULT '',
    fetched_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lyric_pins (
    track_uri  TEXT PRIMARY KEY,
    mode       TEXT NOT NULL,
    synced     TEXT NOT NULL DEFAULT '[]',
    plain      TEXT NOT NULL DEFAULT '[]',
    source     TEXT NOT NULL DEFAULT '',
    pinned_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS translations (
    source_text TEXT NOT NULL,
    target_lang TEXT NOT NULL,
    translated  TEXT NOT NULL DEFAULT '',
    romanised   TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (source_text, target_lang)
);
"""


@dataclass
class HistoryEntry:
    id: int
    track_uri: str
    artist: str
    title: str
    album_art: str
    track_url: str
    source_name: str
    played_at: str
    listened_ms: int
    mode: str
    synced_count: int
    plain_count: int


@dataclass
class MonthSummary:
    year: int
    month: int
    plays: int
    listened_ms: int
    unique_artists: int
    top_song: Optional[tuple[str, str, str, int]]  # title, artist, art, plays
    top_artist: Optional[tuple[str, int]]
    busiest_hour: Optional[tuple[int, int]]
    longest_streak: int
    active_days: int


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def longest_streak(day_strings: list[str]) -> int:
    parsed: set[date] = set()
    for s in day_strings:
        try:
            parsed.add(date.fromisoformat(s[:10]))
        except ValueError:
            continue
    best = 0
    for d in parsed:
        if (d - timedelta(days=1)) in parsed:
            continue
        cur = 1
        while (d + timedelta(days=cur)) in parsed:
            cur += 1
        if cur > best:
            best = cur
    return best


def _serialize_synced(lines: list[LyricLine]) -> str:
    return json.dumps([{"startMs": ln.start_ms, "words": ln.words} for ln in lines], ensure_ascii=False)


def _deserialize_synced(raw: str) -> list[LyricLine]:
    try:
        items = json.loads(raw or "[]")
        out: list[LyricLine] = []
        for it in items:
            if isinstance(it, dict):
                ms = int(it.get("startMs", it.get("start_ms", 0)))
                words = str(it.get("words", ""))
                out.append(LyricLine(start_ms=ms, words=words))
        return out
    except Exception:
        return []


class HistoryStore:

    def __init__(self, data_dir: Path):
        self.db_path = data_dir / "history.db"
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.executescript(SCHEMA)
            self._conn.commit()
        self.enabled = True
        self._current_play_id: int = 0
        self._session_plays: list[HistoryEntry] = []

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def clear_current(self) -> None:
        self._current_play_id = 0

    @property
    def current_play_id(self) -> int:
        return self._current_play_id

    def record_play(
        self,
        uri: str,
        artist: str,
        title: str,
        art: str = "",
        track_url: str = "",
        source_name: str = "",
        played_at: Optional[str] = None,
    ) -> int:
        ts = played_at or now_iso()
        with self._lock:
            if self.enabled:
                cur = self._conn.execute(
                    "INSERT INTO plays(track_uri, artist, title, album_art, track_url, source_name, played_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (uri, artist, title, art, track_url, source_name, ts),
                )
                self._conn.commit()
                self._current_play_id = int(cur.lastrowid or 0)
                return self._current_play_id
            neg_id = -(len(self._session_plays) + 1)
            self._session_plays.append(
                HistoryEntry(
                    id=neg_id,
                    track_uri=uri,
                    artist=artist,
                    title=title,
                    album_art=art,
                    track_url=track_url,
                    source_name=source_name,
                    played_at=ts,
                    listened_ms=0,
                    mode="none",
                    synced_count=0,
                    plain_count=0,
                )
            )
            self._current_play_id = neg_id
            return neg_id

    def set_listened(self, play_id: int, listened_ms: int) -> None:
        if play_id == 0:
            return
        with self._lock:
            if play_id < 0:
                for p in self._session_plays:
                    if p.id == play_id:
                        p.listened_ms = max(0, listened_ms)
                        break
                return
            self._conn.execute(
                "UPDATE plays SET listened_ms = ? WHERE id = ?",
                (max(0, int(listened_ms)), play_id),
            )
            self._conn.commit()

    def cache_lyrics(self, uri: str, lyrics: Lyrics) -> None:
        if not uri or lyrics.is_none or not self.enabled:
            return
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO lyrics(track_uri, mode, synced, plain, source, fetched_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    uri,
                    lyrics.mode,
                    _serialize_synced(lyrics.synced),
                    json.dumps(lyrics.plain, ensure_ascii=False),
                    lyrics.source,
                    now_iso(),
                ),
            )
            self._conn.commit()

    def pin_lyrics(self, uri: str, lyrics: Lyrics) -> None:
        if not uri or lyrics.is_none:
            return
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO lyric_pins(track_uri, mode, synced, plain, source, pinned_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    uri,
                    lyrics.mode,
                    _serialize_synced(lyrics.synced),
                    json.dumps(lyrics.plain, ensure_ascii=False),
                    lyrics.source or "Pinned",
                    now_iso(),
                ),
            )
            self._conn.commit()

    def unpin_lyrics(self, uri: str) -> None:
        if not uri:
            return
        with self._lock:
            self._conn.execute("DELETE FROM lyric_pins WHERE track_uri = ?", (uri,))
            self._conn.commit()

    def get_pinned_lyrics(self, uri: str) -> Optional[Lyrics]:
        if not uri:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT mode, synced, plain, source FROM lyric_pins WHERE track_uri = ?", (uri,)
            ).fetchone()
            if not row:
                return None
            return Lyrics(
                mode=row["mode"],
                synced=_deserialize_synced(row["synced"]),
                plain=json.loads(row["plain"] or "[]"),
                source=row["source"] or "Pinned",
            )

    def get_cached_lyrics(self, uri: str) -> Optional[Lyrics]:
        if not uri:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT mode, synced, plain, source FROM lyrics WHERE track_uri = ?", (uri,)
            ).fetchone()
            if not row:
                return None
            return Lyrics(
                mode=row["mode"],
                synced=_deserialize_synced(row["synced"]),
                plain=json.loads(row["plain"] or "[]"),
                source=row["source"] or "Cache",
            )

    def get_effective_lyrics(self, uri: str) -> Optional[Lyrics]:
        return self.get_pinned_lyrics(uri) or self.get_cached_lyrics(uri)

    def clear_cached_lyrics(self) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM lyrics")
            self._conn.commit()

    def delete_cached_lyrics(self, uri: str) -> None:
        if not uri:
            return
        with self._lock:
            self._conn.execute("DELETE FROM lyrics WHERE track_uri = ?", (uri,))
            self._conn.commit()

    def get_translation(self, text: str, target_lang: str) -> Optional[tuple[str, str]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT translated, romanised FROM translations WHERE source_text = ? AND target_lang = ?",
                (text, target_lang),
            ).fetchone()
            if not row:
                return None
            return row["translated"], row["romanised"]

    def save_translation(self, text: str, target_lang: str, translated: str, romanised: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO translations(source_text, target_lang, translated, romanised) "
                "VALUES (?, ?, ?, ?)",
                (text, target_lang, translated, romanised),
            )
            self._conn.commit()

    def list_history(self, query: str = "", limit: int = 200) -> list[HistoryEntry]:
        q = query.strip().lower()
        eff_mode = "CASE WHEN pn.track_uri IS NOT NULL THEN pn.mode ELSE COALESCE(l.mode, 'none') END"
        eff_synced = "CASE WHEN pn.track_uri IS NOT NULL THEN pn.synced ELSE COALESCE(l.synced, '[]') END"
        eff_plain = "CASE WHEN pn.track_uri IS NOT NULL THEN pn.plain ELSE COALESCE(l.plain, '[]') END"

        sql = f"""
        SELECT p.id, p.track_uri, p.artist, p.title, p.album_art, p.track_url, p.source_name,
               p.played_at, p.listened_ms,
               {eff_mode} AS mode,
               {eff_synced} AS synced_json,
               {eff_plain} AS plain_json
        FROM plays p
        LEFT JOIN lyrics l ON l.track_uri = p.track_uri
        LEFT JOIN lyric_pins pn ON pn.track_uri = p.track_uri
        """
        params: list[object] = []
        if q:
            like = f"%{q}%"
            sql += (
                f" WHERE LOWER(p.title) LIKE ? OR LOWER(p.artist) LIKE ? "
                f" OR LOWER({eff_synced}) LIKE ? OR LOWER({eff_plain}) LIKE ?"
            )
            params.extend([like, like, like, like])
        sql += " ORDER BY p.played_at DESC, p.id DESC LIMIT ?"
        params.append(limit)

        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            entries: list[HistoryEntry] = []
            for p in reversed(self._session_plays):
                if not q or q in p.title.lower() or q in p.artist.lower():
                    entries.append(p)
            for r in rows:
                try:
                    sc = len(json.loads(r["synced_json"] or "[]"))
                except Exception:
                    sc = 0
                try:
                    pc = len(json.loads(r["plain_json"] or "[]"))
                except Exception:
                    pc = 0
                entries.append(
                    HistoryEntry(
                        id=r["id"],
                        track_uri=r["track_uri"],
                        artist=r["artist"],
                        title=r["title"],
                        album_art=r["album_art"],
                        track_url=r["track_url"],
                        source_name=r["source_name"],
                        played_at=r["played_at"],
                        listened_ms=r["listened_ms"] or 0,
                        mode=r["mode"],
                        synced_count=sc,
                        plain_count=pc,
                    )
                )
            return entries

    def delete_play(self, play_id: int) -> None:
        with self._lock:
            if play_id < 0:
                self._session_plays = [p for p in self._session_plays if p.id != play_id]
                return
            self._conn.execute("DELETE FROM plays WHERE id = ?", (play_id,))
            self._conn.commit()

    def clear_history(self) -> None:
        with self._lock:
            self._session_plays.clear()
            self._conn.execute("DELETE FROM plays")
            self._conn.commit()

    def get_overview_stats(self) -> dict[str, object]:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS plays, COALESCE(SUM(listened_ms), 0) AS ms, "
                "COUNT(DISTINCT LOWER(artist)) AS artists FROM plays"
            ).fetchone()
            days = [r[0] for r in self._conn.execute("SELECT DISTINCT substr(played_at, 1, 10) FROM plays").fetchall()]
            cutoff = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%dT00:00:00")
            week_artists = [
                (r[0], r[1])
                for r in self._conn.execute(
                    "SELECT artist, COUNT(*) AS c FROM plays WHERE played_at >= ? AND artist != '' "
                    "GROUP BY artist ORDER BY c DESC LIMIT 8",
                    (cutoff,),
                ).fetchall()
            ]
            all_artists = [
                (r[0], r[1])
                for r in self._conn.execute(
                    "SELECT artist, COUNT(*) AS c FROM plays WHERE artist != '' "
                    "GROUP BY artist ORDER BY c DESC LIMIT 8"
                ).fetchall()
            ]
            top_tracks = [
                (r[0], r[1], r[2], r[3], r[4])
                for r in self._conn.execute(
                    "SELECT title, artist, MAX(album_art), COUNT(*) AS c, COALESCE(SUM(listened_ms), 0) "
                    "FROM plays WHERE title != '' GROUP BY LOWER(title), LOWER(artist) ORDER BY c DESC LIMIT 8"
                ).fetchall()
            ]
            return {
                "plays": row["plays"] if row else 0,
                "listened_ms": row["ms"] if row else 0,
                "unique_artists": row["artists"] if row else 0,
                "longest_streak": longest_streak(days),
                "active_days": len(days),
                "top_artists_7d": week_artists,
                "top_artists_all": all_artists,
                "top_tracks": top_tracks,
            }

    def plays_per_day(self, days_back: int = 182) -> dict[str, int]:
        cutoff = (date.today() - timedelta(days=days_back)).isoformat()
        with self._lock:
            rows = self._conn.execute(
                "SELECT substr(played_at, 1, 10) AS d, COUNT(*) AS c "
                "FROM plays WHERE substr(played_at, 1, 10) >= ? GROUP BY d",
                (cutoff,),
            ).fetchall()
            return {r["d"]: int(r["c"]) for r in rows}

    def month_summary(self, year: int, month: int) -> MonthSummary:
        prefix = f"{year:04d}-{month:02d}-"
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS plays, COALESCE(SUM(listened_ms), 0) AS ms, "
                "COUNT(DISTINCT LOWER(artist)) AS artists FROM plays WHERE played_at LIKE ?",
                (f"{prefix}%",),
            ).fetchone()
            top_song_row = self._conn.execute(
                "SELECT title, artist, MAX(album_art), COUNT(*) AS c FROM plays "
                "WHERE played_at LIKE ? AND title != '' "
                "GROUP BY LOWER(title), LOWER(artist) ORDER BY c DESC LIMIT 1",
                (f"{prefix}%",),
            ).fetchone()
            top_artist_row = self._conn.execute(
                "SELECT artist, COUNT(*) AS c FROM plays WHERE played_at LIKE ? AND artist != '' "
                "GROUP BY artist ORDER BY c DESC LIMIT 1",
                (f"{prefix}%",),
            ).fetchone()
            hour_row = self._conn.execute(
                "SELECT CAST(substr(played_at, 12, 2) AS INTEGER) AS h, COUNT(*) AS c FROM plays "
                "WHERE played_at LIKE ? GROUP BY h ORDER BY c DESC LIMIT 1",
                (f"{prefix}%",),
            ).fetchone()
            days = [
                r[0]
                for r in self._conn.execute(
                    "SELECT DISTINCT substr(played_at, 1, 10) FROM plays WHERE played_at LIKE ?",
                    (f"{prefix}%",),
                ).fetchall()
            ]
            return MonthSummary(
                year=year,
                month=month,
                plays=row["plays"] if row else 0,
                listened_ms=row["ms"] if row else 0,
                unique_artists=row["artists"] if row else 0,
                top_song=(top_song_row[0], top_song_row[1], top_song_row[2], top_song_row[3])
                if top_song_row
                else None,
                top_artist=(top_artist_row[0], top_artist_row[1]) if top_artist_row else None,
                busiest_hour=(hour_row[0], hour_row[1]) if hour_row else None,
                longest_streak=longest_streak(days),
                active_days=len(days),
            )

