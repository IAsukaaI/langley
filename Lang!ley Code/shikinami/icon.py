from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw


def find_shikinami_icon() -> Optional[Path]:
    names = ("Shiki!namiIcon.png", "shiki!namiicon.png")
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


def load_shikinami_icon(size: int = 64) -> Image.Image:
    icon_path = find_shikinami_icon()
    if icon_path is not None:
        try:
            im = Image.open(icon_path).convert("RGBA")
            w, h = im.size
            if w != h:
                side = min(w, h)
                im = im.crop(
                    ((w - side) // 2, (h - side) // 2, (w - side) // 2 + side, (h - side) // 2 + side)
                )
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
        outline="#E11D48",
        width=max(2, size // 24),
    )
    tri = [
        (int(size * 0.40), int(size * 0.28)),
        (int(size * 0.40), int(size * 0.72)),
        (int(size * 0.74), int(size * 0.50)),
    ]
    draw.polygon(tri, fill="#FB7185")
    return img

