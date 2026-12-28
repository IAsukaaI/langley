import os
import threading
import webbrowser
import tkinter as tk
from core.config_manager import APP_TITLE, APP_VERSION, IS_MS_STORE, IS_STORE_EDITION, USER_DATA_DIR
from ui.theme import THEME, FONTS, DOCS_URL, SUPPORT_URL
from ui.widgets import (
    ActionButton,
    Card,
    ScrollableView,
    SectionHeader,
    StatusBadge,
    ToggleRow,
)
from ui.modals import ToolTip


class SettingsView(ScrollableView):
    def __init__(self, parent, app):
        super().__init__(parent, bg=THEME["bg_app"], padx=22, pady=18)
        self.app = app
        self._build()

    def _build(self):
        app = self.app
        bg = THEME["bg_app"]

        SectionHeader(
            self.body,
            "Settings",
            "Startup behavior, Discord IPC diagnostics, privacy controls, and app info",
            bg=bg,
        ).pack(fill="x", pady=(0, 14))

        gen_card = Card(self.body, padx=16, pady=14)
        gen_card.pack(fill="x", pady=(0, 14))
        _, _, self.badge_ui_mode = gen_card.header(
            "General",
            "Interface layout, Windows startup, and system tray behavior",
            badge=("Modern UI", "accent"),
        )
        ToggleRow(
            gen_card,
            "Modern Desktop UI",
            "Switch between the modern resizable dark desktop UI (1040×680) and the classic compact Legacy UI (500×616). Changes apply immediately.",
            variable=app.v_modern_ui,
            command=app._toggle_ui_mode,
        ).pack(fill="x")
        autostart_desc = (
            "Managed via Windows Startup Task (MSIX) so Lang!ley launches silently in the tray at sign-in."
            if IS_MS_STORE
            else "Registers Lang!ley in Windows startup using --minimized so it launches quietly without popping open."
        )
        ToggleRow(
            gen_card,
            "Autostart Lang!ley with Windows",
            autostart_desc,
            variable=app.v_auto,
            command=app._save_cfg,
        ).pack(fill="x")
        ToggleRow(
            gen_card,
            "Start Minimized to System Tray",
            "Launches silently into the Windows notification area on startup.",
            variable=app.v_mini,
            command=app._save_cfg,
        ).pack(fill="x")
        ToggleRow(
            gen_card,
            "Close Window to System Tray",
            "Clicking the window close button keeps Lang!ley running in the tray. Turn off to exit completely.",
            variable=app.v_close_to_tray,
            command=app._save_close_to_tray,
            divider=False,
        ).pack(fill="x")

        ipc_card = Card(self.body, padx=16, pady=14)
        ipc_card.pack(fill="x", pady=(0, 14))
        _, ipc_right, self.badge_ipc = ipc_card.header(
            "Discord IPC",
            "Local named-pipe connection to the desktop Discord client",
            badge=("Connecting...", "warn"),
        )

        ipc_row = tk.Frame(ipc_card, bg=THEME["bg_surface_alt"], padx=14, pady=12)
        ipc_row.pack(fill="x", pady=(0, 10))
        left_info = tk.Frame(ipc_row, bg=THEME["bg_surface_alt"])
        left_info.pack(side="left", fill="x", expand=True)

        self.lbl_ipc_state = tk.Label(
            left_info,
            text="Status: Connecting to Discord desktop client...",
            font=FONTS["body_bold"],
            fg=THEME["text_primary"],
            bg=THEME["bg_surface_alt"],
            anchor="w",
        )
        self.lbl_ipc_state.pack(fill="x")
        self.lbl_ipc_meta = tk.Label(
            left_info,
            text="Gentle reconnect backoff: 2s → 5s → 15s → 30s",
            font=FONTS["small"],
            fg=THEME["text_muted"],
            bg=THEME["bg_surface_alt"],
            anchor="w",
        )
        self.lbl_ipc_meta.pack(fill="x", pady=(2, 0))

        self.btn_reconnect = ActionButton(
            ipc_row,
            "Reconnect Now",
            command=app._reconnect_discord_action,
            variant="primary",
            padx=14,
            pady=6,
        )
        self.btn_reconnect.pack(side="right", padx=(12, 0))

        tk.Label(
            ipc_card,
            text="Lang!ley uses exponential backoff when Discord is closed or restarting, avoiding aggressive pipe polling and keeping RAM/CPU usage minimal.",
            font=FONTS["small"],
            fg=THEME["text_muted"],
            bg=THEME["bg_surface"],
            anchor="w",
            justify="left",
            wraplength=640,
        ).pack(fill="x")

        priv_card = Card(self.body, padx=16, pady=14)
        priv_card.pack(fill="x", pady=(0, 14))
        priv_card.header(
            "Privacy & Account Data",
            f"Local config stored in {USER_DATA_DIR}",
            badge=("Local Only", "accent"),
        )

        priv_row = tk.Frame(priv_card, bg=THEME["bg_surface"])
        priv_row.pack(fill="x")
        tk.Label(
            priv_row,
            text="All account tokens, cookies, PSN/Xbox sessions, and launcher profiles stay strictly on your PC with zero telemetry and zero game/memory injection. Resetting clears stored JSON credentials and unlinks every active session immediately.",
            font=FONTS["small"],
            fg=THEME["text_muted"],
            bg=THEME["bg_surface"],
            anchor="w",
            justify="left",
            wraplength=480,
        ).pack(side="left", fill="x", expand=True, padx=(0, 14))

        btn_reset = ActionButton(
            priv_row,
            "Reset Account Settings",
            command=app._reset_account_settings_action,
            variant="danger",
            padx=14,
            pady=7,
        )
        btn_reset.pack(side="right")
        btn_open_dir = ActionButton(
            priv_row,
            "Open Data Folder",
            command=lambda: os.startfile(USER_DATA_DIR) if os.path.isdir(USER_DATA_DIR) else None,
            variant="secondary",
            padx=12,
            pady=7,
        )
        btn_open_dir.pack(side="right", padx=(0, 8))
        ToolTip(
            btn_open_dir,
            "Opens Lang!ley's local data folder (%APPDATA%\\Lang!ley) in File Explorer.",
            THEME,
        )
        ToolTip(
            btn_reset,
            "Prompts for confirmation, wipes saved tokens/cookies from local JSON config, and refreshes all account cards.",
            THEME,
        )

        about_card = Card(self.body, padx=16, pady=14)
        about_card.pack(fill="x")

        top = tk.Frame(about_card, bg=THEME["bg_surface"])
        top.pack(fill="x", pady=(0, 12))
        if app._tk_ico_hdr is not None:
            tk.Label(top, image=app._tk_ico_hdr, bg=THEME["bg_surface"]).pack(
                side="left", padx=(0, 10)
            )
        title_col = tk.Frame(top, bg=THEME["bg_surface"])
        title_col.pack(side="left", fill="x", expand=True)
        name_line = tk.Frame(title_col, bg=THEME["bg_surface"])
        name_line.pack(fill="x")
        tk.Label(
            name_line,
            text=APP_TITLE,
            font=FONTS["subheading"],
            fg=THEME["text_primary"],
            bg=THEME["bg_surface"],
        ).pack(side="left", padx=(0, 8))
        StatusBadge(name_line, f"v{APP_VERSION}", "accent").pack(side="left", padx=(0, 6))
        edition_txt = "Microsoft Store Edition" if (IS_MS_STORE or IS_STORE_EDITION) else "GitHub Standalone"
        StatusBadge(name_line, edition_txt, "muted").pack(side="left", padx=(0, 6))
        StatusBadge(name_line, "0% Ban Risk", "ok").pack(side="left")

        tk.Label(
            title_col,
            text="Published by Asukaa  •  asukaa.de  •  Copyright © 2026 All Rights Reserved",
            font=FONTS["small"],
            fg=THEME["text_muted"],
            bg=THEME["bg_surface"],
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

        links = tk.Frame(about_card, bg=THEME["bg_surface"])
        links.pack(fill="x")
        ActionButton(
            links, "Patch Notes", command=app._show_patch_notes_modal, variant="secondary", padx=12, pady=5
        ).pack(side="left", padx=(0, 6))
        ActionButton(
            links, "License & Privacy", command=app._show_license_modal, variant="secondary", padx=12, pady=5
        ).pack(side="left", padx=(0, 6))
        if not getattr(app.engine.updater, "STORE_MANAGED", False):
            btn_chk = ActionButton(
                links,
                "Check for Updates",
                command=lambda: threading.Thread(
                    target=lambda: app.engine.updater.check_now(manual=True), daemon=True
                ).start(),
                variant="secondary",
                padx=12,
                pady=5,
            )
            btn_chk.pack(side="left", padx=(0, 6))
            ToolTip(btn_chk, "Checks for a new release and installs updates automatically.", THEME)
        ActionButton(
            links, "Docs / Website", command=lambda: webbrowser.open(DOCS_URL), variant="ghost", padx=12, pady=5
        ).pack(side="right")
        ActionButton(
            links, "Support", command=lambda: webbrowser.open(SUPPORT_URL), variant="ghost", padx=12, pady=5
        ).pack(side="right", padx=(0, 4))

    def refresh(self):
        self.tick()

    def tick(self):
        s = self.app.state
        rpc = self.app.engine.rpc
        if hasattr(self, "badge_ui_mode"):
            is_modern = getattr(self.app, "ui_mode", "modern") == "modern"
            self.badge_ui_mode.set("Modern UI" if is_modern else "Legacy UI", "accent" if is_modern else "warn")
        if not s.active:
            self.badge_ipc.set("● Paused", "warn")
            self.lbl_ipc_state.configure(text="Status: Rich Presence paused by user", fg=THEME["status_warn"])
            self.lbl_ipc_meta.configure(text="Click Resume RPC on the Dashboard to broadcast again.")
        elif s.discord_ok:
            uname = s.discord_username or s.discord_display_name
            user_str = f" as @{uname}" if uname else ""
            pipe_str = f" (pipe #{rpc.pipe_index})" if getattr(rpc, "pipe_index", -1) >= 0 else ""
            self.badge_ipc.set("● Connected", "ok")
            self.lbl_ipc_state.configure(
                text=f"Connected{user_str}{pipe_str}", fg=THEME["status_ok"]
            )
            self.lbl_ipc_meta.configure(text="Gentle reconnect backoff armed: 2s → 5s → 15s → 30s")
        else:
            retry_in = 0.0
            try:
                retry_in = float(rpc.next_retry_in())
            except Exception:
                retry_in = 0.0
            if retry_in > 0.2:
                self.badge_ipc.set("● Reconnecting", "warn")
                self.lbl_ipc_state.configure(
                    text="Waiting for desktop Discord client...", fg=THEME["status_warn"]
                )
                self.lbl_ipc_meta.configure(
                    text=f"Next automatic reconnect in {int(retry_in) + 1}s  •  Backoff: 2s → 5s → 15s → 30s"
                )
            else:
                self.badge_ipc.set("● Disconnected", "err")
                self.lbl_ipc_state.configure(
                    text="Discord IPC pipe not detected", fg=THEME["status_err"]
                )
                self.lbl_ipc_meta.configure(
                    text="Make sure the Discord desktop app is running, or click Reconnect Now."
                )

