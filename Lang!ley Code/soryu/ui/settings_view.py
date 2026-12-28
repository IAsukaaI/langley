from __future__ import annotations

import os
import subprocess
import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

from soryu import theme as T
from soryu.engine import SoryuEngine
from soryu.widgets import (
    Card,
    DarkEntry,
    FlatButton,
    ScrollableFrame,
    SectionHeader,
    ToggleSwitch,
)


class SettingsView(tk.Frame):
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
        on_always_on_top: Callable[[bool], None],
        rpc_toggle_vars: Optional[dict[str, tk.BooleanVar]] = None,
        on_rpc_toggles_changed: Optional[Callable[[], None]] = None,
        embedded: bool = False,
        overlay_locked_var: Optional[tk.BooleanVar] = None,
        on_set_overlay_lock: Optional[Callable[[bool], None]] = None,
        overlay_opacity_var: Optional[tk.IntVar] = None,
        on_set_overlay_opacity: Optional[Callable[[int], None]] = None,
        overlay_trans_bg_var: Optional[tk.BooleanVar] = None,
        on_set_overlay_trans_bg: Optional[Callable[[bool], None]] = None,
    ):
        super().__init__(parent, bg=T.BG_APP)
        self.engine = engine
        self._toast = on_toast
        self._on_always_on_top = on_always_on_top
        self._rpc_toggle_vars = rpc_toggle_vars
        self._on_rpc_toggles_changed = on_rpc_toggles_changed
        self._embedded = embedded
        self._overlay_locked_var = overlay_locked_var
        self._on_set_overlay_lock = on_set_overlay_lock
        self._overlay_opacity_var = overlay_opacity_var
        self._on_set_overlay_opacity = on_set_overlay_opacity
        self._overlay_trans_bg_var = overlay_trans_bg_var
        self._on_set_overlay_trans_bg = on_set_overlay_trans_bg
        self._op_trace_id: Optional[str] = None
        self._build()
        self.bind("<Destroy>", self._on_destroy, add="+")

    def scroll_wheel(self, delta: int) -> None:
        self._scroll.scroll_wheel(delta)

    def _build(self) -> None:
        hdr = SectionHeader(self, "Settings", "Configure Discord Rich Presence, lyrics timing, blacklist, and behavior.")
        hdr.pack(fill="x", padx=20, pady=(18, 12))

        self._scroll = ScrollableFrame(self, bg=T.BG_APP)
        self._scroll.pack(fill="both", expand=True, padx=20, pady=(0, 18))
        scroll = self._scroll

        dc = Card(
            scroll.inner,
            title="Discord Rich Presence",
            subtitle="Connects automatically to the Discord desktop app over local IPC.",
        )
        dc.pack(fill="x", pady=(0, 12))

        dc_actions = tk.Frame(dc.body, bg=T.BG_CARD)
        dc_actions.pack(fill="x", pady=(0, 10))
        FlatButton(dc_actions, "Reconnect Discord", command=self._reconnect_discord, variant="secondary", padx=12, pady=6).pack(side="left")

        if self._rpc_toggle_vars:
            rpc_box = tk.Frame(dc.body, bg=T.BG_CARD_ALT, highlightthickness=1, highlightbackground=T.BORDER, padx=12, pady=8)
            rpc_box.pack(fill="x", pady=(0, 10))
            for key, label in self.RPC_SWITCH_DEFS:
                var = self._rpc_toggle_vars.get(key)
                if var is None:
                    continue
                row = tk.Frame(rpc_box, bg=T.BG_CARD_ALT)
                row.pack(fill="x", pady=3)
                tk.Label(row, text=label, bg=T.BG_CARD_ALT, fg=T.TEXT_PRIMARY, font=T.font(9), anchor="w").pack(side="left", fill="x", expand=True)
                ToggleSwitch(
                    row,
                    variable=var,
                    command=(lambda _v: self._on_rpc_toggles_changed()) if self._on_rpc_toggles_changed else None,
                    bg=T.BG_CARD_ALT,
                ).pack(side="right")

        self._add_toggle_row(dc.body, "Show song name in Discord member list", "status_shows_song")
        self._add_toggle_row(dc.body, "Show 'Paused' status while music is paused", "show_paused_rpc")
        self._add_toggle_row(dc.body, "Link track title & cover to Spotify / YouTube Music", "link_track")
        self._add_toggle_row(dc.body, "Include 'Listen on ...' button on profile", "listen_button")

        self._add_text_setting(dc.body, "Custom cover image URL (leave blank for album art)", "custom_image", "https://...")
        self._add_text_setting(dc.body, "Instrumental break text", "instrumental_text", "♪ ─ ─ ─ ─ ─ ─ ─ ─ ♪")

        lyr = Card(scroll.inner, title="Lyrics & Translations", subtitle="Control LRCLIB fallback, global sync offset, and under-line romanisation/translation.")
        lyr.pack(fill="x", pady=(0, 12))
        self._add_toggle_row(lyr.body, "Automatic LRCLIB fallback when player has no lyrics", "lrclib_fallback")

        sub_row = tk.Frame(lyr.body, bg=T.BG_CARD)
        sub_row.pack(fill="x", pady=6)
        tk.Label(sub_row, text="Under each lyric line", bg=T.BG_CARD, fg=T.TEXT_SECONDARY, font=T.font(9)).pack(side="left")
        self.subline_var = tk.StringVar(value=str(self.engine.config.get("subline_mode", "off")))
        combo = ttk.Combobox(
            sub_row,
            textvariable=self.subline_var,
            values=["off", "romanise", "translate", "both"],
            state="readonly",
            width=14,
            style="Dark.TCombobox",
        )
        combo.pack(side="right")
        combo.bind("<<ComboboxSelected>>", lambda _e: (self.engine.config.set("subline_mode", self.subline_var.get()), self._toast(f"Subline mode: {self.subline_var.get()}")))

        off_row = tk.Frame(lyr.body, bg=T.BG_CARD)
        off_row.pack(fill="x", pady=6)
        tk.Label(off_row, text="Global lyric timing offset (ms)", bg=T.BG_CARD, fg=T.TEXT_SECONDARY, font=T.font(9)).pack(side="left")
        self.global_off_entry = DarkEntry(off_row, width=10)
        self.global_off_entry.set(str(self.engine.config.get("global_offset_ms", 0)))
        self.global_off_entry.pack(side="right", padx=(8, 0))
        FlatButton(off_row, "Apply", command=self._save_global_offset, variant="secondary", padx=10, pady=4).pack(side="right")

        bl = Card(scroll.inner, title="Blacklist", subtitle="Tracks whose title or artist contains any of these terms will never be sent to Discord.")
        bl.pack(fill="x", pady=(0, 12))

        bl_add = tk.Frame(bl.body, bg=T.BG_CARD)
        bl_add.pack(fill="x", pady=(0, 8))
        self.bl_entry = DarkEntry(bl_add, placeholder="Artist or track keyword...", on_submit=lambda _t: self._add_blacklist())
        self.bl_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        FlatButton(bl_add, "Add Term", command=self._add_blacklist, variant="secondary", padx=12, pady=6).pack(side="left")

        self.bl_list_frame = tk.Frame(bl.body, bg=T.BG_CARD)
        self.bl_list_frame.pack(fill="x")
        self._render_blacklist()

        beh = Card(scroll.inner, title="Behavior & Overlay", subtitle="Window preferences and local data storage.")
        beh.pack(fill="x", pady=(0, 12))
        self._add_toggle_row(beh.body, "Record listening history & cache lyrics locally", "save_history", on_change=lambda v: setattr(self.engine.db, "enabled", v))
        if not self._embedded:
            self._add_toggle_row(beh.body, "Minimize to system tray when closing window", "close_to_tray")
            self._add_toggle_row(beh.body, "Keep main window always on top", "always_on_top", on_change=self._on_always_on_top)
        self._add_toggle_row(beh.body, "Show next lyric line on desktop overlay", "overlay_show_next")
        lock_row = tk.Frame(beh.body, bg=T.BG_CARD)
        lock_row.pack(fill="x", pady=5)
        tk.Label(
            lock_row,
            text="Lock desktop lyrics overlay (click-through)",
            bg=T.BG_CARD,
            fg=T.TEXT_SECONDARY,
            font=T.font(9),
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

        def _toggle_overlay_lock(val: bool) -> None:
            if self._on_set_overlay_lock is not None:
                self._on_set_overlay_lock(bool(val))
            else:
                self.engine.config.set("overlay_locked", bool(val))

        ToggleSwitch(
            lock_row,
            value=bool(self.engine.config.get("overlay_locked", False)),
            variable=self._overlay_locked_var,
            command=_toggle_overlay_lock,
            bg=T.BG_CARD,
        ).pack(side="right")

        op_row = tk.Frame(beh.body, bg=T.BG_CARD)
        op_row.pack(fill="x", pady=5)
        tk.Label(
            op_row,
            text="Overlay background opacity",
            bg=T.BG_CARD,
            fg=T.TEXT_SECONDARY,
            font=T.font(9),
            anchor="w",
        ).pack(side="left")

        raw_op_cfg = self.engine.config.get("overlay_opacity", 0.90)
        init_pct = max(
            0,
            min(100, int(round((0.90 if raw_op_cfg is None else float(raw_op_cfg)) * 100))),
        )
        op_var = self._overlay_opacity_var or tk.IntVar(value=init_pct)
        self._op_val_lbl = tk.Label(
            op_row,
            text=f"{op_var.get()}%",
            bg=T.BG_CARD,
            fg=T.ACCENT_SOFT,
            font=T.font(9, "bold"),
            width=5,
            anchor="e",
        )
        self._op_val_lbl.pack(side="right")

        def _on_scale(raw_val: str) -> None:
            pct = max(0, min(100, int(round(float(raw_val)))))
            self._op_val_lbl.configure(text=f"{pct}%")
            if self._on_set_overlay_opacity is not None:
                self._on_set_overlay_opacity(pct)
            else:
                self.engine.config.set("overlay_opacity", round(pct / 100.0, 2))

        self.opacity_scale = tk.Scale(
            op_row,
            from_=0,
            to=100,
            resolution=5,
            orient="horizontal",
            showvalue=False,
            variable=op_var,
            command=_on_scale,
            bg=T.BG_CARD,
            fg=T.TEXT_PRIMARY,
            troughcolor=T.BG_INPUT,
            activebackground=T.ACCENT,
            highlightthickness=0,
            bd=0,
            length=190,
            sliderlength=16,
            cursor="hand2",
        )
        self.opacity_scale.pack(side="right", padx=(12, 8))

        if self._overlay_opacity_var is not None:
            def _sync_op_lbl(*_a) -> None:
                try:
                    if self._op_val_lbl.winfo_exists():
                        self._op_val_lbl.configure(text=f"{int(self._overlay_opacity_var.get())}%")
                except Exception:
                    pass

            self._op_trace_id = self._overlay_opacity_var.trace_add("write", _sync_op_lbl)

        tbg_row = tk.Frame(beh.body, bg=T.BG_CARD)
        tbg_row.pack(fill="x", pady=5)
        tk.Label(
            tbg_row,
            text="Transparent overlay background (floating text only)",
            bg=T.BG_CARD,
            fg=T.TEXT_SECONDARY,
            font=T.font(9),
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

        def _toggle_trans_bg(val: bool) -> None:
            if self._on_set_overlay_trans_bg is not None:
                self._on_set_overlay_trans_bg(bool(val))
            else:
                self.engine.config.set("overlay_transparent_bg", bool(val))

        ToggleSwitch(
            tbg_row,
            value=bool(self.engine.config.get("overlay_transparent_bg", False)),
            variable=self._overlay_trans_bg_var,
            command=_toggle_trans_bg,
            bg=T.BG_CARD,
        ).pack(side="right")

        data_row = tk.Frame(beh.body, bg=T.BG_CARD)
        data_row.pack(fill="x", pady=(10, 0))
        tk.Label(data_row, text=f"Data folder: {self.engine.config.data_dir}", bg=T.BG_CARD, fg=T.TEXT_MUTED, font=T.font(8)).pack(side="left")
        FlatButton(data_row, "Open Folder", command=self._open_data_dir, variant="secondary", padx=10, pady=4).pack(side="right")

        log_card = Card(scroll.inner, title="Diagnostic Log", subtitle="Recent engine, source, lyric, and Discord RPC events.")
        log_card.pack(fill="x", pady=(0, 12))
        self.log_box = tk.Text(
            log_card.body,
            height=9,
            bg=T.BG_INPUT,
            fg=T.TEXT_MUTED,
            font=("Consolas", 9),
            relief="flat",
            bd=0,
            padx=10,
            pady=8,
            highlightthickness=1,
            highlightbackground=T.BORDER,
        )
        self.log_box.pack(fill="x")
        self.log_box.configure(state="disabled")
        FlatButton(log_card.body, "Refresh Log", command=self.refresh_logs, variant="secondary", padx=10, pady=4).pack(anchor="e", pady=(8, 0))

    def _add_toggle_row(self, parent: tk.Misc, label: str, cfg_key: str, on_change: Callable[[bool], None] | None = None) -> None:
        row = tk.Frame(parent, bg=T.BG_CARD)
        row.pack(fill="x", pady=5)
        tk.Label(row, text=label, bg=T.BG_CARD, fg=T.TEXT_SECONDARY, font=T.font(9), anchor="w").pack(side="left", fill="x", expand=True)

        def _toggle(val: bool) -> None:
            self.engine.config.set(cfg_key, val)
            if on_change:
                on_change(val)

        ToggleSwitch(row, value=bool(self.engine.config.get(cfg_key, False)), command=_toggle, bg=T.BG_CARD).pack(side="right")

    def _add_text_setting(self, parent: tk.Misc, label: str, cfg_key: str, placeholder: str) -> None:
        wrap = tk.Frame(parent, bg=T.BG_CARD)
        wrap.pack(fill="x", pady=(8, 2))
        tk.Label(wrap, text=label, bg=T.BG_CARD, fg=T.TEXT_MUTED, font=T.font(8), anchor="w").pack(fill="x", pady=(0, 4))
        row = tk.Frame(wrap, bg=T.BG_CARD)
        row.pack(fill="x")
        entry = DarkEntry(row, placeholder=placeholder)
        entry.set(str(self.engine.config.get(cfg_key, "") or ""))
        entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        FlatButton(
            row,
            "Save",
            command=lambda e=entry, k=cfg_key: (self.engine.config.set(k, e.get().strip()), self._toast("Setting saved")),
            variant="secondary",
            padx=10,
            pady=6,
        ).pack(side="left")

    def _reconnect_discord(self) -> None:
        self.engine.reconnect_discord()
        self._toast("Reconnecting to Discord...")

    def _save_global_offset(self) -> None:
        try:
            ms = max(-5000, min(5000, int(self.global_off_entry.get().strip() or "0")))
            self.engine.config.set("global_offset_ms", ms)
            self._toast(f"Global lyric offset set to {ms} ms")
        except ValueError:
            self._toast("Enter a valid integer in milliseconds")

    def _add_blacklist(self) -> None:
        term = self.bl_entry.get().strip()
        if not term:
            return
        terms = list(self.engine.config.get("blacklist", []))
        if term.lower() not in [t.lower() for t in terms]:
            terms.append(term)
            self.engine.config.set("blacklist", terms)
            self.engine.refresh_blacklist()
        self.bl_entry.set("")
        self._render_blacklist()

    def _remove_blacklist(self, term: str) -> None:
        terms = [t for t in self.engine.config.get("blacklist", []) if t != term]
        self.engine.config.set("blacklist", terms)
        self.engine.refresh_blacklist()
        self._render_blacklist()

    def _render_blacklist(self) -> None:
        for child in self.bl_list_frame.winfo_children():
            child.destroy()
        terms = list(self.engine.config.get("blacklist", []))
        if not terms:
            tk.Label(self.bl_list_frame, text="No blacklisted terms.", bg=T.BG_CARD, fg=T.TEXT_DIM, font=T.font(8)).pack(anchor="w")
            return
        for t in terms:
            chip = tk.Frame(self.bl_list_frame, bg=T.BG_CARD_ALT, highlightthickness=1, highlightbackground=T.BORDER)
            chip.pack(side="left", padx=(0, 6), pady=3)
            tk.Label(chip, text=t, bg=T.BG_CARD_ALT, fg=T.TEXT_SECONDARY, font=T.font(8), padx=8, pady=3).pack(side="left")
            btn = tk.Label(chip, text="×", bg=T.BG_CARD_ALT, fg=T.RED, font=T.font(9, "bold"), padx=6, cursor="hand2")
            btn.pack(side="left")
            btn.bind("<Button-1>", lambda _e, term=t: self._remove_blacklist(term))

    def _open_data_dir(self) -> None:
        d = self.engine.config.data_dir
        if os.name == "nt":
            os.startfile(str(d))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", str(d)])

    def _on_destroy(self, event=None) -> None:
        if event is not None and event.widget is not self:
            return
        if self._overlay_opacity_var is not None and self._op_trace_id is not None:
            try:
                self._overlay_opacity_var.trace_remove("write", self._op_trace_id)
            except Exception:
                pass
            self._op_trace_id = None

    def refresh_logs(self) -> None:
        lines = self.engine.logs()
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.insert("1.0", "\n".join(lines[-80:]))
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

