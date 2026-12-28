import tkinter as tk
from core.config_manager import GACHA_SUB_GAME_DEFS
from ui.theme import THEME, FONTS
from ui.widgets import (
    ActionButton,
    Card,
    ScrollableView,
    SectionHeader,
    StatusBadge,
    TextInput,
    ToggleRow,
)
from ui.modals import ToolTip


class IntegrationsView(ScrollableView):
    PC_PLATFORMS = (
        ("epic", "Epic Games", "OAuth login for Epic Games Store titles, Fortnite telemetry & friends.", "Epic Name", "Login with Browser"),
        ("steam", "Steam", "OpenID 2.0 sign-in for profile, library & live CS2/Dota 2 stats.", "SteamID / URL", "Login with Browser"),
        ("riot", "Riot Games", "Auto-detect Riot ID (Name#TAG) from Riot Client or browser.", "Riot ID", "Login with Browser"),
        ("battlenet", "Battle.net", "Sync your BattleTag (Name#1234) and Battle.net friends.", "BattleTag", "Login with Browser"),
        ("ea", "EA App", "Detect your EA ID from EA App / Origin session data.", "EA ID", "Login with Browser"),
        ("ubisoft", "Ubisoft Connect", "Sync your Ubisoft Connect username from local session files.", "Ubisoft ID", "Login with Browser"),
        ("gog", "GOG Galaxy", "Detect your GOG Galaxy username from local DB or Registry.", "GOG User", "Login with Browser"),
        ("roblox", "Roblox", "Sync your @username, UserID & live experience metadata.", "User / URL", "Login with Browser"),
        ("minecraft", "Minecraft", "Detect IGN from Lunar, Badlion, Feather, Prism or Official.", "Minecraft IGN", "Login with Browser"),
    )

    def __init__(self, parent, app):
        super().__init__(parent, bg=THEME["bg_app"], padx=22, pady=18)
        self.app = app
        self.badges = {}
        self.err_labels = {}
        self.inputs = {}
        self.browser_btns = {}
        self._gacha_expanded = False
        self._build()

    def _build(self):
        app = self.app
        bg = THEME["bg_app"]

        hdr = SectionHeader(
            self.body,
            "Integrations",
            "Connect console networks, PC launchers, and media playback",
            bg=bg,
        )
        hdr.pack(fill="x", pady=(0, 14))
        btn_reset = ActionButton(
            hdr.right,
            "↺ Reset Accounts",
            command=app._reset_account_settings_action,
            variant="danger",
            padx=12,
            pady=6,
        )
        btn_reset.pack(side="right")
        ToolTip(btn_reset, "Clears all stored tokens, cookies, and linked accounts from local config.", THEME)

        tk.Label(
            self.body,
            text="Console & Cloud Accounts",
            font=FONTS["card_title"],
            fg=THEME["text_primary"],
            bg=bg,
            anchor="w",
        ).pack(fill="x", pady=(0, 8))

        con_grid = tk.Frame(self.body, bg=bg)
        con_grid.pack(fill="x", pady=(0, 16))
        con_grid.grid_columnconfigure(0, weight=1, uniform="con")
        con_grid.grid_columnconfigure(1, weight=1, uniform="con")

        self._build_xbox_card(con_grid, 0)
        self._build_psn_card(con_grid, 1)

        media_card = Card(self.body, padx=16, pady=14)
        media_card.pack(fill="x", pady=(0, 16))
        _, m_right, self.badge_media = media_card.header(
            "Sor!yu — Music & Synced Lyrics",
            "Live playback detection, synced lyrics & Discord Listening RPC",
            badge=("● Idle", "muted"),
        )
        ActionButton(
            m_right,
            "Open Sor!yu Tab →",
            command=lambda: app._switch_tab("soryu"),
            variant="primary",
            padx=10,
            pady=4,
        ).pack(side="right", padx=(8, 0))
        now_box = tk.Frame(
            media_card,
            bg=THEME["bg_input"],
            highlightbackground=THEME["border"],
            highlightthickness=1,
            padx=14,
            pady=10,
        )
        now_box.pack(fill="x", pady=(0, 10))
        self.lbl_media_source = tk.Label(
            now_box,
            text="SOURCE: NO MEDIA DETECTED",
            font=FONTS["micro"],
            fg=THEME["accent_text"],
            bg=THEME["bg_input"],
            anchor="w",
        )
        self.lbl_media_source.pack(fill="x")
        self.lbl_media_title = tk.Label(
            now_box,
            text="Play a song on Spotify, YT Music or your browser",
            font=FONTS["card_title"],
            fg=THEME["text_primary"],
            bg=THEME["bg_input"],
            anchor="w",
        )
        self.lbl_media_title.pack(fill="x", pady=(3, 1))
        self.lbl_media_artist = tk.Label(
            now_box,
            text="—",
            font=FONTS["small"],
            fg=THEME["text_muted"],
            bg=THEME["bg_input"],
            anchor="w",
        )
        self.lbl_media_artist.pack(fill="x")

        prog_wrap = tk.Frame(now_box, bg=THEME["bg_input"])
        prog_wrap.pack(fill="x", pady=(8, 0))
        self.lbl_time_cur = tk.Label(
            prog_wrap, text="00:00", font=FONTS["micro"], fg=THEME["text_muted"], bg=THEME["bg_input"]
        )
        self.lbl_time_cur.pack(side="left")
        self.prog_canvas = tk.Canvas(
            prog_wrap, height=5, bg=THEME["bg_surface_alt"], highlightthickness=0
        )
        self.prog_canvas.pack(side="left", fill="x", expand=True, padx=8)
        self.lbl_time_end = tk.Label(
            prog_wrap, text="—", font=FONTS["micro"], fg=THEME["text_muted"], bg=THEME["bg_input"]
        )
        self.lbl_time_end.pack(side="right")

        ctrl_row = tk.Frame(media_card, bg=THEME["bg_surface"])
        ctrl_row.pack(fill="x", pady=(0, 8))
        for txt, cmd in (
            ("⏮ Previous", app.engine.media_prev_track),
            ("⏯ Play / Pause", app.engine.media_play_pause),
            ("⏭ Next Track", app.engine.media_next_track),
        ):
            ActionButton(ctrl_row, txt, command=cmd, variant="secondary", padx=14, pady=6).pack(
                side="left", fill="x", expand=True, padx=3
            )

        ToggleRow(
            media_card,
            "Show the Music you listen to while in Game in RPC",
            "Appends the current song title to your Discord game activity.",
            variable=app.v_music_ingame_rpc,
            command=app._toggle_music_lyrics_rpc,
        ).pack(fill="x")
        ToggleRow(
            media_card,
            "Show the Lyrics you're listening to while in Game in RPC",
            "Appends the live synced lyric line to your Discord game activity.",
            variable=app.v_lyrics_ingame_rpc,
            command=app._toggle_music_lyrics_rpc,
        ).pack(fill="x")
        ToggleRow(
            media_card,
            "Show the Music you listen to in RPC",
            "Displays a Discord Listening status even when you are not in a game.",
            variable=app.v_music_rpc,
            command=app._toggle_music_lyrics_rpc,
        ).pack(fill="x")
        ToggleRow(
            media_card,
            "Show the Lyrics you listen to in RPC",
            "Shows live synced lyrics in your Discord Listening status when not in a game.",
            variable=app.v_lyrics_rpc,
            command=app._toggle_music_lyrics_rpc,
            divider=False,
        ).pack(fill="x")

        tk.Label(
            self.body,
            text="PC Launchers & Platforms",
            font=FONTS["card_title"],
            fg=THEME["text_primary"],
            bg=bg,
            anchor="w",
        ).pack(fill="x", pady=(0, 8))

        pc_grid = tk.Frame(self.body, bg=bg)
        pc_grid.pack(fill="x", pady=(0, 16))
        pc_grid.grid_columnconfigure(0, weight=1, uniform="pc")
        pc_grid.grid_columnconfigure(1, weight=1, uniform="pc")

        for idx, (pkey, title, desc, inp_lbl, btn_txt) in enumerate(self.PC_PLATFORMS):
            r, c = divmod(idx, 2)
            self._build_account_card(
                pc_grid, r, c, pkey, title, desc, inp_lbl, btn_txt
            )

        gacha_hdr = tk.Frame(self.body, bg=bg)
        gacha_hdr.pack(fill="x", pady=(0, 8))
        tk.Label(
            gacha_hdr,
            text=f"HoYoPlay & Gacha Accounts ({len(GACHA_SUB_GAME_DEFS)} Titles)",
            font=FONTS["card_title"],
            fg=THEME["text_primary"],
            bg=bg,
        ).pack(side="left")
        self.btn_toggle_gacha = ActionButton(
            gacha_hdr,
            "Show Gacha Accounts ▾",
            command=self._toggle_gacha_section,
            variant="secondary",
            padx=10,
            pady=4,
        )
        self.btn_toggle_gacha.pack(side="right")

        self._gacha_container = tk.Frame(self.body, bg=bg)
        self._gacha_container.grid_columnconfigure(0, weight=1, uniform="gc")
        self._gacha_container.grid_columnconfigure(1, weight=1, uniform="gc")
        for idx, gdef in enumerate(GACHA_SUB_GAME_DEFS):
            gkey = gdef["key"]
            plat_key = f"gacha_{gkey}"
            r, c = divmod(idx, 2)
            self._build_account_card(
                self._gacha_container,
                r,
                c,
                plat_key,
                gdef["name"],
                f"{gdef['publisher']} • Portal login, local sync or UID ({gdef['level_prefix']})",
                "UID / Profile",
                "Browser Login",
            )

    def _toggle_gacha_section(self):
        self._gacha_expanded = not self._gacha_expanded
        if self._gacha_expanded:
            self._gacha_container.pack(fill="x", pady=(0, 8))
            self.btn_toggle_gacha.configure(text="Hide Gacha Accounts ▴")
        else:
            self._gacha_container.pack_forget()
            self.btn_toggle_gacha.configure(text="Show Gacha Accounts ▾")
        self.update_scroll()

    def _build_xbox_card(self, parent, col):
        app = self.app
        card = Card(parent, border=THEME["border_strong"], padx=16, pady=14)
        card.grid(row=0, column=col, sticky="nsew", padx=(0, 7))

        top = tk.Frame(card, bg=THEME["bg_surface"])
        top.pack(fill="x")
        tk.Label(
            top, text="Xbox Live", font=FONTS["card_title"], fg=THEME["text_primary"], bg=THEME["bg_surface"]
        ).pack(side="left")
        badge = StatusBadge(top, "Not Linked", "muted")
        badge.pack(side="right")
        self.badges["xbox"] = badge

        tk.Label(
            card,
            text="Links Xbox Series X|S, Xbox One, PC Game Pass & automatic richPresence location sync.",
            font=FONTS["small"],
            fg=THEME["text_muted"],
            bg=THEME["bg_surface"],
            anchor="w",
            justify="left",
            wraplength=290,
        ).pack(fill="x", pady=(4, 8))

        err_box = tk.Frame(card, bg=THEME["status_err_bg"], padx=8, pady=5)
        err_lbl = tk.Label(
            err_box,
            text="",
            font=FONTS["small"],
            fg=THEME["status_err"],
            bg=THEME["status_err_bg"],
            anchor="w",
            justify="left",
            wraplength=275,
        )
        err_lbl.pack(fill="x")
        self.err_labels["xbox"] = (err_box, err_lbl)

        btns = tk.Frame(card, bg=THEME["bg_surface"])
        btns.pack(fill="x", pady=(4, 8))
        b_login = ActionButton(
            btns,
            "Browser Login",
            command=lambda: app._browser_login_action("xbox"),
            variant="primary",
            padx=12,
            pady=5,
        )
        b_login.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.browser_btns["xbox"] = b_login
        ActionButton(
            btns,
            "Auto-Detect",
            command=lambda: app._auto_detect_account_action("xbox"),
            variant="secondary",
            padx=10,
            pady=5,
        ).pack(side="left", padx=(0, 5))
        ActionButton(
            btns,
            "Unlink",
            command=lambda: app._unlink_account_action("xbox"),
            variant="danger",
            padx=10,
            pady=5,
        ).pack(side="right")

        inp_row = tk.Frame(card, bg=THEME["bg_surface"])
        inp_row.pack(fill="x")
        ent = TextInput(inp_row)
        if app.state.xbox_gamertag:
            ent.insert(0, app.state.xbox_gamertag)
        ent.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.inputs["xbox"] = ent
        ActionButton(
            inp_row,
            "Save",
            command=lambda: app._manual_link_account_action("xbox"),
            variant="secondary",
            padx=10,
            pady=4,
        ).pack(side="right")

    def _build_psn_card(self, parent, col):
        app = self.app
        card = Card(parent, border=THEME["border_strong"], padx=16, pady=14)
        card.grid(row=0, column=col, sticky="nsew", padx=(7, 0))

        top = tk.Frame(card, bg=THEME["bg_surface"])
        top.pack(fill="x")
        tk.Label(
            top, text="PlayStation Network", font=FONTS["card_title"], fg=THEME["text_primary"], bg=THEME["bg_surface"]
        ).pack(side="left")
        badge = StatusBadge(top, "Not Linked", "muted")
        badge.pack(side="right")
        self.badges["psn"] = badge

        tk.Label(
            card,
            text="Links PS5 & PS4 presence via your 64-character npsso cookie or PSN Online ID.",
            font=FONTS["small"],
            fg=THEME["text_muted"],
            bg=THEME["bg_surface"],
            anchor="w",
            justify="left",
            wraplength=290,
        ).pack(fill="x", pady=(4, 8))

        err_box = tk.Frame(card, bg=THEME["status_err_bg"], padx=8, pady=5)
        err_lbl = tk.Label(
            err_box,
            text="",
            font=FONTS["small"],
            fg=THEME["status_err"],
            bg=THEME["status_err_bg"],
            anchor="w",
            justify="left",
            wraplength=275,
        )
        err_lbl.pack(fill="x")
        self.err_labels["psn"] = (err_box, err_lbl)

        btns = tk.Frame(card, bg=THEME["bg_surface"])
        btns.pack(fill="x", pady=(4, 8))
        b_login = ActionButton(
            btns,
            "Browser Login",
            command=lambda: app._browser_login_action("psn"),
            variant="primary",
            padx=12,
            pady=5,
        )
        b_login.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.browser_btns["psn"] = b_login
        ActionButton(
            btns,
            "Paste Token",
            command=app._paste_link_psn_action,
            variant="secondary",
            padx=10,
            pady=5,
        ).pack(side="left", padx=(0, 5))
        ActionButton(
            btns,
            "Unlink",
            command=lambda: app._unlink_account_action("psn"),
            variant="danger",
            padx=10,
            pady=5,
        ).pack(side="right")

        inp_row = tk.Frame(card, bg=THEME["bg_surface"])
        inp_row.pack(fill="x")
        ent = TextInput(inp_row)
        if app.state.psn_online_id:
            ent.insert(0, app.state.psn_online_id)
        ent.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.inputs["psn"] = ent
        ActionButton(
            inp_row,
            "Link PSN",
            command=lambda: app._manual_link_account_action("psn"),
            variant="secondary",
            padx=10,
            pady=4,
        ).pack(side="right")

    def _build_account_card(self, parent, row, col, plat_key, title, desc, inp_lbl, btn_txt):
        app = self.app
        card = Card(parent, padx=14, pady=12)
        card.grid(
            row=row,
            column=col,
            sticky="nsew",
            padx=(0, 6) if col == 0 else (6, 0),
            pady=(0, 10),
        )

        top = tk.Frame(card, bg=THEME["bg_surface"])
        top.pack(fill="x")
        tk.Label(
            top, text=title, font=FONTS["body_bold"], fg=THEME["text_primary"], bg=THEME["bg_surface"]
        ).pack(side="left")
        badge = StatusBadge(top, "Not Linked", "muted")
        badge.pack(side="right")
        self.badges[plat_key] = badge

        tk.Label(
            card,
            text=desc,
            font=FONTS["small"],
            fg=THEME["text_muted"],
            bg=THEME["bg_surface"],
            anchor="w",
            justify="left",
            wraplength=290,
        ).pack(fill="x", pady=(3, 7))

        err_box = tk.Frame(card, bg=THEME["status_err_bg"], padx=8, pady=4)
        err_lbl = tk.Label(
            err_box,
            text="",
            font=FONTS["small"],
            fg=THEME["status_err"],
            bg=THEME["status_err_bg"],
            anchor="w",
            justify="left",
            wraplength=275,
        )
        err_lbl.pack(fill="x")
        self.err_labels[plat_key] = (err_box, err_lbl)

        btns = tk.Frame(card, bg=THEME["bg_surface"])
        btns.pack(fill="x", pady=(2, 7))
        b_br = ActionButton(
            btns,
            btn_txt,
            command=lambda k=plat_key: app._browser_login_action(k),
            variant="primary" if plat_key in ("epic", "steam") else "secondary",
            padx=9,
            pady=4,
        )
        b_br.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.browser_btns[plat_key] = b_br

        ActionButton(
            btns,
            "Detect",
            command=lambda k=plat_key: app._auto_detect_account_action(k),
            variant="secondary",
            padx=8,
            pady=4,
        ).pack(side="left", padx=(0, 4))
        ActionButton(
            btns,
            "Unlink",
            command=lambda k=plat_key: app._unlink_account_action(k),
            variant="ghost",
            padx=8,
            pady=4,
        ).pack(side="right")

        inp_row = tk.Frame(card, bg=THEME["bg_surface"])
        inp_row.pack(fill="x")
        tk.Label(
            inp_row,
            text=inp_lbl,
            font=FONTS["micro"],
            fg=THEME["text_muted"],
            bg=THEME["bg_surface"],
        ).pack(side="left", padx=(0, 5))
        ent = TextInput(inp_row, font=FONTS["small"])
        ent.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.inputs[plat_key] = ent
        ActionButton(
            inp_row,
            "Save",
            command=lambda k=plat_key: app._manual_link_account_action(k),
            variant="secondary",
            padx=8,
            pady=3,
        ).pack(side="right")

    def clear_inputs(self):
        for ent in self.inputs.values():
            try:
                ent.delete(0, "end")
            except Exception:
                pass

    def set_psn_input(self, value):
        ent = self.inputs.get("psn")
        if ent is not None:
            ent.delete(0, "end")
            ent.insert(0, value)

    def _set_inline_feedback(self, plat_key, msg, variant="err"):
        pair = self.err_labels.get(plat_key)
        if not pair:
            return
        box, lbl = pair
        if msg:
            bg = THEME["status_err_bg"] if variant == "err" else THEME["status_warn_bg"]
            fg = THEME["status_err"] if variant == "err" else THEME["status_warn"]
            box.configure(bg=bg)
            lbl.configure(text=msg, fg=fg, bg=bg)
            if not box.winfo_ismapped():
                box.pack(fill="x", pady=(0, 6))
        else:
            if box.winfo_ismapped():
                box.pack_forget()

    def refresh(self):
        app = self.app
        s = app.state

        for plat_k in (
            "epic", "steam", "riot", "battlenet", "ea",
            "ubisoft", "gog", "xbox", "psn", "roblox", "minecraft",
        ):
            badge = self.badges.get(plat_k)
            if not badge:
                continue
            if s.auth_pending.get(plat_k):
                badge.set("⏳ Waiting for Browser...", "warn")
                self._set_inline_feedback(plat_k, "")
                continue

            health = s.get_token_health(plat_k)
            h_status = health.get("status", "")
            h_msg = health.get("message", "")
            summary = s.platform_account_summary(plat_k)

            if h_status in ("expired", "error"):
                badge.set("Token Expired – Re-link Required", "err")
                detail = h_msg or (
                    "Your npsso token expired or was rejected. Click Browser Login to refresh it."
                    if plat_k == "psn"
                    else "Session expired or invalid. Click Browser Login to re-link."
                )
                self._set_inline_feedback(plat_k, detail, "err")
            elif h_status == "warning":
                badge.set("⚠ Attention Needed", "warn")
                self._set_inline_feedback(plat_k, h_msg, "warn")
            elif summary:
                badge.set(f"● Connected ({summary[:20]})", "ok")
                self._set_inline_feedback(plat_k, "")
            else:
                badge.set("Not Linked", "muted")
                self._set_inline_feedback(plat_k, "")

        btn_epic = self.browser_btns.get("epic")
        if btn_epic:
            if s.auth_pending.get("epic"):
                btn_epic.configure(text="Opening Browser...")
            elif s.epic_ok and s.epic_name:
                btn_epic.configure(text=f"Re-Link ({s.epic_name[:12]})")
            else:
                btn_epic.configure(text="Login with Browser")

        installed_names = {g.get("name", "").lower() for g in (s.gacha_installed_games or [])}
        for gdef in GACHA_SUB_GAME_DEFS:
            gk = gdef["key"]
            pk = f"gacha_{gk}"
            badge = self.badges.get(pk)
            if not badge:
                continue
            if s.auth_pending.get(pk) or s.auth_pending.get("gacha"):
                badge.set("⏳ Waiting...", "warn")
            else:
                gs = s.gacha_game_summary(gk)
                if gs:
                    badge.set(f"● Linked ({gs[:18]})", "ok")
                else:
                    prof = s.gacha_profiles.get(gk, {})
                    if not prof.get("unlinked") and gdef["name"].lower() in installed_names:
                        badge.set("● Auto-Detect Ready", "warn")
                    else:
                        badge.set("Not Linked", "muted")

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
            inp = self.inputs.get(pk)
            if inp and focused != inp.entry and cur_val and not inp.get().strip():
                inp.insert(0, str(cur_val))

        if s.media_title:
            self.lbl_media_source.configure(text=f"SOURCE: {s.media_app.upper()}")
            self.lbl_media_title.configure(text=s.media_title[:56])
            sub = s.media_artist[:60] if s.media_artist else "Unknown Artist"
            if s.media_lyric_line and not s.media_lyric_line.startswith(("⏸", "—")):
                sub = f"{sub}  ·  ♪ {s.media_lyric_line[:44]}"
            self.lbl_media_artist.configure(text=sub)
            self.badge_media.set(
                "● PLAYING" if s.media_playing else "● PAUSED",
                "ok" if s.media_playing else "warn",
            )
        else:
            self.lbl_media_source.configure(text="SOURCE: NO MEDIA DETECTED")
            self.lbl_media_title.configure(text="Play a song on Spotify, YT Music or your browser")
            self.lbl_media_artist.configure(text="—")
            self.badge_media.set("● IDLE", "muted")

        self.tick()

    def tick(self):
        s = self.app.state
        cur = self.app.engine.media_current_pos()
        dur = max(0, int(getattr(s, "media_duration", 0) or 0))
        self.lbl_time_cur.configure(text=self.app._fmt_sec(cur))
        self.lbl_time_end.configure(text=self.app._fmt_sec(dur) if dur > 0 else ("Live" if s.media_title else "—"))
        self.prog_canvas.delete("all")
        w = max(10, self.prog_canvas.winfo_width())
        if s.media_title:
            denom = float(dur) if dur > 0 else 210.0
            ratio = min(1.0, (cur / denom) if dur > 0 else ((cur % 210) / 210.0))
            fill_w = max(2, int(w * ratio)) if cur > 0 else 0
            bar_col = THEME["accent"] if s.media_playing else THEME["status_warn"]
            if fill_w > 0:
                self.prog_canvas.create_rectangle(0, 0, fill_w, 5, fill=bar_col, outline="")

