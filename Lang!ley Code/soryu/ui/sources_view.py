from __future__ import annotations

import os
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from typing import Callable

from soryu import theme as T
from soryu.engine import SoryuEngine
from soryu.models import PlaybackSnapshot
from soryu.widgets import Card, FlatButton, ScrollableFrame, SectionHeader, StatusPill, ToggleSwitch


class SourcesView(tk.Frame):
    def __init__(self, parent: tk.Misc, engine: SoryuEngine, on_toast: Callable[[str], None]):
        super().__init__(parent, bg=T.BG_APP)
        self.engine = engine
        self._toast = on_toast
        self._pills: dict[str, StatusPill] = {}
        self._details: dict[str, tk.Label] = {}
        self._code_lbl: tk.Label | None = None
        self._smtc_apps_lbl: tk.Label | None = None
        self._build()

    def _build(self) -> None:
        hdr = SectionHeader(
            self,
            "Music Sources",
            "Connect Spotify, YouTube Music, or any Browser player (Chrome, Edge, Firefox, Brave). Sor!yu automatically follows whichever started playing last.",
        )
        hdr.pack(fill="x", padx=20, pady=(18, 12))

        self._scroll = ScrollableFrame(self, bg=T.BG_APP)
        self._scroll.pack(fill="both", expand=True, padx=20, pady=(0, 18))
        scroll = self._scroll

        smtc_card = Card(
            scroll.inner,
            title="Browser & Windows Media (Zero Setup)",
            subtitle="Reads media directly from Windows SMTC — works out of the box for Spotify in Browser, YouTube Music in Browser, SoundCloud, Apple Music, and Spotify Desktop.",
        )
        smtc_card.pack(fill="x", pady=(0, 12))
        self._add_source_controls(
            smtc_card,
            key="smtc",
            cfg_key="source_smtc_enabled",
        )
        allow_row = tk.Frame(smtc_card.body, bg=T.BG_CARD)
        allow_row.pack(fill="x", pady=(8, 0))
        tk.Label(
            allow_row,
            text="Allow all browser sites & Windows media apps (including non-music video players)",
            bg=T.BG_CARD,
            fg=T.TEXT_SECONDARY,
            font=T.font(9),
        ).pack(side="left")
        ToggleSwitch(
            allow_row,
            value=bool(self.engine.config.get("smtc_allow_all_media", False)),
            command=lambda v: self.engine.config.set("smtc_allow_all_media", v),
            bg=T.BG_CARD,
        ).pack(side="right")

        self._smtc_apps_lbl = tk.Label(
            smtc_card.body,
            text="Detected sessions: none",
            bg=T.BG_CARD,
            fg=T.TEXT_MUTED,
            font=T.font(8),
            anchor="w",
        )
        self._smtc_apps_lbl.pack(fill="x", pady=(8, 0))

        ext_card = Card(
            scroll.inner,
            title="Sor!yu Browser Companion Extension (Enhanced Browser Sync)",
            subtitle="Optional Chrome / Edge / Brave extension for open.spotify.com, music.youtube.com, youtube.com, and soundcloud.com. Gives exact track URLs, cover art URLs, and sub-second timing.",
        )
        ext_card.pack(fill="x", pady=(0, 12))
        self._add_source_controls(
            ext_card,
            key="browser_ext",
            cfg_key="source_browser_ws_enabled",
        )
        ext_actions = tk.Frame(ext_card.body, bg=T.BG_CARD)
        ext_actions.pack(fill="x", pady=(10, 0))
        FlatButton(
            ext_actions,
            "Open Extension Folder",
            command=self._open_extension_folder,
            variant="primary",
            padx=12,
            pady=5,
        ).pack(side="left", padx=(0, 10))
        tk.Label(
            ext_actions,
            text="Chrome/Edge → Extensions → Developer Mode → Load Unpacked → select browser_extension/",
            bg=T.BG_CARD,
            fg=T.TEXT_MUTED,
            font=T.font(8),
        ).pack(side="left")

        pear_card = Card(
            scroll.inner,
            title="YouTube Music · Pear Desktop",
            subtitle="Connects to Pear Desktop's built-in API Server plugin on 127.0.0.1:26538. Enable Plugins → API Server in Pear Desktop and click Allow.",
        )
        pear_card.pack(fill="x", pady=(0, 12))
        self._add_source_controls(
            pear_card,
            key="ytmusic_pear",
            cfg_key="source_ytmusic_pear_enabled",
        )

        ytmd_card = Card(
            scroll.inner,
            title="YouTube Music · YouTube Music Desktop App (ytmdesktop)",
            subtitle="Connects to ytmdesktop's Companion Server on 127.0.0.1:9863. Turn on Settings → Integrations → Companion server + Enable companion authorization.",
        )
        ytmd_card.pack(fill="x", pady=(0, 12))
        self._add_source_controls(
            ytmd_card,
            key="ytmusic_ytmd",
            cfg_key="source_ytmusic_ytmd_enabled",
        )
        self._code_lbl = tk.Label(
            ytmd_card.body,
            text="",
            bg=T.BG_CARD,
            fg=T.AMBER,
            font=T.font(10, "bold"),
            anchor="w",
        )
        self._code_lbl.pack(fill="x", pady=(6, 0))

        sp_card = Card(
            scroll.inner,
            title="Spotify Desktop Bridge (Spicetify)",
            subtitle="Optional high-precision WebSocket bridge on ws://127.0.0.1:8765 for desktop Spotify + Spicetify (also works without Spicetify via Windows SMTC above).",
        )
        sp_card.pack(fill="x", pady=(0, 12))
        self._add_source_controls(
            sp_card,
            key="spotify_bridge",
            cfg_key="source_spotify_ws_enabled",
        )

    def _add_source_controls(self, card: Card, *, key: str, cfg_key: str) -> None:
        row = tk.Frame(card.body, bg=T.BG_CARD)
        row.pack(fill="x")

        pill = StatusPill(row, text="Idle", tone="slate")
        pill.pack(side="left")
        self._pills[key] = pill

        detail = tk.Label(row, text="", bg=T.BG_CARD, fg=T.TEXT_MUTED, font=T.font(9), anchor="w")
        detail.pack(side="left", fill="x", expand=True, padx=12)
        self._details[key] = detail

        ToggleSwitch(
            row,
            value=bool(self.engine.config.get(cfg_key, True)),
            command=lambda v, ck=cfg_key: self.engine.config.set(ck, v),
            bg=T.BG_CARD,
        ).pack(side="right")

    def scroll_wheel(self, delta: int) -> None:
        self._scroll.scroll_wheel(delta)

    def _open_extension_folder(self) -> None:
        candidates = [
            Path(__file__).resolve().parent.parent / "browser_extension",
        ]
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            candidates.append(Path(meipass) / "soryu" / "browser_extension")
        ext_dir = next((p for p in candidates if p.exists()), None)
        if ext_dir is None:
            self._toast("browser_extension folder not found")
            return
        if os.name == "nt":
            os.startfile(str(ext_dir))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", str(ext_dir)])

    def refresh(self, snap: PlaybackSnapshot) -> None:
        tone_map = {
            "connected": ("Connected", "emerald"),
            "waiting": ("Waiting for Allow", "amber"),
            "searching": ("Listening", "slate"),
            "locked": ("Locked / Port busy", "amber"),
            "denied": ("Denied", "red"),
            "off": ("Disabled", "slate"),
        }
        for key, pill in self._pills.items():
            st = snap.sources.get(key)
            if not st:
                continue
            label, tone = tone_map.get(st.status, (st.status.title(), "slate"))
            pill.set(label, tone)
            self._details[key].configure(text=st.detail)

        ytmd_st = snap.sources.get("ytmusic_ytmd")
        if self._code_lbl is not None:
            if ytmd_st and ytmd_st.auth_code:
                self._code_lbl.configure(text=f"Pairing Code:  {ytmd_st.auth_code}  (Click Allow in ytmdesktop)")
            else:
                self._code_lbl.configure(text="")

        if self._smtc_apps_lbl is not None:
            apps = self.engine.detected_smtc_apps()
            self._smtc_apps_lbl.configure(
                text=f"Detected Windows media sessions: {', '.join(apps)}" if apps else "Detected Windows media sessions: none"
            )

