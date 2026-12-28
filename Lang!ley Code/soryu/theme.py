from __future__ import annotations

import ctypes
import os
import tkinter as tk
from tkinter import ttk

BG_APP = "#0E1117"
BG_SIDEBAR = "#131720"
BG_CARD = "#161B26"
BG_CARD_ALT = "#1C2230"
BG_HOVER = "#212838"
BG_INPUT = "#0E1117"
BORDER = "#252D3D"
BORDER_LIGHT = "#334155"

FONT_FAMILY = "Segoe UI"
TEXT_PRIMARY = "#F1F5F9"
TEXT_SECONDARY = "#CBD5E1"
TEXT_MUTED = "#8B95A8"
TEXT_DIM = "#5E687D"

ACCENT = "#5865F2"
ACCENT_HOVER = "#4752C4"
ACCENT_SOFT = "#A5B4FC"
ACCENT_BG = "#1D2240"

EMERALD = "#34D399"
EMERALD_BG = "#112822"
AMBER = "#FBBF24"
AMBER_BG = "#2B2211"
RED = "#F87171"
RED_BG = "#2D161A"
SLATE_PILL = "#94A3B8"
SLATE_PILL_BG = "#1E2534"


def font(size: int = 10, weight: str = "normal") -> tuple[str, int, str]:
    return (FONT_FAMILY, size, weight)


def apply_dark_titlebar(window: tk.Misc) -> None:
    if os.name != "nt":
        return
    try:
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        if not hwnd:
            hwnd = window.winfo_id()
        value = ctypes.c_int(1)
        for attr in (20, 19):
            res = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(value), ctypes.sizeof(value)
            )
            if res == 0:
                break
        caption_bgr = ctypes.c_int(0x00201713)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd, 35, ctypes.byref(caption_bgr), ctypes.sizeof(caption_bgr)
        )
    except Exception:
        pass


def configure_ttk_styles(root: tk.Misc) -> None:
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        pass

    style.configure(
        "Dark.Vertical.TScrollbar",
        troughcolor=BG_APP,
        background=BORDER,
        darkcolor=BORDER,
        lightcolor=BORDER,
        bordercolor=BG_APP,
        arrowcolor=TEXT_MUTED,
        relief="flat",
        width=10,
    )
    style.map(
        "Dark.Vertical.TScrollbar",
        background=[("active", BORDER_LIGHT), ("pressed", ACCENT)],
    )

    style.configure(
        "Dark.TCombobox",
        fieldbackground=BG_INPUT,
        background=BG_CARD_ALT,
        foreground=TEXT_PRIMARY,
        arrowcolor=TEXT_SECONDARY,
        bordercolor=BORDER,
        lightcolor=BORDER,
        darkcolor=BORDER,
        padding=6,
    )
    style.map(
        "Dark.TCombobox",
        fieldbackground=[("readonly", BG_INPUT)],
        foreground=[("readonly", TEXT_PRIMARY)],
    )

