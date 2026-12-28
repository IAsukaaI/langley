import os
import threading
import tkinter as tk
from core.config_manager import CFG, GACHA_SUB_GAME_DEFS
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


class DetectorsView(ScrollableView):
    def __init__(self, parent, app):
        super().__init__(parent, bg=THEME["bg_app"], padx=22, pady=18)
        self.app = app
        self._mc_expanded = False
        self._gacha_expanded = False
        self._row_badges = {}
        self._prio_btns = {}
        self._build()

    def _build(self):
        app = self.app
        bg = THEME["bg_app"]

        hdr = SectionHeader(
            self.body,
            "Detectors & OCR",
            "Configure console sync, opt-in HUD OCR, fullscreen focus debounce, and game networks",
            bg=bg,
        )
        hdr.pack(fill="x", pady=(0, 14))
        self.badge_total_rpc = StatusBadge(hdr.right, "13 / 13 On", "ok")
        self.badge_total_rpc.pack(side="left", padx=(0, 8))
        ActionButton(
            hdr.right,
            "Enable All",
            command=lambda: app._set_all_rpcs(True),
            variant="success",
            padx=10,
            pady=5,
        ).pack(side="left", padx=(0, 4))
        ActionButton(
            hdr.right,
            "All Off",
            command=lambda: app._set_all_rpcs(False),
            variant="secondary",
            padx=10,
            pady=5,
        ).pack(side="left")

        gta_card = Card(self.body, padx=16, pady=14)
        gta_card.pack(fill="x", pady=(0, 14))
        _, _, self.badge_console_master = gta_card.header(
            "GTA 6 / Console Location Enrichment",
            "Automatic Xbox Live richPresence passthrough and opt-in HUD OCR with 0% game/memory interaction",
            badge=("● 0% Ban Risk", "ok"),
        )

        self._add_toggle(
            gta_card,
            "console_master",
            "Master Switch: Hybrid Console Rich Presence",
            "Enables PS5, PS4, Xbox Series X|S, Xbox One, Remote Play, and Capture Card presence.",
            app.v_console_en,
            app._toggle_console_rpc,
        )
        self._add_toggle(
            gta_card,
            "xbox_live",
            "Xbox Live Console Sync + Automatic richPresence",
            "Polls your linked Xbox Live account every 18s for console titles, official art, and automatic richPresence location passthrough (e.g., Leonida / Vice City).",
            app.v_console_xbox_en,
            app._toggle_console_rpc,
        )
        self._add_toggle(
            gta_card,
            "psn",
            "PlayStation Network Sync (PS5 & PS4)",
            "Polls your linked PSN session in the background every 18s for active PS5 and PS4 games.",
            app.v_console_psn_en,
            app._toggle_console_rpc,
        )
        self._add_toggle(
            gta_card,
            "remote_capture",
            "Remote Play & Capture Card Detection (Zero-Account)",
            "Detects PS Remote Play, Xbox Streaming, Elgato 4K Capture Utility, and OBS console windows locally.",
            app.v_console_remote_en,
            app._toggle_console_rpc,
        )
        self._add_toggle(
            gta_card,
            "gta_enrich",
            "GTA 6 / V / FiveM Location & Session Detection",
            "Combines Xbox Live richPresence locations, Cfx.re FiveM server metadata, and Rockstar Launcher logs.",
            app.v_gta_enrich_en,
            app._toggle_console_rpc,
        )
        self._add_toggle(
            gta_card,
            "gta_ocr",
            "Opt-In HUD Location OCR (Capture Card / Remote Play / PS5)",
            "Off by default. Reads district text from HUD pixels every 4s using built-in Windows OCR. Zero game, driver, or memory interaction (0% ban risk).",
            app.v_gta_ocr_en,
            app._toggle_console_rpc,
            divider=True,
        )

        ov_wrap = tk.Frame(gta_card, bg=THEME["bg_surface"], pady=8)
        ov_wrap.pack(fill="x")
        ov_hdr = tk.Frame(ov_wrap, bg=THEME["bg_surface"])
        ov_hdr.pack(fill="x", pady=(0, 6))
        tk.Label(
            ov_hdr,
            text="Manual Console Game Override",
            font=FONTS["body_bold"],
            fg=THEME["text_primary"],
            bg=THEME["bg_surface"],
        ).pack(side="left")
        tk.Label(
            ov_hdr,
            text="Fallback for Capture Card / Remote Play users",
            font=FONTS["small"],
            fg=THEME["text_muted"],
            bg=THEME["bg_surface"],
        ).pack(side="left", padx=(8, 0))
        self.btn_console_plat_pref = ActionButton(
            ov_hdr,
            f"Platform: {app.state.console_platform_pref}",
            command=app._cycle_console_platform_pref,
            variant="secondary",
            padx=10,
            pady=3,
        )
        self.btn_console_plat_pref.pack(side="right")

        ov_row = tk.Frame(ov_wrap, bg=THEME["bg_surface"])
        ov_row.pack(fill="x")
        self.ent_console_override = TextInput(ov_row)
        if app.state.console_game_override:
            self.ent_console_override.insert(0, app.state.console_game_override)
        self.ent_console_override.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ActionButton(
            ov_row, "Apply", command=app._apply_console_override_action, variant="primary", padx=12, pady=5
        ).pack(side="left", padx=(0, 4))
        ActionButton(
            ov_row, "Clear", command=app._clear_console_override_action, variant="secondary", padx=10, pady=5
        ).pack(side="right")

        diva_card = Card(self.body, padx=16, pady=14)
        diva_card.pack(fill="x", pady=(0, 14))
        _, _, self.badge_diva = diva_card.header(
            "Hatsune Miku: Project DIVA Mega Mix+",
            "Song title, difficulty, live combo, and rhythm session summary via opt-in HUD OCR",
            badge=("● Ready", "warn"),
        )
        self._add_toggle(
            diva_card,
            "diva",
            "Enable Project DIVA Mega Mix+ Detector",
            "Detects DivaMegaMix.exe and Steam AppID 1761390 using the shared TTL process scanner.",
            app.v_diva_en,
            app._toggle_console_rpc,
        )
        self._add_toggle(
            diva_card,
            "diva_ocr",
            "Opt-In Song, Difficulty, Combo & Results OCR",
            "Off by default. Uses built-in Windows OCR every 2.5s to read Song Title, Difficulty (Easy–ExExtreme), live Combo, and post-song Clear Rank / Accuracy / Max Combo summary (0% memory interaction).",
            app.v_diva_ocr_en,
            app._toggle_console_rpc,
            divider=False,
        )
        self.lbl_diva_live = tk.Label(
            diva_card,
            text="",
            font=FONTS["small_bold"],
            fg=THEME["status_ok"],
            bg=THEME["status_ok_bg"],
            anchor="w",
            padx=10,
            pady=6,
        )

        focus_card = Card(self.body, padx=16, pady=14)
        focus_card.pack(fill="x", pady=(0, 14))
        _, _, self.badge_fs = focus_card.header(
            "Smart Auto-Pause & Presence Priority",
            "Keep your game status stable across Alt-Tabs and competing overlays",
            badge=("● On", "ok"),
        )
        self._add_toggle(
            focus_card,
            "smart_fs",
            "Smart Auto-Pause (Fullscreen / Gaming Focus)",
            "Locks your active fullscreen game across short Alt-Tabs with a 12-second grace window and debounces media changes for 4 seconds so brief browser flickers never overwrite your Discord status.",
            app.v_smart_fs,
            app._toggle_smart_fullscreen,
        )

        guard_row = tk.Frame(focus_card, bg=THEME["bg_surface"], pady=8)
        guard_row.pack(fill="x")
        g_left = tk.Frame(guard_row, bg=THEME["bg_surface"])
        g_left.pack(side="left", fill="x", expand=True, padx=(0, 12))
        g_title = tk.Frame(g_left, bg=THEME["bg_surface"])
        g_title.pack(fill="x")
        tk.Label(
            g_title,
            text="Universal Discord Priority Guard",
            font=FONTS["body_bold"],
            fg=THEME["text_primary"],
            bg=THEME["bg_surface"],
        ).pack(side="left")
        self.badge_guard_status = StatusBadge(g_title, "Armed", "warn")
        self.badge_guard_status.pack(side="left", padx=(8, 0))
        self.lbl_medal_detail = tk.Label(
            g_left,
            text="Keeps Lang!ley at #1 priority above native game RPCs, Medal.tv, Overwolf, GeForce Overlay, and Xbox Game Bar.",
            font=FONTS["small"],
            fg=THEME["text_muted"],
            bg=THEME["bg_surface"],
            anchor="w",
            justify="left",
            wraplength=460,
        )
        self.lbl_medal_detail.pack(fill="x", pady=(2, 0))

        g_right = tk.Frame(guard_row, bg=THEME["bg_surface"])
        g_right.pack(side="right")
        ActionButton(
            g_right,
            "⚡ Re-Assert",
            command=lambda: threading.Thread(target=app.engine.force_reassert_rpc, daemon=True).start(),
            variant="warning",
            padx=9,
            pady=4,
        ).pack(side="left", padx=(0, 10))
        from ui.widgets import ToggleSwitch
        ToggleSwitch(
            g_right,
            variable=app.v_medal_prio,
            command=app._toggle_medal_priority,
            bg=THEME["bg_surface"],
        ).pack(side="right")

        tk.Frame(focus_card, bg=THEME["border"], height=1).pack(fill="x", pady=(6, 10))

        prio_hdr = tk.Frame(focus_card, bg=THEME["bg_surface"])
        prio_hdr.pack(fill="x", pady=(0, 6))
        tk.Label(
            prio_hdr,
            text="Platform Priority Mode",
            font=FONTS["body_bold"],
            fg=THEME["text_primary"],
            bg=THEME["bg_surface"],
        ).pack(side="left")
        self.badge_prio_mode = StatusBadge(prio_hdr, "AUTO", "ok")
        self.badge_prio_mode.pack(side="right")

        prio_grid = tk.Frame(focus_card, bg=THEME["bg_surface"])
        prio_grid.pack(fill="x")
        prio_labels = {
            "auto": "AUTO", "fortnite": "Fortnite", "minecraft": "Minecraft",
            "gacha": "Gacha", "riot": "Riot", "ea": "EA", "ubisoft": "Ubisoft",
            "gog": "GOG", "battlenet": "Battle.net", "steam": "Steam",
            "roblox": "Roblox", "xbox": "Xbox", "console": "Console",
            "custom_apps": "Custom",
        }
        for idx, pk in enumerate(app.PRIORITY_ORDER):
            r, c = divmod(idx, 7)
            prio_grid.grid_columnconfigure(c, weight=1, uniform="pr")
            b = ActionButton(
                prio_grid,
                prio_labels.get(pk, pk.upper()),
                command=lambda k=pk: app._set_priority_mode(k),
                variant="secondary",
                padx=6,
                pady=4,
            )
            b.grid(row=r, column=c, sticky="ew", padx=2, pady=2)
            self._prio_btns[pk] = b

        net_card = Card(self.body, padx=16, pady=14)
        net_card.pack(fill="x", pady=(0, 14))
        net_card.header(
            "PC Game Networks",
            "Toggle which launchers and games Lang!ley broadcasts to Discord",
        )

        net_grid = tk.Frame(net_card, bg=THEME["bg_surface"])
        net_grid.pack(fill="x")
        net_grid.grid_columnconfigure(0, weight=1, uniform="net")
        net_grid.grid_columnconfigure(1, weight=1, uniform="net")

        network_defs = (
            ("fortnite", "Epic Games & Fortnite", app.v_fortnite_en, app._toggle_fortnite_rpc),
            ("steam", "Steam (incl. CS2 / Dota 2 GSI)", app.v_steam_en, app._toggle_steam_rpc),
            ("minecraft", "Minecraft (5 Clients)", app.v_mc_en, app._toggle_mc_rpc),
            ("gacha", f"HoYoPlay & Gacha ({len(GACHA_SUB_GAME_DEFS)} Titles)", app.v_gacha_en, app._toggle_gacha_rpc),
            ("riot", "Riot Games (VALORANT / LoL)", app.v_riot_en, app._toggle_launcher_rpc),
            ("battlenet", "Battle.net", app.v_battlenet_en, app._toggle_launcher_rpc),
            ("ea", "EA App", app.v_ea_en, app._toggle_launcher_rpc),
            ("ubisoft", "Ubisoft Connect", app.v_ubisoft_en, app._toggle_launcher_rpc),
            ("gog", "GOG Galaxy", app.v_gog_en, app._toggle_launcher_rpc),
            ("roblox", "Roblox", app.v_roblox_en, app._toggle_roblox_rpc),
            ("xbox", "Xbox / PC Game Pass", app.v_xbox_en, app._toggle_xbox_rpc),
            ("custom_apps", "Custom External .exe Apps", app.v_custom_en, app._toggle_custom_rpc),
        )
        from ui.widgets import ToggleSwitch
        for idx, (key, title, var, cmd) in enumerate(network_defs):
            r, c = divmod(idx, 2)
            cell = tk.Frame(net_grid, bg=THEME["bg_surface_alt"], padx=10, pady=7)
            cell.grid(
                row=r,
                column=c,
                sticky="nsew",
                padx=(0, 5) if c == 0 else (5, 0),
                pady=3,
            )
            left = tk.Frame(cell, bg=THEME["bg_surface_alt"])
            left.pack(side="left", fill="x", expand=True)
            tk.Label(
                left,
                text=title,
                font=FONTS["small_bold"],
                fg=THEME["text_primary"],
                bg=THEME["bg_surface_alt"],
                anchor="w",
            ).pack(side="left")
            b = StatusBadge(left, "Ready", "warn")
            b.pack(side="left", padx=(6, 0))
            self._row_badges[f"net_{key}"] = b
            ToggleSwitch(cell, variable=var, command=cmd, bg=THEME["bg_surface_alt"]).pack(side="right")

        sub_btns = tk.Frame(net_card, bg=THEME["bg_surface"])
        sub_btns.pack(fill="x", pady=(10, 0))
        self.btn_toggle_mc = ActionButton(
            sub_btns,
            "Minecraft Clients (5) ▾",
            command=self._toggle_mc_subs,
            variant="secondary",
            padx=10,
            pady=4,
        )
        self.btn_toggle_mc.pack(side="left", padx=(0, 6))
        self.btn_toggle_gacha_subs = ActionButton(
            sub_btns,
            f"Gacha Titles ({len(GACHA_SUB_GAME_DEFS)}) ▾",
            command=self._toggle_gacha_subs,
            variant="secondary",
            padx=10,
            pady=4,
        )
        self.btn_toggle_gacha_subs.pack(side="left")

        self._mc_frame = tk.Frame(net_card, bg=THEME["bg_surface"], pady=6)
        mc_defs = (
            ("lunar", "Lunar Client", app.v_mc_lunar),
            ("badlion", "Badlion Client", app.v_mc_badlion),
            ("feather", "Feather Client", app.v_mc_feather),
            ("labymod", "LabyMod 4", app.v_mc_labymod),
            ("prism_vanilla", "Prism / Vanilla Java & Bedrock", app.v_mc_prism),
        )
        for mkey, mtitle, mvar in mc_defs:
            ToggleRow(
                self._mc_frame,
                mtitle,
                f"Detect active {mtitle} game windows.",
                variable=mvar,
                command=app._toggle_mc_rpc,
                divider=False,
            ).pack(fill="x")

        self._gacha_frame = tk.Frame(net_card, bg=THEME["bg_surface"], pady=6)
        for gdef in GACHA_SUB_GAME_DEFS:
            gk = gdef["key"]
            ToggleRow(
                self._gacha_frame,
                f"{gdef['name']} ({gdef['publisher']})",
                gdef["tip"],
                variable=app.v_gacha_sub[gk],
                command=app._toggle_gacha_rpc,
                divider=False,
            ).pack(fill="x")

        custom_card = Card(self.body, padx=16, pady=14)
        custom_card.pack(fill="x")
        _, c_right = custom_card.header(
            "Custom External Applications (.exe)",
            "Add standalone games or tools to display on Discord while visible",
        )
        ActionButton(
            c_right,
            "+ Add via Dialog",
            command=app._show_add_custom_modal,
            variant="primary",
            padx=10,
            pady=4,
        ).pack(side="right")

        r1 = tk.Frame(custom_card, bg=THEME["bg_surface"])
        r1.pack(fill="x", pady=(0, 6))
        self.ent_custom_exe = TextInput(r1)
        self.ent_custom_exe.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ActionButton(
            r1, "Browse...", command=app._browse_custom_exe_inline, variant="secondary", padx=10, pady=4
        ).pack(side="right")

        r2 = tk.Frame(custom_card, bg=THEME["bg_surface"])
        r2.pack(fill="x", pady=(0, 6))
        tk.Label(r2, text="Name", font=FONTS["micro"], fg=THEME["text_muted"], bg=THEME["bg_surface"]).pack(
            side="left", padx=(0, 5)
        )
        self.ent_custom_name = TextInput(r2, width=18)
        self.ent_custom_name.pack(side="left", padx=(0, 10))
        tk.Label(r2, text="Status", font=FONTS["micro"], fg=THEME["text_muted"], bg=THEME["bg_surface"]).pack(
            side="left", padx=(0, 5)
        )
        self.ent_custom_state = TextInput(r2)
        self.ent_custom_state.insert(0, "In Game")
        self.ent_custom_state.pack(side="left", fill="x", expand=True, padx=(0, 10))
        tk.Label(r2, text="Icon URL", font=FONTS["micro"], fg=THEME["text_muted"], bg=THEME["bg_surface"]).pack(
            side="left", padx=(0, 5)
        )
        self.ent_custom_icon = TextInput(r2, width=18)
        self.ent_custom_icon.pack(side="left", padx=(0, 6))
        ActionButton(
            r2, "+ Save", command=app._add_custom_exe_inline, variant="success", padx=10, pady=4
        ).pack(side="right")

        self.custom_apps_list_frame = tk.Frame(custom_card, bg=THEME["bg_surface"])
        self.custom_apps_list_frame.pack(fill="x", pady=(4, 0))
        self.render_custom_apps()

    def _add_toggle(self, parent, key, title, desc, var, cmd, divider=True):
        row = ToggleRow(
            parent,
            title,
            desc,
            variable=var,
            command=cmd,
            badge=("Ready", "warn"),
            divider=divider,
        )
        row.pack(fill="x")
        if row.badge is not None:
            self._row_badges[key] = row.badge
        return row

    def _toggle_mc_subs(self):
        self._mc_expanded = not self._mc_expanded
        if self._mc_expanded:
            self._mc_frame.pack(fill="x", pady=(6, 0))
            self.btn_toggle_mc.configure(text="Minecraft Clients (5) ▴")
        else:
            self._mc_frame.pack_forget()
            self.btn_toggle_mc.configure(text="Minecraft Clients (5) ▾")
        self.update_scroll()

    def _toggle_gacha_subs(self):
        self._gacha_expanded = not self._gacha_expanded
        if self._gacha_expanded:
            self._gacha_frame.pack(fill="x", pady=(6, 0))
            self.btn_toggle_gacha_subs.configure(text=f"Gacha Titles ({len(GACHA_SUB_GAME_DEFS)}) ▴")
        else:
            self._gacha_frame.pack_forget()
            self.btn_toggle_gacha_subs.configure(text=f"Gacha Titles ({len(GACHA_SUB_GAME_DEFS)}) ▾")
        self.update_scroll()

    def clear_override_input(self):
        try:
            self.ent_console_override.delete(0, "end")
        except Exception:
            pass

    def render_custom_apps(self):
        for child in self.custom_apps_list_frame.winfo_children():
            child.destroy()
        apps = CFG.get_custom_apps()
        if not apps:
            tk.Label(
                self.custom_apps_list_frame,
                text="No custom external .exe apps added yet.",
                font=FONTS["small"],
                fg=THEME["text_muted"],
                bg=THEME["bg_surface"],
                anchor="w",
            ).pack(fill="x", pady=(2, 0))
        else:
            for item in apps:
                row = tk.Frame(
                    self.custom_apps_list_frame, bg=THEME["bg_surface_alt"], padx=10, pady=6
                )
                row.pack(fill="x", pady=2)
                nm = item.get("name") or item.get("exe_name") or "Custom App"
                ex = item.get("exe_name") or os.path.basename(item.get("exe_path", ""))
                st = item.get("state") or item.get("status_text") or "In Game"
                tk.Label(
                    row,
                    text=f"{nm}  •  {ex}",
                    font=FONTS["small_bold"],
                    fg=THEME["text_primary"],
                    bg=THEME["bg_surface_alt"],
                ).pack(side="left")
                tk.Label(
                    row,
                    text=st,
                    font=FONTS["small"],
                    fg=THEME["text_muted"],
                    bg=THEME["bg_surface_alt"],
                ).pack(side="left", padx=(10, 0))
                ActionButton(
                    row,
                    "Remove",
                    command=lambda k=ex: self.app._remove_custom_exe_action(k),
                    variant="danger",
                    padx=8,
                    pady=2,
                ).pack(side="right")
        self.update_scroll()

    def refresh(self):
        app = self.app
        s = app.state
        prio_key = s.platform_priority if s.platform_priority in app.PRIORITY_ORDER else "auto"

        enabled_total = sum(
            1
            for flag in (
                s.fortnite_enabled, s.minecraft_enabled, s.gacha_enabled,
                s.riot_enabled, s.ea_enabled, s.ubisoft_enabled, s.gog_enabled,
                s.battlenet_enabled, s.steam_enabled, s.roblox_enabled,
                s.xbox_enabled, s.console_enabled, s.custom_apps_enabled,
            )
            if flag
        )
        self.badge_total_rpc.set(
            f"{enabled_total} / 13 On", "ok" if enabled_total > 0 else "err"
        )

        layer_states = {
            "console_master": (s.console_enabled, s.console_running),
            "xbox_live": (s.console_enabled and s.console_xbox_enabled, s.console_running and "xbox_api" in (s.console_source or "")),
            "psn": (s.console_enabled and s.console_psn_enabled, s.console_running and "psn_api" in (s.console_source or "")),
            "remote_capture": (s.console_enabled and s.console_remote_capture_enabled, s.console_running and (s.console_remote_active or s.console_capture_active)),
            "gta_enrich": (s.gta_enrich_enabled, bool(s.gta_location_text or s.gta_standalone_running)),
            "gta_ocr": (s.gta_enrich_enabled and s.gta_hud_ocr_enabled, bool(s.gta_hud_ocr_enabled and s.gta_location_text)),
            "diva": (s.diva_enabled, bool(s.diva_running)),
            "diva_ocr": (s.diva_enabled and s.diva_hud_ocr_enabled, bool(s.diva_running and (s.diva_song_title or s.diva_summary_text))),
            "smart_fs": (s.smart_fullscreen_focus, bool(s.fullscreen_focus_active)),
        }
        for key, (enabled, active) in layer_states.items():
            b = self._row_badges.get(key)
            if not b:
                continue
            if not enabled:
                b.set("○ Off", "muted")
            elif active:
                b.set("★ Active", "ok")
            else:
                b.set("● Ready", "warn")

        if s.diva_running and s.diva_enabled:
            self.badge_diva.set("★ Playing", "ok")
            parts = [p for p in (s.diva_song_title, s.diva_difficulty, f"Combo {s.diva_combo}" if s.diva_combo else "", s.diva_summary_text) if p]
            txt = "  •  ".join(parts) if parts else "Hatsune Miku: Project DIVA Mega Mix+ running"
            self.lbl_diva_live.configure(text=f"♪  {txt}")
            if not self.lbl_diva_live.winfo_ismapped():
                self.lbl_diva_live.pack(fill="x", pady=(6, 0))
        else:
            self.badge_diva.set("● Ready" if s.diva_enabled else "○ Off", "warn" if s.diva_enabled else "muted")
            if self.lbl_diva_live.winfo_ismapped():
                self.lbl_diva_live.pack_forget()

        if not s.smart_fullscreen_focus:
            self.badge_fs.set("○ Off", "muted")
        elif s.fullscreen_focus_active:
            self.badge_fs.set("★ Focused", "ok")
        else:
            self.badge_fs.set("● On", "ok")

        plat_now = s.active_platform()
        is_game_active = plat_now not in ("paused", "idle")
        if not s.medal_priority_enabled:
            self.badge_guard_status.set("○ Off", "muted")
            self.lbl_medal_detail.configure(
                text="Priority Guard is off — native game RPCs or overlays may share your Discord status."
            )
        elif s.medal_running or is_game_active:
            self.badge_guard_status.set(f"★ Locked #1 ({s.medal_reassertions})", "ok")
            enc = "Clip recorder active" if s.medal_encoder_active else ("Overlay detected" if s.medal_running else "Top slot locked")
            self.lbl_medal_detail.configure(
                text=f"Active ({enc}) • Lang!ley is held above competing RPCs ({s.medal_reassertions} locks)."
            )
        else:
            self.badge_guard_status.set("● Armed", "warn")
            self.lbl_medal_detail.configure(
                text="Keeps Lang!ley at #1 priority above native game RPCs, Medal.tv, Overwolf, GeForce Overlay, and Xbox Game Bar."
            )

        self.badge_prio_mode.set(
            "AUTO" if prio_key == "auto" else f"OVERRIDE: {prio_key.upper()}",
            "ok" if prio_key == "auto" else "warn",
        )
        for pk, pb in self._prio_btns.items():
            pb.set_variant("primary" if pk == prio_key else "secondary")

        self.btn_console_plat_pref.configure(text=f"Platform: {s.console_platform_pref or 'PS5'}")

        net_states = {
            "fortnite": (s.fortnite_enabled, s.running or s.epic_game_running),
            "steam": (s.steam_enabled, s.steam_running),
            "minecraft": (s.minecraft_enabled, s.minecraft_running),
            "gacha": (s.gacha_enabled, s.gacha_running),
            "riot": (s.riot_enabled, s.riot_running),
            "battlenet": (s.battlenet_enabled, s.battlenet_running),
            "ea": (s.ea_enabled, s.ea_running),
            "ubisoft": (s.ubisoft_enabled, s.ubisoft_running),
            "gog": (s.gog_enabled, s.gog_running),
            "roblox": (s.roblox_enabled, s.roblox_running),
            "xbox": (s.xbox_enabled, s.xbox_running),
            "custom_apps": (s.custom_apps_enabled, s.custom_app_running),
        }
        for key, (en, run) in net_states.items():
            b = self._row_badges.get(f"net_{key}")
            if not b:
                continue
            if not en:
                b.set("Off", "muted")
            elif run:
                b.set("Active", "ok")
            else:
                b.set("Ready", "warn")

