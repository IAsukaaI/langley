from __future__ import annotations

import sys
import tkinter as tk
from datetime import date, timedelta
from pathlib import Path
from tkinter import ttk
from typing import Callable, Optional

from PIL import Image, ImageDraw, ImageTk

from soryu import theme as T


def find_soryu_icon() -> Optional[Path]:
    names = ("Sor!yuIcon.png", "sor!yuicon.png")
    dirs: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", "")
    if meipass:
        dirs.append(Path(meipass))
    here = Path(__file__).resolve().parent
    dirs.extend([here.parent, here])
    try:
        dirs.append(Path(sys.argv[0]).resolve().parent)
    except Exception:
        pass
    dirs.append(Path.cwd())
    for d in dirs:
        for name in names:
            p = d / name
            if p.is_file():
                return p
    return None


def generate_app_icon(size: int = 64) -> Image.Image:
    icon_path = find_soryu_icon()
    if icon_path is not None:
        try:
            im = Image.open(icon_path).convert("RGBA")
            w, h = im.size
            if w != h:
                side = min(w, h)
                im = im.crop(((w - side) // 2, (h - side) // 2, (w - side) // 2 + side, (h - side) // 2 + side))
            return im.resize((size, size), Image.Resampling.LANCZOS)
        except Exception:
            pass

    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    pad = max(2, size // 16)
    rad = max(6, size // 4)
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=rad,
        fill="#131720",
        outline="#5865F2",
        width=max(2, size // 24),
    )
    bars = [
        (0.28, 0.34, 0.68, "#A5B4FC"),
        (0.50, 0.22, 0.76, "#5865F2"),
        (0.72, 0.38, 0.64, "#34D399"),
    ]
    bw = max(3, int(size * 0.11))
    for cx_r, y0_r, y1_r, color in bars:
        cx = int(size * cx_r)
        y0 = int(size * y0_r)
        y1 = int(size * y1_r)
        draw.rounded_rectangle([cx - bw // 2, y0, cx + bw // 2, y1], radius=bw // 2, fill=color)
    return img


class Card(tk.Frame):

    def __init__(
        self,
        parent: tk.Misc,
        title: str = "",
        subtitle: str = "",
        bg: str = T.BG_CARD,
        pad: int = 16,
        **kwargs,
    ):
        super().__init__(
            parent,
            bg=bg,
            highlightbackground=T.BORDER,
            highlightcolor=T.BORDER,
            highlightthickness=1,
            bd=0,
            **kwargs,
        )
        self._card_bg = bg
        self.body = tk.Frame(self, bg=bg)
        self.body.pack(fill="both", expand=True, padx=pad, pady=pad)

        if title:
            hdr = tk.Frame(self.body, bg=bg)
            hdr.pack(fill="x", pady=(0, 10))
            self.header_frame = hdr
            tk.Label(
                hdr,
                text=title,
                bg=bg,
                fg=T.TEXT_PRIMARY,
                font=T.font(11, "bold"),
                anchor="w",
            ).pack(side="left")
            if subtitle:
                tk.Label(
                    self.body,
                    text=subtitle,
                    bg=bg,
                    fg=T.TEXT_MUTED,
                    font=T.font(9),
                    anchor="w",
                    justify="left",
                ).pack(fill="x", pady=(0, 10))
        else:
            self.header_frame = None


class StatusPill(tk.Frame):

    TONES = {
        "emerald": (T.EMERALD_BG, T.EMERALD),
        "amber": (T.AMBER_BG, T.AMBER),
        "red": (T.RED_BG, T.RED),
        "accent": (T.ACCENT_BG, T.ACCENT_SOFT),
        "slate": (T.SLATE_PILL_BG, T.SLATE_PILL),
    }

    def __init__(self, parent: tk.Misc, text: str = "", tone: str = "slate", dot: bool = True):
        bg, fg = self.TONES.get(tone, self.TONES["slate"])
        super().__init__(parent, bg=bg, highlightthickness=1, highlightbackground=bg, bd=0)
        self._dot_enabled = dot
        self._dot = tk.Label(self, text="●", bg=bg, fg=fg, font=T.font(7))
        if dot:
            self._dot.pack(side="left", padx=(8, 4), pady=3)
        self._lbl = tk.Label(
            self,
            text=text,
            bg=bg,
            fg=fg,
            font=T.font(9, "bold"),
        )
        self._lbl.pack(side="left", padx=(0 if dot else 8, 9), pady=3)

    def set(self, text: str, tone: str = "slate") -> None:
        bg, fg = self.TONES.get(tone, self.TONES["slate"])
        self.configure(bg=bg, highlightbackground=bg)
        self._dot.configure(bg=bg, fg=fg)
        self._lbl.configure(text=text, bg=bg, fg=fg)


class ToggleSwitch(tk.Canvas):

    def __init__(
        self,
        parent: tk.Misc,
        value: bool = False,
        command: Optional[Callable[[bool], None]] = None,
        bg: str = T.BG_CARD,
        variable: Optional[tk.BooleanVar] = None,
    ):
        super().__init__(parent, width=42, height=22, bg=bg, highlightthickness=0, cursor="hand2")
        self._var = variable
        self._value = bool(variable.get()) if variable is not None else bool(value)
        self._command = command
        self._trace_id: Optional[str] = None
        if self._var is not None:
            self._trace_id = self._var.trace_add("write", self._on_var_write)
            self.bind("<Destroy>", self._on_destroy, add="+")
        self.bind("<Button-1>", self._toggle)
        self._draw()

    def _on_var_write(self, *_args) -> None:
        if self._var is None:
            return
        try:
            if not self.winfo_exists():
                return
            b = bool(self._var.get())
            if b != self._value:
                self._value = b
                self._draw()
        except Exception:
            pass

    def _on_destroy(self, _event=None) -> None:
        if self._var is not None and self._trace_id is not None:
            try:
                self._var.trace_remove("write", self._trace_id)
            except Exception:
                pass
            self._trace_id = None

    def _draw(self) -> None:
        self.delete("all")
        track = T.ACCENT if self._value else T.BORDER
        knob = T.TEXT_PRIMARY if self._value else T.TEXT_MUTED
        self.create_oval(1, 1, 21, 21, fill=track, outline=track)
        self.create_oval(21, 1, 41, 21, fill=track, outline=track)
        self.create_rectangle(11, 1, 31, 21, fill=track, outline=track)
        kx = 23 if self._value else 4
        self.create_oval(kx, 4, kx + 14, 18, fill=knob, outline=knob)

    def _toggle(self, _event=None) -> None:
        self._value = not self._value
        if self._var is not None:
            self._var.set(self._value)
        self._draw()
        if self._command:
            try:
                self._command(self._value)
            except TypeError:
                self._command()  # type: ignore[call-arg]

    def get(self) -> bool:
        if self._var is not None:
            return bool(self._var.get())
        return self._value

    def set(self, value: bool) -> None:
        b = bool(value)
        if self._var is not None:
            self._var.set(b)
        if b != self._value:
            self._value = b
            self._draw()


class FlatButton(tk.Label):

    STYLES = {
        "primary": (T.ACCENT, T.ACCENT_HOVER, T.TEXT_PRIMARY, T.ACCENT),
        "secondary": (T.BG_CARD_ALT, T.BG_HOVER, T.TEXT_PRIMARY, T.BORDER),
        "danger": (T.RED_BG, "#3F1C21", T.RED, "#4C1D24"),
        "ghost": (T.BG_CARD, T.BG_CARD_ALT, T.TEXT_SECONDARY, T.BG_CARD),
    }

    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        command: Optional[Callable[[], None]] = None,
        variant: str = "secondary",
        padx: int = 12,
        pady: int = 6,
        font_size: int = 9,
        bold: bool = False,
        **kwargs,
    ):
        bg, hover, fg, border = self.STYLES.get(variant, self.STYLES["secondary"])
        self._bg = bg
        self._hover = hover
        self._fg = fg
        self._command = command
        super().__init__(
            parent,
            text=text,
            bg=bg,
            fg=fg,
            font=T.font(font_size, "bold" if bold else "normal"),
            padx=padx,
            pady=pady,
            cursor="hand2",
            highlightthickness=1,
            highlightbackground=border,
            **kwargs,
        )
        self.bind("<Enter>", lambda _e: self.configure(bg=self._hover))
        self.bind("<Leave>", lambda _e: self.configure(bg=self._bg))
        self.bind("<Button-1>", self._on_click)

    def _on_click(self, _event=None) -> None:
        if self._command:
            self._command()


class SidebarButton(tk.Frame):

    def __init__(self, parent: tk.Misc, icon: str, text: str, command: Callable[[], None]):
        super().__init__(parent, bg=T.BG_SIDEBAR, cursor="hand2")
        self._command = command
        self._active = False

        self._bar = tk.Frame(self, bg=T.BG_SIDEBAR, width=3)
        self._bar.pack(side="left", fill="y", pady=4)

        self._inner = tk.Frame(self, bg=T.BG_SIDEBAR)
        self._inner.pack(side="left", fill="both", expand=True, padx=(8, 10), pady=2)

        self._icon = tk.Label(self._inner, text=icon, bg=T.BG_SIDEBAR, fg=T.TEXT_MUTED, font=T.font(11), width=2)
        self._icon.pack(side="left", pady=7)

        self._lbl = tk.Label(self._inner, text=text, bg=T.BG_SIDEBAR, fg=T.TEXT_SECONDARY, font=T.font(10), anchor="w")
        self._lbl.pack(side="left", fill="x", expand=True, padx=(6, 0), pady=7)

        for w in (self, self._bar, self._inner, self._icon, self._lbl):
            w.bind("<Button-1>", lambda _e: self._command())
            w.bind("<Enter>", self._on_enter)
            w.bind("<Leave>", self._on_leave)

    def _apply_colors(self, bg: str, bar: str, fg: str, ic: str) -> None:
        self.configure(bg=bg)
        self._bar.configure(bg=bar)
        self._inner.configure(bg=bg)
        self._icon.configure(bg=bg, fg=ic)
        self._lbl.configure(bg=bg, fg=fg, font=T.font(10, "bold" if self._active else "normal"))

    def set_active(self, active: bool) -> None:
        self._active = active
        if active:
            self._apply_colors(T.BG_CARD_ALT, T.ACCENT, T.TEXT_PRIMARY, T.ACCENT_SOFT)
        else:
            self._apply_colors(T.BG_SIDEBAR, T.BG_SIDEBAR, T.TEXT_SECONDARY, T.TEXT_MUTED)

    def _on_enter(self, _e=None) -> None:
        if not self._active:
            self._apply_colors(T.BG_CARD, T.BG_CARD, T.TEXT_PRIMARY, T.TEXT_SECONDARY)

    def _on_leave(self, _e=None) -> None:
        if not self._active:
            self._apply_colors(T.BG_SIDEBAR, T.BG_SIDEBAR, T.TEXT_SECONDARY, T.TEXT_MUTED)


class DarkEntry(tk.Frame):

    def __init__(
        self,
        parent: tk.Misc,
        placeholder: str = "",
        width: int = 28,
        show: str = "",
        on_submit: Optional[Callable[[str], None]] = None,
    ):
        super().__init__(
            parent,
            bg=T.BG_INPUT,
            highlightthickness=1,
            highlightbackground=T.BORDER,
            highlightcolor=T.ACCENT,
        )
        self.var = tk.StringVar()
        self._placeholder = placeholder
        self._showing_ph = False
        self._show = show
        self.entry = tk.Entry(
            self,
            textvariable=self.var,
            bg=T.BG_INPUT,
            fg=T.TEXT_PRIMARY,
            insertbackground=T.TEXT_PRIMARY,
            selectbackground=T.ACCENT,
            selectforeground=T.TEXT_PRIMARY,
            relief="flat",
            bd=0,
            font=T.font(10),
            width=width,
            show=show,
        )
        self.entry.pack(fill="x", expand=True, padx=10, pady=7)
        self.entry.bind("<FocusIn>", self._focus_in)
        self.entry.bind("<FocusOut>", self._focus_out)
        if on_submit:
            self.entry.bind("<Return>", lambda _e: on_submit(self.get()))
        if placeholder:
            self._set_placeholder()

    def _set_placeholder(self) -> None:
        if not self.var.get():
            self._showing_ph = True
            self.entry.configure(fg=T.TEXT_DIM, show="")
            self.var.set(self._placeholder)

    def _focus_in(self, _e=None) -> None:
        self.configure(highlightbackground=T.ACCENT)
        if self._showing_ph:
            self._showing_ph = False
            self.var.set("")
            self.entry.configure(fg=T.TEXT_PRIMARY, show=self._show)

    def _focus_out(self, _e=None) -> None:
        self.configure(highlightbackground=T.BORDER)
        if self._placeholder and not self.var.get():
            self._set_placeholder()

    def get(self) -> str:
        return "" if self._showing_ph else self.var.get()

    def set(self, value: str) -> None:
        self._showing_ph = False
        self.entry.configure(fg=T.TEXT_PRIMARY, show=self._show)
        self.var.set(value)
        if not value and self._placeholder:
            self._set_placeholder()


class SeekBar(tk.Canvas):

    def __init__(
        self,
        parent: tk.Misc,
        on_seek: Callable[[float], None],
        bg: str = T.BG_CARD,
        height: int = 16,
    ):
        super().__init__(parent, height=height, bg=bg, highlightthickness=0, cursor="hand2")
        self._on_seek = on_seek
        self._ratio = 0.0
        self._dragging = False
        self._hover = False
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)

    def set_ratio(self, ratio: float) -> None:
        if self._dragging:
            return
        clamped = max(0.0, min(1.0, float(ratio)))
        if abs(clamped - self._ratio) > 0.0008:
            self._ratio = clamped
            self._draw()

    def _ratio_from_x(self, x: int) -> float:
        w = max(1, self.winfo_width() - 12)
        return max(0.0, min(1.0, (x - 6) / float(w)))

    def _on_enter(self, _e) -> None:
        self._hover = True
        self._draw()

    def _on_leave(self, _e) -> None:
        self._hover = False
        self._draw()

    def _on_press(self, e) -> None:
        self._dragging = True
        self._ratio = self._ratio_from_x(e.x)
        self._draw()

    def _on_drag(self, e) -> None:
        if self._dragging:
            self._ratio = self._ratio_from_x(e.x)
            self._draw()

    def _on_release(self, e) -> None:
        if self._dragging:
            self._dragging = False
            self._ratio = self._ratio_from_x(e.x)
            self._draw()
            self._on_seek(self._ratio)

    def _draw(self) -> None:
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 20:
            return
        cy = h // 2
        x0, x1 = 6, w - 6
        fill_x = x0 + int((x1 - x0) * self._ratio)
        self.create_line(x0, cy, x1, cy, fill=T.BORDER, width=4, capstyle="round")
        if fill_x > x0:
            self.create_line(x0, cy, fill_x, cy, fill=T.ACCENT, width=4, capstyle="round")
        if self._hover or self._dragging:
            r = 5
            self.create_oval(fill_x - r, cy - r, fill_x + r, cy + r, fill=T.TEXT_PRIMARY, outline=T.ACCENT, width=2)


class ScrollableFrame(tk.Frame):

    def __init__(self, parent: tk.Misc, bg: str = T.BG_APP):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview, style="Dark.Vertical.TScrollbar")
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        self.inner.bind("<Configure>", self._on_inner_config)
        self.canvas.bind("<Configure>", self._on_canvas_config)

    def _on_inner_config(self, _e=None) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_config(self, e) -> None:
        self.canvas.itemconfigure(self._win_id, width=e.width)

    def scroll_wheel(self, delta: int) -> None:
        try:
            self.canvas.yview_scroll(int(-1 * (delta / 120)), "units")
        except Exception:
            pass


class SectionHeader(tk.Frame):

    def __init__(self, parent: tk.Misc, title: str, subtitle: str = ""):
        super().__init__(parent, bg=T.BG_APP)
        left = tk.Frame(self, bg=T.BG_APP)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text=title, bg=T.BG_APP, fg=T.TEXT_PRIMARY, font=T.font(16, "bold"), anchor="w").pack(fill="x")
        if subtitle:
            tk.Label(left, text=subtitle, bg=T.BG_APP, fg=T.TEXT_MUTED, font=T.font(9), anchor="w").pack(fill="x", pady=(2, 0))
        self.right = tk.Frame(self, bg=T.BG_APP)
        self.right.pack(side="right")


class StatTile(Card):

    def __init__(self, parent: tk.Misc, label: str, value: str = "0", sub: str = ""):
        super().__init__(parent, bg=T.BG_CARD, pad=14)
        tk.Label(self.body, text=label, bg=T.BG_CARD, fg=T.TEXT_MUTED, font=T.font(9), anchor="w").pack(fill="x")
        self.val_lbl = tk.Label(self.body, text=value, bg=T.BG_CARD, fg=T.TEXT_PRIMARY, font=T.font(18, "bold"), anchor="w")
        self.val_lbl.pack(fill="x", pady=(4, 2))
        self.sub_lbl = tk.Label(self.body, text=sub, bg=T.BG_CARD, fg=T.ACCENT_SOFT, font=T.font(8), anchor="w")
        self.sub_lbl.pack(fill="x")

    def set(self, value: str, sub: str = "") -> None:
        self.val_lbl.configure(text=value)
        self.sub_lbl.configure(text=sub)


class HeatmapCanvas(tk.Canvas):

    LEVELS = ["#1C2230", "#2A315A", "#3D478E", "#5865F2", "#818CF8"]

    def __init__(self, parent: tk.Misc, weeks: int = 26, bg: str = T.BG_CARD):
        cell = 13
        gap = 3
        width = weeks * (cell + gap) + 34
        height = 7 * (cell + gap) + 22
        super().__init__(parent, width=width, height=height, bg=bg, highlightthickness=0)
        self._weeks = weeks
        self._cell = cell
        self._gap = gap
        self._counts: dict[str, int] = {}

    def set_data(self, counts: dict[str, int]) -> None:
        self._counts = counts
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        today = date.today()
        days_since_sun = (today.weekday() + 1) % 7
        end_sun = today - timedelta(days=days_since_sun)
        start_day = end_sun - timedelta(days=(self._weeks - 1) * 7)
        max_c = max(self._counts.values()) if self._counts else 1

        day_labels = {1: "Mon", 3: "Wed", 5: "Fri"}
        for r, txt in day_labels.items():
            y = 18 + r * (self._cell + self._gap) + self._cell // 2
            self.create_text(14, y, text=txt, fill=T.TEXT_DIM, font=T.font(7))

        last_month = -1
        for w in range(self._weeks):
            x = 32 + w * (self._cell + self._gap)
            col_date = start_day + timedelta(days=w * 7)
            if col_date.month != last_month:
                last_month = col_date.month
                self.create_text(x + 6, 8, text=col_date.strftime("%b"), fill=T.TEXT_MUTED, font=T.font(7), anchor="w")
            for r in range(7):
                d = start_day + timedelta(days=w * 7 + r)
                if d > today:
                    continue
                c = self._counts.get(d.isoformat(), 0)
                if c <= 0:
                    lvl = 0
                else:
                    ratio = c / max(1, max_c)
                    lvl = 1 if ratio < 0.25 else (2 if ratio < 0.5 else (3 if ratio < 0.8 else 4))
                y = 18 + r * (self._cell + self._gap)
                self.create_rectangle(
                    x, y, x + self._cell, y + self._cell,
                    fill=self.LEVELS[lvl],
                    outline=T.BG_CARD,
                    width=1,
                )


def format_ms(ms: int) -> str:
    sec = max(0, int(ms) // 1000)
    m, s = divmod(sec, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def format_duration_human(ms: int) -> str:
    mins = max(0, int(ms) // 60_000)
    if mins < 60:
        return f"{mins}m"
    hours, rem = divmod(mins, 60)
    return f"{hours}h {rem}m"


def make_placeholder_art(size: int = 84) -> ImageTk.PhotoImage:
    img = Image.new("RGBA", (size, size), T.BG_CARD_ALT)
    if find_soryu_icon() is not None:
        inner = max(8, size - 6)
        tile = generate_app_icon(inner)
        offset = (size - inner) // 2
        img.paste(tile, (offset, offset), tile)
        draw = ImageDraw.Draw(img)
        draw.rectangle([0, 0, size - 1, size - 1], outline=T.BORDER, width=1)
        return ImageTk.PhotoImage(img)
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, size - 1, size - 1], outline=T.BORDER, width=1)
    cx, cy = size // 2, size // 2
    r = max(5, size // 9)
    draw.ellipse([cx - r - 6, cy + 4, cx + r - 6, cy + 4 + r * 2], fill=T.TEXT_DIM)
    draw.rectangle([cx + r - 9, cy - 16, cx + r - 5, cy + 12], fill=T.TEXT_DIM)
    draw.rectangle([cx + r - 9, cy - 16, cx + r + 8, cy - 11], fill=T.ACCENT_SOFT)
    return ImageTk.PhotoImage(img)

