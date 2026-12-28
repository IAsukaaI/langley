import tkinter as tk
from tkinter import ttk
from ui.theme import THEME, FONTS


_SCROLLBAR_STYLE_READY = False


def ensure_ttk_styles(root=None):
    global _SCROLLBAR_STYLE_READY
    if _SCROLLBAR_STYLE_READY:
        return
    try:
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(
            "Langley.Vertical.TScrollbar",
            gripcount=0,
            background=THEME["border_strong"],
            darkcolor=THEME["border_strong"],
            lightcolor=THEME["border_strong"],
            troughcolor=THEME["bg_app"],
            bordercolor=THEME["bg_app"],
            arrowcolor=THEME["text_muted"],
            relief="flat",
            width=8,
        )
        style.map(
            "Langley.Vertical.TScrollbar",
            background=[("active", THEME["text_muted"]), ("pressed", THEME["accent"])],
        )
        _SCROLLBAR_STYLE_READY = True
    except Exception:
        pass


class SectionHeader(tk.Frame):
    def __init__(self, parent, title, subtitle="", bg=None):
        bg_col = bg or THEME["bg_app"]
        super().__init__(parent, bg=bg_col)
        left = tk.Frame(self, bg=bg_col)
        left.pack(side="left", fill="x", expand=True)
        self.lbl_title = tk.Label(
            left,
            text=title,
            font=FONTS["subheading"],
            fg=THEME["text_primary"],
            bg=bg_col,
            anchor="w",
        )
        self.lbl_title.pack(fill="x")
        if subtitle:
            self.lbl_sub = tk.Label(
                left,
                text=subtitle,
                font=FONTS["small"],
                fg=THEME["text_muted"],
                bg=bg_col,
                anchor="w",
            )
            self.lbl_sub.pack(fill="x", pady=(1, 0))
        else:
            self.lbl_sub = None
        self.right = tk.Frame(self, bg=bg_col)
        self.right.pack(side="right", anchor="center")


class Card(tk.Frame):
    def __init__(self, parent, bg=None, border=None, padx=16, pady=14, **kwargs):
        self.bg_col = bg or THEME["bg_surface"]
        self.border_col = border or THEME["border"]
        super().__init__(
            parent,
            bg=self.bg_col,
            highlightbackground=self.border_col,
            highlightthickness=1,
            padx=padx,
            pady=pady,
            **kwargs,
        )

    def header(self, title, subtitle="", badge=None):
        hdr = tk.Frame(self, bg=self.bg_col)
        hdr.pack(fill="x", pady=(0, 10))
        left = tk.Frame(hdr, bg=self.bg_col)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(
            left,
            text=title,
            font=FONTS["card_title"],
            fg=THEME["text_primary"],
            bg=self.bg_col,
            anchor="w",
        ).pack(fill="x")
        if subtitle:
            tk.Label(
                left,
                text=subtitle,
                font=FONTS["small"],
                fg=THEME["text_muted"],
                bg=self.bg_col,
                anchor="w",
            ).pack(fill="x", pady=(1, 0))
        right = tk.Frame(hdr, bg=self.bg_col)
        right.pack(side="right", anchor="center")
        if badge is not None:
            b = StatusBadge(right, badge[0], badge[1])
            b.pack(side="right")
            return hdr, right, b
        return hdr, right


_BADGE_COLORS = {
    "ok": (THEME["status_ok"], THEME["status_ok_bg"]),
    "warn": (THEME["status_warn"], THEME["status_warn_bg"]),
    "err": (THEME["status_err"], THEME["status_err_bg"]),
    "accent": (THEME["accent_text"], THEME["accent_soft"]),
    "muted": (THEME["text_muted"], THEME["bg_surface_alt"]),
}


class StatusBadge(tk.Frame):
    def __init__(self, parent, text="", variant="muted", font=None):
        fg, bg = _BADGE_COLORS.get(variant, _BADGE_COLORS["muted"])
        super().__init__(parent, bg=bg, padx=8, pady=2)
        self.lbl = tk.Label(
            self,
            text=text,
            font=font or FONTS["micro"],
            fg=fg,
            bg=bg,
        )
        self.lbl.pack()

    def set(self, text, variant="muted"):
        fg, bg = _BADGE_COLORS.get(variant, _BADGE_COLORS["muted"])
        self.configure(bg=bg)
        self.lbl.configure(text=text, fg=fg, bg=bg)


_BTN_VARIANTS = {
    "primary": (THEME["accent"], THEME["accent_hover"], "#FFFFFF"),
    "secondary": (THEME["bg_surface_alt"], THEME["bg_surface_hover"], THEME["text_primary"]),
    "success": (THEME["status_ok_bg"], "#183B35", THEME["status_ok"]),
    "warning": (THEME["status_warn_bg"], "#3B301B", THEME["status_warn"]),
    "danger": (THEME["status_err_bg"], "#402229", THEME["status_err"]),
    "ghost": (THEME["bg_surface"], THEME["bg_surface_hover"], THEME["text_secondary"]),
}


class ActionButton(tk.Button):
    def __init__(
        self,
        parent,
        text,
        command=None,
        variant="secondary",
        font=None,
        padx=12,
        pady=5,
        bg_override=None,
        **kwargs,
    ):
        self._variant = variant
        self._bg_override = bg_override
        bg, hover, fg = _BTN_VARIANTS.get(variant, _BTN_VARIANTS["secondary"])
        if bg_override:
            bg = bg_override
        self._base_bg = bg
        self._hover_bg = hover
        super().__init__(
            parent,
            text=text,
            command=command,
            font=font or FONTS["small_bold"],
            bg=bg,
            fg=fg,
            activebackground=hover,
            activeforeground=fg,
            disabledforeground=THEME["text_muted"],
            relief="flat",
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            padx=padx,
            pady=pady,
            **kwargs,
        )
        self.bind("<Enter>", self._on_enter, add="+")
        self.bind("<Leave>", self._on_leave, add="+")

    def _on_enter(self, _=None):
        if str(self.cget("state")) != "disabled":
            self.configure(bg=self._hover_bg)

    def _on_leave(self, _=None):
        self.configure(bg=self._base_bg)

    def set_variant(self, variant):
        self._variant = variant
        bg, hover, fg = _BTN_VARIANTS.get(variant, _BTN_VARIANTS["secondary"])
        if self._bg_override and variant == "ghost":
            bg = self._bg_override
        self._base_bg = bg
        self._hover_bg = hover
        self.configure(bg=bg, fg=fg, activebackground=hover, activeforeground=fg)


class ToggleSwitch(tk.Canvas):
    def __init__(self, parent, variable, command=None, bg=None, width=38, height=20):
        self._var = variable
        self._command = command
        self._sw_w = width
        self._sw_h = height
        self._bg = bg or THEME["bg_surface"]
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=self._bg,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.bind("<Button-1>", self._toggle)
        self._trace_id = self._var.trace_add("write", lambda *_: self._draw())
        self.bind("<Destroy>", self._cleanup, add="+")
        self._draw()

    def _cleanup(self, _=None):
        try:
            self._var.trace_remove("write", self._trace_id)
        except Exception:
            pass

    def _toggle(self, _=None):
        self._var.set(not bool(self._var.get()))
        self._draw()
        if callable(self._command):
            self._command()

    def _draw(self):
        if not self.winfo_exists():
            return
        self.delete("all")
        on = bool(self._var.get())
        track = THEME["accent"] if on else THEME["border_strong"]
        w, h = self._sw_w, self._sw_h
        r = h // 2
        self.create_oval(1, 1, h - 1, h - 1, fill=track, outline=track)
        self.create_oval(w - h + 1, 1, w - 1, h - 1, fill=track, outline=track)
        self.create_rectangle(r, 1, w - r, h - 1, fill=track, outline=track)

        pad = 3
        d = h - pad * 2
        kx = w - d - pad if on else pad
        self.create_oval(kx, pad, kx + d, pad + d, fill="#FFFFFF", outline="#FFFFFF")


class TextInput(tk.Frame):
    def __init__(self, parent, font=None, width=None, show="", **kwargs):
        super().__init__(
            parent,
            bg=THEME["bg_input"],
            highlightbackground=THEME["border"],
            highlightthickness=1,
            padx=8,
            pady=4,
        )
        entry_kw = dict(
            font=font or FONTS["body"],
            bg=THEME["bg_input"],
            fg=THEME["text_primary"],
            insertbackground=THEME["text_primary"],
            relief="flat",
            bd=0,
            highlightthickness=0,
            show=show,
        )
        if width is not None:
            entry_kw["width"] = width
        entry_kw.update(kwargs)
        self.entry = tk.Entry(self, **entry_kw)
        self.entry.pack(fill="x", expand=True)
        self.entry.bind("<FocusIn>", lambda _: self.configure(highlightbackground=THEME["accent"]), add="+")
        self.entry.bind("<FocusOut>", lambda _: self.configure(highlightbackground=THEME["border"]), add="+")

    def get(self):
        return self.entry.get()

    def delete(self, start, end=None):
        return self.entry.delete(start, end)

    def insert(self, index, text):
        return self.entry.insert(index, text)


class ToggleRow(tk.Frame):
    def __init__(
        self,
        parent,
        title,
        description,
        variable,
        command=None,
        badge=None,
        bg=None,
        divider=True,
        wraplength=540,
    ):
        bg_col = bg or THEME["bg_surface"]
        super().__init__(parent, bg=bg_col)
        inner = tk.Frame(self, bg=bg_col, pady=8)
        inner.pack(fill="x")

        left = tk.Frame(inner, bg=bg_col)
        left.pack(side="left", fill="x", expand=True, padx=(0, 14))

        title_line = tk.Frame(left, bg=bg_col)
        title_line.pack(fill="x")
        self.lbl_title = tk.Label(
            title_line,
            text=title,
            font=FONTS["body_bold"],
            fg=THEME["text_primary"],
            bg=bg_col,
            anchor="w",
        )
        self.lbl_title.pack(side="left")

        if badge is not None:
            self.badge = StatusBadge(title_line, badge[0], badge[1])
            self.badge.pack(side="left", padx=(8, 0))
        else:
            self.badge = None

        self.lbl_desc = tk.Label(
            left,
            text=description,
            font=FONTS["small"],
            fg=THEME["text_muted"],
            bg=bg_col,
            anchor="w",
            justify="left",
            wraplength=wraplength,
        )
        self.lbl_desc.pack(fill="x", pady=(2, 0))
        left.bind(
            "<Configure>",
            lambda e: self.lbl_desc.configure(wraplength=max(160, e.width - 6)),
            add="+",
        )

        self.switch = ToggleSwitch(inner, variable=variable, command=command, bg=bg_col)
        self.switch.pack(side="right", anchor="center")

        if divider:
            tk.Frame(self, bg=THEME["border"], height=1).pack(fill="x")


class ScrollableView(tk.Frame):
    def __init__(self, parent, bg=None, padx=22, pady=18):
        ensure_ttk_styles(parent.winfo_toplevel())
        bg_col = bg or THEME["bg_app"]
        super().__init__(parent, bg=bg_col)
        self._bg = bg_col

        self.canvas = tk.Canvas(self, bg=bg_col, highlightthickness=0, bd=0)
        self.scrollbar = ttk.Scrollbar(
            self,
            orient="vertical",
            command=self.canvas.yview,
            style="Langley.Vertical.TScrollbar",
        )
        self.body = tk.Frame(self.canvas, bg=bg_col, padx=padx, pady=pady)
        self._win_id = self.canvas.create_window((0, 0), window=self.body, anchor="nw")

        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        self.body.bind("<Configure>", self._on_body_configure, add="+")
        self.canvas.bind("<Configure>", self._on_canvas_configure, add="+")

    def _on_body_configure(self, _=None):
        try:
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        except Exception:
            pass

    def _on_canvas_configure(self, event):
        try:
            self.canvas.itemconfigure(self._win_id, width=event.width)
        except Exception:
            pass

    def update_scroll(self):
        try:
            self.body.update_idletasks()
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        except Exception:
            pass

    def scroll_wheel(self, delta):
        try:
            if not self.canvas.winfo_exists():
                return
            bbox = self.canvas.bbox("all")
            if not bbox:
                return
            content_h = bbox[3] - bbox[1]
            view_h = self.canvas.winfo_height()
            if content_h <= view_h + 2:
                return
            step = -1 if delta > 0 else 1
            if abs(delta) >= 120:
                step = int(-1 * (delta / 120))
            self.canvas.yview_scroll(step, "units")
        except Exception:
            pass

