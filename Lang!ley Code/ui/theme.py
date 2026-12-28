import ctypes
from PIL import Image, ImageDraw
from core.config_manager import WEB_URL, LANGLEY_URL

DOCS_URL = LANGLEY_URL
SUPPORT_URL = "https://asukaa.de/langley/Help/SUPPORT"
DISCORD_URL = "https://discord.com/invite/np4jxeugKM"

THEME = {
    "bg_app": "#0E1117",
    "bg_sidebar": "#131720",
    "bg_surface": "#161B26",
    "bg_surface_alt": "#1C2230",
    "bg_surface_hover": "#232B3B",
    "bg_input": "#11151E",
    "bg_discord": "#111214",
    "bg_discord_btn": "#2B2D31",
    "bg_discord_btn_hover": "#383A40",
    "border": "#252D3D",
    "border_strong": "#364259",
    "border_discord": "#2B2D31",
    "accent": "#5865F2",
    "accent_hover": "#4752C4",
    "accent_soft": "#1D2342",
    "accent_text": "#A5B4FC",
    "text_primary": "#F1F5F9",
    "text_secondary": "#CBD5E1",
    "text_muted": "#8B95A8",
    "status_ok": "#34D399",
    "status_ok_bg": "#122B27",
    "status_warn": "#FBBF24",
    "status_warn_bg": "#2C2414",
    "status_err": "#F87171",
    "status_err_bg": "#2E1A1F",
    "outer_bg": "#0E1117",
    "panel_bg": "#131720",
    "card_bg": "#161B26",
    "card_alt": "#1C2230",
    "border_dark": "#252D3D",
    "border_light": "#364259",
}

FONTS = {
    "heading": ("Segoe UI", 16, "bold"),
    "subheading": ("Segoe UI", 12, "bold"),
    "card_title": ("Segoe UI", 10, "bold"),
    "body": ("Segoe UI", 9),
    "body_bold": ("Segoe UI", 9, "bold"),
    "small": ("Segoe UI", 8),
    "small_bold": ("Segoe UI", 8, "bold"),
    "micro": ("Segoe UI", 7, "bold"),
    "mono": ("Consolas", 8),
}


def apply_dark_titlebar(window):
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
    except Exception:
        pass


def make_rounded_thumb(pil_img, size=80, radius=14, border_col="#2B2D31"):
    im = pil_img.convert("RGBA")
    w, h = im.size
    if w != h:
        side = min(w, h)
        im = im.crop(((w - side) // 2, (h - side) // 2, (w - side) // 2 + side, (h - side) // 2 + side))
    im = im.resize((size, size), Image.LANCZOS)

    scale = 2
    hi = size * scale
    mask = Image.new("L", (hi, hi), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle([0, 0, hi - 1, hi - 1], radius=radius * scale, fill=255)
    mask = mask.resize((size, size), Image.LANCZOS)

    out_size = size + 4
    canvas = Image.new("RGBA", (out_size, out_size), (0, 0, 0, 0))
    cd = ImageDraw.Draw(canvas)
    cd.rounded_rectangle(
        [0, 0, out_size - 1, out_size - 1],
        radius=radius + 2,
        fill=border_col,
    )
    canvas.paste(im, (2, 2), mask)
    return canvas

