import os
import threading
import webbrowser
import tkinter as tk
from core.config_manager import (
    APP_TITLE,
    APP_VERSION,
    CFG,
    GACHA_SUB_GAME_DEFS,
    GSI_PORT,
    WEB_URL,
)
from ui.modals import ToolTip

LEGACY_PAL = {
    "outer_bg": "#B2AB99",
    "panel_bg": "#6E695A",
    "card_bg": "#5D584B",
    "card_alt": "#534E42",
    "border_dark": "#454138",
    "border_light": "#DCD6C4",
    "text_primary": "#F0EAD8",
    "text_muted": "#C2B9A7",
    "status_ok": "#C8D6B9",
    "status_warn": "#E6D0A3",
    "status_err": "#D6A79A",
}


class LegacyShell(tk.Frame):
    PAL = LEGACY_PAL

    def __init__(self, parent, app):
        super().__init__(parent, bg=LEGACY_PAL["outer_bg"])
        self.app = app
        self.current_tab = "dashboard"
        self.gamehub_lib_filter = "all"
        self.friends_platform = "epic"
        self.friends_filter_online = False
        self._tab_btns = {}
        self._gh_flt_btns = {}
        self._friend_plat_btns = {}
        self._lbl_acc_status = {}
        self._ent_acc_input = {}
        self._btn_acc_browser = {}
        self._lbl_set_plat_status = {}
        self._lbl_mc_rows = {}
        self._lbl_gacha_rows = {}
        self._lbl_console_rows = {}
        self._prio_btns = {}
        self._build()

    def _tip(self, widget, text):
        ToolTip(widget, text, LEGACY_PAL)
        return widget

    def _build(self):
        p = LEGACY_PAL
        app = self.app

        self.cv = tk.Canvas(self, width=500, height=616, bg=p["outer_bg"], highlightthickness=0)
        self.cv.pack(fill="both", expand=True)
        self.cv.create_rectangle(20, 20, 480, 596, fill=p["panel_bg"], outline=p["border_light"], width=2)
        self.cv.create_rectangle(14, 14, 486, 602, outline=p["border_dark"], width=2)
        for x1, y1, x2, y2 in ((6, 6, 14, 14), (486, 6, 494, 14), (6, 602, 14, 610), (486, 602, 494, 610)):
            self.cv.create_rectangle(x1, y1, x2, y2, fill=p["border_dark"], outline="")
        for r, c in ((160, "#757061"), (116, "#7E7869"), (72, "#878172")):
            self.cv.create_oval(250 - r, 308 - r, 250 + r, 308 + r, fill=c, outline="")

        hdr = tk.Frame(self.cv, bg=p["border_dark"], padx=10, pady=7)
        self.cv.create_window(250, 46, window=hdr, width=432, height=36)
        if app._tk_ico_hdr_legacy is not None:
            tk.Label(hdr, image=app._tk_ico_hdr_legacy, bg=p["border_dark"]).pack(side="left", padx=(0, 7))
        tk.Label(
            hdr,
            text=f"{APP_TITLE} - Play Everything. Show Everything.",
            font=("Segoe UI", 9, "bold"),
            fg=p["text_primary"],
            bg=p["border_dark"],
        ).pack(side="left")
        lnk = tk.Label(
            hdr,
            text="asukaa.de ↗",
            font=("Segoe UI", 8, "underline"),
            fg=p["text_muted"],
            bg=p["border_dark"],
            cursor="hand2",
        )
        lnk.pack(side="right")
        lnk.bind("<Button-1>", lambda _: webbrowser.open(WEB_URL))
        self.btn_hdr_update = tk.Button(
            hdr,
            text="⚡ Update",
            command=app._show_update_modal,
            font=("Segoe UI", 8, "bold"),
            bg=p["card_bg"],
            fg=p["status_ok"],
            activebackground=p["outer_bg"],
            relief="flat",
            cursor="hand2",
            padx=6,
            pady=0,
        )

        sbox = tk.Frame(
            self.cv,
            bg=p["card_bg"],
            highlightbackground=p["border_light"],
            highlightthickness=1,
            padx=10,
            pady=4,
        )
        self.cv.create_window(250, 86, window=sbox, width=432, height=30)
        self.lbl_discord = tk.Label(
            sbox,
            text="● Discord: Connecting...",
            font=("Segoe UI", 8, "bold"),
            fg=p["status_warn"],
            bg=p["card_bg"],
            anchor="w",
        )
        self.lbl_discord.pack(side="left", fill="x", expand=True)
        self.lbl_medal_pill = tk.Label(
            sbox,
            text="● Priority Guard: Armed",
            font=("Segoe UI", 7, "bold"),
            fg=p["status_ok"],
            bg=p["card_bg"],
            anchor="e",
        )
        self.lbl_medal_pill.pack(side="right")

        tbar = tk.Frame(self.cv, bg=p["panel_bg"])
        self.cv.create_window(250, 120, window=tbar, width=432, height=28)
        for key, label in (
            ("dashboard", "DASHBOARD"),
            ("gamehub", "GAME HUB"),
            ("friends", "FRIENDS"),
            ("media", "SOR!YU"),
            ("shikinami", "SHIKI"),
            ("accounts", "ACCOUNTS"),
            ("settings", "SETTINGS"),
        ):
            b = tk.Button(
                tbar,
                text=label,
                command=lambda k=key: self.switch_tab(k),
                font=("Segoe UI", 7, "bold"),
                relief="flat",
                cursor="hand2",
            )
            b.pack(side="left", expand=True, fill="both", padx=1)
            self._tab_btns[key] = b

        self.view_container = tk.Frame(self.cv, bg=p["panel_bg"])
        self.cv.create_window(250, 338, window=self.view_container, width=432, height=392)

        self._build_dashboard_tab()
        self._build_gamehub_tab()
        self._build_friends_tab()
        self._build_media_tab()
        self._build_shikinami_tab()
        self._build_accounts_tab()
        self._build_settings_tab()

        bbar = tk.Frame(self.cv, bg=p["panel_bg"])
        self.cv.create_window(250, 562, window=bbar, width=432, height=34)
        self.btn_pause = tk.Button(
            bbar,
            text="Pause RPC",
            command=app._pause_action,
            font=("Segoe UI", 8, "bold"),
            bg=p["card_bg"],
            fg=p["text_primary"],
            activebackground=p["outer_bg"],
            relief="flat",
            cursor="hand2",
        )
        self.btn_pause.pack(side="left", expand=True, fill="both", padx=(0, 2))
        for txt, cmd, fg in (
            ("↻ Refresh", lambda: threading.Thread(target=app.engine.rescan, daemon=True).start(), p["text_primary"]),
            ("Hide to Tray", app.withdraw, p["text_primary"]),
            ("Patch Notes", app._show_patch_notes_modal, p["status_warn"]),
            ("License", app._show_license_modal, p["text_primary"]),
        ):
            tk.Button(
                bbar,
                text=txt,
                command=cmd,
                font=("Segoe UI", 8, "bold"),
                bg=p["card_bg"],
                fg=fg,
                activebackground=p["outer_bg"],
                relief="flat",
                cursor="hand2",
            ).pack(side="left", expand=True, fill="both", padx=2)
        tk.Button(
            bbar,
            text="Quit",
            command=app.shutdown,
            font=("Segoe UI", 8, "bold"),
            bg=p["card_bg"],
            fg=p["status_err"],
            activebackground=p["outer_bg"],
            relief="flat",
            cursor="hand2",
        ).pack(side="right", fill="y", ipadx=8, padx=(2, 0))

        self.switch_tab("dashboard")

    def _row(self, parent, title, val, r):
        p = LEGACY_PAL
        tk.Label(parent, text=title, font=("Segoe UI", 8), fg=p["text_muted"], bg=p["card_bg"], anchor="w").grid(
            row=r, column=0, sticky="w", pady=0
        )
        lbl = tk.Label(parent, text=val, font=("Segoe UI", 8, "bold"), fg=p["text_primary"], bg=p["card_bg"], anchor="e")
        lbl.grid(row=r, column=1, sticky="e", pady=0)
        parent.grid_columnconfigure(1, weight=1)
        return lbl

    def _build_dashboard_tab(self):
        p = LEGACY_PAL
        app = self.app
        self.tab_dashboard = tk.Frame(self.view_container, bg=p["panel_bg"])

        rpc_card = tk.Frame(
            self.tab_dashboard,
            bg=p["border_dark"],
            highlightbackground=p["border_light"],
            highlightthickness=1,
            padx=10,
            pady=6,
        )
        rpc_card.pack(side="top", fill="x", pady=(0, 4))
        top_bar = tk.Frame(rpc_card, bg=p["border_dark"])
        top_bar.pack(fill="x", pady=(0, 3))
        tk.Label(
            top_bar,
            text="LIVE DISCORD RICH PRESENCE PREVIEW",
            font=("Segoe UI", 7, "bold"),
            fg=p["status_warn"],
            bg=p["border_dark"],
        ).pack(side="left")
        self.btn_priority = tk.Button(
            top_bar,
            text="Priority: AUTO",
            command=app._cycle_priority,
            font=("Segoe UI", 7, "bold"),
            bg=p["card_bg"],
            fg=p["status_ok"],
            activebackground=p["outer_bg"],
            relief="flat",
            cursor="hand2",
            padx=6,
            pady=0,
        )
        self.btn_priority.pack(side="right")

        body_row = tk.Frame(rpc_card, bg=p["border_dark"])
        body_row.pack(fill="x")
        self.lbl_rpc_thumb = tk.Label(
            body_row, image=app._tk_default_thumb_legacy, bg=p["card_bg"], width=56, height=56
        )
        self.lbl_rpc_thumb.pack(side="left", padx=(0, 10))
        self.lbl_rpc_thumb.bind("<Button-1>", app._open_current_media_url)
        txt_col = tk.Frame(body_row, bg=p["border_dark"])
        txt_col.pack(side="left", fill="both", expand=True)
        self.lbl_rpc_headline = tk.Label(
            txt_col, text="Waiting for Game...", font=("Segoe UI", 9, "bold"), fg=p["text_primary"], bg=p["border_dark"], anchor="w"
        )
        self.lbl_rpc_headline.pack(fill="x")
        self.lbl_rpc_details = tk.Label(
            txt_col, text="Launch Any Game or Launcher", font=("Segoe UI", 8), fg=p["status_ok"], bg=p["border_dark"], anchor="w"
        )
        self.lbl_rpc_details.pack(fill="x")
        self.lbl_rpc_state = tk.Label(
            txt_col, text="Idle in Background", font=("Segoe UI", 8), fg=p["text_muted"], bg=p["border_dark"], anchor="w"
        )
        self.lbl_rpc_state.pack(fill="x")
        self.lbl_rpc_timer = tk.Label(
            txt_col, text="● Standby Mode", font=("Segoe UI", 7, "bold"), fg=p["status_warn"], bg=p["border_dark"], anchor="w"
        )
        self.lbl_rpc_timer.pack(fill="x")

        cfg_bar = tk.Frame(
            self.tab_dashboard,
            bg=p["border_dark"],
            highlightbackground=p["border_light"],
            highlightthickness=1,
            padx=10,
            pady=4,
        )
        cfg_bar.pack(side="bottom", fill="x", pady=(4, 0))
        tk.Button(
            cfg_bar,
            text="⚙ Open Settings →",
            command=lambda: self.switch_tab("settings"),
            font=("Segoe UI", 7, "bold"),
            bg=p["card_bg"],
            fg=p["status_warn"],
            activebackground=p["outer_bg"],
            relief="flat",
            cursor="hand2",
            padx=7,
            pady=1,
        ).pack(side="right", padx=(6, 0))
        self.lbl_dash_cfg_summary = tk.Label(
            cfg_bar,
            text="13/13 RPCs On • Priority: AUTO • Guard: ON",
            font=("Segoe UI", 7, "bold"),
            fg=p["status_ok"],
            bg=p["border_dark"],
            anchor="w",
        )
        self.lbl_dash_cfg_summary.pack(side="left", fill="x", expand=True)

        card = tk.Frame(
            self.tab_dashboard,
            bg=p["card_bg"],
            highlightbackground=p["border_dark"],
            highlightthickness=2,
            padx=12,
            pady=5,
        )
        card.pack(side="top", fill="both", expand=True)
        hdr_row = tk.Frame(card, bg=p["card_bg"])
        hdr_row.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 2))
        tk.Label(
            hdr_row, text="REAL-TIME MULTI-PLATFORM TELEMETRY", font=("Segoe UI", 7, "bold"), fg=p["status_warn"], bg=p["card_bg"]
        ).pack(side="left")
        tk.Label(
            hdr_row, text="Auto-detects active games", font=("Segoe UI", 7), fg=p["text_muted"], bg=p["card_bg"]
        ).pack(side="right")

        self.lbl_state = self._row(card, "Epic Games / Fortnite", "Offline", 1)
        self.lbl_mode = self._row(card, "Playlist & Party", "Solo (1/4)", 2)
        self.lbl_skin = self._row(card, "Outfit & Season Level", "—", 3)
        self.lbl_steam_dash = self._row(card, "Steam Status", "Ready", 4)
        self.lbl_roblox_dash = self._row(card, "Roblox Status", "Ready", 5)
        self.lbl_xbox_dash = self._row(card, "Xbox / Consoles (PS5 • Series X)", "Ready", 6)
        self.lbl_launchers_dash = self._row(card, "Launchers / Gacha / Custom", "Ready", 7)
        self.lbl_mc_dash = self._row(card, "Minecraft Clients", "Ready", 8)
        self.lbl_medal_dash = self._row(card, "Discord Priority Guard", "Armed", 9)
        self.lbl_dash_music = self._row(card, "Active Media", "No Media Playing", 10)

    def _build_gamehub_tab(self):
        p = LEGACY_PAL
        app = self.app
        self.tab_gamehub = tk.Frame(
            self.view_container, bg=p["card_bg"], highlightbackground=p["border_dark"], highlightthickness=2, padx=10, pady=8
        )
        info_box = tk.Frame(
            self.tab_gamehub, bg=p["border_dark"], highlightbackground=p["border_light"], highlightthickness=1, padx=9, pady=6
        )
        info_box.pack(fill="x", pady=(0, 6))
        top_st = tk.Frame(info_box, bg=p["border_dark"])
        top_st.pack(fill="x")
        self.lbl_steam_profile = tk.Label(
            top_st, text="Steam Profile: Detecting...", font=("Segoe UI", 8, "bold"), fg=p["text_primary"], bg=p["border_dark"], anchor="w"
        )
        self.lbl_steam_profile.pack(side="left")
        self.lbl_steam_tab_status = tk.Label(
            top_st, text="● STEAM STANDBY", font=("Segoe UI", 7, "bold"), fg=p["status_warn"], bg=p["border_dark"]
        )
        self.lbl_steam_tab_status.pack(side="right")
        self.lbl_steam_active_detail = tk.Label(
            info_box, text="Active Game: None", font=("Segoe UI", 8), fg=p["text_muted"], bg=p["border_dark"], anchor="w"
        )
        self.lbl_steam_active_detail.pack(fill="x", pady=(2, 1))
        self.lbl_steam_gsi_status = tk.Label(
            info_box, text=f"Live Match Stats: Port {GSI_PORT}", font=("Segoe UI", 7), fg=p["status_ok"], bg=p["border_dark"], anchor="w"
        )
        self.lbl_steam_gsi_status.pack(fill="x")

        act_bar = tk.Frame(self.tab_gamehub, bg=p["card_bg"])
        act_bar.pack(fill="x", pady=(0, 6))
        self.btn_install_gsi = tk.Button(
            act_bar, text="✓ Live Stats", command=app._install_gsi_action, font=("Segoe UI", 7, "bold"),
            bg=p["border_dark"], fg=p["status_ok"], relief="flat", cursor="hand2", pady=4,
        )
        self.btn_install_gsi.pack(side="left", expand=True, fill="x", padx=(0, 2))
        tk.Button(
            act_bar, text="➕ Add .exe", command=app._show_add_custom_modal, font=("Segoe UI", 7, "bold"),
            bg=p["border_dark"], fg=p["status_warn"], relief="flat", cursor="hand2", pady=4,
        ).pack(side="left", expand=True, fill="x", padx=2)
        tk.Button(
            act_bar, text="✕ Close", command=lambda: threading.Thread(target=app.engine.steam.close_game, daemon=True).start(),
            font=("Segoe UI", 7, "bold"), bg=p["border_dark"], fg=p["status_err"], relief="flat", cursor="hand2", pady=4,
        ).pack(side="left", expand=True, fill="x", padx=2)
        tk.Button(
            act_bar, text="↻ Rescan", command=app._rescan_steam_library, font=("Segoe UI", 7, "bold"),
            bg=p["border_dark"], fg=p["text_primary"], relief="flat", cursor="hand2", pady=4,
        ).pack(side="left", expand=True, fill="x", padx=(2, 0))

        flt_bar = tk.Frame(self.tab_gamehub, bg=p["card_bg"])
        flt_bar.pack(fill="x", pady=(0, 4))
        self.lbl_steam_lib_count = tk.Label(
            flt_bar, text="GAMES:", font=("Segoe UI", 7, "bold"), fg=p["text_muted"], bg=p["card_bg"]
        )
        self.lbl_steam_lib_count.pack(side="left")
        for fkey, flbl in (("custom", "Custom"), ("gacha", "Gacha"), ("launchers", "Launch"), ("xbox", "Xbox"), ("steam", "Steam"), ("epic", "Epic"), ("all", "All")):
            fb = tk.Button(
                flt_bar, text=flbl, command=lambda k=fkey: self._set_gamehub_filter(k),
                font=("Segoe UI", 7, "bold"), relief="flat", cursor="hand2", padx=4, pady=0,
            )
            fb.pack(side="right", padx=1)
            self._gh_flt_btns[fkey] = fb

        lib_wrap = tk.Frame(self.tab_gamehub, bg=p["border_dark"])
        lib_wrap.pack(fill="both", expand=True)
        self.steam_canvas = tk.Canvas(lib_wrap, bg=p["border_dark"], highlightthickness=0)
        sb = tk.Scrollbar(lib_wrap, orient="vertical", command=self.steam_canvas.yview)
        self.steam_inner = tk.Frame(self.steam_canvas, bg=p["border_dark"])
        self.steam_canvas.create_window((0, 0), window=self.steam_inner, anchor="nw", width=388)
        self.steam_canvas.configure(yscrollcommand=sb.set)
        self.steam_canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self._set_gamehub_filter("all")

    def _set_gamehub_filter(self, fkey):
        self.gamehub_lib_filter = fkey
        p = LEGACY_PAL
        for k, b in self._gh_flt_btns.items():
            b.configure(
                bg=p["border_dark"] if k == fkey else p["panel_bg"],
                fg=p["status_ok"] if k == fkey else p["text_muted"],
            )
        self.render_games()

    def _build_friends_tab(self):
        p = LEGACY_PAL
        self.tab_friends = tk.Frame(
            self.view_container, bg=p["card_bg"], highlightbackground=p["border_dark"], highlightthickness=2, padx=10, pady=8
        )
        r1 = tk.Frame(self.tab_friends, bg=p["card_bg"])
        r1.pack(fill="x", pady=(0, 2))
        r2 = tk.Frame(self.tab_friends, bg=p["card_bg"])
        r2.pack(fill="x", pady=(0, 5))
        for key, label in (("epic", "EPIC"), ("steam", "STEAM"), ("roblox", "ROBLOX"), ("xbox", "XBOX"), ("discord", "DISCORD")):
            b = tk.Button(r1, text=label, command=lambda k=key: self._switch_friends_platform(k), font=("Segoe UI", 7, "bold"), relief="flat", cursor="hand2", pady=2)
            b.pack(side="left", expand=True, fill="x", padx=1)
            self._friend_plat_btns[key] = b
        for key, label in (("riot", "RIOT"), ("ea", "EA"), ("ubisoft", "UBISOFT"), ("gog", "GOG"), ("battlenet", "B.NET")):
            b = tk.Button(r2, text=label, command=lambda k=key: self._switch_friends_platform(k), font=("Segoe UI", 7, "bold"), relief="flat", cursor="hand2", pady=2)
            b.pack(side="left", expand=True, fill="x", padx=1)
            self._friend_plat_btns[key] = b

        top = tk.Frame(self.tab_friends, bg=p["card_bg"])
        top.pack(fill="x", pady=(0, 4))
        self.lbl_friends_hdr = tk.Label(top, text="FRIENDS LIST", font=("Segoe UI", 8, "bold"), fg=p["text_muted"], bg=p["card_bg"])
        self.lbl_friends_hdr.pack(side="left")
        self.btn_filter_friends = tk.Button(
            top, text="Filter: All", command=self._toggle_friends_filter,
            font=("Segoe UI", 7, "bold"), bg=p["border_dark"], fg=p["text_primary"], relief="flat", cursor="hand2", padx=7, pady=1,
        )
        self.btn_filter_friends.pack(side="right")

        list_wrap = tk.Frame(self.tab_friends, bg=p["border_dark"])
        list_wrap.pack(fill="both", expand=True)
        self.friends_canvas = tk.Canvas(list_wrap, bg=p["border_dark"], highlightthickness=0)
        sb = tk.Scrollbar(list_wrap, orient="vertical", command=self.friends_canvas.yview)
        self.friends_inner = tk.Frame(self.friends_canvas, bg=p["border_dark"])
        self.friends_canvas.create_window((0, 0), window=self.friends_inner, anchor="nw", width=388)
        self.friends_canvas.configure(yscrollcommand=sb.set)
        self.friends_canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        self.friend_add_bar = tk.Frame(self.tab_friends, bg=p["card_bg"], pady=4)
        self.lbl_friend_add_hint = tk.Label(
            self.friend_add_bar, text="Add:", font=("Segoe UI", 7, "bold"), fg=p["text_muted"], bg=p["card_bg"]
        )
        self.lbl_friend_add_hint.pack(side="left", padx=(0, 4))
        self.ent_add_friend = tk.Entry(
            self.friend_add_bar, font=("Segoe UI", 8), bg=p["border_dark"], fg=p["text_primary"],
            insertbackground=p["text_primary"], relief="flat",
        )
        self.ent_add_friend.pack(side="left", fill="x", expand=True, ipady=2, padx=(0, 4))
        self.ent_add_friend.bind("<Return>", lambda _: self._add_friend_action())
        tk.Button(
            self.friend_add_bar, text="+ Add", command=self._add_friend_action,
            font=("Segoe UI", 7, "bold"), bg=p["border_dark"], fg=p["status_ok"], relief="flat", cursor="hand2", padx=8, pady=2,
        ).pack(side="right")
        self._switch_friends_platform("epic")

    def _toggle_friends_filter(self):
        self.friends_filter_online = not self.friends_filter_online
        self.btn_filter_friends.configure(text="Filter: Online" if self.friends_filter_online else "Filter: All")
        self.render_friends()

    def _switch_friends_platform(self, plat_key):
        self.friends_platform = plat_key
        p = LEGACY_PAL
        for k, b in self._friend_plat_btns.items():
            b.configure(
                bg=p["border_dark"] if k == plat_key else p["panel_bg"],
                fg=p["status_ok"] if k == plat_key else p["text_muted"],
            )
        if plat_key in ("epic", "xbox", "discord", "riot", "ea", "ubisoft", "gog", "battlenet"):
            self.lbl_friend_add_hint.configure(text=f"Add {plat_key.upper()}:")
            self.friend_add_bar.pack(fill="x", pady=(4, 0))
        else:
            self.friend_add_bar.pack_forget()
        self.render_friends()

    def _add_friend_action(self):
        val = self.ent_add_friend.get().strip()
        if not val:
            return
        self.app._add_friend_for_platform(self.friends_platform, val)
        self.ent_add_friend.delete(0, "end")
        self.render_friends()

    def _build_media_tab(self):
        p = LEGACY_PAL
        app = self.app
        self.tab_media = tk.Frame(
            self.view_container, bg=p["card_bg"], highlightbackground=p["border_dark"], highlightthickness=2, padx=12, pady=8
        )
        top = tk.Frame(self.tab_media, bg=p["card_bg"])
        top.pack(fill="x", pady=(0, 4))
        tk.Label(top, text="SOR!YU — MUSIC & SYNCED LYRICS", font=("Segoe UI", 8, "bold"), fg=p["status_warn"], bg=p["card_bg"]).pack(side="left")
        self.lbl_media_badge = tk.Label(top, text="● IDLE", font=("Segoe UI", 8, "bold"), fg=p["text_muted"], bg=p["card_bg"])
        self.lbl_media_badge.pack(side="right")

        now_box = tk.Frame(
            self.tab_media, bg=p["border_dark"], highlightbackground=p["border_light"], highlightthickness=1, padx=12, pady=8
        )
        now_box.pack(fill="x", pady=(0, 8))
        self.lbl_media_app = tk.Label(now_box, text="SOURCE: NO MEDIA DETECTED", font=("Segoe UI", 7, "bold"), fg=p["status_warn"], bg=p["border_dark"], anchor="w")
        self.lbl_media_app.pack(fill="x")
        self.lbl_media_title = tk.Label(now_box, text="Play a song on Spotify or YT Music", font=("Segoe UI", 9, "bold"), fg=p["text_primary"], bg=p["border_dark"], anchor="w")
        self.lbl_media_title.pack(fill="x", pady=(2, 1))
        self.lbl_media_artist = tk.Label(now_box, text="—", font=("Segoe UI", 8), fg=p["text_muted"], bg=p["border_dark"], anchor="w")
        self.lbl_media_artist.pack(fill="x")
        self.lbl_media_lyric = tk.Label(now_box, text="", font=("Segoe UI", 8, "italic"), fg=p["status_ok"], bg=p["border_dark"], anchor="w")
        self.lbl_media_lyric.pack(fill="x", pady=(2, 0))

        prog_wrap = tk.Frame(now_box, bg=p["border_dark"])
        prog_wrap.pack(fill="x", pady=(6, 0))
        self.lbl_time_cur = tk.Label(prog_wrap, text="00:00", font=("Segoe UI", 7), fg=p["text_muted"], bg=p["border_dark"])
        self.lbl_time_cur.pack(side="left")
        self.prog_canvas = tk.Canvas(prog_wrap, height=6, bg=p["card_bg"], highlightthickness=0)
        self.prog_canvas.pack(side="left", fill="x", expand=True, padx=8)
        self.lbl_time_end = tk.Label(prog_wrap, text="Live", font=("Segoe UI", 7), fg=p["text_muted"], bg=p["border_dark"])
        self.lbl_time_end.pack(side="right")

        ctrl = tk.Frame(self.tab_media, bg=p["card_bg"])
        ctrl.pack(fill="x", pady=(0, 6))
        for txt, cmd in (("⏮ Prev", app.engine.media_prev_track), ("⏯ Play / Pause", app.engine.media_play_pause), ("⏭ Next", app.engine.media_next_track)):
            tk.Button(
                ctrl, text=txt, command=cmd, font=("Segoe UI", 8, "bold"),
                bg=p["border_dark"], fg=p["text_primary"], relief="flat", cursor="hand2", pady=4,
            ).pack(side="left", expand=True, fill="x", padx=2)

        util = tk.Frame(self.tab_media, bg=p["card_bg"])
        util.pack(fill="x", pady=(0, 6))
        for txt, cmd in (
            ("Mini Player", app.toggle_soryu_mini_player),
            ("Lyrics Overlay", app.toggle_soryu_overlay),
            ("🔒 Lock", app.toggle_soryu_overlay_lock),
            ("Full Sor!yu UI", lambda: (setattr(app, "current_tab", "soryu"), app._set_ui_mode("modern", mark_prompted=True))),
        ):
            btn = tk.Button(
                util, text=txt, command=cmd, font=("Segoe UI", 7, "bold"),
                bg=p["panel_bg"], fg=p["status_ok"] if "Full" in txt else p["text_primary"], relief="flat", cursor="hand2", pady=3,
            )
            btn.pack(side="left", expand=True, fill="x", padx=2)
            if "Lock" in txt:
                self.btn_overlay_lock = btn

        opt = tk.Frame(self.tab_media, bg=p["panel_bg"], padx=8, pady=6)
        opt.pack(fill="x")
        for label, var in (
            ("Show the Music you listen to while in Game in RPC", app.v_music_ingame_rpc),
            ("Show the Lyrics you're listening to while in Game in RPC", app.v_lyrics_ingame_rpc),
            ("Show the Music you listen to in RPC", app.v_music_rpc),
            ("Show the Lyrics you listen to in RPC", app.v_lyrics_rpc),
        ):
            tk.Checkbutton(
                opt,
                text=label,
                variable=var,
                command=app._toggle_music_lyrics_rpc,
                font=("Segoe UI", 7, "bold"),
                fg=p["text_primary"],
                bg=p["panel_bg"],
                selectcolor=p["border_dark"],
                activebackground=p["panel_bg"],
                cursor="hand2",
                anchor="w",
            ).pack(anchor="w", pady=1)

    def _build_shikinami_tab(self):
        p = LEGACY_PAL
        app = self.app
        self.tab_shikinami = tk.Frame(
            self.view_container, bg=p["card_bg"], highlightbackground=p["border_dark"], highlightthickness=2, padx=10, pady=8
        )
        top = tk.Frame(self.tab_shikinami, bg=p["card_bg"])
        top.pack(fill="x", pady=(0, 6))
        self.lbl_shiki_source = tk.Label(
            top, text="SOURCE: NO VIDEO DETECTED", font=("Segoe UI", 8, "bold"), fg=p["status_warn"], bg=p["card_bg"]
        )
        self.lbl_shiki_source.pack(side="left")
        self.lbl_shiki_badge = tk.Label(
            top, text="● IDLE", font=("Segoe UI", 7, "bold"), fg=p["text_muted"], bg=p["card_bg"]
        )
        self.lbl_shiki_badge.pack(side="right")

        box = tk.Frame(
            self.tab_shikinami, bg=p["border_dark"], highlightbackground=p["border_light"], highlightthickness=1, padx=10, pady=10
        )
        box.pack(fill="x", pady=(0, 8))
        self.lbl_shiki_title = tk.Label(
            box, text="Open Netflix, YouTube, or Twitch", font=("Segoe UI", 10, "bold"), fg=p["text_primary"], bg=p["border_dark"], anchor="w"
        )
        self.lbl_shiki_title.pack(fill="x")
        self.lbl_shiki_creator = tk.Label(
            box, text="—", font=("Segoe UI", 8), fg=p["text_muted"], bg=p["border_dark"], anchor="w"
        )
        self.lbl_shiki_creator.pack(fill="x", pady=(2, 0))

        ctrl = tk.Frame(self.tab_shikinami, bg=p["card_bg"])
        ctrl.pack(fill="x", pady=(0, 6))
        for txt, cmd in (
            ("⏮ Prev", app.engine.shikinami.control_prev),
            ("⏯ Play / Pause", app.engine.shikinami.control_play_pause),
            ("⏭ Next", app.engine.shikinami.control_next),
        ):
            tk.Button(
                ctrl, text=txt, command=cmd, font=("Segoe UI", 8, "bold"),
                bg=p["border_dark"], fg=p["text_primary"], relief="flat", cursor="hand2", pady=4,
            ).pack(side="left", expand=True, fill="x", padx=2)

        util = tk.Frame(self.tab_shikinami, bg=p["card_bg"])
        util.pack(fill="x", pady=(0, 6))
        tk.Button(
            util,
            text="Full Shiki!nami UI",
            command=lambda: (setattr(app, "current_tab", "shikinami"), app._set_ui_mode("modern", mark_prompted=True)),
            font=("Segoe UI", 7, "bold"),
            bg=p["panel_bg"],
            fg=p["status_ok"],
            relief="flat",
            cursor="hand2",
            pady=3,
        ).pack(fill="x", padx=2)

        opt = tk.Frame(self.tab_shikinami, bg=p["panel_bg"], padx=8, pady=6)
        opt.pack(fill="x")
        for label, var in (
            ("Show the Video you're watching in RPC", app.v_video_rpc),
            ("Show the Video you're watching while in Game in RPC", app.v_video_ingame_rpc),
        ):
            tk.Checkbutton(
                opt,
                text=label,
                variable=var,
                command=app._toggle_video_rpc,
                font=("Segoe UI", 7, "bold"),
                fg=p["text_primary"],
                bg=p["panel_bg"],
                selectcolor=p["border_dark"],
                activebackground=p["panel_bg"],
                cursor="hand2",
                anchor="w",
            ).pack(anchor="w", pady=1)

    def _build_accounts_tab(self):
        p = LEGACY_PAL
        app = self.app
        self.tab_accounts = tk.Frame(
            self.view_container, bg=p["card_bg"], highlightbackground=p["border_dark"], highlightthickness=2, padx=10, pady=8
        )
        hdr = tk.Frame(self.tab_accounts, bg=p["card_bg"])
        hdr.pack(fill="x", pady=(0, 6))
        tk.Label(hdr, text="ACCOUNT LINKING & BROWSER CONNECTIONS", font=("Segoe UI", 8, "bold"), fg=p["status_warn"], bg=p["card_bg"]).pack(side="left")
        tk.Button(
            hdr, text="↺ Reset Accounts", command=app._reset_account_settings_action,
            font=("Segoe UI", 7, "bold"), bg=p["border_dark"], fg=p["status_err"], relief="flat", cursor="hand2", padx=6, pady=1,
        ).pack(side="right")

        wrap = tk.Frame(self.tab_accounts, bg=p["border_dark"])
        wrap.pack(fill="both", expand=True)
        self.accounts_canvas = tk.Canvas(wrap, bg=p["card_bg"], highlightthickness=0)
        sb = tk.Scrollbar(wrap, orient="vertical", command=self.accounts_canvas.yview)
        self.accounts_inner = tk.Frame(self.accounts_canvas, bg=p["card_bg"], padx=2, pady=2)
        self.accounts_canvas.create_window((0, 0), window=self.accounts_inner, anchor="nw", width=390)
        self.accounts_canvas.configure(yscrollcommand=sb.set)
        self.accounts_canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        def _make_card(plat_key, title, inp_lbl, btn_txt="🌐 Login via Browser"):
            box = tk.Frame(self.accounts_inner, bg=p["border_dark"], highlightbackground=p["border_light"], highlightthickness=1, padx=9, pady=5)
            box.pack(fill="x", pady=(0, 5))
            r1 = tk.Frame(box, bg=p["border_dark"])
            r1.pack(fill="x")
            tk.Label(r1, text=title, font=("Segoe UI", 8, "bold"), fg=p["status_warn"], bg=p["border_dark"]).pack(side="left")
            lbl_st = tk.Label(r1, text="Not Linked", font=("Segoe UI", 7, "bold"), fg=p["text_muted"], bg=p["border_dark"])
            lbl_st.pack(side="right")
            self._lbl_acc_status[plat_key] = lbl_st

            br = tk.Frame(box, bg=p["border_dark"])
            br.pack(fill="x", pady=(2, 2))
            b_br = tk.Button(
                br, text=btn_txt, command=lambda k=plat_key: app._browser_login_action(k),
                font=("Segoe UI", 7, "bold"), bg=p["card_bg"], fg=p["status_ok"], relief="flat", cursor="hand2", padx=7, pady=2,
            )
            b_br.pack(side="left", fill="x", expand=True, padx=(0, 3))
            self._btn_acc_browser[plat_key] = b_br
            tk.Button(
                br, text="↻ Auto", command=lambda k=plat_key: app._auto_detect_account_action(k),
                font=("Segoe UI", 7, "bold"), bg=p["card_bg"], fg=p["text_primary"], relief="flat", cursor="hand2", padx=6, pady=2,
            ).pack(side="left", padx=(0, 3))
            tk.Button(
                br, text="Unlink", command=lambda k=plat_key: app._unlink_account_action(k),
                font=("Segoe UI", 7, "bold"), bg=p["card_bg"], fg=p["status_err"], relief="flat", cursor="hand2", padx=6, pady=2,
            ).pack(side="right")

            ir = tk.Frame(box, bg=p["border_dark"])
            ir.pack(fill="x", pady=(1, 0))
            tk.Label(ir, text=inp_lbl, font=("Segoe UI", 7, "bold"), fg=p["text_muted"], bg=p["border_dark"]).pack(side="left", padx=(0, 4))
            ent = tk.Entry(ir, font=("Segoe UI", 8), bg=p["card_bg"], fg=p["text_primary"], insertbackground=p["text_primary"], relief="flat")
            ent.pack(side="left", fill="x", expand=True, ipady=2, padx=(0, 4))
            self._ent_acc_input[plat_key] = ent
            tk.Button(
                ir, text="Save", command=lambda k=plat_key: app._manual_link_account_action(k),
                font=("Segoe UI", 7, "bold"), bg=p["card_bg"], fg=p["status_ok"], relief="flat", cursor="hand2", padx=7, pady=1,
            ).pack(side="right")

        for pk, title, inp_lbl, btxt in (
            ("epic", "1. EPIC GAMES", "Epic Name:", "🌐 Epic OAuth"),
            ("steam", "2. STEAM", "SteamID / URL:", "🌐 Steam OpenID"),
            ("riot", "3. RIOT GAMES", "Riot ID:", "🌐 Login via Browser"),
            ("battlenet", "4. BLIZZARD BATTLE.NET", "BattleTag:", "🌐 Login via Browser"),
            ("ea", "5. EA APP", "EA ID:", "🌐 Login via Browser"),
            ("ubisoft", "6. UBISOFT CONNECT", "Ubisoft ID:", "🌐 Login via Browser"),
            ("gog", "7. GOG GALAXY", "GOG User:", "🌐 Login via Browser"),
            ("xbox", "8. XBOX LIVE / GAME PASS", "Gamertag:", "🌐 Login via Browser"),
            ("roblox", "9. ROBLOX", "User / URL:", "🌐 Login via Browser"),
            ("minecraft", "10. MINECRAFT", "MC IGN:", "🌐 Login via Browser"),
            ("psn", "11. PLAYSTATION NETWORK (PS5/PS4)", "PSN / npsso:", "🌐 Get npsso / Sign In"),
        ):
            _make_card(pk, title, inp_lbl, btxt)

        tk.Frame(self.accounts_inner, bg=p["border_light"], height=1).pack(fill="x", pady=(6, 4))
        tk.Label(
            self.accounts_inner,
            text=f"GACHA GAMES ACCOUNTS ({len(GACHA_SUB_GAME_DEFS)} TITLES)",
            font=("Segoe UI", 8, "bold"),
            fg=p["status_warn"],
            bg=p["card_bg"],
            anchor="w",
        ).pack(fill="x", pady=(0, 4))
        for idx, gdef in enumerate(GACHA_SUB_GAME_DEFS, start=1):
            _make_card(f"gacha_{gdef['key']}", f"{idx}. {gdef['name']} ({gdef['publisher']})", "UID / Profile:", "🌐 Login")

        self.accounts_inner.update_idletasks()
        self.accounts_canvas.config(scrollregion=self.accounts_canvas.bbox("all"))

    def _build_settings_tab(self):
        p = LEGACY_PAL
        app = self.app
        self.tab_settings = tk.Frame(
            self.view_container, bg=p["card_bg"], highlightbackground=p["border_dark"], highlightthickness=2, padx=10, pady=8
        )
        hdr = tk.Frame(self.tab_settings, bg=p["card_bg"])
        hdr.pack(fill="x", pady=(0, 6))
        tk.Label(hdr, text="SETTINGS & RPC CONFIGURATION", font=("Segoe UI", 8, "bold"), fg=p["status_warn"], bg=p["card_bg"]).pack(side="left")
        tk.Button(
            hdr, text="○ All Off", command=lambda: app._set_all_rpcs(False),
            font=("Segoe UI", 7, "bold"), bg=p["border_dark"], fg=p["text_muted"], relief="flat", cursor="hand2", padx=6, pady=1,
        ).pack(side="right", padx=(2, 0))
        tk.Button(
            hdr, text="✓ Enable All", command=lambda: app._set_all_rpcs(True),
            font=("Segoe UI", 7, "bold"), bg=p["border_dark"], fg=p["status_ok"], relief="flat", cursor="hand2", padx=6, pady=1,
        ).pack(side="right", padx=2)

        wrap = tk.Frame(self.tab_settings, bg=p["border_dark"])
        wrap.pack(fill="both", expand=True)
        self.settings_canvas = tk.Canvas(wrap, bg=p["card_bg"], highlightthickness=0)
        sb = tk.Scrollbar(wrap, orient="vertical", command=self.settings_canvas.yview)
        self.settings_inner = tk.Frame(self.settings_canvas, bg=p["card_bg"], padx=2, pady=2)
        self.settings_canvas.create_window((0, 0), window=self.settings_inner, anchor="nw", width=390)
        self.settings_canvas.configure(yscrollcommand=sb.set)
        self.settings_canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        tk.Label(self.settings_inner, text="1. INTERFACE & APP PREFERENCES", font=("Segoe UI", 8, "bold"), fg=p["status_warn"], bg=p["card_bg"], anchor="w").pack(fill="x", pady=(0, 2))
        app_card = tk.Frame(self.settings_inner, bg=p["border_dark"], highlightbackground=p["border_light"], highlightthickness=1, padx=9, pady=6)
        app_card.pack(fill="x", pady=(0, 8))

        ui_row = tk.Frame(app_card, bg=p["card_alt"], padx=6, pady=4)
        ui_row.pack(fill="x", pady=(0, 5))
        tk.Checkbutton(
            ui_row,
            text="Use Modern Desktop UI (Switch from Legacy UI)",
            variable=app.v_modern_ui,
            command=app._toggle_ui_mode,
            font=("Segoe UI", 8, "bold"),
            fg=p["status_ok"],
            bg=p["card_alt"],
            selectcolor=p["card_bg"],
            activebackground=p["card_alt"],
            cursor="hand2",
        ).pack(side="left")

        for text, var, cmd in (
            ("Autostart Lang!ley with Windows (--minimized)", app.v_auto, app._save_cfg),
            ("Start Minimized to System Tray", app.v_mini, app._save_cfg),
            ("Close Window to System Tray", app.v_close_to_tray, app._save_close_to_tray),
            ("Show the Music you listen to while in Game in RPC", app.v_music_ingame_rpc, app._toggle_music_lyrics_rpc),
            ("Show the Lyrics you're listening to while in Game in RPC", app.v_lyrics_ingame_rpc, app._toggle_music_lyrics_rpc),
            ("Show the Music you listen to in RPC", app.v_music_rpc, app._toggle_music_lyrics_rpc),
            ("Show the Lyrics you listen to in RPC", app.v_lyrics_rpc, app._toggle_music_lyrics_rpc),
            ("Smart Auto-Pause (Fullscreen / Gaming Focus)", app.v_smart_fs, app._toggle_smart_fullscreen),
        ):
            tk.Checkbutton(
                app_card, text=text, variable=var, command=cmd, font=("Segoe UI", 8, "bold"),
                fg=p["text_primary"], bg=p["border_dark"], selectcolor=p["card_bg"],
                activebackground=p["border_dark"], cursor="hand2",
            ).pack(anchor="w")

        ipc_row = tk.Frame(app_card, bg=p["border_dark"])
        ipc_row.pack(fill="x", pady=(4, 0))
        self.lbl_ipc_status = tk.Label(ipc_row, text="Discord IPC: Checking...", font=("Segoe UI", 7, "bold"), fg=p["status_warn"], bg=p["border_dark"])
        self.lbl_ipc_status.pack(side="left")
        tk.Button(
            ipc_row, text="↻ Reconnect IPC", command=app._reconnect_discord_action,
            font=("Segoe UI", 7, "bold"), bg=p["card_bg"], fg=p["status_ok"], relief="flat", cursor="hand2", padx=6, pady=1,
        ).pack(side="right")

        tk.Label(self.settings_inner, text="2. PRIORITY & DISCORD GUARD", font=("Segoe UI", 8, "bold"), fg=p["status_warn"], bg=p["card_bg"], anchor="w").pack(fill="x", pady=(0, 2))
        prio_card = tk.Frame(self.settings_inner, bg=p["border_dark"], highlightbackground=p["border_light"], highlightthickness=1, padx=9, pady=6)
        prio_card.pack(fill="x", pady=(0, 8))
        r1 = tk.Frame(prio_card, bg=p["border_dark"])
        r1.pack(fill="x", pady=(0, 2))
        r2 = tk.Frame(prio_card, bg=p["border_dark"])
        r2.pack(fill="x", pady=(0, 4))
        for idx, pk in enumerate(app.PRIORITY_ORDER):
            target = r1 if idx < 7 else r2
            pb = tk.Button(target, text=pk.upper()[:6], command=lambda k=pk: app._set_priority_mode(k), font=("Segoe UI", 7, "bold"), relief="flat", cursor="hand2", pady=1)
            pb.pack(side="left", expand=True, fill="x", padx=1)
            self._prio_btns[pk] = pb
        md = tk.Frame(prio_card, bg=p["border_dark"])
        md.pack(fill="x")
        tk.Checkbutton(
            md, text="Universal Priority Guard", variable=app.v_medal_prio, command=app._toggle_medal_priority,
            font=("Segoe UI", 8, "bold"), fg=p["status_ok"], bg=p["border_dark"], selectcolor=p["card_bg"],
            activebackground=p["border_dark"], cursor="hand2",
        ).pack(side="left")
        tk.Button(
            md, text="⚡ Re-Assert", command=lambda: threading.Thread(target=app.engine.force_reassert_rpc, daemon=True).start(),
            font=("Segoe UI", 7, "bold"), bg=p["card_bg"], fg=p["status_warn"], relief="flat", cursor="hand2", padx=6, pady=1,
        ).pack(side="right")

        tk.Label(self.settings_inner, text="3. RICH PRESENCE NETWORK TOGGLES", font=("Segoe UI", 8, "bold"), fg=p["status_warn"], bg=p["card_bg"], anchor="w").pack(fill="x", pady=(0, 2))
        rpc_card = tk.Frame(self.settings_inner, bg=p["border_dark"], highlightbackground=p["border_light"], highlightthickness=1, padx=9, pady=6)
        rpc_card.pack(fill="x", pady=(0, 8))
        for key, label, var, cmd in (
            ("fortnite", "Epic Games & Fortnite", app.v_fortnite_en, app._toggle_fortnite_rpc),
            ("minecraft", "Minecraft (5 Clients)", app.v_mc_en, app._toggle_mc_rpc),
            ("gacha", f"HoYoPlay & Gacha ({len(GACHA_SUB_GAME_DEFS)} Titles)", app.v_gacha_en, app._toggle_gacha_rpc),
            ("riot", "Riot Games", app.v_riot_en, app._toggle_launcher_rpc),
            ("ea", "EA App", app.v_ea_en, app._toggle_launcher_rpc),
            ("ubisoft", "Ubisoft Connect", app.v_ubisoft_en, app._toggle_launcher_rpc),
            ("gog", "GOG Galaxy", app.v_gog_en, app._toggle_launcher_rpc),
            ("battlenet", "Battle.net", app.v_battlenet_en, app._toggle_launcher_rpc),
            ("steam", "Steam", app.v_steam_en, app._toggle_steam_rpc),
            ("roblox", "Roblox", app.v_roblox_en, app._toggle_roblox_rpc),
            ("xbox", "Xbox / PC Game Pass", app.v_xbox_en, app._toggle_xbox_rpc),
            ("console", "Consoles (PS5 / Xbox / Capture)", app.v_console_en, app._toggle_console_rpc),
            ("custom_apps", "Custom External .exe Apps", app.v_custom_en, app._toggle_custom_rpc),
        ):
            row = tk.Frame(rpc_card, bg=p["border_dark"])
            row.pack(fill="x")
            tk.Checkbutton(
                row, text=label, variable=var, command=cmd, font=("Segoe UI", 8, "bold"),
                fg=p["text_primary"], bg=p["border_dark"], selectcolor=p["card_bg"],
                activebackground=p["border_dark"], cursor="hand2",
            ).pack(side="left")
            st_lbl = tk.Label(row, text="● Ready", font=("Segoe UI", 7, "bold"), fg=p["status_warn"], bg=p["border_dark"])
            st_lbl.pack(side="right")
            self._lbl_set_plat_status[key] = st_lbl

        tk.Label(self.settings_inner, text="4. MINECRAFT CLIENTS", font=("Segoe UI", 8, "bold"), fg=p["status_warn"], bg=p["card_bg"], anchor="w").pack(fill="x", pady=(0, 2))
        mc_card = tk.Frame(self.settings_inner, bg=p["border_dark"], highlightbackground=p["border_light"], highlightthickness=1, padx=9, pady=6)
        mc_card.pack(fill="x", pady=(0, 8))
        for mk, mlbl, mvar in (
            ("lunar", "Lunar Client", app.v_mc_lunar),
            ("badlion", "Badlion Client", app.v_mc_badlion),
            ("feather", "Feather Client", app.v_mc_feather),
            ("labymod", "LabyMod 4", app.v_mc_labymod),
            ("prism_vanilla", "Prism / Vanilla", app.v_mc_prism),
        ):
            row = tk.Frame(mc_card, bg=p["border_dark"])
            row.pack(fill="x")
            tk.Checkbutton(
                row, text=mlbl, variable=mvar, command=app._toggle_mc_rpc, font=("Segoe UI", 8),
                fg=p["text_primary"], bg=p["border_dark"], selectcolor=p["card_bg"],
                activebackground=p["border_dark"], cursor="hand2",
            ).pack(side="left")
            lbl = tk.Label(row, text="● Ready", font=("Segoe UI", 7, "bold"), fg=p["status_warn"], bg=p["border_dark"])
            lbl.pack(side="right")
            self._lbl_mc_rows[mk] = lbl

        tk.Label(
            self.settings_inner,
            text=f"5. GACHA GAMES ({len(GACHA_SUB_GAME_DEFS)} TITLES)",
            font=("Segoe UI", 8, "bold"), fg=p["status_warn"], bg=p["card_bg"], anchor="w",
        ).pack(fill="x", pady=(0, 2))
        gc_card = tk.Frame(self.settings_inner, bg=p["border_dark"], highlightbackground=p["border_light"], highlightthickness=1, padx=9, pady=6)
        gc_card.pack(fill="x", pady=(0, 8))
        for gdef in GACHA_SUB_GAME_DEFS:
            gk = gdef["key"]
            row = tk.Frame(gc_card, bg=p["border_dark"])
            row.pack(fill="x")
            tk.Checkbutton(
                row, text=f"{gdef['name']} ({gdef['publisher']})", variable=app.v_gacha_sub[gk], command=app._toggle_gacha_rpc,
                font=("Segoe UI", 8), fg=p["text_primary"], bg=p["border_dark"], selectcolor=p["card_bg"],
                activebackground=p["border_dark"], cursor="hand2",
            ).pack(side="left")
            lbl = tk.Label(row, text="● Ready", font=("Segoe UI", 7, "bold"), fg=p["status_warn"], bg=p["border_dark"])
            lbl.pack(side="right")
            self._lbl_gacha_rows[gk] = lbl

        tk.Label(self.settings_inner, text="6. CONSOLE, GTA & PROJECT DIVA OCR", font=("Segoe UI", 8, "bold"), fg=p["status_warn"], bg=p["card_bg"], anchor="w").pack(fill="x", pady=(0, 2))
        con_card = tk.Frame(self.settings_inner, bg=p["border_dark"], highlightbackground=p["border_light"], highlightthickness=1, padx=9, pady=6)
        con_card.pack(fill="x", pady=(0, 8))
        for ck, clbl, cvar in (
            ("xbox_live", "Xbox Live Console Sync + richPresence", app.v_console_xbox_en),
            ("psn", "PlayStation Network Sync (PS5 / PS4)", app.v_console_psn_en),
            ("remote_capture", "Remote Play & Capture Card", app.v_console_remote_en),
            ("gta_enrich", "GTA 6 / V / FiveM Location Enrichment", app.v_gta_enrich_en),
            ("gta_ocr", "Opt-In GTA HUD Location OCR", app.v_gta_ocr_en),
            ("diva", "Project DIVA Mega Mix+ Detector", app.v_diva_en),
            ("diva_ocr", "Opt-In Project DIVA HUD OCR", app.v_diva_ocr_en),
        ):
            row = tk.Frame(con_card, bg=p["border_dark"])
            row.pack(fill="x")
            tk.Checkbutton(
                row, text=clbl, variable=cvar, command=app._toggle_console_rpc, font=("Segoe UI", 8),
                fg=p["text_primary"], bg=p["border_dark"], selectcolor=p["card_bg"],
                activebackground=p["border_dark"], cursor="hand2",
            ).pack(side="left")
            lbl = tk.Label(row, text="● Ready", font=("Segoe UI", 7, "bold"), fg=p["status_warn"], bg=p["border_dark"])
            lbl.pack(side="right")
            self._lbl_console_rows[ck] = lbl

        ov_hdr = tk.Frame(con_card, bg=p["border_dark"])
        ov_hdr.pack(fill="x", pady=(4, 2))
        tk.Label(ov_hdr, text="Console Override:", font=("Segoe UI", 7, "bold"), fg=p["text_muted"], bg=p["border_dark"]).pack(side="left")
        self.btn_console_plat_pref = tk.Button(
            ov_hdr, text=f"Platform: {app.state.console_platform_pref}", command=app._cycle_console_platform_pref,
            font=("Segoe UI", 7, "bold"), bg=p["card_bg"], fg=p["status_ok"], relief="flat", cursor="hand2", padx=6, pady=0,
        )
        self.btn_console_plat_pref.pack(side="right")
        ov_row = tk.Frame(con_card, bg=p["border_dark"])
        ov_row.pack(fill="x")
        self.ent_console_override = tk.Entry(ov_row, font=("Segoe UI", 8), bg=p["card_bg"], fg=p["text_primary"], insertbackground=p["text_primary"], relief="flat")
        if app.state.console_game_override:
            self.ent_console_override.insert(0, app.state.console_game_override)
        self.ent_console_override.pack(side="left", fill="x", expand=True, ipady=2, padx=(0, 4))
        tk.Button(ov_row, text="Apply", command=app._apply_console_override_action, font=("Segoe UI", 7, "bold"), bg=p["card_bg"], fg=p["status_ok"], relief="flat", cursor="hand2", padx=6, pady=1).pack(side="left", padx=(0, 2))
        tk.Button(ov_row, text="Clear", command=app._clear_console_override_action, font=("Segoe UI", 7, "bold"), bg=p["card_bg"], fg=p["text_muted"], relief="flat", cursor="hand2", padx=6, pady=1).pack(side="right")

        tk.Label(self.settings_inner, text="7. CUSTOM EXTERNAL APPS (.EXE)", font=("Segoe UI", 8, "bold"), fg=p["status_warn"], bg=p["card_bg"], anchor="w").pack(fill="x", pady=(0, 2))
        cu_card = tk.Frame(self.settings_inner, bg=p["border_dark"], highlightbackground=p["border_light"], highlightthickness=1, padx=9, pady=6)
        cu_card.pack(fill="x", pady=(0, 8))
        c1 = tk.Frame(cu_card, bg=p["border_dark"])
        c1.pack(fill="x", pady=(0, 3))
        self.ent_custom_exe = tk.Entry(c1, font=("Segoe UI", 8), bg=p["card_bg"], fg=p["text_primary"], insertbackground=p["text_primary"], relief="flat")
        self.ent_custom_exe.pack(side="left", fill="x", expand=True, ipady=2, padx=(0, 4))
        tk.Button(c1, text="Browse", command=app._browse_custom_exe_inline, font=("Segoe UI", 7, "bold"), bg=p["card_bg"], fg=p["status_ok"], relief="flat", cursor="hand2", padx=6, pady=1).pack(side="right")
        c2 = tk.Frame(cu_card, bg=p["border_dark"])
        c2.pack(fill="x", pady=(0, 4))
        self.ent_custom_name = tk.Entry(c2, font=("Segoe UI", 8), bg=p["card_bg"], fg=p["text_primary"], insertbackground=p["text_primary"], relief="flat", width=14)
        self.ent_custom_name.pack(side="left", ipady=2, padx=(0, 4))
        self.ent_custom_state = tk.Entry(c2, font=("Segoe UI", 8), bg=p["card_bg"], fg=p["text_primary"], insertbackground=p["text_primary"], relief="flat", width=12)
        self.ent_custom_state.insert(0, "In Game")
        self.ent_custom_state.pack(side="left", ipady=2, padx=(0, 4))
        self.ent_custom_icon = tk.Entry(c2, font=("Segoe UI", 8), bg=p["card_bg"], fg=p["text_primary"], insertbackground=p["text_primary"], relief="flat")
        self.ent_custom_icon.pack(side="left", fill="x", expand=True, ipady=2, padx=(0, 4))
        tk.Button(c2, text="+ Save", command=app._add_custom_exe_inline, font=("Segoe UI", 7, "bold"), bg=p["card_bg"], fg=p["status_ok"], relief="flat", cursor="hand2", padx=6, pady=1).pack(side="right")
        self.custom_apps_list_frame = tk.Frame(cu_card, bg=p["border_dark"])
        self.custom_apps_list_frame.pack(fill="x")
        self.render_custom_apps()

        tk.Label(self.settings_inner, text="8. ACCOUNT & PRIVACY", font=("Segoe UI", 8, "bold"), fg=p["status_warn"], bg=p["card_bg"], anchor="w").pack(fill="x", pady=(0, 2))
        priv_card = tk.Frame(self.settings_inner, bg=p["border_dark"], highlightbackground=p["border_light"], highlightthickness=1, padx=9, pady=6)
        priv_card.pack(fill="x", pady=(0, 6))
        tk.Button(
            priv_card, text="↺ Reset Account Settings", command=app._reset_account_settings_action,
            font=("Segoe UI", 8, "bold"), bg=p["card_bg"], fg=p["status_err"], relief="flat", cursor="hand2", padx=10, pady=3,
        ).pack(anchor="w")

        self.settings_inner.update_idletasks()
        self.settings_canvas.config(scrollregion=self.settings_canvas.bbox("all"))

    def switch_tab(self, tab_key):
        alias = {
            "integrations": "accounts",
            "detectors": "settings",
            "library": "gamehub",
            "steam": "gamehub",
            "launchers": "gamehub",
            "soryu": "media",
            "music": "media",
            "video": "shikinami",
            "watching": "shikinami",
            "shiki": "shikinami",
        }
        key = alias.get(tab_key, tab_key)
        if key not in ("dashboard", "gamehub", "friends", "media", "shikinami", "accounts", "settings"):
            key = "dashboard"
        self.current_tab = key
        p = LEGACY_PAL
        for k, b in self._tab_btns.items():
            b.configure(
                bg=p["border_dark"] if k == key else p["card_bg"],
                fg=p["status_ok"] if k == key else p["text_muted"],
            )
        for frame in (
            self.tab_dashboard, self.tab_gamehub, self.tab_friends,
            self.tab_media, self.tab_shikinami, self.tab_accounts, self.tab_settings,
        ):
            frame.pack_forget()
        target = getattr(self, f"tab_{key}")
        target.pack(fill="both", expand=True)
        if key == "gamehub":
            self.render_games()
        elif key == "friends":
            self.render_friends()
        elif key == "accounts":
            self.accounts_inner.update_idletasks()
            self.accounts_canvas.config(scrollregion=self.accounts_canvas.bbox("all"))
        elif key == "settings":
            self.render_custom_apps()
            self.settings_inner.update_idletasks()
            self.settings_canvas.config(scrollregion=self.settings_canvas.bbox("all"))

    def scroll_wheel(self, delta):
        try:
            units = int(-1 * (delta / 120))
            if self.current_tab == "friends":
                self.friends_canvas.yview_scroll(units, "units")
            elif self.current_tab == "gamehub":
                self.steam_canvas.yview_scroll(units, "units")
            elif self.current_tab == "accounts":
                self.accounts_canvas.yview_scroll(units, "units")
            elif self.current_tab == "settings":
                self.settings_canvas.yview_scroll(units, "units")
        except Exception:
            pass

    def set_preview_thumb(self, tk_img):
        if hasattr(self, "lbl_rpc_thumb"):
            self.lbl_rpc_thumb.configure(image=tk_img)

    def clear_account_inputs(self):
        for ent in self._ent_acc_input.values():
            try:
                ent.delete(0, "end")
            except Exception:
                pass

    def get_account_input(self, plat):
        ent = self._ent_acc_input.get(plat)
        return ent.get().strip() if ent is not None else ""

    def clear_account_input(self, plat):
        ent = self._ent_acc_input.get(plat)
        if ent is not None:
            ent.delete(0, "end")

    def set_psn_input(self, value):
        ent = self._ent_acc_input.get("psn")
        if ent is not None:
            ent.delete(0, "end")
            ent.insert(0, value)

    def set_account_badge(self, plat, text, fg_key="status_warn"):
        lbl = self._lbl_acc_status.get(plat)
        if lbl is not None:
            lbl.configure(text=text, fg=LEGACY_PAL.get(fg_key, LEGACY_PAL["text_muted"]))

    def get_console_override(self):
        return self.ent_console_override.get().strip()

    def clear_console_override(self):
        self.ent_console_override.delete(0, "end")

    def get_custom_inline_fields(self):
        return (
            self.ent_custom_exe.get().strip(),
            self.ent_custom_name.get().strip(),
            self.ent_custom_state.get().strip() or "In Game",
            self.ent_custom_icon.get().strip(),
        )

    def set_custom_inline_exe(self, path, auto_name=""):
        self.ent_custom_exe.delete(0, "end")
        self.ent_custom_exe.insert(0, path)
        if auto_name and not self.ent_custom_name.get().strip():
            self.ent_custom_name.insert(0, auto_name)

    def clear_custom_inline_fields(self):
        self.ent_custom_exe.delete(0, "end")
        self.ent_custom_name.delete(0, "end")
        self.ent_custom_icon.delete(0, "end")

    def set_gsi_button_text(self, text):
        self.btn_install_gsi.configure(text=text)

    def set_update_status(self, text):
        if hasattr(self, "btn_hdr_update"):
            self.btn_hdr_update.configure(text=text)
            if not self.btn_hdr_update.winfo_ismapped():
                self.btn_hdr_update.pack(side="right", padx=(0, 8))

    def render_custom_apps(self):
        p = LEGACY_PAL
        for child in self.custom_apps_list_frame.winfo_children():
            child.destroy()
        apps = CFG.get_custom_apps()
        if not apps:
            tk.Label(self.custom_apps_list_frame, text="No custom apps added yet.", font=("Segoe UI", 7), fg=p["text_muted"], bg=p["border_dark"], anchor="w").pack(fill="x")
        else:
            for item in apps:
                row = tk.Frame(self.custom_apps_list_frame, bg=p["card_bg"], padx=6, pady=3)
                row.pack(fill="x", pady=1)
                nm = item.get("name") or item.get("exe_name") or "Custom App"
                ex = item.get("exe_name") or os.path.basename(item.get("exe_path", ""))
                tk.Label(row, text=f"• {nm[:22]} ({ex[:16]})", font=("Segoe UI", 7, "bold"), fg=p["text_primary"], bg=p["card_bg"]).pack(side="left")
                tk.Button(row, text="✕", command=lambda k=ex: self.app._remove_custom_exe_action(k), font=("Segoe UI", 7, "bold"), bg=p["card_bg"], fg=p["status_err"], relief="flat", cursor="hand2", padx=4).pack(side="right")
        self.settings_inner.update_idletasks()
        self.settings_canvas.config(scrollregion=self.settings_canvas.bbox("all"))

    def render_games(self):
        p = LEGACY_PAL
        s = self.app.state
        for child in self.steam_inner.winfo_children():
            child.destroy()
        flt = self.gamehub_lib_filter
        entries = []
        if flt in ("all", "epic"):
            for g in s.epic_installed_games:
                is_fn = g["name"].lower() == "fortnite"
                entries.append(("epic", g["name"], "Epic", s.running if is_fn else (s.epic_game_running and s.epic_game_name == g["name"]), g))
        if flt in ("all", "custom"):
            for item in CFG.get_custom_apps():
                nm = item.get("name") or item.get("exe_name") or "Custom App"
                entries.append(("custom", nm, "Custom", s.custom_app_running and s.custom_app_name == nm, item))
        if flt in ("all", "gacha"):
            for g in s.gacha_installed_games:
                entries.append(("gacha", g["name"], "Gacha", s.gacha_running and s.gacha_game_name == g["name"], g))
        if flt in ("all", "steam"):
            for g in s.steam_installed_games:
                aid = g["appid"]
                entries.append(("steam", g["name"], f"Steam", s.steam_running and s.steam_appid == aid, g))
        if flt in ("all", "xbox"):
            for g in s.xbox_installed_games:
                entries.append(("xbox", g["name"], "Xbox", s.xbox_running and s.xbox_game_name == g["name"], g))
        if flt in ("all", "launchers"):
            for lbl, rflag, rname, glist in (
                ("Riot", s.riot_running, s.riot_game_name, s.riot_installed_games),
                ("EA", s.ea_running, s.ea_game_name, s.ea_installed_games),
                ("Ubi", s.ubisoft_running, s.ubisoft_game_name, s.ubisoft_installed_games),
                ("GOG", s.gog_running, s.gog_game_name, s.gog_installed_games),
                ("B.net", s.battlenet_running, s.battlenet_game_name, s.battlenet_installed_games),
            ):
                for g in glist:
                    entries.append(("launcher", g["name"], lbl, rflag and rname == g["name"], g))

        self.lbl_steam_lib_count.configure(text=f"GAMES ({len(entries)}):")
        if not entries:
            tk.Label(self.steam_inner, text="No games found for this filter.", font=("Segoe UI", 8), fg=p["text_muted"], bg=p["border_dark"], pady=24).pack(fill="x")
        else:
            for kind, name, badge, running, obj in entries:
                row_bg = p["card_bg"] if running else "#4F4B40"
                row = tk.Frame(self.steam_inner, bg=row_bg, padx=8, pady=4)
                row.pack(fill="x", pady=1, padx=2)
                tk.Label(row, text=("▶ " if running else "• ") + name[:26], font=("Segoe UI", 8, "bold"), fg=p["status_ok"] if running else p["text_primary"], bg=row_bg).pack(side="left")
                if kind == "steam":
                    aid = obj["appid"]
                    cmd = (lambda a=aid: threading.Thread(target=lambda: self.app.engine.steam.close_game(a), daemon=True).start()) if running else (lambda a=aid: threading.Thread(target=lambda: self.app.engine.steam.launch_game(a), daemon=True).start())
                    tk.Button(row, text="✕ Close" if running else "▶ Launch", command=cmd, font=("Segoe UI", 7, "bold"), bg=p["border_dark"], fg=p["status_err"] if running else p["status_ok"], relief="flat", cursor="hand2", padx=6).pack(side="right")
                elif kind == "epic":
                    if running:
                        tk.Label(row, text="★ RUNNING", font=("Segoe UI", 7, "bold"), fg=p["status_ok"], bg=row_bg).pack(side="right")
                    else:
                        tk.Button(row, text="▶ Launch", command=lambda ge=obj: threading.Thread(target=lambda: self.app.engine.epic.launch_game(ge), daemon=True).start(), font=("Segoe UI", 7, "bold"), bg=p["border_dark"], fg=p["status_ok"], relief="flat", cursor="hand2", padx=6).pack(side="right")
                elif kind == "custom":
                    ek = obj.get("exe_name") or os.path.basename(obj.get("exe_path", ""))
                    ep = obj.get("exe_path") or ""
                    tk.Button(row, text="✕", command=lambda k=ek: self.app._remove_custom_exe_action(k), font=("Segoe UI", 7, "bold"), bg=p["border_dark"], fg=p["status_err"], relief="flat", cursor="hand2", padx=4).pack(side="right", padx=(2, 0))
                    if running:
                        tk.Label(row, text="★ RUNNING", font=("Segoe UI", 7, "bold"), fg=p["status_ok"], bg=row_bg).pack(side="right")
                    elif ep and os.path.exists(ep):
                        tk.Button(row, text="▶ Launch", command=lambda d=ep: os.startfile(d), font=("Segoe UI", 7, "bold"), bg=p["border_dark"], fg=p["status_ok"], relief="flat", cursor="hand2", padx=6).pack(side="right")
                else:
                    gdir = obj.get("install_dir") or ""
                    if running:
                        tk.Label(row, text="★ RUNNING", font=("Segoe UI", 7, "bold"), fg=p["status_ok"], bg=row_bg).pack(side="right")
                    elif gdir and os.path.exists(gdir):
                        tk.Button(row, text="📂 Folder", command=lambda d=gdir: os.startfile(d), font=("Segoe UI", 7, "bold"), bg=p["border_dark"], fg=p["text_primary"], relief="flat", cursor="hand2", padx=6).pack(side="right")
                tk.Label(row, text=badge, font=("Segoe UI", 7), fg=p["text_muted"], bg=row_bg).pack(side="right", padx=(0, 6))
        self.steam_inner.update_idletasks()
        self.steam_canvas.config(scrollregion=self.steam_canvas.bbox("all"))

    def render_friends(self):
        p = LEGACY_PAL
        s = self.app.state
        for child in self.friends_inner.winfo_children():
            child.destroy()
        plat = self.friends_platform
        source_map = {
            "epic": s.friends_list,
            "steam": s.steam_friends,
            "roblox": s.roblox_friends,
            "xbox": s.xbox_friends,
            "discord": s.discord_friends,
            "riot": s.riot_friends,
            "ea": s.ea_friends,
            "ubisoft": s.ubisoft_friends,
            "gog": s.gog_friends,
            "battlenet": s.battlenet_friends,
        }
        items = list(source_map.get(plat) or [])
        if self.friends_filter_online:
            items = [f for f in items if f.get("online") or f.get("in_game") or f.get("in_party")]
        self.lbl_friends_hdr.configure(text=f"{plat.upper()} FRIENDS ({len(items)})")
        if not items:
            tk.Label(self.friends_inner, text="No friends to display for this platform/filter.", font=("Segoe UI", 8), fg=p["text_muted"], bg=p["border_dark"], pady=24).pack(fill="x")
        else:
            for f in items:
                active = bool(f.get("in_party") or f.get("in_game"))
                online = bool(f.get("online"))
                row_bg = p["card_bg"] if (active or online) else "#4F4B40"
                row = tk.Frame(self.friends_inner, bg=row_bg, padx=8, pady=4)
                row.pack(fill="x", pady=1, padx=2)
                tk.Label(row, text=str(f.get("name", ""))[:24], font=("Segoe UI", 8, "bold"), fg=p["status_ok"] if active else (p["text_primary"] if online else p["text_muted"]), bg=row_bg).pack(side="left")
                if f.get("tracked"):
                    tk.Button(row, text="✕", command=lambda fn=f["name"], pk=plat: self.app._remove_friend_action(pk, fn), font=("Segoe UI", 7, "bold"), bg=row_bg, fg=p["status_err"], relief="flat", cursor="hand2", padx=3).pack(side="right", padx=(4, 0))
                tk.Label(row, text=str(f.get("status") or ("Online" if online else "Offline"))[:22], font=("Segoe UI", 7), fg=p["status_ok"] if active else p["text_muted"], bg=row_bg).pack(side="right")
        self.friends_inner.update_idletasks()
        self.friends_canvas.config(scrollregion=self.friends_canvas.bbox("all"))

    def refresh(self):
        p = LEGACY_PAL
        s = self.app.state
        app = self.app
        store_managed = getattr(app.engine.updater, "STORE_MANAGED", False)
        if s.update_available and not store_managed:
            upd_txt = getattr(app.engine.updater, "status_text", "") or f"⚡ Updating v{s.update_version}"
            self.btn_hdr_update.configure(text=upd_txt[:22])
            self.btn_hdr_update.pack(side="right", padx=(0, 8))
        else:
            self.btn_hdr_update.pack_forget()

        if not s.active:
            self.lbl_discord.configure(text="● Discord: Paused", fg=p["status_warn"])
            self.lbl_ipc_status.configure(text="Discord IPC: Paused", fg=p["status_warn"])
        elif s.discord_ok:
            uname = s.discord_username or s.discord_display_name
            u_str = f" — @{uname}" if uname else ""
            self.lbl_discord.configure(text=f"● Discord: Connected{u_str}", fg=p["status_ok"])
            self.lbl_ipc_status.configure(text=f"Discord IPC: Connected{u_str}", fg=p["status_ok"])
        else:
            self.lbl_discord.configure(text="● Discord: Disconnected", fg=p["status_err"])
            self.lbl_ipc_status.configure(text="Discord IPC: Disconnected", fg=p["status_err"])

        prio_key = s.platform_priority if s.platform_priority in app.PRIORITY_ORDER else "auto"
        self.btn_priority.configure(text=f"Priority: {prio_key.upper()}")
        self.btn_pause.configure(text="Pause RPC" if s.active else "Resume RPC")
        self.lbl_rpc_thumb.configure(cursor="hand2" if app._current_media_click_url() else "")
        self.lbl_rpc_headline.configure(text=(s.rpc_headline or "Waiting for Game...")[:46])
        self.lbl_rpc_details.configure(text=(s.rpc_details or "")[:54])
        self.lbl_rpc_state.configure(text=(s.rpc_state or "")[:54])
        self.lbl_skin.configure(text=f"{s.skin_name[:22]} • Lv.{s.season_level}")

        if s.running:
            self.lbl_state.configure(text=f"{'In Match' if s.in_match else 'In Lobby'} • {s.timer_str('fortnite')}", fg=p["status_ok"])
        elif s.epic_game_running:
            self.lbl_state.configure(text=f"{s.epic_game_name[:20]} • {s.timer_str('fortnite')}", fg=p["status_ok"])
        else:
            self.lbl_state.configure(text="Ready" if s.fortnite_enabled else "Disabled", fg=p["text_muted"])

        self.lbl_mode.configure(text=f"{s.mode} ({s.party_size}/{s.party_max})")
        self.lbl_steam_dash.configure(text=f"{s.steam_game_name[:20]} • {s.timer_str('steam')}" if s.steam_running else ("Ready" if s.steam_enabled else "Disabled"), fg=p["status_ok"] if s.steam_running else p["text_muted"])
        self.lbl_roblox_dash.configure(text=f"{(s.roblox_game_name or 'Roblox')[:20]}" if s.roblox_running else ("Ready" if s.roblox_enabled else "Disabled"), fg=p["status_ok"] if s.roblox_running else p["text_muted"])
        if s.console_running and s.console_enabled:
            self.lbl_xbox_dash.configure(text=f"{s.console_platform or 'PS5'}: {(s.console_game_name or '')[:14]}", fg=p["status_ok"])
        elif s.xbox_running and s.xbox_enabled:
            self.lbl_xbox_dash.configure(text=f"{(s.xbox_game_name or 'Xbox')[:20]}", fg=p["status_ok"])
        else:
            self.lbl_xbox_dash.configure(text="Ready", fg=p["text_muted"])
        self.lbl_mc_dash.configure(text=f"{(s.minecraft_client_name or 'MC')[:20]}" if s.minecraft_running else ("Ready" if s.minecraft_enabled else "Disabled"), fg=p["status_ok"] if s.minecraft_running else p["text_muted"])
        self.lbl_medal_dash.configure(text=f"★ Locked #1 ({s.medal_reassertions})" if (s.medal_priority_enabled and (s.medal_running or s.active_platform() not in ("paused", "idle"))) else ("Armed" if s.medal_priority_enabled else "Off"), fg=p["status_ok"] if s.medal_priority_enabled else p["text_muted"])
        self.lbl_medal_pill.configure(text="★ Priority Guard: Active" if (s.medal_priority_enabled and s.medal_running) else ("● Priority Guard: Armed" if s.medal_priority_enabled else "○ Priority Guard: Off"), fg=p["status_ok"] if s.medal_priority_enabled else p["text_muted"])

        for pk in ("epic", "steam", "riot", "battlenet", "ea", "ubisoft", "gog", "xbox", "psn", "roblox", "minecraft"):
            lbl = self._lbl_acc_status.get(pk)
            if not lbl:
                continue
            if s.auth_pending.get(pk):
                lbl.configure(text="⏳ Waiting...", fg=p["status_warn"])
            else:
                hl = s.get_token_health(pk)
                summ = s.platform_account_summary(pk)
                if hl.get("status") in ("expired", "error"):
                    lbl.configure(text=f"⚠ {(hl.get('message') or 'Expired')[:26]}", fg=p["status_err"])
                elif summ:
                    lbl.configure(text=f"✓ {summ[:24]}", fg=p["status_ok"])
                else:
                    lbl.configure(text="Not Linked", fg=p["text_muted"])
        for gdef in GACHA_SUB_GAME_DEFS:
            gk = gdef["key"]
            lbl = self._lbl_acc_status.get(f"gacha_{gk}")
            if lbl:
                gs = s.gacha_game_summary(gk)
                lbl.configure(text=f"✓ {gs[:24]}" if gs else "Not Linked", fg=p["status_ok"] if gs else p["text_muted"])

        val_map = {
            "epic": s.epic_name,
            "steam": s.steam_id64,
            "battlenet": s.battlenet_battletag,
            "riot": s.riot_id,
            "roblox": s.roblox_user_name,
            "xbox": s.xbox_gamertag,
            "ea": s.ea_account_name,
            "ubisoft": s.ubisoft_username,
            "gog": s.gog_username,
            "minecraft": s.minecraft_username,
            "psn": s.psn_online_id,
        }
        for gdef in GACHA_SUB_GAME_DEFS:
            gk = gdef["key"]
            gp = s.gacha_profiles.get(gk) or {}
            val_map[f"gacha_{gk}"] = gp.get("uid") or gp.get("account_name") or ""
        try:
            focused = app.focus_get()
        except Exception:
            focused = None
        for pk, cur_val in val_map.items():
            ent = self._ent_acc_input.get(pk)
            if ent is not None and focused != ent and cur_val and not ent.get().strip():
                ent.insert(0, str(cur_val))

        for pk, pb in self._prio_btns.items():
            pb.configure(bg=p["card_bg"] if pk == prio_key else p["panel_bg"], fg=p["status_ok"] if pk == prio_key else p["text_muted"])
        self.btn_console_plat_pref.configure(text=f"Platform: {s.console_platform_pref or 'PS5'}")

        self.lbl_steam_profile.configure(text=f"Steam: {s.steam_user_name or 'Local Registry Mode'}")
        self.lbl_steam_tab_status.configure(text=f"● {s.steam_game_name[:18]}" if s.steam_running else "● STEAM STANDBY", fg=p["status_ok"] if s.steam_running else p["status_warn"])
        self.lbl_steam_active_detail.configure(text=f"Active Game: {s.steam_game_name}" if s.steam_running else "Active Game: None")
        self.lbl_dash_cfg_summary.configure(text=f"Priority: {prio_key.upper()} • Guard: {'ON' if s.medal_priority_enabled else 'OFF'}")

        for k, flag, active in (
            ("fortnite", s.fortnite_enabled, s.running or s.epic_game_running),
            ("steam", s.steam_enabled, s.steam_running),
            ("minecraft", s.minecraft_enabled, s.minecraft_running),
            ("gacha", s.gacha_enabled, s.gacha_running),
            ("riot", s.riot_enabled, s.riot_running),
            ("ea", s.ea_enabled, s.ea_running),
            ("ubisoft", s.ubisoft_enabled, s.ubisoft_running),
            ("gog", s.gog_enabled, s.gog_running),
            ("battlenet", s.battlenet_enabled, s.battlenet_running),
            ("roblox", s.roblox_enabled, s.roblox_running),
            ("xbox", s.xbox_enabled, s.xbox_running),
            ("console", s.console_enabled, s.console_running),
            ("custom_apps", s.custom_apps_enabled, s.custom_app_running),
        ):
            lbl = self._lbl_set_plat_status.get(k)
            if lbl:
                lbl.configure(text="★ Active" if (flag and active) else ("● Ready" if flag else "○ Off"), fg=p["status_ok"] if (flag and active) else (p["status_warn"] if flag else p["text_muted"]))

        for gdef in GACHA_SUB_GAME_DEFS:
            gk = gdef["key"]
            lbl = self._lbl_gacha_rows.get(gk)
            if lbl:
                on = s.gacha_enabled and bool(s.gacha_sub_enabled.get(gk, True))
                act = on and s.gacha_running and s.gacha_game_key == gk
                lbl.configure(text="★ Active" if act else ("● Ready" if on else "○ Off"), fg=p["status_ok"] if act else (p["status_warn"] if on else p["text_muted"]))

        for ck, en, act in (
            ("xbox_live", s.console_enabled and s.console_xbox_enabled, s.console_running and "xbox_api" in (s.console_source or "")),
            ("psn", s.console_enabled and s.console_psn_enabled, s.console_running and "psn_api" in (s.console_source or "")),
            ("remote_capture", s.console_enabled and s.console_remote_capture_enabled, s.console_running and (s.console_remote_active or s.console_capture_active)),
            ("gta_enrich", s.gta_enrich_enabled, bool(s.gta_location_text or s.gta_standalone_running)),
            ("gta_ocr", s.gta_enrich_enabled and s.gta_hud_ocr_enabled, bool(s.gta_hud_ocr_enabled and s.gta_location_text)),
            ("diva", s.diva_enabled, bool(s.diva_running)),
            ("diva_ocr", s.diva_enabled and s.diva_hud_ocr_enabled, bool(s.diva_running and s.diva_song_title)),
        ):
            lbl = self._lbl_console_rows.get(ck)
            if lbl:
                lbl.configure(text="★ Active" if act else ("● Ready" if en else "○ Off"), fg=p["status_ok"] if act else (p["status_warn"] if en else p["text_muted"]))

        if s.media_title:
            self.lbl_dash_music.configure(text=f"{'▶' if s.media_playing else '⏸'} {s.media_str()[:26]}", fg=p["status_ok"] if s.media_playing else p["status_warn"])
            self.lbl_media_app.configure(text=f"SOURCE: {s.media_app.upper()}")
            self.lbl_media_title.configure(text=s.media_title[:40])
            self.lbl_media_artist.configure(text=s.media_artist[:44] if s.media_artist else "—")
            if s.media_lyric_line and not s.media_lyric_line.startswith(("⏸", "—")):
                self.lbl_media_lyric.configure(text=f"♪ {s.media_lyric_line[:52]}")
            else:
                self.lbl_media_lyric.configure(text="")
            self.lbl_media_badge.configure(text="● PLAYING" if s.media_playing else "● PAUSED", fg=p["status_ok"] if s.media_playing else p["status_warn"])
        else:
            self.lbl_dash_music.configure(text="No Media Playing", fg=p["text_muted"])
            self.lbl_media_app.configure(text="SOURCE: NO MEDIA DETECTED")
            self.lbl_media_title.configure(text="Play a song on Spotify or YT Music")
            self.lbl_media_artist.configure(text="—")
            self.lbl_media_lyric.configure(text="")
            self.lbl_media_badge.configure(text="● IDLE", fg=p["text_muted"])

        if hasattr(self, "lbl_shiki_title"):
            if s.video_title:
                vsvc = (s.video_service or "VIDEO").upper()
                self.lbl_shiki_source.configure(text=f"SOURCE: {vsvc}")
                self.lbl_shiki_title.configure(text=s.video_title[:42])
                self.lbl_shiki_creator.configure(text=(s.video_creator or s.video_service or "—")[:46])
                self.lbl_shiki_badge.configure(
                    text="● WATCHING" if s.video_playing else "● PAUSED",
                    fg=p["status_ok"] if s.video_playing else p["status_warn"],
                )
            else:
                self.lbl_shiki_source.configure(text="SOURCE: NO VIDEO DETECTED")
                self.lbl_shiki_title.configure(text="Open Netflix, YouTube, or Twitch")
                self.lbl_shiki_creator.configure(text="—")
                self.lbl_shiki_badge.configure(text="● IDLE", fg=p["text_muted"])

        if hasattr(self, "btn_overlay_lock"):
            ov_locked = bool(self.app.v_overlay_locked.get())
            self.btn_overlay_lock.configure(
                text="🔓 Unlock" if ov_locked else "🔒 Lock",
                fg=p["status_warn"] if ov_locked else p["text_primary"],
            )

        self.tick()
        if self.current_tab == "gamehub":
            self.render_games()
        elif self.current_tab == "friends":
            self.render_friends()

    def tick(self):
        p = LEGACY_PAL
        s = self.app.state
        plat = s.active_platform()
        cur = self.app.engine.media_current_pos()
        vcur = self.app.engine.video_current_pos()
        if s.video_title:
            s.video_pos = vcur
        dur = max(0, int(getattr(s, "media_duration", 0) or 0))
        if plat not in ("paused", "idle"):
            self.lbl_rpc_timer.configure(text=f"⏱ {s.timer_str(plat)} elapsed", fg=p["status_ok"])
        elif s.watching_rpc_active:
            vdur = max(0, int(getattr(s, "video_duration", 0) or 0))
            dur_txt = self.app._fmt_sec(vdur) if vdur > 0 else "Live"
            self.lbl_rpc_timer.configure(text=f"📺 WATCHING • {self.app._fmt_sec(vcur)} / {dur_txt}", fg=p["status_ok"])
        elif s.listening_rpc_active:
            dur_txt = self.app._fmt_sec(dur) if dur > 0 else "Live"
            self.lbl_rpc_timer.configure(text=f"♪ LISTENING • {self.app._fmt_sec(cur)} / {dur_txt}", fg=p["status_ok"])
        else:
            self.lbl_rpc_timer.configure(text="● Standby Mode", fg=p["status_warn"])
        self.lbl_time_cur.configure(text=self.app._fmt_sec(cur))
        self.lbl_time_end.configure(text=self.app._fmt_sec(dur) if dur > 0 else "Live")
        self.prog_canvas.delete("all")
        w = max(10, self.prog_canvas.winfo_width())
        if s.media_title:
            denom = float(dur) if dur > 0 else 210.0
            ratio = min(1.0, (cur / denom) if dur > 0 else ((cur % 210) / 210.0))
            fill_w = max(2, int(w * ratio)) if cur > 0 else 0
            if fill_w > 0:
                self.prog_canvas.create_rectangle(0, 0, fill_w, 6, fill=p["status_ok"] if s.media_playing else p["status_warn"], outline="")

