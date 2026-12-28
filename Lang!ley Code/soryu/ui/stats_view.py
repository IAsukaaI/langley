from __future__ import annotations

import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import filedialog
from typing import Callable

from PIL import Image, ImageDraw, ImageFont

from soryu import theme as T
from soryu.engine import SoryuEngine
from soryu.widgets import (
    Card,
    FlatButton,
    HeatmapCanvas,
    ScrollableFrame,
    SectionHeader,
    StatTile,
    format_duration_human,
)


class StatsView(tk.Frame):
    def __init__(self, parent: tk.Misc, engine: SoryuEngine, on_toast: Callable[[str], None]):
        super().__init__(parent, bg=T.BG_APP)
        self.engine = engine
        self._toast = on_toast
        self._build()

    def scroll_wheel(self, delta: int) -> None:
        self.scroll.scroll_wheel(delta)

    def _build(self) -> None:
        hdr = SectionHeader(self, "Stats & Wrapped", "Listening insights, activity heatmap, and monthly summary card.")
        hdr.pack(fill="x", padx=20, pady=(18, 12))
        FlatButton(hdr.right, "Refresh", command=self.reload, variant="secondary", padx=12, pady=5).pack(side="left", padx=(0, 8))
        FlatButton(hdr.right, "Save Wrapped PNG", command=self._export_wrapped_png, variant="primary", padx=12, pady=5).pack(side="left")

        self.scroll = ScrollableFrame(self, bg=T.BG_APP)
        self.scroll.pack(fill="both", expand=True, padx=20, pady=(0, 18))

        tiles = tk.Frame(self.scroll.inner, bg=T.BG_APP)
        tiles.pack(fill="x", pady=(0, 12))
        for i in range(4):
            tiles.columnconfigure(i, weight=1)

        self.tile_plays = StatTile(tiles, "Total Plays", "0", "All time")
        self.tile_plays.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self.tile_time = StatTile(tiles, "Listening Time", "0m", "Recorded")
        self.tile_time.grid(row=0, column=1, sticky="nsew", padx=4)
        self.tile_artists = StatTile(tiles, "Unique Artists", "0", "Discovered")
        self.tile_artists.grid(row=0, column=2, sticky="nsew", padx=4)
        self.tile_streak = StatTile(tiles, "Best Streak", "0d", "Consecutive days")
        self.tile_streak.grid(row=0, column=3, sticky="nsew", padx=(8, 0))

        self.hm_card = Card(self.scroll.inner, title="Activity Heatmap", subtitle="Plays per day over the last 26 weeks.")
        self.hm_card.pack(fill="x", pady=(0, 12))
        self.heatmap = HeatmapCanvas(self.hm_card.body, weeks=26, bg=T.BG_CARD)
        self.heatmap.pack(anchor="w")

        cols = tk.Frame(self.scroll.inner, bg=T.BG_APP)
        cols.pack(fill="x", pady=(0, 12))
        cols.columnconfigure(0, weight=1)
        cols.columnconfigure(1, weight=1)

        self.artists_card = Card(cols, title="Top Artists", subtitle="Most played artists overall.")
        self.artists_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.artists_box = tk.Frame(self.artists_card.body, bg=T.BG_CARD)
        self.artists_box.pack(fill="both", expand=True)

        self.tracks_card = Card(cols, title="Top Tracks", subtitle="Songs on heavy rotation.")
        self.tracks_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        self.tracks_box = tk.Frame(self.tracks_card.body, bg=T.BG_CARD)
        self.tracks_box.pack(fill="both", expand=True)

        today = date.today()
        self.wrapped_card = Card(
            self.scroll.inner,
            title=f"Monthly Wrapped · {today.strftime('%B %Y')}",
            subtitle="Snapshot of your listening highlights this month.",
        )
        self.wrapped_card.pack(fill="x", pady=(0, 12))
        self.wrapped_lbl = tk.Label(
            self.wrapped_card.body,
            text="No plays recorded this month yet.",
            bg=T.BG_CARD,
            fg=T.TEXT_SECONDARY,
            font=T.font(10),
            justify="left",
            anchor="w",
        )
        self.wrapped_lbl.pack(fill="x")

    def reload(self) -> None:
        st = self.engine.db.get_overview_stats()
        self.tile_plays.set(str(st["plays"]), f"{st['active_days']} active days")
        self.tile_time.set(format_duration_human(int(st["listened_ms"])), "Total listened")
        self.tile_artists.set(str(st["unique_artists"]), "Distinct artists")
        self.tile_streak.set(f"{st['longest_streak']}d", "Longest streak")

        self.heatmap.set_data(self.engine.db.plays_per_day(182))

        for w in self.artists_box.winfo_children():
            w.destroy()
        artists = st["top_artists_all"]
        if not artists:
            tk.Label(self.artists_box, text="No artists recorded yet.", bg=T.BG_CARD, fg=T.TEXT_MUTED, font=T.font(9)).pack(anchor="w")
        else:
            for idx, (name, count) in enumerate(artists, start=1):
                row = tk.Frame(self.artists_box, bg=T.BG_CARD_ALT, highlightthickness=1, highlightbackground=T.BORDER)
                row.pack(fill="x", pady=2)
                tk.Label(row, text=f"{idx}.", bg=T.BG_CARD_ALT, fg=T.ACCENT_SOFT, font=T.font(9, "bold"), width=3).pack(side="left", padx=(6, 2), pady=5)
                tk.Label(row, text=name, bg=T.BG_CARD_ALT, fg=T.TEXT_PRIMARY, font=T.font(9), anchor="w").pack(side="left", fill="x", expand=True)
                tk.Label(row, text=f"{count} plays", bg=T.BG_CARD_ALT, fg=T.TEXT_MUTED, font=T.font(8)).pack(side="right", padx=10)

        for w in self.tracks_box.winfo_children():
            w.destroy()
        tracks = st["top_tracks"]
        if not tracks:
            tk.Label(self.tracks_box, text="No tracks recorded yet.", bg=T.BG_CARD, fg=T.TEXT_MUTED, font=T.font(9)).pack(anchor="w")
        else:
            for idx, (title, artist, _art, count, _ms) in enumerate(tracks, start=1):
                row = tk.Frame(self.tracks_box, bg=T.BG_CARD_ALT, highlightthickness=1, highlightbackground=T.BORDER)
                row.pack(fill="x", pady=2)
                tk.Label(row, text=f"{idx}.", bg=T.BG_CARD_ALT, fg=T.ACCENT_SOFT, font=T.font(9, "bold"), width=3).pack(side="left", padx=(6, 2), pady=5)
                tk.Label(row, text=f"{title} — {artist}", bg=T.BG_CARD_ALT, fg=T.TEXT_PRIMARY, font=T.font(9), anchor="w").pack(side="left", fill="x", expand=True)
                tk.Label(row, text=f"{count}×", bg=T.BG_CARD_ALT, fg=T.TEXT_MUTED, font=T.font(8)).pack(side="right", padx=10)

        today = date.today()
        m = self.engine.db.month_summary(today.year, today.month)
        if m.plays == 0:
            self.wrapped_lbl.configure(text="Listen to a few tracks this month to generate your Sor!yu Wrapped summary.")
        else:
            lines = [
                f"Plays: {m.plays}   ·   Listening time: {format_duration_human(m.listened_ms)}   ·   Artists: {m.unique_artists}   ·   Active days: {m.active_days}",
            ]
            if m.top_song:
                lines.append(f"Top Track: {m.top_song[0]} — {m.top_song[1]} ({m.top_song[3]} plays)")
            if m.top_artist:
                lines.append(f"Top Artist: {m.top_artist[0]} ({m.top_artist[1]} plays)")
            if m.busiest_hour is not None:
                lines.append(f"Peak Listening Hour: {m.busiest_hour[0]:02d}:00 ({m.busiest_hour[1]} plays)   ·   Streak: {m.longest_streak}d")
            self.wrapped_lbl.configure(text="\n".join(lines))

    def _export_wrapped_png(self) -> None:
        today = date.today()
        m = self.engine.db.month_summary(today.year, today.month)
        path = filedialog.asksaveasfilename(
            title="Save Monthly Wrapped Card",
            initialfile=f"soryu-wrapped-{today.year}-{today.month:02d}.png",
            defaultextension=".png",
            filetypes=[("PNG Image", "*.png")],
        )
        if not path:
            return

        w, h = 720, 420
        img = Image.new("RGB", (w, h), T.BG_APP)
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle([20, 20, w - 20, h - 20], radius=16, fill=T.BG_CARD, outline=T.BORDER, width=2)
        draw.rectangle([20, 20, 26, h - 20], fill=T.ACCENT)

        try:
            f_title = ImageFont.truetype("seguisb.ttf", 28)
            f_sub = ImageFont.truetype("segoeui.ttf", 16)
            f_stat = ImageFont.truetype("seguisb.ttf", 22)
            f_body = ImageFont.truetype("segoeui.ttf", 15)
        except Exception:
            f_title = f_sub = f_stat = f_body = ImageFont.load_default()

        draw.text((54, 46), f"Sor!yu Wrapped · {today.strftime('%B %Y')}", fill=T.TEXT_PRIMARY, font=f_title)
        draw.text((54, 84), "Personal Listening Summary", fill=T.ACCENT_SOFT, font=f_sub)

        cards = [
            ("PLAYS", str(m.plays)),
            ("TIME", format_duration_human(m.listened_ms)),
            ("ARTISTS", str(m.unique_artists)),
            ("STREAK", f"{m.longest_streak}d"),
        ]
        for i, (k, v) in enumerate(cards):
            x0 = 54 + i * 158
            draw.rounded_rectangle([x0, 128, x0 + 144, 212], radius=10, fill=T.BG_CARD_ALT, outline=T.BORDER, width=1)
            draw.text((x0 + 14, 140), k, fill=T.TEXT_MUTED, font=f_body)
            draw.text((x0 + 14, 168), v, fill=T.TEXT_PRIMARY, font=f_stat)

        y = 242
        top_song = f"{m.top_song[0]} — {m.top_song[1]} ({m.top_song[3]}×)" if m.top_song else "—"
        top_artist = f"{m.top_artist[0]} ({m.top_artist[1]} plays)" if m.top_artist else "—"
        peak = f"{m.busiest_hour[0]:02d}:00" if m.busiest_hour else "—"
        draw.text((54, y), f"Top Track:   {top_song}", fill=T.TEXT_PRIMARY, font=f_body)
        draw.text((54, y + 34), f"Top Artist:  {top_artist}", fill=T.TEXT_SECONDARY, font=f_body)
        draw.text((54, y + 68), f"Peak Hour:   {peak}   ·   Active Days: {m.active_days}", fill=T.TEXT_MUTED, font=f_body)

        img.save(path, format="PNG")
        self._toast(f"Saved Wrapped card to {Path(path).name}")

