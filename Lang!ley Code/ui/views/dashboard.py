import threading
import tkinter as tk
from ui.theme import THEME, FONTS
from ui.widgets import (
    ActionButton,
    Card,
    ScrollableView,
    StatusBadge,
    ToggleSwitch,
)
from ui.modals import ToolTip


class DashboardView(ScrollableView):
    def __init__(self, parent, app):
        super().__init__(parent, bg=THEME["bg_app"], padx=22, pady=18)
        self.app = app
        self._build()

    def _build(self):
        app = self.app
        bg = THEME["bg_app"]

        top_bar = tk.Frame(self.body, bg=bg)
        top_bar.pack(fill="x", pady=(0, 14))

        src_group = tk.Frame(top_bar, bg=bg)
        src_group.pack(side="left", fill="x", expand=True)

        title_row = tk.Frame(src_group, bg=bg)
        title_row.pack(fill="x")
        tk.Label(
            title_row,
            text="Dashboard",
            font=FONTS["heading"],
            fg=THEME["text_primary"],
            bg=bg,
        ).pack(side="left", padx=(0, 10))
        self.badge_source = StatusBadge(title_row, "● Idle", "muted")
        self.badge_source.pack(side="left")

        self.lbl_source_sub = tk.Label(
            src_group,
            text="Waiting for an active game, console session, or media playback",
            font=FONTS["small"],
            fg=THEME["text_muted"],
            bg=bg,
            anchor="w",
        )
        self.lbl_source_sub.pack(fill="x", pady=(2, 0))

        ctrl_group = tk.Frame(top_bar, bg=bg)
        ctrl_group.pack(side="right", anchor="center")

        self.badge_guard = StatusBadge(ctrl_group, "● Guard Armed", "warn")
        self.badge_guard.pack(side="left", padx=(0, 8))
        ToolTip(
            self.badge_guard,
            "Universal Discord Priority Guard keeps Lang!ley at #1 above native game RPCs and overlays.",
            THEME,
        )

        self.btn_priority = ActionButton(
            ctrl_group,
            "Priority: AUTO",
            command=app._cycle_priority,
            variant="secondary",
            padx=10,
            pady=6,
        )
        self.btn_priority.pack(side="left", padx=(0, 6))
        ToolTip(
            self.btn_priority,
            "Cycle which platform takes priority on Discord when multiple games are open.",
            THEME,
        )

        btn_refresh = ActionButton(
            ctrl_group,
            "↻ Refresh",
            command=lambda: threading.Thread(target=app.engine.rescan, daemon=True).start(),
            variant="secondary",
            padx=10,
            pady=6,
        )
        btn_refresh.pack(side="left", padx=(0, 6))

        self.btn_pause = ActionButton(
            ctrl_group,
            "Pause RPC",
            command=app._pause_action,
            variant="primary",
            padx=14,
            pady=6,
        )
        self.btn_pause.pack(side="left")

        preview_card = Card(
            self.body,
            bg=THEME["bg_discord"],
            border=THEME["border_discord"],
            padx=18,
            pady=16,
        )
        preview_card.pack(fill="x", pady=(0, 14))

        prev_hdr = tk.Frame(preview_card, bg=THEME["bg_discord"])
        prev_hdr.pack(fill="x", pady=(0, 12))
        tk.Label(
            prev_hdr,
            text="LIVE DISCORD RICH PRESENCE PREVIEW",
            font=FONTS["micro"],
            fg=THEME["text_muted"],
            bg=THEME["bg_discord"],
        ).pack(side="left")
        self.badge_preview_mode = StatusBadge(prev_hdr, "STANDBY", "muted")
        self.badge_preview_mode.pack(side="right")

        prev_body = tk.Frame(preview_card, bg=THEME["bg_discord"])
        prev_body.pack(fill="x")

        self.lbl_rpc_thumb = tk.Label(
            prev_body,
            image=app._tk_default_thumb,
            bg=THEME["bg_discord"],
            width=84,
            height=84,
        )
        self.lbl_rpc_thumb.pack(side="left", padx=(0, 16), anchor="n")
        self.lbl_rpc_thumb.bind("<Button-1>", app._open_current_media_url)

        info = tk.Frame(prev_body, bg=THEME["bg_discord"])
        info.pack(side="left", fill="both", expand=True)

        self.lbl_rpc_activity_kind = tk.Label(
            info,
            text="PLAYING A GAME",
            font=FONTS["micro"],
            fg=THEME["text_secondary"],
            bg=THEME["bg_discord"],
            anchor="w",
        )
        self.lbl_rpc_activity_kind.pack(fill="x")
        self.lbl_rpc_headline = tk.Label(
            info,
            text="Waiting for Game...",
            font=("Segoe UI", 12, "bold"),
            fg=THEME["text_primary"],
            bg=THEME["bg_discord"],
            anchor="w",
        )
        self.lbl_rpc_headline.pack(fill="x", pady=(2, 1))
        self.lbl_rpc_details = tk.Label(
            info,
            text="Launch Any Game or Launcher",
            font=FONTS["body"],
            fg=THEME["text_secondary"],
            bg=THEME["bg_discord"],
            anchor="w",
        )
        self.lbl_rpc_details.pack(fill="x")
        self.lbl_rpc_state = tk.Label(
            info,
            text="Idle in Background",
            font=FONTS["body"],
            fg=THEME["text_muted"],
            bg=THEME["bg_discord"],
            anchor="w",
        )
        self.lbl_rpc_state.pack(fill="x")
        self.lbl_rpc_timer = tk.Label(
            info,
            text="● Standby Mode",
            font=FONTS["small_bold"],
            fg=THEME["status_ok"],
            bg=THEME["bg_discord"],
            anchor="w",
        )
        self.lbl_rpc_timer.pack(fill="x", pady=(4, 0))

        btn_preview = tk.Frame(prev_body, bg=THEME["bg_discord"])
        btn_preview.pack(side="right", anchor="center", padx=(14, 0))
        for txt in ("Visit Developer Website", "Get Lang!ley"):
            pill = tk.Label(
                btn_preview,
                text=txt,
                font=FONTS["small_bold"],
                fg=THEME["text_secondary"],
                bg=THEME["bg_discord_btn"],
                padx=14,
                pady=6,
            )
            pill.pack(fill="x", pady=2)

        media_card = Card(self.body, padx=14, pady=10)
        media_card.pack(fill="x", pady=(0, 14))
        mrow = tk.Frame(media_card, bg=THEME["bg_surface"])
        mrow.pack(fill="x")

        m_left = tk.Frame(mrow, bg=THEME["bg_surface"])
        m_left.pack(side="left", fill="x", expand=True, padx=(0, 12))
        self.lbl_media_line = tk.Label(
            m_left,
            text="♪  No Media Playing",
            font=FONTS["body_bold"],
            fg=THEME["text_secondary"],
            bg=THEME["bg_surface"],
            anchor="w",
        )
        self.lbl_media_line.pack(fill="x")

        prog_row = tk.Frame(m_left, bg=THEME["bg_surface"])
        prog_row.pack(fill="x", pady=(4, 0))
        self.lbl_media_cur = tk.Label(
            prog_row,
            text="00:00",
            font=FONTS["micro"],
            fg=THEME["text_muted"],
            bg=THEME["bg_surface"],
        )
        self.lbl_media_cur.pack(side="left")
        self.media_prog = tk.Canvas(
            prog_row, height=4, bg=THEME["bg_surface_alt"], highlightthickness=0
        )
        self.media_prog.pack(side="left", fill="x", expand=True, padx=8)
        self.lbl_media_end = tk.Label(
            prog_row,
            text="—",
            font=FONTS["micro"],
            fg=THEME["text_muted"],
            bg=THEME["bg_surface"],
        )
        self.lbl_media_end.pack(side="right")

        m_ctrl = tk.Frame(mrow, bg=THEME["bg_surface"])
        m_ctrl.pack(side="right")
        for txt, cmd in (
            ("⏮", app.engine.media_prev_track),
            ("⏯", app.engine.media_play_pause),
            ("⏭", app.engine.media_next_track),
        ):
            ActionButton(
                m_ctrl, txt, command=cmd, variant="secondary", padx=9, pady=4
            ).pack(side="left", padx=2)
        ActionButton(
            m_ctrl, "Sor!yu →", command=lambda: app._switch_tab("soryu"), variant="primary", padx=10, pady=4
        ).pack(side="left", padx=(6, 0))
        ActionButton(
            m_ctrl, "Shiki!nami →", command=lambda: app._switch_tab("shikinami"), variant="secondary", padx=10, pady=4
        ).pack(side="left", padx=(4, 0))

        tk.Label(
            self.body,
            text="Active Modules",
            font=FONTS["card_title"],
            fg=THEME["text_primary"],
            bg=bg,
            anchor="w",
        ).pack(fill="x", pady=(0, 8))

        grid = tk.Frame(self.body, bg=bg)
        grid.pack(fill="x", pady=(0, 14))
        grid.grid_columnconfigure(0, weight=1, uniform="mod")
        grid.grid_columnconfigure(1, weight=1, uniform="mod")

        self._mod_badges = {}
        self._mod_subtitles = {}

        def _make_module_card(row, col, key, title, subtitle, nav_target, toggle_var=None, toggle_cmd=None, action_btn=None):
            c = Card(grid, padx=14, pady=12)
            c.grid(
                row=row,
                column=col,
                sticky="nsew",
                padx=(0, 6) if col == 0 else (6, 0),
                pady=(0, 10),
            )
            hdr = tk.Frame(c, bg=THEME["bg_surface"])
            hdr.pack(fill="x")
            tk.Label(
                hdr,
                text=title,
                font=FONTS["body_bold"],
                fg=THEME["text_primary"],
                bg=THEME["bg_surface"],
                anchor="w",
            ).pack(side="left")
            if toggle_var is not None:
                ToggleSwitch(
                    hdr, variable=toggle_var, command=toggle_cmd, bg=THEME["bg_surface"]
                ).pack(side="right")
            else:
                b = StatusBadge(hdr, "Ready", "muted")
                b.pack(side="right")
                self._mod_badges[key] = b

            sub = tk.Label(
                c,
                text=subtitle,
                font=FONTS["small"],
                fg=THEME["text_muted"],
                bg=THEME["bg_surface"],
                anchor="w",
                justify="left",
                wraplength=280,
            )
            sub.pack(fill="x", pady=(5, 8))
            self._mod_subtitles[key] = sub

            foot = tk.Frame(c, bg=THEME["bg_surface"])
            foot.pack(fill="x")
            if toggle_var is not None:
                b = StatusBadge(foot, "Ready", "muted")
                b.pack(side="left")
                self._mod_badges[key] = b
            if action_btn is not None:
                lbl_a, cmd_a = action_btn
                ActionButton(
                    foot, lbl_a, command=cmd_a, variant="secondary", padx=8, pady=3
                ).pack(side="right", padx=(6, 0))
            ActionButton(
                foot,
                "Configure →",
                command=lambda t=nav_target: app._switch_tab(t),
                variant="ghost",
                padx=8,
                pady=3,
            ).pack(side="right")

        _make_module_card(
            0, 0, "console",
            "Console Sync",
            "PS5, PS4, Xbox Series X|S, Remote Play & Capture",
            "detectors",
            toggle_var=app.v_console_en,
            toggle_cmd=app._toggle_console_rpc,
        )
        _make_module_card(
            0, 1, "diva",
            "Project DIVA OCR",
            "Mega Mix+ song, difficulty, combo & results HUD",
            "detectors",
            toggle_var=app.v_diva_ocr_en,
            toggle_cmd=app._toggle_console_rpc,
        )
        _make_module_card(
            1, 0, "gta",
            "GTA 6 / V Location",
            "Xbox richPresence, FiveM & opt-in HUD OCR",
            "detectors",
            toggle_var=app.v_gta_enrich_en,
            toggle_cmd=app._toggle_console_rpc,
        )
        _make_module_card(
            1, 1, "media_guard",
            "Sor!yu & Focus Guard",
            "Synced lyrics RPC + fullscreen Alt-Tab debounce",
            "soryu",
            toggle_var=app.v_smart_fs,
            toggle_cmd=app._toggle_smart_fullscreen,
        )
        _make_module_card(
            2, 0, "launchers",
            "PC Launchers & Stores",
            "Epic, Steam, Riot, EA, Ubisoft, GOG, Battle.net",
            "integrations",
        )
        _make_module_card(
            2, 1, "guard",
            "Discord Priority Guard",
            "Keeps Lang!ley #1 above overlays & native RPCs",
            "detectors",
            toggle_var=app.v_medal_prio,
            toggle_cmd=app._toggle_medal_priority,
            action_btn=(
                "⚡ Re-Assert",
                lambda: threading.Thread(target=app.engine.force_reassert_rpc, daemon=True).start(),
            ),
        )

        tel_card = Card(self.body, padx=16, pady=14)
        tel_card.pack(fill="x")
        tel_card.header(
            "Live Telemetry",
            "Real-time status across detected games and platforms",
        )
        tel_grid = tk.Frame(tel_card, bg=THEME["bg_surface"])
        tel_grid.pack(fill="x")
        tel_grid.grid_columnconfigure(0, weight=1, uniform="tel")
        tel_grid.grid_columnconfigure(1, weight=1, uniform="tel")

        self._tel_vals = {}
        rows = (
            (0, 0, "epic", "Epic Games / Fortnite"),
            (0, 1, "steam", "Steam"),
            (1, 0, "roblox", "Roblox"),
            (1, 1, "console", "Xbox / Consoles"),
            (2, 0, "launchers", "Launchers / Gacha / Custom"),
            (2, 1, "minecraft", "Minecraft Clients"),
        )
        for r, c, key, label in rows:
            cell = tk.Frame(tel_grid, bg=THEME["bg_surface_alt"], padx=10, pady=8)
            cell.grid(
                row=r,
                column=c,
                sticky="nsew",
                padx=(0, 5) if c == 0 else (5, 0),
                pady=4,
            )
            tk.Label(
                cell,
                text=label,
                font=FONTS["micro"],
                fg=THEME["text_muted"],
                bg=THEME["bg_surface_alt"],
                anchor="w",
            ).pack(fill="x")
            val_lbl = tk.Label(
                cell,
                text="Standby",
                font=FONTS["small_bold"],
                fg=THEME["text_secondary"],
                bg=THEME["bg_surface_alt"],
                anchor="w",
            )
            val_lbl.pack(fill="x", pady=(2, 0))
            self._tel_vals[key] = val_lbl

    def _source_label(self):
        s = self.app.state
        plat = s.active_platform()
        if plat == "paused":
            return "● Paused", "warn", "Presence hidden until you resume RPC"
        if plat == "console":
            cplat = (s.console_platform or s.console_platform_pref or "Console").strip()
            low = cplat.lower()
            if "ps5" in low:
                tag = "PS5"
            elif "ps4" in low:
                tag = "PS4"
            elif "xbox" in low:
                tag = "Xbox"
            else:
                tag = cplat
            return f"● {tag}", "ok", s.console_game_name or "Console game active"
        if plat == "xbox":
            return "● Xbox", "ok", s.xbox_game_name or "Xbox / PC Game Pass active"
        if plat != "idle":
            names = {
                "fortnite": "Fortnite" if s.running else (s.epic_game_name or "Epic Game"),
                "steam": s.steam_game_name or "Steam Game",
                "roblox": s.roblox_game_name or "Roblox",
                "minecraft": s.minecraft_client_name or "Minecraft",
                "gacha": s.gacha_game_name or "Gacha Game",
                "riot": s.riot_game_name or "Riot Game",
                "ea": s.ea_game_name or "EA Game",
                "ubisoft": s.ubisoft_game_name or "Ubisoft Game",
                "gog": s.gog_game_name or "GOG Game",
                "battlenet": s.battlenet_game_name or "Battle.net Game",
                "project_diva": "Project DIVA Mega Mix+",
                "custom_apps": s.custom_app_name or s.gta_standalone_name or "Custom App",
            }
            return "● PC", "ok", names.get(plat, "Active PC Game")
        if s.listening_rpc_active:
            return "● Listening", "accent", (s.rpc_details or s.media_str() or "Listening via Sor!yu")[:64]
        if s.watching_rpc_active:
            return "● Watching", "accent", (s.rpc_details or s.video_title or "Watching via Shiki!nami")[:64]
        if s.media_playing and s.media_title:
            return "● Media", "accent", s.media_str()[:64]
        if s.video_playing and s.video_title:
            return "● Video", "accent", f"{s.video_title} · {s.video_service or 'Video'}"[:64]
        return "● Idle", "muted", "Waiting for an active game, console session, or media playback"

    def refresh(self):
        app = self.app
        s = app.state
        prio_key = s.platform_priority if s.platform_priority in app.PRIORITY_ORDER else "auto"

        src_txt, src_var, src_sub = self._source_label()
        self.badge_source.set(src_txt, src_var)
        self.lbl_source_sub.configure(text=src_sub)
        self.btn_priority.configure(text=f"Priority: {prio_key.upper()}")
        self.btn_pause.configure(text="Pause RPC" if s.active else "Resume RPC")
        self.btn_pause.set_variant("secondary" if s.active else "primary")

        plat_now = s.active_platform()
        is_game_active = plat_now not in ("paused", "idle")
        if not s.medal_priority_enabled:
            self.badge_guard.set("○ Guard Off", "muted")
        elif s.medal_running or is_game_active:
            self.badge_guard.set(f"★ Locked #1 ({s.medal_reassertions})", "ok")
        else:
            self.badge_guard.set("● Guard Armed", "warn")

        if s.watching_rpc_active:
            act_kind = "WATCHING VIDEO"
        elif s.listening_rpc_active:
            act_kind = "LISTENING TO MUSIC"
        else:
            act_kind = "PLAYING A GAME"
        self.lbl_rpc_activity_kind.configure(text=act_kind)
        self.lbl_rpc_thumb.configure(cursor="hand2" if app._current_media_click_url() else "")
        self.lbl_rpc_headline.configure(text=(s.rpc_headline or "Waiting for Game...")[:56])
        self.lbl_rpc_details.configure(text=(s.rpc_details or "Launch Any Game or Launcher")[:72])
        self.lbl_rpc_state.configure(text=(s.rpc_state or "Idle in Background")[:72])
        if plat_now == "paused":
            self.badge_preview_mode.set("PAUSED", "warn")
        elif is_game_active:
            self.badge_preview_mode.set("LIVE", "ok")
        elif s.watching_rpc_active:
            self.badge_preview_mode.set("WATCHING", "accent")
        elif s.listening_rpc_active:
            self.badge_preview_mode.set("LISTENING", "accent")
        else:
            self.badge_preview_mode.set("STANDBY", "muted")

        if not s.console_enabled:
            self._mod_badges["console"].set("○ Off", "muted")
            self._mod_subtitles["console"].configure(text="Console presence disabled")
        elif s.console_running:
            cplat = s.console_platform or s.console_platform_pref or "Console"
            self._mod_badges["console"].set(f"★ {cplat}", "ok")
            self._mod_subtitles["console"].configure(text=s.console_game_name or "Active session")
        else:
            self._mod_badges["console"].set("● Ready", "warn")
            self._mod_subtitles["console"].configure(text="PS5, PS4, Xbox Series X|S, Remote Play & Capture")

        if not s.diva_enabled:
            self._mod_badges["diva"].set("○ Off", "muted")
            self._mod_subtitles["diva"].configure(text="Project DIVA detector disabled")
        elif s.diva_running:
            self._mod_badges["diva"].set("★ Active", "ok")
            self._mod_subtitles["diva"].configure(
                text=s.diva_song_title or s.diva_state_text or "Playing Mega Mix+"
            )
        elif s.diva_hud_ocr_enabled:
            self._mod_badges["diva"].set("● OCR Ready", "ok")
            self._mod_subtitles["diva"].configure(text="HUD OCR opt-in enabled (0% memory access)")
        else:
            self._mod_badges["diva"].set("● OCR Off", "muted")
            self._mod_subtitles["diva"].configure(text="Toggle on to read Song, Difficulty & Combo")

        if not s.gta_enrich_enabled:
            self._mod_badges["gta"].set("○ Off", "muted")
            self._mod_subtitles["gta"].configure(text="GTA location enrichment disabled")
        elif s.gta_location_text:
            self._mod_badges["gta"].set("★ Enriching", "ok")
            self._mod_subtitles["gta"].configure(text=s.gta_location_text[:52])
        elif s.gta_hud_ocr_enabled:
            self._mod_badges["gta"].set("● OCR Ready", "ok")
            self._mod_subtitles["gta"].configure(text="richPresence + FiveM + HUD OCR enabled")
        else:
            self._mod_badges["gta"].set("● Ready", "warn")
            self._mod_subtitles["gta"].configure(text="richPresence & FiveM active • HUD OCR off")

        if not s.smart_fullscreen_focus:
            self._mod_badges["media_guard"].set("○ Off", "muted")
            self._mod_subtitles["media_guard"].configure(text="Auto-pause disabled")
        elif s.fullscreen_focus_active:
            self._mod_badges["media_guard"].set("★ Focused", "ok")
            self._mod_subtitles["media_guard"].configure(text="Holding game RPC during Alt-Tab (12s grace)")
        else:
            self._mod_badges["media_guard"].set("● Armed", "ok")
            med_tag = "Music On" if (s.show_music_rpc or s.show_music_in_game_rpc) else "Music Off"
            lyr_tag = "Lyrics On" if (s.show_lyrics_rpc or s.show_lyrics_in_game_rpc) else "Lyrics Off"
            self._mod_subtitles["media_guard"].configure(text=f"Sor!yu: {med_tag} • {lyr_tag}")

        enabled_cnt = sum(
            1
            for flag in (
                s.fortnite_enabled, s.minecraft_enabled, s.gacha_enabled,
                s.riot_enabled, s.ea_enabled, s.ubisoft_enabled, s.gog_enabled,
                s.battlenet_enabled, s.steam_enabled, s.roblox_enabled,
                s.xbox_enabled, s.console_enabled, s.custom_apps_enabled,
            )
            if flag
        )
        self._mod_badges["launchers"].set(
            f"{enabled_cnt}/13 On",
            "ok" if enabled_cnt > 0 else "err",
        )
        linked_cnt = sum(
            1
            for pk in ("epic", "steam", "riot", "battlenet", "ea", "ubisoft", "gog", "xbox", "psn", "roblox", "minecraft")
            if s.platform_account_summary(pk)
        )
        self._mod_subtitles["launchers"].configure(
            text=f"{linked_cnt} accounts linked • Click Configure to manage"
        )

        if not s.medal_priority_enabled:
            self._mod_badges["guard"].set("○ Off", "muted")
        elif s.medal_running or is_game_active:
            self._mod_badges["guard"].set(f"★ #1 ({s.medal_reassertions})", "ok")
        else:
            self._mod_badges["guard"].set("● Armed", "warn")

        if not s.fortnite_enabled:
            self._tel_vals["epic"].configure(text="Disabled", fg=THEME["text_muted"])
        elif s.running:
            st = "In Match" if s.in_match else "In Lobby"
            self._tel_vals["epic"].configure(
                text=f"{st} • {s.mode} • {s.timer_str('fortnite')}", fg=THEME["status_ok"]
            )
        elif s.epic_game_running:
            self._tel_vals["epic"].configure(
                text=f"{s.epic_game_name[:28]} • {s.timer_str('fortnite')}", fg=THEME["status_ok"]
            )
        else:
            self._tel_vals["epic"].configure(
                text=f"Standby • {s.skin_name[:18]} (Lv.{s.season_level})",
                fg=THEME["text_secondary"],
            )

        if not s.steam_enabled:
            self._tel_vals["steam"].configure(text="Disabled", fg=THEME["text_muted"])
        elif s.diva_running and s.diva_enabled:
            self._tel_vals["steam"].configure(
                text=f"Project DIVA • {s.timer_str('project_diva')}", fg=THEME["status_ok"]
            )
        elif s.steam_running:
            self._tel_vals["steam"].configure(
                text=f"{s.steam_game_name[:26]} • {s.timer_str('steam')}", fg=THEME["status_ok"]
            )
        else:
            self._tel_vals["steam"].configure(text="Standby", fg=THEME["text_secondary"])

        if not s.roblox_enabled:
            self._tel_vals["roblox"].configure(text="Disabled", fg=THEME["text_muted"])
        elif s.roblox_running:
            self._tel_vals["roblox"].configure(
                text=f"{(s.roblox_game_name or 'Roblox')[:26]} • {s.timer_str('roblox')}",
                fg=THEME["status_ok"],
            )
        else:
            self._tel_vals["roblox"].configure(text="Standby", fg=THEME["text_secondary"])

        if s.console_running and s.console_enabled:
            cplat = s.console_platform or s.console_platform_pref or "PS5"
            self._tel_vals["console"].configure(
                text=f"{cplat}: {(s.console_game_name or 'Console')[:20]} • {s.timer_str('console')}",
                fg=THEME["status_ok"],
            )
        elif s.xbox_running and s.xbox_enabled:
            self._tel_vals["console"].configure(
                text=f"{(s.xbox_game_name or 'Xbox')[:26]} • {s.timer_str('xbox')}",
                fg=THEME["status_ok"],
            )
        else:
            self._tel_vals["console"].configure(
                text="Standby" if (s.console_enabled or s.xbox_enabled) else "Disabled",
                fg=THEME["text_secondary"] if (s.console_enabled or s.xbox_enabled) else THEME["text_muted"],
            )

        launcher_active = None
        for key, en, run, name in (
            ("gacha", s.gacha_enabled, s.gacha_running, s.gacha_game_name),
            ("riot", s.riot_enabled, s.riot_running, s.riot_game_name),
            ("ea", s.ea_enabled, s.ea_running, s.ea_game_name),
            ("ubisoft", s.ubisoft_enabled, s.ubisoft_running, s.ubisoft_game_name),
            ("gog", s.gog_enabled, s.gog_running, s.gog_game_name),
            ("battlenet", s.battlenet_enabled, s.battlenet_running, s.battlenet_game_name),
            ("custom_apps", s.custom_apps_enabled, s.custom_app_running, s.custom_app_name),
        ):
            if en and run:
                launcher_active = f"{(name or key)[:26]} • {s.timer_str(key)}"
                break
        if launcher_active:
            self._tel_vals["launchers"].configure(text=launcher_active, fg=THEME["status_ok"])
        else:
            self._tel_vals["launchers"].configure(text="Standby", fg=THEME["text_secondary"])

        if not s.minecraft_enabled:
            self._tel_vals["minecraft"].configure(text="Disabled", fg=THEME["text_muted"])
        elif s.minecraft_running:
            mc_t = f"{s.minecraft_client_name or 'Minecraft'} {s.minecraft_version or ''}".strip()
            self._tel_vals["minecraft"].configure(
                text=f"{mc_t[:26]} • {s.timer_str('minecraft')}", fg=THEME["status_ok"]
            )
        else:
            self._tel_vals["minecraft"].configure(text="Standby", fg=THEME["text_secondary"])

        self.tick()

    def tick(self):
        s = self.app.state
        plat = s.active_platform()
        cur = self.app.engine.media_current_pos()
        s.media_pos = cur
        vcur = self.app.engine.video_current_pos()
        if s.video_title:
            s.video_pos = vcur
        dur = max(0, int(getattr(s, "media_duration", 0) or 0))
        vdur = max(0, int(getattr(s, "video_duration", 0) or 0))
        if plat not in ("paused", "idle"):
            self.lbl_rpc_timer.configure(
                text=f"⏱  {s.timer_str(plat)} elapsed", fg=THEME["status_ok"]
            )
        elif plat == "paused":
            self.lbl_rpc_timer.configure(text="● Paused", fg=THEME["status_warn"])
        elif s.watching_rpc_active:
            dur_txt = self.app._fmt_sec(vdur) if vdur > 0 else "Live"
            self.lbl_rpc_timer.configure(
                text=f"📺  {self.app._fmt_sec(vcur)} / {dur_txt}", fg=THEME["accent_text"]
            )
        elif s.listening_rpc_active:
            dur_txt = self.app._fmt_sec(dur) if dur > 0 else "Live"
            self.lbl_rpc_timer.configure(
                text=f"♪  {self.app._fmt_sec(cur)} / {dur_txt}", fg=THEME["accent_text"]
            )
        else:
            self.lbl_rpc_timer.configure(text="● Standby Mode", fg=THEME["text_muted"])

        self.media_prog.delete("all")
        w = max(10, self.media_prog.winfo_width())
        if s.media_title:
            ico = "▶" if s.media_playing else "⏸"
            line_txt = f"{ico}  {s.media_str()[:52]}  •  {s.media_app}"
            if s.media_lyric_line and not s.media_lyric_line.startswith(("⏸", "—")):
                line_txt = f"{line_txt}  •  ♪ {s.media_lyric_line[:36]}"
            self.lbl_media_line.configure(
                text=line_txt,
                fg=THEME["text_primary"] if s.media_playing else THEME["status_warn"],
            )
            self.lbl_media_cur.configure(text=self.app._fmt_sec(cur))
            self.lbl_media_end.configure(text=self.app._fmt_sec(dur) if dur > 0 else "Live")
            denom = float(dur) if dur > 0 else 210.0
            ratio = min(1.0, (cur / denom) if dur > 0 else ((cur % 210) / 210.0))
            fill_w = max(2, int(w * ratio)) if cur > 0 else 0
            bar_col = THEME["accent"] if s.media_playing else THEME["status_warn"]
            if fill_w > 0:
                self.media_prog.create_rectangle(0, 0, fill_w, 4, fill=bar_col, outline="")
        elif s.video_title:
            ico = "▶" if s.video_playing else "⏸"
            vsvc = s.video_service or "Video"
            self.lbl_media_line.configure(
                text=f"{ico}  {s.video_title[:52]}  •  {vsvc}",
                fg=THEME["text_primary"] if s.video_playing else THEME["status_warn"],
            )
            self.lbl_media_cur.configure(text=self.app._fmt_sec(vcur))
            self.lbl_media_end.configure(text=self.app._fmt_sec(vdur) if vdur > 0 else "Live")
            if vdur > 0:
                ratio = min(1.0, vcur / float(vdur))
                fill_w = max(2, int(w * ratio)) if vcur > 0 else 0
                if fill_w > 0:
                    bar_col = THEME["accent"] if s.video_playing else THEME["status_warn"]
                    self.media_prog.create_rectangle(0, 0, fill_w, 4, fill=bar_col, outline="")
            elif s.video_playing:
                self.media_prog.create_rectangle(0, 0, w, 4, fill=THEME["status_err"], outline="")
        else:
            self.lbl_media_line.configure(
                text="♪  No Media or Video Playing", fg=THEME["text_muted"]
            )
            self.lbl_media_cur.configure(text="00:00")
            self.lbl_media_end.configure(text="—")

