from __future__ import annotations

import threading
import tkinter as tk
from typing import Callable, Optional

from PIL import ImageTk

from soryu import theme as T
from soryu.widgets import (
    Card,
    DarkEntry,
    FlatButton,
    ScrollableFrame,
    SectionHeader,
    StatusPill,
    ToggleSwitch,
    format_ms,
)

from .classifier import PLATFORM_GROUPS
from .engine import ShikinamiEngine
from .icon import load_shikinami_icon


class ShikinamiFrame(tk.Frame):

    def __init__(
        self,
        parent: tk.Misc,
        engine: ShikinamiEngine,
        *,
        rpc_toggle_vars: Optional[dict[str, tk.BooleanVar]] = None,
        on_rpc_toggles_changed: Optional[Callable[[], None]] = None,
    ):
        super().__init__(parent, bg=T.BG_APP)
        self.engine = engine
        self._rpc_toggle_vars = rpc_toggle_vars or {}
        self._on_rpc_toggles_changed = on_rpc_toggles_changed

        self._art_photo: Optional[ImageTk.PhotoImage] = None
        self._last_art_sig = ""
        self._last_hist_sig: tuple = ()
        self._after_id: Optional[str] = None
        self._header_icon = ImageTk.PhotoImage(load_shikinami_icon(26))
        self._placeholder_art = ImageTk.PhotoImage(load_shikinami_icon(64))

        self._build()
        self.bind("<Destroy>", self._on_destroy, add="+")
        self._schedule_tick()

    def _build(self) -> None:
        top = tk.Frame(self, bg=T.BG_SIDEBAR, height=56)
        top.pack(fill="x")
        top.pack_propagate(False)

        brand = tk.Frame(top, bg=T.BG_SIDEBAR)
        brand.pack(side="left", padx=18)
        tk.Label(brand, image=self._header_icon, bg=T.BG_SIDEBAR).pack(side="left", padx=(0, 10))
        b_txt = tk.Frame(brand, bg=T.BG_SIDEBAR)
        b_txt.pack(side="left")
        tk.Label(b_txt, text="Shiki!nami", bg=T.BG_SIDEBAR, fg=T.TEXT_PRIMARY, font=T.font(13, "bold"), anchor="w").pack(fill="x")
        tk.Label(
            b_txt,
            text="Watching Presence · Netflix, YouTube, Twitch & more",
            bg=T.BG_SIDEBAR,
            fg=T.TEXT_MUTED,
            font=T.font(8),
            anchor="w",
        ).pack(fill="x")

        right_bar = tk.Frame(top, bg=T.BG_SIDEBAR)
        right_bar.pack(side="right", padx=18)
        self.status_pill = StatusPill(right_bar, text="Idle", tone="slate")
        self.status_pill.pack(side="left", padx=(0, 10))
        self.btn_rpc = FlatButton(
            right_bar,
            "RPC On",
            command=self._toggle_master_rpc,
            variant="secondary",
            padx=12,
            pady=5,
        )
        self.btn_rpc.pack(side="left")

        tk.Frame(self, bg=T.BORDER, height=1).pack(fill="x")

        self._scroll = ScrollableFrame(self, bg=T.BG_APP)
        self._scroll.pack(fill="both", expand=True)
        body = self._scroll.inner

        hdr = SectionHeader(
            body,
            "Shiki!nami",
            "Automatically shares normal YouTube videos, Netflix, Twitch, Crunchyroll, and local players as Watching status.",
        )
        hdr.pack(fill="x", padx=20, pady=(16, 12))

        nw = Card(body, pad=16)
        nw.pack(fill="x", padx=20, pady=(0, 12))

        nw_top = tk.Frame(nw.body, bg=T.BG_CARD)
        nw_top.pack(fill="x")

        thumb_wrap = tk.Frame(nw_top, bg=T.BG_CARD_ALT, width=112, height=64, highlightthickness=1, highlightbackground=T.BORDER)
        thumb_wrap.pack(side="left", padx=(0, 16))
        thumb_wrap.pack_propagate(False)
        self.art_lbl = tk.Label(thumb_wrap, image=self._placeholder_art, bg=T.BG_CARD_ALT, bd=0)
        self.art_lbl.pack(fill="both", expand=True)

        meta = tk.Frame(nw_top, bg=T.BG_CARD)
        meta.pack(side="left", fill="both", expand=True)

        pills = tk.Frame(meta, bg=T.BG_CARD)
        pills.pack(fill="x", pady=(0, 5))
        self.service_pill = StatusPill(pills, text="No active video", tone="slate")
        self.service_pill.pack(side="left", padx=(0, 8))
        self.discord_pill = StatusPill(pills, text="Discord idle", tone="slate")
        self.discord_pill.pack(side="left")

        self.title_lbl = tk.Label(
            meta,
            text="Nothing playing yet",
            bg=T.BG_CARD,
            fg=T.TEXT_PRIMARY,
            font=T.font(14, "bold"),
            anchor="w",
        )
        self.title_lbl.pack(fill="x")

        self.creator_lbl = tk.Label(
            meta,
            text="Open Netflix, YouTube, Twitch, Crunchyroll, or VLC to start Watching presence",
            bg=T.BG_CARD,
            fg=T.TEXT_SECONDARY,
            font=T.font(9),
            anchor="w",
        )
        self.creator_lbl.pack(fill="x", pady=(2, 0))

        prog_row = tk.Frame(nw.body, bg=T.BG_CARD)
        prog_row.pack(fill="x", pady=(14, 0))
        self.pos_lbl = tk.Label(prog_row, text="0:00", bg=T.BG_CARD, fg=T.TEXT_MUTED, font=T.font(8), width=5, anchor="w")
        self.pos_lbl.pack(side="left")
        self.prog_canvas = tk.Canvas(prog_row, height=6, bg=T.BG_INPUT, highlightthickness=0)
        self.prog_canvas.pack(side="left", fill="x", expand=True, padx=8)
        self.dur_lbl = tk.Label(prog_row, text="—", bg=T.BG_CARD, fg=T.TEXT_MUTED, font=T.font(8), width=6, anchor="e")
        self.dur_lbl.pack(side="right")

        ctrl_row = tk.Frame(nw.body, bg=T.BG_CARD)
        ctrl_row.pack(fill="x", pady=(10, 0))
        center = tk.Frame(ctrl_row, bg=T.BG_CARD)
        center.pack(side="left")
        FlatButton(center, "⏮", command=self.engine.control_prev, variant="secondary", padx=12, pady=4, font_size=10).pack(side="left", padx=(0, 4))
        self.play_btn = FlatButton(center, "▶", command=self.engine.control_play_pause, variant="primary", padx=16, pady=4, font_size=10, bold=True)
        self.play_btn.pack(side="left", padx=(0, 4))
        FlatButton(center, "⏭", command=self.engine.control_next, variant="secondary", padx=12, pady=4, font_size=10).pack(side="left")
        self.hint_lbl = tk.Label(
            ctrl_row,
            text="Normal YouTube videos stay here · Music videos route to Sor!yu",
            bg=T.BG_CARD,
            fg=T.TEXT_DIM,
            font=T.font(8),
            anchor="e",
        )
        self.hint_lbl.pack(side="right")

        dc = Card(body, title="Discord Rich Presence", subtitle="Control how Shiki!nami shows what you are watching on Discord.")
        dc.pack(fill="x", padx=20, pady=(0, 12))

        for key, label in (
            ("video", "Show the Video you're watching in RPC"),
            ("video_in_game", "Show the Video you're watching while in Game in RPC"),
        ):
            var = self._rpc_toggle_vars.get(key)
            if var is None:
                continue
            row = tk.Frame(dc.body, bg=T.BG_CARD)
            row.pack(fill="x", pady=4)
            tk.Label(row, text=label, bg=T.BG_CARD, fg=T.TEXT_PRIMARY, font=T.font(9), anchor="w").pack(side="left", fill="x", expand=True)
            ToggleSwitch(
                row,
                variable=var,
                command=(lambda _v: self._on_rpc_toggles_changed()) if self._on_rpc_toggles_changed else None,
                bg=T.BG_CARD,
            ).pack(side="right")

        p_row = tk.Frame(dc.body, bg=T.BG_CARD)
        p_row.pack(fill="x", pady=4)
        tk.Label(p_row, text="Show 'Paused' status while video is paused", bg=T.BG_CARD, fg=T.TEXT_SECONDARY, font=T.font(9), anchor="w").pack(side="left", fill="x", expand=True)
        ToggleSwitch(
            p_row,
            value=bool(self.engine.config.get("show_paused_rpc", False)),
            command=lambda v: (self.engine.config.set("show_paused_rpc", bool(v)), self.engine.notify_rpc_settings_changed()),
            bg=T.BG_CARD,
        ).pack(side="right")

        pl = Card(body, title="Supported Video Platforms", subtitle="Enable or disable Watching detection for each platform group.")
        pl.pack(fill="x", padx=20, pady=(0, 12))
        grid = tk.Frame(pl.body, bg=T.BG_CARD)
        grid.pack(fill="x")
        grid.grid_columnconfigure(0, weight=1, uniform="plat")
        grid.grid_columnconfigure(1, weight=1, uniform="plat")

        for idx, (grp, lbl, desc) in enumerate(PLATFORM_GROUPS):
            r, c = divmod(idx, 2)
            cell = tk.Frame(grid, bg=T.BG_CARD_ALT, highlightthickness=1, highlightbackground=T.BORDER, padx=12, pady=10)
            cell.grid(row=r, column=c, sticky="nsew", padx=(0, 8) if c == 0 else (8, 0), pady=4)
            txt = tk.Frame(cell, bg=T.BG_CARD_ALT)
            txt.pack(side="left", fill="x", expand=True, padx=(0, 8))
            tk.Label(txt, text=lbl, bg=T.BG_CARD_ALT, fg=T.TEXT_PRIMARY, font=T.font(9, "bold"), anchor="w").pack(fill="x")
            tk.Label(txt, text=desc, bg=T.BG_CARD_ALT, fg=T.TEXT_MUTED, font=T.font(8), anchor="w", wraplength=240, justify="left").pack(fill="x")
            ToggleSwitch(
                cell,
                value=self.engine.config.is_platform_enabled(grp),
                command=lambda val, g=grp: (self.engine.set_platform_enabled(g, val), self.refresh()),
                bg=T.BG_CARD_ALT,
            ).pack(side="right")

        bl = Card(body, title="Blacklist", subtitle="Videos or channels containing any of these terms will never be sent to Discord.")
        bl.pack(fill="x", padx=20, pady=(0, 12))
        bl_add = tk.Frame(bl.body, bg=T.BG_CARD)
        bl_add.pack(fill="x", pady=(0, 8))
        self.bl_entry = DarkEntry(bl_add, placeholder="Channel, show, or keyword...", on_submit=lambda _t: self._add_blacklist())
        self.bl_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        FlatButton(bl_add, "Add Term", command=self._add_blacklist, variant="secondary", padx=12, pady=6).pack(side="left")
        self.bl_list = tk.Frame(bl.body, bg=T.BG_CARD)
        self.bl_list.pack(fill="x")
        self._render_blacklist()

        hc = Card(body, title="Recent Watch History", subtitle="Latest videos detected during this session.")
        hc.pack(fill="x", padx=20, pady=(0, 18))
        if hasattr(hc, "header_frame"):
            FlatButton(hc.header_frame, "Clear", command=self._clear_history, variant="secondary", padx=10, pady=3).pack(side="right")
        self.hist_list = tk.Frame(hc.body, bg=T.BG_CARD)
        self.hist_list.pack(fill="x")
        self._render_history()

    def _toggle_master_rpc(self) -> None:
        cur = bool(self.engine.config.get("rpc_enabled", True))
        self.engine.set_rpc_enabled(not cur)
        self.refresh()

    def _add_blacklist(self) -> None:
        term = self.bl_entry.get().strip()
        if not term:
            return
        self.engine.add_blacklist(term)
        self.bl_entry.set("")
        self._render_blacklist()
        self.refresh()

    def _remove_blacklist(self, term: str) -> None:
        self.engine.remove_blacklist(term)
        self._render_blacklist()
        self.refresh()

    def _render_blacklist(self) -> None:
        for child in self.bl_list.winfo_children():
            child.destroy()
        terms = list(self.engine.config.get("blacklist", []))
        if not terms:
            tk.Label(self.bl_list, text="No blacklisted terms.", bg=T.BG_CARD, fg=T.TEXT_DIM, font=T.font(8)).pack(anchor="w")
            return
        for t in terms:
            chip = tk.Frame(self.bl_list, bg=T.BG_CARD_ALT, highlightthickness=1, highlightbackground=T.BORDER)
            chip.pack(side="left", padx=(0, 6), pady=3)
            tk.Label(chip, text=t, bg=T.BG_CARD_ALT, fg=T.TEXT_SECONDARY, font=T.font(8), padx=8, pady=3).pack(side="left")
            rm = tk.Label(chip, text="×", bg=T.BG_CARD_ALT, fg=T.RED, font=T.font(9, "bold"), padx=6, cursor="hand2")
            rm.pack(side="left")
            rm.bind("<Button-1>", lambda _e, term=t: self._remove_blacklist(term))

    def _clear_history(self) -> None:
        self.engine.clear_history()
        self._render_history()

    def _render_history(self) -> None:
        items = self.engine.history()
        sig = tuple((x.get("uid"), x.get("ts")) for x in items)
        if sig == self._last_hist_sig and self.hist_list.winfo_children():
            return
        self._last_hist_sig = sig
        for child in self.hist_list.winfo_children():
            child.destroy()
        if not items:
            tk.Label(self.hist_list, text="No videos watched yet in this session.", bg=T.BG_CARD, fg=T.TEXT_DIM, font=T.font(8)).pack(anchor="w")
            return
        for entry in items[:10]:
            row = tk.Frame(self.hist_list, bg=T.BG_CARD_ALT, highlightthickness=1, highlightbackground=T.BORDER, padx=10, pady=6)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=str(entry.get("title") or "")[:58], bg=T.BG_CARD_ALT, fg=T.TEXT_PRIMARY, font=T.font(9, "bold"), anchor="w").pack(side="left", fill="x", expand=True)
            meta = f"{entry.get('service') or 'Video'} · {entry.get('ts') or ''}"
            tk.Label(row, text=meta, bg=T.BG_CARD_ALT, fg=T.TEXT_MUTED, font=T.font(8), anchor="e").pack(side="right")

    def _load_art_async(self, url: str, raw_bytes: Optional[bytes], sig: str) -> None:
        def _worker() -> None:
            img = self.engine.art.load_image(url=url, raw_bytes=raw_bytes, size=(112, 64))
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

    def scroll_wheel(self, delta: int) -> None:
        self._scroll.scroll_wheel(delta)

    def refresh(self) -> None:
        if not self.winfo_exists():
            return
        snap = self.engine.snapshot()
        item = snap.item

        self.btn_rpc.configure(text="RPC On" if snap.rpc_enabled else "RPC Paused")
        if item and snap.is_playing:
            self.status_pill.set(f"Watching · {item.service}", "emerald")
            self.service_pill.set(item.source_label or item.service, "accent")
        elif item:
            self.status_pill.set(f"Paused · {item.service}", "amber")
            self.service_pill.set(item.source_label or item.service, "slate")
        else:
            self.status_pill.set("Idle", "slate")
            self.service_pill.set("No active video", "slate")

        if not snap.rpc_enabled:
            self.discord_pill.set("RPC Paused", "slate")
        elif snap.discord_connected:
            u = f" · {snap.discord_user}" if snap.discord_user else ""
            self.discord_pill.set(f"On Discord{u}", "emerald")
        else:
            self.discord_pill.set("Discord offline", "red")

        if item:
            self.title_lbl.configure(text=item.title[:70])
            sub = item.creator or item.service
            if item.blacklisted:
                sub = f"{sub}  ·  Blacklisted (hidden from Discord)"
            self.creator_lbl.configure(text=sub[:80])
            art_sig = f"{item.uid}|{item.art_url}|{len(item.thumb_bytes or b'')}"
            if art_sig != self._last_art_sig:
                self._last_art_sig = art_sig
                self.art_lbl.configure(image=self._placeholder_art)
                if item.art_url or item.thumb_bytes:
                    self._load_art_async(item.art_url, item.thumb_bytes, art_sig)
        else:
            self.title_lbl.configure(text="Nothing playing yet")
            self.creator_lbl.configure(text="Open Netflix, YouTube, Twitch, Crunchyroll, or VLC to start Watching presence")
            if self._last_art_sig:
                self._last_art_sig = ""
                self.art_lbl.configure(image=self._placeholder_art)

        pos_ms = snap.estimated_position_ms()
        dur_ms = snap.duration_ms
        self.pos_lbl.configure(text=format_ms(pos_ms))
        self.dur_lbl.configure(text="Live" if (item and item.is_live) else (format_ms(dur_ms) if dur_ms > 0 else "—"))
        self.play_btn.configure(text="⏸" if snap.is_playing else "▶")

        self.prog_canvas.delete("all")
        w = max(10, self.prog_canvas.winfo_width())
        if item and dur_ms > 0 and not item.is_live:
            ratio = max(0.0, min(1.0, pos_ms / float(dur_ms)))
            fill_w = max(2, int(w * ratio)) if pos_ms > 0 else 0
            if fill_w > 0:
                self.prog_canvas.create_rectangle(0, 0, fill_w, 6, fill=T.ACCENT if snap.is_playing else T.AMBER, outline="")
        elif item and item.is_live:
            self.prog_canvas.create_rectangle(0, 0, w, 6, fill=T.RED, outline="")

        self._render_history()

    def _schedule_tick(self) -> None:
        if not self.winfo_exists():
            return
        try:
            self._after_id = self.after(700, self._on_tick)
        except Exception:
            pass

    def _on_tick(self) -> None:
        self._after_id = None
        if not self.winfo_exists():
            return
        if self.winfo_ismapped():
            self.refresh()
        self._schedule_tick()

    def _on_destroy(self, event=None) -> None:
        if event is not None and event.widget is not self:
            return
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

