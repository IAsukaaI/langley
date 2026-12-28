from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional

from PIL import ImageTk

from soryu import APP_NAME, theme as T
from soryu.engine import SoryuEngine
from soryu.ui.history_view import HistoryView
from soryu.ui.now_playing import NowPlayingView
from soryu.ui.settings_view import SettingsView
from soryu.ui.sources_view import SourcesView
from soryu.ui.stats_view import StatsView
from soryu.widgets import FlatButton, StatusPill, generate_app_icon


class _TopTabButton(tk.Label):
    def __init__(self, parent: tk.Misc, text: str, command: Callable[[], None]):
        self._command = command
        self._active = False
        super().__init__(
            parent,
            text=text,
            bg=T.BG_SIDEBAR,
            fg=T.TEXT_SECONDARY,
            font=T.font(9, "normal"),
            padx=11,
            pady=6,
            cursor="hand2",
            highlightthickness=1,
            highlightbackground=T.BG_SIDEBAR,
        )
        self.bind("<Button-1>", lambda _e: self._command())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

    def set_active(self, active: bool) -> None:
        self._active = bool(active)
        if self._active:
            self.configure(
                bg=T.ACCENT_BG,
                fg=T.TEXT_PRIMARY,
                font=T.font(9, "bold"),
                highlightbackground=T.ACCENT,
            )
        else:
            self.configure(
                bg=T.BG_SIDEBAR,
                fg=T.TEXT_SECONDARY,
                font=T.font(9, "normal"),
                highlightbackground=T.BG_SIDEBAR,
            )

    def _on_enter(self, _e=None) -> None:
        if not self._active:
            self.configure(bg=T.BG_CARD_ALT, fg=T.TEXT_PRIMARY)

    def _on_leave(self, _e=None) -> None:
        if not self._active:
            self.configure(bg=T.BG_SIDEBAR, fg=T.TEXT_SECONDARY)


class SoryuFrame(tk.Frame):

    def __init__(
        self,
        parent: tk.Misc,
        engine: SoryuEngine,
        rpc_toggle_vars: Optional[dict[str, tk.BooleanVar]] = None,
        on_rpc_toggles_changed: Optional[Callable[[], None]] = None,
        on_toggle_mini: Optional[Callable[[], None]] = None,
        on_toggle_overlay: Optional[Callable[[], None]] = None,
        embedded: bool = True,
        overlay_locked_var: Optional[tk.BooleanVar] = None,
        on_toggle_overlay_lock: Optional[Callable[[], None]] = None,
        overlay_opacity_var: Optional[tk.IntVar] = None,
        on_set_overlay_opacity: Optional[Callable[[int], None]] = None,
        overlay_trans_bg_var: Optional[tk.BooleanVar] = None,
        on_set_overlay_trans_bg: Optional[Callable[[bool], None]] = None,
    ):
        super().__init__(parent, bg=T.BG_APP)
        self.engine = engine
        self._rpc_toggle_vars = rpc_toggle_vars
        self._on_rpc_toggles_changed = on_rpc_toggles_changed
        self._on_toggle_mini = on_toggle_mini
        self._on_toggle_overlay = on_toggle_overlay
        self._embedded = embedded
        self._overlay_locked_var = overlay_locked_var
        self._on_toggle_overlay_lock = on_toggle_overlay_lock
        self._overlay_opacity_var = overlay_opacity_var
        self._on_set_overlay_opacity = on_set_overlay_opacity
        self._overlay_trans_bg_var = overlay_trans_bg_var
        self._on_set_overlay_trans_bg = on_set_overlay_trans_bg
        self._lock_trace_id: Optional[str] = None
        self.btn_overlay_lock: Optional[FlatButton] = None

        T.configure_ttk_styles(self.winfo_toplevel())

        self._tab_buttons: dict[str, _TopTabButton] = {}
        self._views: dict[str, tk.Frame] = {}
        self._active_page = "now"
        self._toast_after_id: Optional[str] = None
        self._tick_after_id: Optional[str] = None
        self._tick_count = 0
        self._alive = True

        self._build_layout()
        self._switch_page("now")
        self.bind("<Destroy>", self._on_destroy, add="+")
        self._schedule_tick()

    def _build_layout(self) -> None:
        topbar = tk.Frame(self, bg=T.BG_SIDEBAR, padx=16, pady=10)
        topbar.pack(fill="x")
        tk.Frame(self, bg=T.BORDER, height=1).pack(fill="x")

        left = tk.Frame(topbar, bg=T.BG_SIDEBAR)
        left.pack(side="left", fill="x", expand=True)

        self._brand_icon = ImageTk.PhotoImage(generate_app_icon(24))
        tk.Label(left, image=self._brand_icon, bg=T.BG_SIDEBAR).pack(side="left", padx=(0, 8))
        tk.Label(
            left,
            text=APP_NAME,
            bg=T.BG_SIDEBAR,
            fg=T.TEXT_PRIMARY,
            font=T.font(11, "bold"),
        ).pack(side="left", padx=(0, 14))

        nav_items = (
            ("now", "♪ Now Playing"),
            ("history", "◷ History"),
            ("stats", "▤ Stats"),
            ("sources", "⇄ Sources"),
            ("settings", "⚙ Settings"),
        )
        for key, label in nav_items:
            btn = _TopTabButton(left, label, command=lambda k=key: self._switch_page(k))
            btn.pack(side="left", padx=2)
            self._tab_buttons[key] = btn

        right = tk.Frame(topbar, bg=T.BG_SIDEBAR)
        right.pack(side="right")

        if self._on_toggle_mini is not None:
            FlatButton(
                right,
                "Mini Player",
                command=self._on_toggle_mini,
                variant="secondary",
                padx=9,
                pady=4,
                font_size=8,
            ).pack(side="left", padx=(0, 5))
        if self._on_toggle_overlay is not None:
            FlatButton(
                right,
                "Overlay",
                command=self._on_toggle_overlay,
                variant="secondary",
                padx=9,
                pady=4,
                font_size=8,
            ).pack(side="left", padx=(0, 5))
            if self._on_toggle_overlay_lock is not None:
                self.btn_overlay_lock = FlatButton(
                    right,
                    "🔒 Lock",
                    command=self._on_toggle_overlay_lock,
                    variant="secondary",
                    padx=9,
                    pady=4,
                    font_size=8,
                )
                self.btn_overlay_lock.pack(side="left", padx=(0, 8))
                if self._overlay_locked_var is not None:
                    self._lock_trace_id = self._overlay_locked_var.trace_add(
                        "write", lambda *_a: self._sync_overlay_lock_btn()
                    )
                self._sync_overlay_lock_btn()

        self.discord_pill = StatusPill(right, text="Connecting...", tone="slate")
        self.discord_pill.pack(side="left")

        self.content = tk.Frame(self, bg=T.BG_APP)
        self.content.pack(fill="both", expand=True)

        self.now_view = NowPlayingView(
            self.content,
            self.engine,
            self.show_toast,
            rpc_toggle_vars=self._rpc_toggle_vars,
            on_rpc_toggles_changed=self._on_rpc_toggles_changed,
        )
        self.history_view = HistoryView(self.content, self.engine, self.show_toast)
        self.stats_view = StatsView(self.content, self.engine, self.show_toast)
        self.sources_view = SourcesView(self.content, self.engine, self.show_toast)
        self.settings_view = SettingsView(
            self.content,
            self.engine,
            self.show_toast,
            on_always_on_top=lambda _v: None,
            rpc_toggle_vars=self._rpc_toggle_vars,
            on_rpc_toggles_changed=self._on_rpc_toggles_changed,
            embedded=self._embedded,
            overlay_locked_var=self._overlay_locked_var,
            on_set_overlay_lock=self._set_overlay_lock_from_settings,
            overlay_opacity_var=self._overlay_opacity_var,
            on_set_overlay_opacity=self._on_set_overlay_opacity,
            overlay_trans_bg_var=self._overlay_trans_bg_var,
            on_set_overlay_trans_bg=self._on_set_overlay_trans_bg,
        )

        self._views = {
            "now": self.now_view,
            "history": self.history_view,
            "stats": self.stats_view,
            "sources": self.sources_view,
            "settings": self.settings_view,
        }

        self.toast_lbl = tk.Label(
            self.content,
            text="",
            bg=T.BG_CARD_ALT,
            fg=T.TEXT_PRIMARY,
            font=T.font(9),
            padx=14,
            pady=7,
            highlightthickness=1,
            highlightbackground=T.ACCENT,
        )

    def _switch_page(self, key: str) -> None:
        if key not in self._views:
            key = "now"
        self._active_page = key
        for k, btn in self._tab_buttons.items():
            btn.set_active(k == key)
        for k, view in self._views.items():
            if k == key:
                view.pack(fill="both", expand=True)
            else:
                view.pack_forget()
        if key == "history":
            self.history_view.reload()
        elif key == "stats":
            self.stats_view.reload()
        elif key == "settings":
            self.settings_view.refresh_logs()

    def scroll_wheel(self, delta: int) -> None:
        view = self._views.get(self._active_page)
        if view is not None and hasattr(view, "scroll_wheel"):
            view.scroll_wheel(delta)

    def show_toast(self, text: str) -> None:
        if not self._alive or not self.winfo_exists():
            return
        self.toast_lbl.configure(text=text)
        self.toast_lbl.place(relx=1.0, rely=1.0, x=-20, y=-18, anchor="se")
        self.toast_lbl.lift()
        if self._toast_after_id is not None:
            try:
                self.after_cancel(self._toast_after_id)
            except Exception:
                pass
        self._toast_after_id = self.after(2600, self._hide_toast)

    def _hide_toast(self) -> None:
        self._toast_after_id = None
        try:
            if self._alive and self.toast_lbl.winfo_exists():
                self.toast_lbl.place_forget()
        except Exception:
            pass

    def refresh(self) -> None:
        if self._alive and self.winfo_exists():
            self._tick()

    def _schedule_tick(self) -> None:
        if not self._alive:
            return
        try:
            if not self.winfo_exists():
                return
            self._tick()
            self._tick_after_id = self.after(200, self._schedule_tick)
        except Exception:
            pass

    def _set_overlay_lock_from_settings(self, locked: bool) -> None:
        if self._overlay_locked_var is not None:
            cur = bool(self._overlay_locked_var.get())
            if cur != bool(locked) and self._on_toggle_overlay_lock is not None:
                self._on_toggle_overlay_lock()
                return
            self._overlay_locked_var.set(bool(locked))
        self.engine.config.set("overlay_locked", bool(locked))
        self._sync_overlay_lock_btn()

    def _sync_overlay_lock_btn(self) -> None:
        btn = self.btn_overlay_lock
        if btn is None:
            return
        try:
            if not btn.winfo_exists():
                return
            locked = (
                bool(self._overlay_locked_var.get())
                if self._overlay_locked_var is not None
                else bool(self.engine.config.get("overlay_locked", False))
            )
            variant = "primary" if locked else "secondary"
            bg, hover, fg, border = FlatButton.STYLES[variant]
            btn._bg = bg
            btn._hover = hover
            btn._fg = fg
            btn.configure(
                text="🔓 Unlock" if locked else "🔒 Lock",
                bg=bg,
                fg=fg,
                highlightbackground=border,
            )
        except Exception:
            pass

    def _tick(self) -> None:
        if not self._alive or not self.winfo_exists():
            return
        snap = self.engine.snapshot()
        self._tick_count += 1
        self._sync_overlay_lock_btn()

        if not snap.rpc_enabled:
            self.discord_pill.set("RPC Paused", "slate")
        elif snap.discord_connected:
            u = snap.discord_user or "Connected"
            self.discord_pill.set(f"Online · {u[:14]}", "emerald")
        else:
            self.discord_pill.set("Waiting for Discord", "red")

        self.now_view.refresh(snap)
        if self._active_page == "sources" or self._tick_count % 5 == 0:
            self.sources_view.refresh(snap)
        if self._active_page == "settings" and self._tick_count % 8 == 0:
            self.settings_view.refresh_logs()

    def _on_destroy(self, event=None) -> None:
        if event is not None and event.widget is not self:
            return
        self._alive = False
        if self._overlay_locked_var is not None and self._lock_trace_id is not None:
            try:
                self._overlay_locked_var.trace_remove("write", self._lock_trace_id)
            except Exception:
                pass
            self._lock_trace_id = None
        for aid in (self._tick_after_id, self._toast_after_id):
            if aid is not None:
                try:
                    self.after_cancel(aid)
                except Exception:
                    pass
        self._tick_after_id = None
        self._toast_after_id = None

