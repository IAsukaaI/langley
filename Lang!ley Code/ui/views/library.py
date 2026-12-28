import os
import threading
import tkinter as tk
from core.config_manager import CFG, GSI_PORT
from ui.theme import THEME, FONTS
from ui.widgets import (
    ActionButton,
    Card,
    ScrollableView,
    SectionHeader,
    StatusBadge,
)


class LibraryView(ScrollableView):
    FILTERS = (
        ("all", "All"),
        ("epic", "Epic"),
        ("steam", "Steam"),
        ("xbox", "Xbox"),
        ("launchers", "Launchers"),
        ("gacha", "Gacha"),
        ("custom", "Custom"),
    )

    def __init__(self, parent, app):
        super().__init__(parent, bg=THEME["bg_app"], padx=22, pady=18)
        self.app = app
        self.filter_key = "all"
        self._flt_btns = {}
        self._build()

    def _build(self):
        app = self.app
        bg = THEME["bg_app"]

        hdr = SectionHeader(
            self.body,
            "Game Library",
            "Browse and launch installed Steam, Epic, Xbox, Gacha, Launcher, and custom .exe games",
            bg=bg,
        )
        hdr.pack(fill="x", pady=(0, 14))
        ActionButton(
            hdr.right,
            "+ Add External .exe",
            command=app._show_add_custom_modal,
            variant="primary",
            padx=12,
            pady=6,
        ).pack(side="left", padx=(0, 6))
        ActionButton(
            hdr.right,
            "↻ Rescan",
            command=app._rescan_steam_library,
            variant="secondary",
            padx=12,
            pady=6,
        ).pack(side="left")

        info_card = Card(self.body, padx=16, pady=12)
        info_card.pack(fill="x", pady=(0, 14))
        top = tk.Frame(info_card, bg=THEME["bg_surface"])
        top.pack(fill="x")
        self.lbl_steam_profile = tk.Label(
            top,
            text="Steam Account: Detecting...",
            font=FONTS["body_bold"],
            fg=THEME["text_primary"],
            bg=THEME["bg_surface"],
            anchor="w",
        )
        self.lbl_steam_profile.pack(side="left")
        self.badge_steam = StatusBadge(top, "● Standby", "warn")
        self.badge_steam.pack(side="right")

        self.lbl_steam_active = tk.Label(
            info_card,
            text="Active Game: None",
            font=FONTS["small"],
            fg=THEME["text_muted"],
            bg=THEME["bg_surface"],
            anchor="w",
        )
        self.lbl_steam_active.pack(fill="x", pady=(4, 6))

        act = tk.Frame(info_card, bg=THEME["bg_surface"])
        act.pack(fill="x")
        self.lbl_gsi_status = tk.Label(
            act,
            text=f"CS2 / Dota 2 GSI: Port {GSI_PORT}",
            font=FONTS["small"],
            fg=THEME["text_muted"],
            bg=THEME["bg_surface"],
        )
        self.lbl_gsi_status.pack(side="left")
        ActionButton(
            act,
            "Close Running Steam Game",
            command=lambda: threading.Thread(target=app.engine.steam.close_game, daemon=True).start(),
            variant="danger",
            padx=10,
            pady=4,
        ).pack(side="right", padx=(6, 0))
        self.btn_install_gsi = ActionButton(
            act,
            "Verify Live Stats GSI",
            command=app._install_gsi_action,
            variant="secondary",
            padx=10,
            pady=4,
        )
        self.btn_install_gsi.pack(side="right")

        flt_bar = tk.Frame(self.body, bg=bg)
        flt_bar.pack(fill="x", pady=(0, 10))
        self.lbl_count = tk.Label(
            flt_bar,
            text="Games (0)",
            font=FONTS["card_title"],
            fg=THEME["text_primary"],
            bg=bg,
        )
        self.lbl_count.pack(side="left")

        for fkey, flbl in reversed(self.FILTERS):
            b = ActionButton(
                flt_bar,
                flbl,
                command=lambda k=fkey: self.set_filter(k),
                variant="primary" if fkey == self.filter_key else "secondary",
                padx=10,
                pady=4,
            )
            b.pack(side="right", padx=2)
            self._flt_btns[fkey] = b

        self.list_card = Card(self.body, padx=10, pady=10)
        self.list_card.pack(fill="x")
        self.list_frame = tk.Frame(self.list_card, bg=THEME["bg_surface"])
        self.list_frame.pack(fill="x")

    def set_filter(self, key):
        self.filter_key = key
        for k, b in self._flt_btns.items():
            b.set_variant("primary" if k == key else "secondary")
        self.render_games()

    def _open_dir(self, path):
        if path and os.path.exists(path):
            try:
                os.startfile(path)
            except Exception:
                pass

    def render_games(self):
        s = self.app.state
        for child in self.list_frame.winfo_children():
            child.destroy()

        flt = self.filter_key
        entries = []

        if flt in ("all", "epic"):
            for g in s.epic_installed_games:
                is_fn = g["name"].lower() == "fortnite"
                is_run = s.running if is_fn else (s.epic_game_running and s.epic_game_name == g["name"])
                entries.append({
                    "kind": "epic", "name": g["name"], "badge": "Epic Games",
                    "running": is_run, "dir": g.get("install_dir") or "", "epic_entry": g,
                })

        if flt in ("all", "custom"):
            for app_item in CFG.get_custom_apps():
                nm = app_item.get("name") or app_item.get("exe_name") or "Custom App"
                epath = app_item.get("exe_path") or ""
                ename = app_item.get("exe_name") or os.path.basename(epath)
                entries.append({
                    "kind": "custom", "name": nm, "badge": "Custom .exe",
                    "running": s.custom_app_running and s.custom_app_name == nm,
                    "dir": epath if os.path.exists(epath) else "", "exe_key": ename,
                })

        if flt in ("all", "gacha"):
            for g in s.gacha_installed_games:
                entries.append({
                    "kind": "gacha", "name": g["name"], "badge": "HoYoPlay / Gacha",
                    "running": s.gacha_running and s.gacha_game_name == g["name"],
                    "dir": g.get("install_dir") or "",
                })

        if flt in ("all", "steam"):
            for g in s.steam_installed_games:
                aid = g["appid"]
                entries.append({
                    "kind": "steam", "name": g["name"], "badge": f"Steam • {aid}",
                    "running": s.steam_running and s.steam_appid == aid,
                    "appid": aid, "dir": g.get("install_dir") or "",
                })

        if flt in ("all", "xbox"):
            for g in s.xbox_installed_games:
                entries.append({
                    "kind": "xbox", "name": g["name"], "badge": "Xbox / Game Pass",
                    "running": s.xbox_running and s.xbox_game_name == g["name"],
                    "dir": g.get("install_dir") or "",
                })

        if flt in ("all", "launchers"):
            for plat_lbl, run_flag, run_name, glist in (
                ("Riot Games", s.riot_running, s.riot_game_name, s.riot_installed_games),
                ("EA App", s.ea_running, s.ea_game_name, s.ea_installed_games),
                ("Ubisoft", s.ubisoft_running, s.ubisoft_game_name, s.ubisoft_installed_games),
                ("GOG Galaxy", s.gog_running, s.gog_game_name, s.gog_installed_games),
                ("Battle.net", s.battlenet_running, s.battlenet_game_name, s.battlenet_installed_games),
            ):
                for g in glist:
                    entries.append({
                        "kind": "launcher", "name": g["name"], "badge": plat_lbl,
                        "running": run_flag and run_name == g["name"],
                        "dir": g.get("install_dir") or "",
                    })

        self.lbl_count.configure(text=f"Games ({len(entries)})")
        if not entries:
            tk.Label(
                self.list_frame,
                text="No installed games found for this filter.\nClick Rescan or Add External .exe above.",
                font=FONTS["body"],
                fg=THEME["text_muted"],
                bg=THEME["bg_surface"],
                justify="center",
                pady=28,
            ).pack(fill="x")
            self.update_scroll()
            return

        for item in entries:
            is_run = item["running"]
            row_bg = THEME["accent_soft"] if is_run else THEME["bg_surface_alt"]
            row = tk.Frame(self.list_frame, bg=row_bg, padx=12, pady=8)
            row.pack(fill="x", pady=2)

            tk.Label(
                row,
                text=("▶  " if is_run else "") + item["name"][:44],
                font=FONTS["body_bold"],
                fg=THEME["status_ok"] if is_run else THEME["text_primary"],
                bg=row_bg,
                anchor="w",
            ).pack(side="left")

            if item["kind"] == "steam":
                aid = item["appid"]
                if is_run:
                    ActionButton(
                        row, "Close",
                        command=lambda a=aid: threading.Thread(target=lambda: self.app.engine.steam.close_game(a), daemon=True).start(),
                        variant="danger", padx=10, pady=3,
                    ).pack(side="right")
                else:
                    ActionButton(
                        row, "Launch",
                        command=lambda a=aid: threading.Thread(target=lambda: self.app.engine.steam.launch_game(a), daemon=True).start(),
                        variant="primary", padx=10, pady=3,
                    ).pack(side="right")
            elif item["kind"] == "epic":
                e_ent = item.get("epic_entry") or item.get("dir", "")
                if is_run:
                    StatusBadge(row, "RUNNING", "ok").pack(side="right")
                else:
                    ActionButton(
                        row, "Launch",
                        command=lambda ge=e_ent: threading.Thread(target=lambda: self.app.engine.epic.launch_game(ge), daemon=True).start(),
                        variant="primary", padx=10, pady=3,
                    ).pack(side="right")
            elif item["kind"] == "custom":
                ekey = item.get("exe_key", "")
                gdir = item.get("dir", "")
                ActionButton(
                    row, "Remove",
                    command=lambda k=ekey: self.app._remove_custom_exe_action(k),
                    variant="danger", padx=8, pady=3,
                ).pack(side="right", padx=(6, 0))
                if is_run:
                    StatusBadge(row, "RUNNING", "ok").pack(side="right")
                elif gdir:
                    ActionButton(
                        row, "Launch",
                        command=lambda d=gdir: self._open_dir(d),
                        variant="primary", padx=10, pady=3,
                    ).pack(side="right")
            else:
                gdir = item["dir"]
                if is_run:
                    StatusBadge(row, "RUNNING", "ok").pack(side="right")
                elif gdir:
                    ActionButton(
                        row, "Open Folder",
                        command=lambda d=gdir: self._open_dir(d),
                        variant="secondary", padx=10, pady=3,
                    ).pack(side="right")

            tk.Label(
                row,
                text=item["badge"],
                font=FONTS["micro"],
                fg=THEME["text_muted"],
                bg=row_bg,
            ).pack(side="right", padx=(0, 12))

        self.update_scroll()

    def refresh(self):
        s = self.app.state
        if s.steam_user_name:
            self.lbl_steam_profile.configure(
                text=f"Steam Account: {s.steam_user_name}  •  SteamID64: {s.steam_id64 or 'Local'}",
                fg=THEME["text_primary"],
            )
        else:
            self.lbl_steam_profile.configure(
                text="Steam Account: Ready (Local Registry Mode)",
                fg=THEME["text_secondary"],
            )

        if s.diva_running and s.diva_enabled:
            self.badge_steam.set("● Playing Project DIVA", "ok")
            extra = f" • {s.diva_state_text}" if s.diva_state_text else ""
            self.lbl_steam_active.configure(
                text=f"Active Game: Hatsune Miku: Project DIVA Mega Mix+{extra}",
                fg=THEME["status_ok"],
            )
        elif s.steam_running and s.steam_enabled:
            st_t = s.timer_str("steam")
            self.badge_steam.set(f"● Running ({st_t})", "ok")
            extra = s.steam_gsi_text or s.steam_genre
            self.lbl_steam_active.configure(
                text=f"Active Game: {s.steam_game_name} (AppID {s.steam_appid}) • {extra}",
                fg=THEME["status_ok"],
            )
        else:
            self.badge_steam.set("● Standby", "warn")
            self.lbl_steam_active.configure(
                text="Active Game: None — Launch any game below or from your desktop",
                fg=THEME["text_muted"],
            )

        cfg_games = list(getattr(s, "steam_gsi_configured_games", []) or [])
        if cfg_games:
            self.lbl_gsi_status.configure(
                text=f"Live Match Stats: Auto-Applied ({', '.join(cfg_games)}) • Port {GSI_PORT}",
                fg=THEME["status_ok"],
            )
            self.btn_install_gsi.configure(text=f"✓ GSI: {', '.join(cfg_games)}")
        else:
            self.lbl_gsi_status.configure(
                text=f"Live Match Stats (CS2 / Dota 2): Ready • Port {GSI_PORT}",
                fg=THEME["text_muted"],
            )
            self.btn_install_gsi.configure(text="Verify Live Stats GSI")

        self.render_games()

