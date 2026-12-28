from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Callable, Optional

from PIL import ImageTk

from soryu import theme as T
from soryu.engine import SoryuEngine
from soryu.lyrics import current_index, format_lrc, select_line
from soryu.models import Lyrics, PlaybackSnapshot
from soryu.widgets import (
    Card,
    DarkEntry,
    FlatButton,
    SeekBar,
    StatusPill,
    ToggleSwitch,
    format_ms,
    generate_app_icon,
    make_placeholder_art,
)


class NowPlayingView(tk.Frame):
    RPC_SWITCH_DEFS = (
        ("music_in_game", "Show the Music you listen to while in Game in RPC"),
        ("lyrics_in_game", "Show the Lyrics you're listening to while in Game in RPC"),
        ("music", "Show the Music you listen to in RPC"),
        ("lyrics", "Show the Lyrics you listen to in RPC"),
    )

    def __init__(
        self,
        parent: tk.Misc,
        engine: SoryuEngine,
        on_toast: Callable[[str], None],
        rpc_toggle_vars: Optional[dict[str, tk.BooleanVar]] = None,
        on_rpc_toggles_changed: Optional[Callable[[], None]] = None,
    ):
        super().__init__(parent, bg=T.BG_APP)
        self.engine = engine
        self._toast = on_toast
        self._rpc_toggle_vars = rpc_toggle_vars
        self._on_rpc_toggles_changed = on_rpc_toggles_changed

        self._last_track_uri = ""
        self._last_art_sig = ""
        self._last_lyrics_sig = ""
        self._last_active_idx: Optional[int] = None
        self._current_line_text = ""
        self._art_photo: Optional[ImageTk.PhotoImage] = None
        self._placeholder_art = make_placeholder_art(84)
        self._line_starts: list[int] = []
        self._line_widgets: list[tuple[tk.Frame, tk.Label, tk.Label]] = []
        self._cur_duration_ms = 0

        self._build()

    def _build(self) -> None:
        self.header_card = Card(self, bg=T.BG_CARD, pad=16)
        self.header_card.pack(fill="x", padx=20, pady=(18, 12))

        top_row = tk.Frame(self.header_card.body, bg=T.BG_CARD)
        top_row.pack(fill="x")

        self.art_lbl = tk.Label(top_row, image=self._placeholder_art, bg=T.BG_CARD_ALT, bd=0)
        self.art_lbl.pack(side="left", padx=(0, 16))
        self.art_lbl.bind("<Button-1>", self._open_track_link)

        meta = tk.Frame(top_row, bg=T.BG_CARD)
        meta.pack(side="left", fill="both", expand=True)

        pill_row = tk.Frame(meta, bg=T.BG_CARD)
        pill_row.pack(fill="x", pady=(0, 6))
        self.source_pill = StatusPill(pill_row, text="No active player", tone="slate")
        self.source_pill.pack(side="left", padx=(0, 8))
        self.discord_pill = StatusPill(pill_row, text="Discord idle", tone="slate")
        self.discord_pill.pack(side="left", padx=(0, 8))
        self.lyrics_pill = StatusPill(pill_row, text="No lyrics", tone="slate", dot=False)
        self.lyrics_pill.pack(side="left")

        self.title_lbl = tk.Label(
            meta,
            text="Nothing playing yet",
            bg=T.BG_CARD,
            fg=T.TEXT_PRIMARY,
            font=T.font(15, "bold"),
            anchor="w",
        )
        self.title_lbl.pack(fill="x")

        self.artist_lbl = tk.Label(
            meta,
            text="Play music on Spotify, YouTube Music, or in your browser",
            bg=T.BG_CARD,
            fg=T.TEXT_SECONDARY,
            font=T.font(10),
            anchor="w",
        )
        self.artist_lbl.pack(fill="x", pady=(2, 0))

        self.discord_line_lbl = tk.Label(
            meta,
            text="",
            bg=T.BG_CARD,
            fg=T.ACCENT_SOFT,
            font=T.font(9),
            anchor="w",
        )
        self.discord_line_lbl.pack(fill="x", pady=(6, 0))

        actions = tk.Frame(self.header_card.body, bg=T.BG_CARD)
        actions.pack(fill="x", pady=(12, 0))

        FlatButton(actions, "Search Lyrics", command=self._open_lrclib_dialog, variant="secondary", padx=10, pady=4).pack(side="left", padx=(0, 6))
        FlatButton(actions, "↻ Retry", command=self._retry_lyrics, variant="secondary", padx=10, pady=4).pack(side="left", padx=(0, 6))
        FlatButton(actions, "Copy Line", command=self._copy_current_line, variant="secondary", padx=10, pady=4).pack(side="left", padx=(0, 6))
        FlatButton(actions, "Export .lrc", command=self._export_lrc, variant="secondary", padx=10, pady=4).pack(side="left", padx=(0, 6))
        FlatButton(actions, "Sleep Timer", command=self._open_sleep_dialog, variant="secondary", padx=10, pady=4).pack(side="left", padx=(0, 6))

        off_box = tk.Frame(actions, bg=T.BG_CARD)
        off_box.pack(side="right")
        tk.Label(off_box, text="Sync Offset:", bg=T.BG_CARD, fg=T.TEXT_MUTED, font=T.font(9)).pack(side="left", padx=(0, 6))
        FlatButton(off_box, "-0.1s", command=lambda: self._step_offset(-100), variant="secondary", padx=8, pady=3).pack(side="left")
        self.offset_lbl = tk.Label(off_box, text="0.0s", bg=T.BG_CARD, fg=T.TEXT_PRIMARY, font=T.font(9, "bold"), width=6)
        self.offset_lbl.pack(side="left", padx=4)
        FlatButton(off_box, "+0.1s", command=lambda: self._step_offset(100), variant="secondary", padx=8, pady=3).pack(side="left")

        if self._rpc_toggle_vars:
            rpc_card = Card(self, bg=T.BG_CARD, pad=10)
            rpc_card.pack(fill="x", padx=20, pady=(0, 10))
            grid = tk.Frame(rpc_card.body, bg=T.BG_CARD)
            grid.pack(fill="x")
            grid.columnconfigure(0, weight=1, uniform="soryu_rpc")
            grid.columnconfigure(1, weight=1, uniform="soryu_rpc")
            for idx, (key, label) in enumerate(self.RPC_SWITCH_DEFS):
                var = self._rpc_toggle_vars.get(key)
                if var is None:
                    continue
                r, c = divmod(idx, 2)
                cell = tk.Frame(grid, bg=T.BG_CARD)
                cell.grid(row=r, column=c, sticky="ew", padx=(0, 10) if c == 0 else (10, 0), pady=2)
                tk.Label(
                    cell,
                    text=label,
                    bg=T.BG_CARD,
                    fg=T.TEXT_SECONDARY,
                    font=T.font(8),
                    anchor="w",
                    justify="left",
                    wraplength=255,
                ).pack(side="left", fill="x", expand=True, padx=(0, 8))
                ToggleSwitch(
                    cell,
                    variable=var,
                    command=(lambda _v: self._on_rpc_toggles_changed()) if self._on_rpc_toggles_changed else None,
                    bg=T.BG_CARD,
                ).pack(side="right")

        self.lyrics_card = Card(self, bg=T.BG_CARD, pad=0)
        self.lyrics_card.pack(fill="both", expand=True, padx=20, pady=(0, 12))

        self.lyrics_canvas = tk.Canvas(self.lyrics_card.body, bg=T.BG_CARD, highlightthickness=0, bd=0)
        self.lyrics_sb = tk.Scrollbar(self.lyrics_card.body, orient="vertical", command=self.lyrics_canvas.yview, bg=T.BG_CARD)
        self.lyrics_inner = tk.Frame(self.lyrics_canvas, bg=T.BG_CARD)
        self._lyrics_win = self.lyrics_canvas.create_window((0, 0), window=self.lyrics_inner, anchor="nw")
        self.lyrics_canvas.configure(yscrollcommand=self.lyrics_sb.set)
        self.lyrics_canvas.pack(side="left", fill="both", expand=True, padx=(16, 4), pady=12)
        self.lyrics_sb.pack(side="right", fill="y", pady=8, padx=(0, 4))

        self.lyrics_inner.bind("<Configure>", lambda _e: self.lyrics_canvas.configure(scrollregion=self.lyrics_canvas.bbox("all")))
        self.lyrics_canvas.bind("<Configure>", lambda e: self.lyrics_canvas.itemconfigure(self._lyrics_win, width=e.width))

        self._render_empty_lyrics("Play any track to view synced lyrics here.\nClick any lyric line to jump playback directly to that moment.")

        self.ctrl_card = Card(self, bg=T.BG_CARD, pad=14)
        self.ctrl_card.pack(fill="x", padx=20, pady=(0, 18))

        seek_row = tk.Frame(self.ctrl_card.body, bg=T.BG_CARD)
        seek_row.pack(fill="x")
        self.pos_lbl = tk.Label(seek_row, text="0:00", bg=T.BG_CARD, fg=T.TEXT_MUTED, font=T.font(9), width=6, anchor="w")
        self.pos_lbl.pack(side="left")
        self.seek_bar = SeekBar(seek_row, on_seek=self._on_seek_ratio, bg=T.BG_CARD)
        self.seek_bar.pack(side="left", fill="x", expand=True, padx=8)
        self.dur_lbl = tk.Label(seek_row, text="0:00", bg=T.BG_CARD, fg=T.TEXT_MUTED, font=T.font(9), width=6, anchor="e")
        self.dur_lbl.pack(side="right")

        btn_row = tk.Frame(self.ctrl_card.body, bg=T.BG_CARD)
        btn_row.pack(fill="x", pady=(10, 0))

        self.stats_footer = tk.Label(btn_row, text="Dropped: 0", bg=T.BG_CARD, fg=T.TEXT_DIM, font=T.font(8), anchor="w")
        self.stats_footer.pack(side="left")

        center = tk.Frame(btn_row, bg=T.BG_CARD)
        center.pack(side="top")
        FlatButton(center, "⏮", command=lambda: self.engine.send_command({"type": "player", "action": "prev"}), variant="secondary", padx=12, pady=5, font_size=11).pack(side="left", padx=4)
        self.play_btn = FlatButton(
            center,
            "▶",
            command=lambda: self.engine.send_command({"type": "player", "action": "toggle"}),
            variant="primary",
            padx=18,
            pady=5,
            font_size=11,
            bold=True,
        )
        self.play_btn.pack(side="left", padx=6)
        FlatButton(center, "⏭", command=lambda: self.engine.send_command({"type": "player", "action": "next"}), variant="secondary", padx=12, pady=5, font_size=11).pack(side="left", padx=4)

        self.sleep_lbl = tk.Label(btn_row, text="", bg=T.BG_CARD, fg=T.AMBER, font=T.font(8), anchor="e")
        self.sleep_lbl.pack(side="right")

    def scroll_wheel(self, delta: int) -> None:
        try:
            self.lyrics_canvas.yview_scroll(int(-1 * (delta / 120)), "units")
        except Exception:
            pass

    def _on_lyrics_wheel(self, e) -> None:
        self.scroll_wheel(e.delta)

    def _on_seek_ratio(self, ratio: float) -> None:
        if self._cur_duration_ms > 0:
            target = int(ratio * self._cur_duration_ms)
            self.engine.send_command({"type": "seek", "position_ms": target})

    def _step_offset(self, delta_ms: int) -> None:
        val = self.engine.adjust_offset_ms(delta_ms)
        self.offset_lbl.configure(text=f"{val / 1000.0:+.1f}s")

    def _retry_lyrics(self) -> None:
        if self.engine.refresh_current_lyrics():
            self._last_lyrics_sig = ""
            self._toast("Retrying lyrics lookup...")
        else:
            self._toast("No track active (or lyrics are pinned)")

    def _copy_current_line(self) -> None:
        if not self._current_line_text:
            self._toast("No active lyric line to copy")
            return
        self.clipboard_clear()
        self.clipboard_append(self._current_line_text)
        self._toast("Copied current lyric line")

    def _export_lrc(self) -> None:
        snap = self.engine.snapshot()
        if not snap.track or snap.lyrics.is_none:
            self._toast("No lyrics available to export")
            return
        safe_name = "".join(c for c in f"{snap.track.artist} - {snap.track.title}" if c not in r'\/:*?"<>|').strip() or "lyrics"
        ext = ".lrc" if snap.lyrics.mode == "synced" else ".txt"
        path = filedialog.asksaveasfilename(
            title="Export Lyrics",
            initialfile=f"{safe_name}{ext}",
            defaultextension=ext,
            filetypes=[("LRC Synced Lyrics", "*.lrc"), ("Plain Text", "*.txt")],
        )
        if not path:
            return
        content = format_lrc(snap.lyrics.synced) if snap.lyrics.mode == "synced" else "\n".join(snap.lyrics.plain)
        Path(path).write_text(content, encoding="utf-8")
        self._toast(f"Saved lyrics to {Path(path).name}")

    def _open_sleep_dialog(self) -> None:
        dlg = tk.Toplevel(self)
        dlg.title("Sleep Timer · Sor!yu")
        dlg.configure(bg=T.BG_APP)
        dlg.geometry("320x230")
        dlg.resizable(False, False)
        T.apply_dark_titlebar(dlg)
        try:
            ico = ImageTk.PhotoImage(generate_app_icon(32))
            dlg._icon_photo = ico  # type: ignore[attr-defined]
            dlg.iconphoto(False, ico)
        except Exception:
            pass

        card = Card(dlg, title="Sleep Timer", subtitle="Automatically pause playback after a set duration.", pad=14)
        card.pack(fill="both", expand=True, padx=14, pady=14)

        row = tk.Frame(card.body, bg=T.BG_CARD)
        row.pack(fill="x", pady=(0, 10))
        for mins in (15, 30, 60):
            FlatButton(
                row,
                f"{mins}m",
                command=lambda m=mins: (self.engine.set_sleep_timer(m), self._toast(f"Sleep timer: {m} min"), dlg.destroy()),
                variant="secondary",
                padx=14,
                pady=6,
            ).pack(side="left", padx=(0, 8))

        row2 = tk.Frame(card.body, bg=T.BG_CARD)
        row2.pack(fill="x")
        FlatButton(
            row2,
            "End of Track",
            command=lambda: (self.engine.set_sleep_timer(after_track=True), self._toast("Will pause after current track"), dlg.destroy()),
            variant="primary",
            padx=12,
            pady=6,
        ).pack(side="left", padx=(0, 8))
        FlatButton(
            row2,
            "Cancel Timer",
            command=lambda: (self.engine.set_sleep_timer(0, after_track=False), self._toast("Sleep timer cleared"), dlg.destroy()),
            variant="danger",
            padx=12,
            pady=6,
        ).pack(side="left")

    def _open_lrclib_dialog(self) -> None:
        snap = self.engine.snapshot()
        default_q = f"{snap.track.artist} {snap.track.title}".strip() if snap.track else ""

        dlg = tk.Toplevel(self)
        dlg.title("Search & Pin Lyrics (LRCLIB) · Sor!yu")
        dlg.configure(bg=T.BG_APP)
        dlg.geometry("560x440")
        T.apply_dark_titlebar(dlg)
        try:
            ico = ImageTk.PhotoImage(generate_app_icon(32))
            dlg._icon_photo = ico  # type: ignore[attr-defined]
            dlg.iconphoto(False, ico)
        except Exception:
            pass

        top = tk.Frame(dlg, bg=T.BG_APP)
        top.pack(fill="x", padx=16, pady=(14, 10))
        q_entry = DarkEntry(top, placeholder="Artist and song title...")
        q_entry.set(default_q)
        q_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))

        results_box = tk.Frame(dlg, bg=T.BG_CARD, highlightthickness=1, highlightbackground=T.BORDER)
        results_box.pack(fill="both", expand=True, padx=16, pady=(0, 12))

        status_lbl = tk.Label(results_box, text="Enter a search query and press Search.", bg=T.BG_CARD, fg=T.TEXT_MUTED, font=T.font(9))
        status_lbl.pack(pady=16)

        def do_search(_q: str = "") -> None:
            query = q_entry.get().strip()
            if not query:
                return
            for child in results_box.winfo_children():
                child.destroy()
            tk.Label(results_box, text="Searching LRCLIB...", bg=T.BG_CARD, fg=T.TEXT_MUTED, font=T.font(9)).pack(pady=16)

            def _bg() -> None:
                try:
                    items = self.engine.search_lrclib_manual(query)
                except Exception as exc:
                    items = []
                    try:
                        if self.winfo_exists():
                            self.after(0, lambda err=exc: self._toast(f"LRCLIB error: {err}"))
                    except tk.TclError:
                        pass
                try:
                    if self.winfo_exists() and dlg.winfo_exists():
                        self.after(0, lambda res=items: _render_results(res))
                except tk.TclError:
                    pass

            threading.Thread(target=_bg, daemon=True).start()

        def _render_results(items: list[dict]) -> None:
            try:
                if not results_box.winfo_exists():
                    return
            except tk.TclError:
                return
            for child in results_box.winfo_children():
                child.destroy()
            if not items:
                tk.Label(results_box, text="No results found on LRCLIB.", bg=T.BG_CARD, fg=T.TEXT_MUTED, font=T.font(9)).pack(pady=16)
                return
            for item in items[:8]:
                row = tk.Frame(results_box, bg=T.BG_CARD_ALT, highlightthickness=1, highlightbackground=T.BORDER)
                row.pack(fill="x", padx=10, pady=4)
                has_sync = bool(item.get("syncedLyrics"))
                dur = format_ms(int(float(item.get("duration") or 0) * 1000))
                title = f"{item.get('trackName', '')} — {item.get('artistName', '')}"
                sub = f"{'Synced' if has_sync else 'Plain'} · {dur} · {item.get('albumName') or 'Single'}"
                info = tk.Frame(row, bg=T.BG_CARD_ALT)
                info.pack(side="left", fill="x", expand=True, padx=10, pady=6)
                tk.Label(info, text=title, bg=T.BG_CARD_ALT, fg=T.TEXT_PRIMARY, font=T.font(9, "bold"), anchor="w").pack(fill="x")
                tk.Label(info, text=sub, bg=T.BG_CARD_ALT, fg=T.TEXT_MUTED, font=T.font(8), anchor="w").pack(fill="x")
                FlatButton(
                    row,
                    "Pin",
                    command=lambda it=item: (self.engine.pin_lrclib_result(it), self._toast("Pinned lyrics to track"), dlg.destroy()),
                    variant="primary",
                    padx=12,
                    pady=4,
                ).pack(side="right", padx=10)

        FlatButton(top, "Search", command=do_search, variant="primary", padx=14, pady=6).pack(side="left")

        bot = tk.Frame(dlg, bg=T.BG_APP)
        bot.pack(fill="x", padx=16, pady=(0, 14))
        FlatButton(
            bot,
            "Reset Pinned Lyrics",
            command=lambda: (self.engine.unpin_current_lyrics(), self._toast("Reset pinned override"), dlg.destroy()),
            variant="danger",
            padx=12,
            pady=5,
        ).pack(side="left")
        if default_q:
            dlg.after(120, do_search)

    def _render_empty_lyrics(self, message: str) -> None:
        for child in self.lyrics_inner.winfo_children():
            child.destroy()
        self._line_widgets.clear()
        self._line_starts.clear()
        tk.Label(
            self.lyrics_inner,
            text=message,
            bg=T.BG_CARD,
            fg=T.TEXT_MUTED,
            font=T.font(10),
            justify="center",
            pady=48,
        ).pack(fill="both", expand=True)

    def _rebuild_lyrics_sheet(self, lyrics: Lyrics) -> None:
        for child in self.lyrics_inner.winfo_children():
            child.destroy()
        self._line_widgets.clear()
        self._line_starts.clear()
        self._last_active_idx = None

        if lyrics.is_none:
            self._render_empty_lyrics("No lyrics found for this track yet.\nClick 'Search Lyrics' above to search LRCLIB manually.")
            return

        if lyrics.mode == "synced" and lyrics.synced:
            for idx, ln in enumerate(lyrics.synced):
                row = tk.Frame(self.lyrics_inner, bg=T.BG_CARD, cursor="hand2")
                row.pack(fill="x", pady=2)
                main_lbl = tk.Label(
                    row,
                    text=ln.words or "♪",
                    bg=T.BG_CARD,
                    fg=T.TEXT_MUTED,
                    font=T.font(12),
                    anchor="w",
                    justify="left",
                    wraplength=640,
                    padx=12,
                    pady=5,
                )
                main_lbl.pack(fill="x")
                sub_lbl = tk.Label(
                    row,
                    text="",
                    bg=T.BG_CARD,
                    fg=T.TEXT_DIM,
                    font=T.font(9),
                    anchor="w",
                    justify="left",
                    wraplength=640,
                    padx=12,
                )
                ms = ln.start_ms
                for w in (row, main_lbl, sub_lbl):
                    w.bind("<Button-1>", lambda _e, target=ms: self.engine.send_command({"type": "seek", "position_ms": target}))
                self._line_starts.append(ms)
                self._line_widgets.append((row, main_lbl, sub_lbl))
        elif lyrics.plain:
            for words in lyrics.plain:
                row = tk.Frame(self.lyrics_inner, bg=T.BG_CARD)
                row.pack(fill="x", pady=1)
                lbl = tk.Label(
                    row,
                    text=words or " ",
                    bg=T.BG_CARD,
                    fg=T.TEXT_SECONDARY,
                    font=T.font(11),
                    anchor="w",
                    justify="left",
                    wraplength=640,
                    padx=12,
                    pady=3,
                )
                lbl.pack(fill="x")
                sub_lbl = tk.Label(row, text="", bg=T.BG_CARD, fg=T.TEXT_DIM, font=T.font(9), anchor="w", padx=12)
                self._line_widgets.append((row, lbl, sub_lbl))

    def _open_track_link(self, _event=None) -> None:
        url = self.engine.open_current_track()
        if url:
            self._toast("Opening song in browser…")

    def _load_art_async(self, url: str, raw_bytes: Optional[bytes], sig: str, track_uri: str = "") -> None:
        def _worker() -> None:
            img = self.engine.art.load_image(
                url=url, raw_bytes=raw_bytes, size=(84, 84), track_uri=track_uri
            )
            if img is None:
                return

            def _apply() -> None:
                try:
                    if not self.winfo_exists() or sig != self._last_art_sig:
                        return
                    self._art_photo = ImageTk.PhotoImage(img)
                    self.art_lbl.configure(image=self._art_photo)
                except tk.TclError:
                    pass

            try:
                if self.winfo_exists():
                    self.after(0, _apply)
            except tk.TclError:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def refresh(self, snap: PlaybackSnapshot) -> None:
        if snap.track:
            self.source_pill.set(snap.active_source_label or "Playing", "accent" if snap.is_playing else "slate")
        else:
            self.source_pill.set("No active player", "slate")

        if not snap.rpc_enabled:
            self.discord_pill.set("RPC Paused", "slate")
        elif snap.discord_connected:
            self.discord_pill.set(f"On Discord · {snap.discord_user}", "emerald")
        else:
            self.discord_pill.set("Discord offline", "red")

        if snap.lyrics.mode == "synced":
            self.lyrics_pill.set(f"Synced · {snap.lyrics.source or 'LRCLIB'}", "emerald")
        elif snap.lyrics.mode == "plain":
            self.lyrics_pill.set(f"Plain · {snap.lyrics.source or 'LRCLIB'}", "amber")
        else:
            self.lyrics_pill.set("No lyrics", "slate")

        if snap.track:
            self.art_lbl.configure(cursor="hand2")
            self.title_lbl.configure(text=snap.track.title)
            sub = snap.track.artist
            if snap.track.album:
                sub = f"{sub}  ·  {snap.track.album}" if sub else snap.track.album
            self.artist_lbl.configure(text=sub or "Unknown artist")
            if snap.discord_line:
                self.discord_line_lbl.configure(text=f"Discord status:  {snap.discord_line}")
            else:
                self.discord_line_lbl.configure(text="")

            art_sig = f"{snap.track.uri}|{snap.track.album_art}|{len(snap.track.album_art_bytes or b'')}"
            if art_sig != self._last_art_sig:
                self._last_art_sig = art_sig
                self.art_lbl.configure(image=self._placeholder_art)
                if snap.track.album_art or snap.track.album_art_bytes:
                    self._load_art_async(
                        snap.track.album_art,
                        snap.track.album_art_bytes,
                        art_sig,
                        track_uri=snap.track.uri,
                    )
        else:
            self.art_lbl.configure(cursor="")
            self.title_lbl.configure(text="Nothing playing yet")
            self.artist_lbl.configure(text="Play music on Spotify, YouTube Music, or in your browser")
            self.discord_line_lbl.configure(text="")
            if self._last_art_sig:
                self._last_art_sig = ""
                self.art_lbl.configure(image=self._placeholder_art)

        off_ms = self.engine.current_offset_ms()
        self.offset_lbl.configure(text=f"{off_ms / 1000.0:+.1f}s")

        pos_ms = snap.estimated_position_ms()
        dur_ms = snap.duration_ms
        self._cur_duration_ms = dur_ms
        self.pos_lbl.configure(text=format_ms(pos_ms))
        self.dur_lbl.configure(text=format_ms(dur_ms))
        self.seek_bar.set_ratio((pos_ms / float(dur_ms)) if dur_ms > 0 else 0.0)
        self.play_btn.configure(text="⏸" if snap.is_playing else "▶")

        self.stats_footer.configure(text=f"Lines dropped: {snap.dropped_lines}")
        if snap.sleep_after_track:
            self.sleep_lbl.configure(text="Sleep: after track")
        elif snap.sleep_timer_end_ms > 0:
            rem = max(0, (snap.sleep_timer_end_ms - int(__import__("time").time() * 1000)) // 1000)
            self.sleep_lbl.configure(text=f"Sleep in {rem // 60}:{rem % 60:02d}")
        else:
            self.sleep_lbl.configure(text="")

        lyr_sig = f"{snap.track.uri if snap.track else ''}|{snap.lyrics.mode}|{snap.lyrics.source}|{snap.lyrics.line_count}"
        if lyr_sig != self._last_lyrics_sig:
            self._last_lyrics_sig = lyr_sig
            self._rebuild_lyrics_sheet(snap.lyrics)

        cur_txt, _ = select_line(snap.lyrics, pos_ms + off_ms, dur_ms)
        self._current_line_text = cur_txt

        if snap.lyrics.mode == "synced" and self._line_widgets:
            active_idx = current_index(snap.lyrics.synced, pos_ms + off_ms)
            if active_idx != self._last_active_idx:
                prev = self._last_active_idx
                self._last_active_idx = active_idx
                for idx in (prev, active_idx):
                    if idx is None or not (0 <= idx < len(self._line_widgets)):
                        continue
                    row, lbl, sub_lbl = self._line_widgets[idx]
                    is_cur = idx == active_idx
                    bg = T.BG_CARD_ALT if is_cur else T.BG_CARD
                    fg = T.TEXT_PRIMARY if is_cur else (T.TEXT_DIM if (active_idx is not None and idx < active_idx) else T.TEXT_MUTED)
                    row.configure(bg=bg)
                    lbl.configure(bg=bg, fg=fg, font=T.font(13, "bold") if is_cur else T.font(11))
                    sub_lbl.configure(bg=bg, fg=T.ACCENT_SOFT if is_cur else T.TEXT_DIM)

                if active_idx is not None and len(self._line_widgets) > 4:
                    frac = max(0.0, min(1.0, (active_idx - 3) / float(len(self._line_widgets))))
                    self.lyrics_canvas.yview_moveto(frac)

            if active_idx is not None and 0 <= active_idx < len(self._line_widgets):
                sub_text = self.engine.get_subline(snap.lyrics.synced[active_idx].words)
                _, _, sub_lbl = self._line_widgets[active_idx]
                if sub_text:
                    sub_lbl.configure(text=sub_text)
                    if not sub_lbl.winfo_ismapped():
                        sub_lbl.pack(fill="x", pady=(0, 5))
                elif sub_lbl.winfo_ismapped():
                    sub_lbl.pack_forget()

