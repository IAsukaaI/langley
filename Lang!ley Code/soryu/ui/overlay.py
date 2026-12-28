from __future__ import annotations

import ctypes
import os
import tkinter as tk
from typing import Callable, Optional

from soryu import theme as T
from soryu.engine import SoryuEngine
from soryu.lyrics import select_line
from soryu.models import PlaybackSnapshot

_TRANSPARENT_KEY = "#010203"


def _root_hwnd(widget: tk.Misc) -> int:
    try:
        hwnd = ctypes.windll.user32.GetAncestor(widget.winfo_id(), 2)  # GA_ROOT
    except Exception:
        hwnd = 0
    if not hwnd:
        try:
            hwnd = widget.winfo_id()
        except Exception:
            hwnd = 0
    return int(hwnd or 0)


def _set_win_clickthrough(hwnd: int, enabled: bool) -> None:
    if os.name != "nt" or not hwnd:
        return
    try:
        gwl_exstyle = -20
        ws_ex_layered = 0x00080000
        ws_ex_transparent = 0x00000020
        style = ctypes.windll.user32.GetWindowLongW(hwnd, gwl_exstyle)
        if enabled:
            style |= ws_ex_layered | ws_ex_transparent
        else:
            style = (style | ws_ex_layered) & ~ws_ex_transparent
        ctypes.windll.user32.SetWindowLongW(hwnd, gwl_exstyle, style)
        ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0027)
    except Exception:
        pass


class DesktopOverlayWindow(tk.Toplevel):

    def __init__(
        self,
        parent: tk.Misc,
        engine: SoryuEngine,
        on_close: Callable[[], None],
        on_lock_changed: Optional[Callable[[bool], None]] = None,
        on_opacity_changed: Optional[Callable[[float], None]] = None,
    ):
        super().__init__(parent)
        self.engine = engine
        self._on_close = on_close
        self._on_lock_changed = on_lock_changed
        self._on_opacity_changed = on_opacity_changed
        self._locked = bool(self.engine.config.get("overlay_locked", False))
        try:
            raw_cfg = self.engine.config.get("overlay_opacity", 0.90)
            raw_op = 0.90 if raw_cfg is None else float(raw_cfg)
        except (TypeError, ValueError):
            raw_op = 0.90
        self._opacity = max(0.0, min(1.0, raw_op))
        self._transparent_bg = bool(self.engine.config.get("overlay_transparent_bg", False))
        self._drag_x = 0
        self._drag_y = 0
        self._bg_clickthrough_state: Optional[bool] = None
        self._syncing_bg = False

        self._bg_win = tk.Toplevel(parent)
        self._bg_win.overrideredirect(True)
        self._bg_win.attributes("-topmost", True)
        self._bg_win.configure(bg=T.BORDER)
        self._bg_card = tk.Frame(self._bg_win, bg=T.BG_CARD)
        self._bg_card.pack(
            fill="both",
            expand=True,
            padx=0 if self._locked else 1,
            pady=0 if self._locked else 1,
        )
        try:
            self._bg_win.attributes("-alpha", self._opacity)
        except Exception:
            pass

        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg=_TRANSPARENT_KEY)
        if os.name == "nt":
            try:
                self.attributes("-transparentcolor", _TRANSPARENT_KEY)
            except Exception:
                pass
        try:
            self.attributes("-alpha", 1.0)
        except Exception:
            pass

        w, h = 680, 108
        sx = int(self.engine.config.get("overlay_x", -1))
        sy = int(self.engine.config.get("overlay_y", -1))
        if sx < 0 or sy < 0:
            sx = max(40, (self.winfo_screenwidth() - w) // 2)
            sy = max(40, self.winfo_screenheight() - h - 90)
        self.geometry(f"{w}x{h}+{sx}+{sy}")

        self.box = tk.Frame(
            self,
            bg=_TRANSPARENT_KEY,
            highlightthickness=0,
        )
        self.box.pack(fill="both", expand=True, padx=4, pady=4)

        self.bar = tk.Frame(self.box, bg=T.BG_SIDEBAR)
        self.bar.pack(fill="x")
        tk.Label(self.bar, text="Sor!yu Overlay  ·  Drag to move", bg=T.BG_SIDEBAR, fg=T.TEXT_MUTED, font=T.font(8), padx=8, pady=2).pack(side="left")
        close_lbl = tk.Label(self.bar, text="×", bg=T.BG_SIDEBAR, fg=T.TEXT_SECONDARY, font=T.font(9, "bold"), padx=8, cursor="hand2")
        close_lbl.pack(side="right")
        close_lbl.bind("<Button-1>", lambda _e: self.close())
        lock_lbl = tk.Label(self.bar, text="Lock", bg=T.BG_SIDEBAR, fg=T.ACCENT_SOFT, font=T.font(8, "bold"), padx=8, cursor="hand2")
        lock_lbl.pack(side="right")
        lock_lbl.bind("<Button-1>", lambda _e: self.set_locked(True))

        plus_lbl = tk.Label(self.bar, text="+", bg=T.BG_SIDEBAR, fg=T.TEXT_SECONDARY, font=T.font(9, "bold"), padx=6, cursor="hand2")
        plus_lbl.pack(side="right")
        plus_lbl.bind("<Button-1>", lambda _e: self.step_opacity(0.10))
        self._op_lbl = tk.Label(
            self.bar,
            text=f"{int(round(self._opacity * 100))}%",
            bg=T.BG_SIDEBAR,
            fg=T.TEXT_MUTED,
            font=T.font(8),
            width=4,
            anchor="center",
        )
        self._op_lbl.pack(side="right")
        minus_lbl = tk.Label(self.bar, text="−", bg=T.BG_SIDEBAR, fg=T.TEXT_SECONDARY, font=T.font(9, "bold"), padx=6, cursor="hand2")
        minus_lbl.pack(side="right")
        minus_lbl.bind("<Button-1>", lambda _e: self.step_opacity(-0.10))

        fs = int(self.engine.config.get("overlay_font_size", 18) or 18)
        self.cur_lbl = tk.Label(
            self.box,
            text="Sor!yu Desktop Lyrics",
            bg=_TRANSPARENT_KEY,
            fg=T.TEXT_PRIMARY,
            font=T.font(fs, "bold"),
            anchor="center",
            justify="center",
            wraplength=640,
            pady=4,
        )
        self.cur_lbl.pack(fill="x", padx=12)

        self.nxt_lbl = tk.Label(
            self.box,
            text="",
            bg=_TRANSPARENT_KEY,
            fg=T.TEXT_MUTED,
            font=T.font(max(10, fs - 6)),
            anchor="center",
            justify="center",
            wraplength=640,
        )
        self.nxt_lbl.pack(fill="x", padx=12, pady=(0, 6))

        for w_drag in (self.box, self.bar, self.cur_lbl, self.nxt_lbl, self._bg_win, self._bg_card):
            w_drag.bind("<Button-1>", self._start_drag)
            w_drag.bind("<B1-Motion>", self._on_drag)
            w_drag.bind("<ButtonRelease-1>", self._end_drag)

        self.bind("<Configure>", self._on_configure, add="+")
        self.bind("<Destroy>", self._on_destroy, add="+")

        self.update_idletasks()
        self._apply_bg_style()
        self.after(60, lambda: self.set_locked(self._locked) if self.winfo_exists() else None)

    def _on_configure(self, event=None) -> None:
        if event is not None and event.widget is not self:
            return
        self._sync_bg_window()

    def _on_destroy(self, event=None) -> None:
        if event is not None and event.widget is not self:
            return
        bg = getattr(self, "_bg_win", None)
        if bg is not None:
            try:
                if bg.winfo_exists():
                    bg.destroy()
            except Exception:
                pass

    def _sync_bg_window(self, force_clickthrough: bool = False) -> None:
        if self._syncing_bg:
            return
        bg = getattr(self, "_bg_win", None)
        if bg is None:
            return
        try:
            if not self.winfo_exists() or not bg.winfo_exists():
                return
        except Exception:
            return
        self._syncing_bg = True
        try:
            hide_bg = self._transparent_bg or self._opacity <= 0.001
            if hide_bg:
                try:
                    if bg.state() != "withdrawn":
                        bg.withdraw()
                except Exception:
                    pass
                return

            pad = 0 if self._locked else 1
            try:
                self._bg_card.pack_configure(padx=pad, pady=pad)
            except Exception:
                pass

            x = self.winfo_x()
            y = self.winfo_y()
            w = max(1, self.winfo_width() - 8)
            h = max(1, self.winfo_height() - 8)
            bx = x + 4
            by = y + 4

            try:
                was_withdrawn = bg.state() == "withdrawn"
            except Exception:
                was_withdrawn = False

            try:
                bg.attributes("-alpha", self._opacity)
            except Exception:
                pass
            bg.geometry(f"{w}x{h}+{bx}+{by}")
            if was_withdrawn:
                bg.deiconify()
                bg.update_idletasks()

            if os.name == "nt":
                fg_hwnd = _root_hwnd(self)
                bg_hwnd = _root_hwnd(bg)
                if force_clickthrough or was_withdrawn or self._bg_clickthrough_state != self._locked:
                    if bg_hwnd:
                        _set_win_clickthrough(bg_hwnd, self._locked)
                        self._bg_clickthrough_state = self._locked
                if fg_hwnd and bg_hwnd:
                    try:
                        ctypes.windll.user32.SetWindowPos(bg_hwnd, fg_hwnd, bx, by, w, h, 0x0010)
                    except Exception:
                        pass
            else:
                try:
                    self.lift(bg)
                except Exception:
                    pass
        except Exception:
            pass
        finally:
            self._syncing_bg = False

    def _apply_bg_style(self) -> None:
        try:
            self.attributes("-alpha", 1.0)
        except Exception:
            pass
        self.box.configure(bg=_TRANSPARENT_KEY, highlightthickness=0)
        self.cur_lbl.configure(bg=_TRANSPARENT_KEY)
        self.nxt_lbl.configure(bg=_TRANSPARENT_KEY)
        self._sync_bg_window()

    def set_opacity(self, opacity: float) -> None:
        val = max(0.0, min(1.0, float(opacity)))
        self._opacity = val
        self.engine.config.set("overlay_opacity", round(val, 2))
        try:
            self.attributes("-alpha", 1.0)
        except Exception:
            pass
        self._sync_bg_window()
        try:
            if self._op_lbl.winfo_exists():
                self._op_lbl.configure(text=f"{int(round(val * 100))}%")
        except Exception:
            pass
        if self._on_opacity_changed is not None:
            try:
                self._on_opacity_changed(val)
            except Exception:
                pass

    def step_opacity(self, delta: float) -> None:
        self.set_opacity(round(self._opacity + delta, 2))

    def set_transparent_bg(self, enabled: bool) -> None:
        self._transparent_bg = bool(enabled)
        self.engine.config.set("overlay_transparent_bg", self._transparent_bg)
        self._apply_bg_style()

    def set_locked(self, locked: bool) -> None:
        self._locked = bool(locked)
        self.engine.config.set("overlay_locked", self._locked)
        if self._locked:
            self.bar.pack_forget()
        else:
            self.bar.pack(fill="x", before=self.cur_lbl)
        self.update_idletasks()
        if os.name == "nt":
            _set_win_clickthrough(_root_hwnd(self), self._locked)
        self._apply_bg_style()
        self._sync_bg_window(force_clickthrough=True)
        if self._on_lock_changed is not None:
            try:
                self._on_lock_changed(self._locked)
            except Exception:
                pass

    def toggle_lock(self) -> bool:
        self.set_locked(not self._locked)
        return self._locked

    def _start_drag(self, e) -> None:
        if self._locked:
            return
        self._drag_x = e.x_root - self.winfo_x()
        self._drag_y = e.y_root - self.winfo_y()
        self._sync_bg_window()

    def _on_drag(self, e) -> None:
        if self._locked:
            return
        nx = e.x_root - self._drag_x
        ny = e.y_root - self._drag_y
        self.geometry(f"+{nx}+{ny}")
        self._sync_bg_window()

    def _end_drag(self, _e) -> None:
        if self._locked:
            return
        self._sync_bg_window()
        self.engine.config.set("overlay_x", self.winfo_x())
        self.engine.config.set("overlay_y", self.winfo_y())

    def close(self) -> None:
        bg = getattr(self, "_bg_win", None)
        if bg is not None:
            try:
                if bg.winfo_exists():
                    bg.destroy()
            except Exception:
                pass
        self._on_close()
        try:
            self.destroy()
        except Exception:
            pass

    def refresh(self, snap: PlaybackSnapshot) -> None:
        if not self.winfo_exists():
            return
        if not snap.track or not snap.is_playing:
            self.cur_lbl.configure(text=snap.track.title if snap.track else "Sor!yu Overlay")
            self.nxt_lbl.configure(text="Paused" if snap.track else "Waiting for playback")
            return
        pos_ms = snap.estimated_position_ms() + self.engine.current_offset_ms()
        cur, nxt = select_line(snap.lyrics, pos_ms, snap.duration_ms)
        self.cur_lbl.configure(text=cur or f"{snap.track.title} — {snap.track.artist}")
        show_next = bool(self.engine.config.get("overlay_show_next", True))
        self.nxt_lbl.configure(text=nxt if show_next else "")

