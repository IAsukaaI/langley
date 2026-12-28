from __future__ import annotations

import threading
import tkinter as tk
from typing import Callable, Optional

from PIL import ImageTk

from soryu import theme as T
from soryu.engine import SoryuEngine
from soryu.lyrics import select_line
from soryu.models import PlaybackSnapshot
from soryu.widgets import FlatButton, make_placeholder_art


class MiniPlayerWindow(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Misc,
        engine: SoryuEngine,
        on_close: Callable[[], None],
        on_prev: Optional[Callable[[], None]] = None,
        on_toggle: Optional[Callable[[], None]] = None,
        on_next: Optional[Callable[[], None]] = None,
    ):
        super().__init__(parent)
        self.engine = engine
        self._on_close = on_close
        self._on_prev = on_prev or (lambda: self.engine.send_command({"type": "player", "action": "prev"}))
        self._on_toggle = on_toggle or (lambda: self.engine.send_command({"type": "player", "action": "toggle"}))
        self._on_next = on_next or (lambda: self.engine.send_command({"type": "player", "action": "next"}))
        self._drag_x = 0
        self._drag_y = 0
        self._press_x = 0
        self._press_y = 0
        self._press_on_art = False
        self._art_sig = ""
        self._art_photo: Optional[ImageTk.PhotoImage] = None
        self._placeholder = make_placeholder_art(44)

        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg=T.BORDER)

        w, h = 470, 68
        sx = int(self.engine.config.get("mini_x", -1))
        sy = int(self.engine.config.get("mini_y", -1))
        if sx < 0 or sy < 0:
            sx = max(24, self.winfo_screenwidth() - w - 28)
            sy = max(24, self.winfo_screenheight() - h - 72)
        self.geometry(f"{w}x{h}+{sx}+{sy}")

        frame = tk.Frame(self, bg=T.BG_CARD)
        frame.pack(fill="both", expand=True, padx=1, pady=1)

        self.art_lbl = tk.Label(frame, image=self._placeholder, bg=T.BG_CARD_ALT, bd=0)
        self.art_lbl.pack(side="left", padx=(10, 10), pady=11)

        ctrls = tk.Frame(frame, bg=T.BG_CARD)
        ctrls.pack(side="right", padx=(6, 8))
        FlatButton(ctrls, "⏮", command=self._on_prev, variant="ghost", padx=6, pady=4, font_size=10).pack(side="left")
        self.play_btn = FlatButton(ctrls, "▶", command=self._on_toggle, variant="primary", padx=8, pady=4, font_size=10)
        self.play_btn.pack(side="left", padx=3)
        self.skip_btn = FlatButton(ctrls, "⏭ Skip", command=self._on_next, variant="secondary", padx=8, pady=4, font_size=9)
        self.skip_btn.pack(side="left", padx=(0, 2))
        FlatButton(ctrls, "×", command=self.close, variant="ghost", padx=6, pady=4, font_size=10).pack(side="left", padx=(2, 0))

        info = tk.Frame(frame, bg=T.BG_CARD)
        info.pack(side="left", fill="both", expand=True, pady=11)

        self.lyric_lbl = tk.Label(
            info,
            text="Sor!yu Mini Player",
            bg=T.BG_CARD,
            fg=T.TEXT_PRIMARY,
            font=T.font(10, "bold"),
            anchor="w",
        )
        self.lyric_lbl.pack(fill="x")

        self.sub_lbl = tk.Label(
            info,
            text="Waiting for music...",
            bg=T.BG_CARD,
            fg=T.TEXT_MUTED,
            font=T.font(8),
            anchor="w",
        )
        self.sub_lbl.pack(fill="x")

        for w_drag in (frame, self.art_lbl, info, self.lyric_lbl, self.sub_lbl):
            w_drag.bind("<Button-1>", self._start_drag)
            w_drag.bind("<B1-Motion>", self._on_drag)
            w_drag.bind("<ButtonRelease-1>", self._end_drag)

    def _start_drag(self, e) -> None:
        self._press_x = e.x_root
        self._press_y = e.y_root
        self._press_on_art = e.widget is self.art_lbl
        self._drag_x = e.x_root - self.winfo_x()
        self._drag_y = e.y_root - self.winfo_y()

    def _on_drag(self, e) -> None:
        nx = e.x_root - self._drag_x
        ny = e.y_root - self._drag_y
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        ww, wh = self.winfo_width(), self.winfo_height()
        if abs(nx) < 18:
            nx = 10
        elif abs(sw - (nx + ww)) < 18:
            nx = sw - ww - 10
        if abs(ny) < 18:
            ny = 10
        elif abs(sh - (ny + wh)) < 18:
            ny = sh - wh - 48
        self.geometry(f"+{nx}+{ny}")

    def _end_drag(self, e) -> None:
        if (
            self._press_on_art
            and abs(e.x_root - self._press_x) < 5
            and abs(e.y_root - self._press_y) < 5
        ):
            self._press_on_art = False
            self.engine.open_current_track()
            return
        self._press_on_art = False
        self.engine.config.set("mini_x", self.winfo_x())
        self.engine.config.set("mini_y", self.winfo_y())

    def close(self) -> None:
        self._on_close()
        try:
            self.destroy()
        except Exception:
            pass

    def refresh(self, snap: PlaybackSnapshot) -> None:
        if not self.winfo_exists():
            return
        self.play_btn.configure(text="⏸" if snap.is_playing else "▶")
        if not snap.track:
            self.art_lbl.configure(cursor="")
            self.lyric_lbl.configure(text="Sor!yu Mini Player")
            self.sub_lbl.configure(text="Nothing playing")
            return
        self.art_lbl.configure(cursor="hand2")
        pos_ms = snap.estimated_position_ms() + self.engine.current_offset_ms()
        cur, _ = select_line(snap.lyrics, pos_ms, snap.duration_ms)
        self.lyric_lbl.configure(text=(cur or snap.track.title)[:42])
        self.sub_lbl.configure(text=f"{snap.track.title} — {snap.track.artist}"[:48])

        sig = f"{snap.track.uri}|{snap.track.album_art}|{len(snap.track.album_art_bytes or b'')}"
        if sig != self._art_sig:
            self._art_sig = sig
            self.art_lbl.configure(image=self._placeholder)
            if snap.track.album_art or snap.track.album_art_bytes:
                url = snap.track.album_art
                raw = snap.track.album_art_bytes
                track_uri = snap.track.uri

                def _bg() -> None:
                    img = self.engine.art.load_image(
                        url=url, raw_bytes=raw, size=(44, 44), track_uri=track_uri
                    )
                    if img is None:
                        return

                    def _apply() -> None:
                        try:
                            if self.winfo_exists() and sig == self._art_sig:
                                self._art_photo = ImageTk.PhotoImage(img)
                                self.art_lbl.configure(image=self._art_photo)
                        except tk.TclError:
                            pass

                    try:
                        if self.winfo_exists():
                            self.after(0, _apply)
                    except tk.TclError:
                        pass

                threading.Thread(target=_bg, daemon=True).start()

