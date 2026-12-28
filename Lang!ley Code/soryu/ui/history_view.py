from __future__ import annotations

import tkinter as tk
import webbrowser
from collections import defaultdict
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Callable

from soryu import theme as T
from soryu.database import HistoryEntry
from soryu.engine import SoryuEngine
from soryu.lyrics import format_lrc
from soryu.widgets import (
    Card,
    DarkEntry,
    FlatButton,
    ScrollableFrame,
    SectionHeader,
    StatusPill,
    format_duration_human,
    format_ms,
)


class HistoryView(tk.Frame):
    def __init__(self, parent: tk.Misc, engine: SoryuEngine, on_toast: Callable[[str], None]):
        super().__init__(parent, bg=T.BG_APP)
        self.engine = engine
        self._toast = on_toast
        self._build()

    def _build(self) -> None:
        hdr = SectionHeader(self, "History", "Plays recorded after 20 seconds of listening, searchable across lyrics.")
        hdr.pack(fill="x", padx=20, pady=(18, 12))

        FlatButton(hdr.right, "Refresh", command=self.reload, variant="secondary", padx=12, pady=5).pack(side="left", padx=(0, 8))
        FlatButton(hdr.right, "Clear All", command=self._confirm_clear, variant="danger", padx=12, pady=5).pack(side="left")

        search_row = tk.Frame(self, bg=T.BG_APP)
        search_row.pack(fill="x", padx=20, pady=(0, 12))
        self.search_entry = DarkEntry(search_row, placeholder="Search titles, artists, or lyrics...", on_submit=lambda _q: self.reload())
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        FlatButton(search_row, "Search", command=self.reload, variant="primary", padx=14, pady=7).pack(side="left")

        self.scroll = ScrollableFrame(self, bg=T.BG_APP)
        self.scroll.pack(fill="both", expand=True, padx=20, pady=(0, 18))

    def scroll_wheel(self, delta: int) -> None:
        self.scroll.scroll_wheel(delta)

    def _confirm_clear(self) -> None:
        if messagebox.askyesno("Clear History", "Delete all recorded listening history? Cached lyrics remain intact."):
            self.engine.db.clear_history()
            self._toast("Listening history cleared")
            self.reload()

    def reload(self) -> None:
        for child in self.scroll.inner.winfo_children():
            child.destroy()

        entries = self.engine.db.list_history(query=self.search_entry.get(), limit=200)
        if not entries:
            c = Card(self.scroll.inner, bg=T.BG_CARD, pad=24)
            c.pack(fill="x", pady=6)
            tk.Label(
                c.body,
                text="No listening history matches yet. Tracks are saved automatically after 20 seconds of playback.",
                bg=T.BG_CARD,
                fg=T.TEXT_MUTED,
                font=T.font(10),
            ).pack()
            return

        grouped: dict[str, list[HistoryEntry]] = defaultdict(list)
        for item in entries:
            day_key = item.played_at[:10] if len(item.played_at) >= 10 else "Unknown"
            grouped[day_key].append(item)

        for day, items in grouped.items():
            total_ms = sum(x.listened_ms for x in items)
            day_card = Card(self.scroll.inner, bg=T.BG_CARD, pad=12)
            day_card.pack(fill="x", pady=(0, 12))

            dhdr = tk.Frame(day_card.body, bg=T.BG_CARD)
            dhdr.pack(fill="x", pady=(0, 8))
            tk.Label(dhdr, text=day, bg=T.BG_CARD, fg=T.TEXT_PRIMARY, font=T.font(10, "bold")).pack(side="left")
            tk.Label(
                dhdr,
                text=f"{len(items)} play{'s' if len(items) != 1 else ''}  ·  {format_duration_human(total_ms)}",
                bg=T.BG_CARD,
                fg=T.TEXT_MUTED,
                font=T.font(9),
            ).pack(side="right")

            for entry in items:
                row = tk.Frame(day_card.body, bg=T.BG_CARD_ALT, highlightthickness=1, highlightbackground=T.BORDER)
                row.pack(fill="x", pady=3)

                left = tk.Frame(row, bg=T.BG_CARD_ALT)
                left.pack(side="left", fill="x", expand=True, padx=10, pady=7)
                tk.Label(left, text=entry.title or "Untitled", bg=T.BG_CARD_ALT, fg=T.TEXT_PRIMARY, font=T.font(10, "bold"), anchor="w").pack(fill="x")
                time_part = entry.played_at[11:16] if len(entry.played_at) >= 16 else ""
                src_part = f" · {entry.source_name}" if entry.source_name else ""
                tk.Label(
                    left,
                    text=f"{entry.artist or 'Unknown'}  ·  {time_part}{src_part}  ·  {format_ms(entry.listened_ms)}",
                    bg=T.BG_CARD_ALT,
                    fg=T.TEXT_MUTED,
                    font=T.font(8),
                    anchor="w",
                ).pack(fill="x")

                right = tk.Frame(row, bg=T.BG_CARD_ALT)
                right.pack(side="right", padx=10)

                if entry.mode == "synced":
                    StatusPill(right, f"Synced ({entry.synced_count})", "emerald", dot=False).pack(side="left", padx=(0, 6))
                elif entry.mode == "plain":
                    StatusPill(right, f"Plain ({entry.plain_count})", "amber", dot=False).pack(side="left", padx=(0, 6))

                if entry.mode in ("synced", "plain"):
                    FlatButton(right, "Lyrics", command=lambda e=entry: self._open_lyrics_modal(e), variant="secondary", padx=8, pady=3).pack(side="left", padx=(0, 4))
                if entry.track_url:
                    FlatButton(right, "Open", command=lambda u=entry.track_url: webbrowser.open(u), variant="secondary", padx=8, pady=3).pack(side="left", padx=(0, 4))
                FlatButton(right, "×", command=lambda pid=entry.id: self._delete_entry(pid), variant="danger", padx=7, pady=3).pack(side="left")

    def _delete_entry(self, play_id: int) -> None:
        self.engine.db.delete_play(play_id)
        self.reload()

    def _open_lyrics_modal(self, entry: HistoryEntry) -> None:
        lyr = self.engine.db.get_effective_lyrics(entry.track_uri)
        if not lyr or lyr.is_none:
            self._toast("Lyrics no longer cached for this track")
            return
        dlg = tk.Toplevel(self)
        dlg.title(f"{entry.title} — Lyrics · Sor!yu")
        dlg.configure(bg=T.BG_APP)
        dlg.geometry("540x520")
        T.apply_dark_titlebar(dlg)

        top = tk.Frame(dlg, bg=T.BG_APP)
        top.pack(fill="x", padx=16, pady=(14, 10))
        tk.Label(top, text=f"{entry.title} — {entry.artist}", bg=T.BG_APP, fg=T.TEXT_PRIMARY, font=T.font(11, "bold"), anchor="w").pack(side="left", fill="x", expand=True)

        text_plain = "\n".join([ln.words for ln in lyr.synced]) if lyr.mode == "synced" else "\n".join(lyr.plain)
        text_lrc = format_lrc(lyr.synced) if lyr.mode == "synced" else text_plain

        def do_copy() -> None:
            dlg.clipboard_clear()
            dlg.clipboard_append(text_plain)
            self._toast("Copied full lyrics to clipboard")

        def do_export() -> None:
            ext = ".lrc" if lyr.mode == "synced" else ".txt"
            path = filedialog.asksaveasfilename(
                title="Export Lyrics",
                initialfile=f"{entry.artist} - {entry.title}{ext}",
                defaultextension=ext,
            )
            if path:
                Path(path).write_text(text_lrc if path.endswith(".lrc") else text_plain, encoding="utf-8")
                self._toast(f"Exported {Path(path).name}")

        FlatButton(top, "Copy", command=do_copy, variant="secondary", padx=10, pady=4).pack(side="right", padx=(6, 0))
        FlatButton(top, "Export", command=do_export, variant="primary", padx=10, pady=4).pack(side="right")

        box = tk.Text(
            dlg,
            bg=T.BG_CARD,
            fg=T.TEXT_SECONDARY,
            font=T.font(10),
            relief="flat",
            bd=0,
            padx=14,
            pady=12,
            wrap="word",
            highlightthickness=1,
            highlightbackground=T.BORDER,
        )
        box.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        box.insert("1.0", text_lrc if lyr.mode == "synced" else text_plain)
        box.configure(state="disabled")

