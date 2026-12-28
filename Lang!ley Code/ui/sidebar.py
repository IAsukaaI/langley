import webbrowser
import tkinter as tk
from PIL import ImageTk
from core.config_manager import APP_TITLE, APP_VERSION
from ui.theme import THEME, FONTS, DOCS_URL, SUPPORT_URL, DISCORD_URL
from ui.widgets import StatusBadge, ActionButton
from ui.modals import ToolTip
from soryu.widgets import generate_app_icon
from shikinami.icon import load_shikinami_icon


class _NavItem(tk.Frame):
    def __init__(self, parent, icon, label, command, icon_image=None):
        super().__init__(parent, bg=THEME["bg_sidebar"], cursor="hand2")
        self._command = command
        self._active = False
        self._icon_image = icon_image

        self._strip = tk.Frame(self, bg=THEME["bg_sidebar"], width=3)
        self._strip.pack(side="left", fill="y")

        self._inner = tk.Frame(self, bg=THEME["bg_sidebar"], padx=12, pady=8)
        self._inner.pack(side="left", fill="both", expand=True)

        if icon_image is not None:
            self._lbl_icon = tk.Label(
                self._inner,
                image=icon_image,
                bg=THEME["bg_sidebar"],
            )
            self._lbl_icon.pack(side="left", padx=(0, 6))
        else:
            self._lbl_icon = tk.Label(
                self._inner,
                text=icon,
                font=("Segoe UI", 10),
                fg=THEME["text_muted"],
                bg=THEME["bg_sidebar"],
                width=2,
                anchor="w",
            )
            self._lbl_icon.pack(side="left")

        self._lbl_text = tk.Label(
            self._inner,
            text=label,
            font=FONTS["body_bold"],
            fg=THEME["text_secondary"],
            bg=THEME["bg_sidebar"],
            anchor="w",
        )
        self._lbl_text.pack(side="left", fill="x", expand=True)

        for w in (self, self._strip, self._inner, self._lbl_icon, self._lbl_text):
            w.bind("<Button-1>", self._on_click)
            w.bind("<Enter>", self._on_enter)
            w.bind("<Leave>", self._on_leave)

    def _on_click(self, _=None):
        if callable(self._command):
            self._command()

    def _apply_colors(self, bg, strip, icon_fg, text_fg):
        self.configure(bg=bg)
        self._strip.configure(bg=strip)
        self._inner.configure(bg=bg)
        self._lbl_icon.configure(bg=bg, fg=icon_fg)
        self._lbl_text.configure(bg=bg, fg=text_fg)

    def _on_enter(self, _=None):
        if not self._active:
            self._apply_colors(
                THEME["bg_surface_alt"],
                THEME["bg_surface_alt"],
                THEME["text_primary"],
                THEME["text_primary"],
            )

    def _on_leave(self, _=None):
        self.set_active(self._active)

    def set_active(self, active):
        self._active = bool(active)
        if self._active:
            self._apply_colors(
                THEME["accent_soft"],
                THEME["accent"],
                THEME["accent_text"],
                THEME["text_primary"],
            )
        else:
            self._apply_colors(
                THEME["bg_sidebar"],
                THEME["bg_sidebar"],
                THEME["text_muted"],
                THEME["text_secondary"],
            )


class Sidebar(tk.Frame):
    PRIMARY_NAV = (
        ("dashboard", "◉", "Dashboard"),
        ("soryu", "♪", "Sor!yu"),
        ("shikinami", "▶", "Shiki!nami"),
        ("integrations", "☍", "Integrations"),
        ("detectors", "◎", "Detectors & OCR"),
        ("settings", "⚙", "Settings"),
    )
    SECONDARY_NAV = (
        ("library", "▦", "Library"),
        ("friends", "♟", "Friends"),
    )

    def __init__(
        self,
        parent,
        icon_photo,
        on_select_tab,
        on_open_ipc,
        on_hide_tray,
        on_quit,
        on_open_update,
        on_open_patch_notes=None,
    ):
        super().__init__(parent, bg=THEME["bg_sidebar"], width=232)
        self.pack_propagate(False)
        self._on_open_ipc = on_open_ipc
        self._nav_items = {}

        right_edge = tk.Frame(self, bg=THEME["border"], width=1)
        right_edge.pack(side="right", fill="y")

        col = tk.Frame(self, bg=THEME["bg_sidebar"], padx=14, pady=18)
        col.pack(side="left", fill="both", expand=True)

        brand = tk.Frame(col, bg=THEME["bg_sidebar"])
        brand.pack(fill="x", pady=(0, 18))

        brand_top = tk.Frame(brand, bg=THEME["bg_sidebar"])
        brand_top.pack(fill="x")
        if icon_photo is not None:
            tk.Label(brand_top, image=icon_photo, bg=THEME["bg_sidebar"]).pack(
                side="left", padx=(0, 9)
            )
        tk.Label(
            brand_top,
            text=APP_TITLE,
            font=("Segoe UI", 14, "bold"),
            fg=THEME["text_primary"],
            bg=THEME["bg_sidebar"],
        ).pack(side="left")
        StatusBadge(brand_top, f"v{APP_VERSION}", "accent").pack(side="right", pady=2)

        tk.Label(
            brand,
            text="Play Everything. Show Everything.",
            font=FONTS["small"],
            fg=THEME["text_muted"],
            bg=THEME["bg_sidebar"],
            anchor="w",
        ).pack(fill="x", pady=(4, 0))

        try:
            self._tk_soryu_icon = ImageTk.PhotoImage(generate_app_icon(18))
        except Exception:
            self._tk_soryu_icon = None
        try:
            self._tk_shikinami_icon = ImageTk.PhotoImage(load_shikinami_icon(18))
        except Exception:
            self._tk_shikinami_icon = None
        for key, icon, label in self.PRIMARY_NAV:
            img = (
                self._tk_soryu_icon
                if key == "soryu"
                else (self._tk_shikinami_icon if key == "shikinami" else None)
            )
            item = _NavItem(col, icon, label, command=lambda k=key: on_select_tab(k), icon_image=img)
            item.pack(fill="x", pady=2)
            self._nav_items[key] = item

        tk.Frame(col, bg=THEME["border"], height=1).pack(fill="x", pady=(14, 10))
        tk.Label(
            col,
            text="WORKSPACE",
            font=FONTS["micro"],
            fg=THEME["text_muted"],
            bg=THEME["bg_sidebar"],
            anchor="w",
        ).pack(fill="x", padx=6, pady=(0, 4))

        for key, icon, label in self.SECONDARY_NAV:
            item = _NavItem(col, icon, label, command=lambda k=key: on_select_tab(k))
            item.pack(fill="x", pady=2)
            self._nav_items[key] = item

        self.btn_update = ActionButton(
            col,
            "⚡ Update Available",
            command=on_open_update,
            variant="success",
            padx=10,
            pady=6,
        )

        footer = tk.Frame(col, bg=THEME["bg_sidebar"])
        footer.pack(side="bottom", fill="x")

        self._conn_pill = tk.Frame(
            footer,
            bg=THEME["bg_surface"],
            highlightbackground=THEME["border"],
            highlightthickness=1,
            padx=10,
            pady=7,
            cursor="hand2",
        )
        self._conn_pill.pack(fill="x", pady=(0, 10))
        self._lbl_conn_dot = tk.Label(
            self._conn_pill,
            text="●",
            font=FONTS["small_bold"],
            fg=THEME["status_warn"],
            bg=THEME["bg_surface"],
        )
        self._lbl_conn_dot.pack(side="left", padx=(0, 6))
        conn_txt = tk.Frame(self._conn_pill, bg=THEME["bg_surface"])
        conn_txt.pack(side="left", fill="x", expand=True)
        self._lbl_conn_title = tk.Label(
            conn_txt,
            text="Discord Connecting...",
            font=FONTS["small_bold"],
            fg=THEME["text_primary"],
            bg=THEME["bg_surface"],
            anchor="w",
        )
        self._lbl_conn_title.pack(fill="x")
        self._lbl_conn_sub = tk.Label(
            conn_txt,
            text="IPC standby",
            font=FONTS["micro"],
            fg=THEME["text_muted"],
            bg=THEME["bg_surface"],
            anchor="w",
        )
        self._lbl_conn_sub.pack(fill="x")

        for w in (self._conn_pill, self._lbl_conn_dot, conn_txt, self._lbl_conn_title, self._lbl_conn_sub):
            w.bind("<Button-1>", lambda _: on_open_ipc())
        ToolTip(
            self._conn_pill,
            "Live Discord IPC connection status. Click to open Settings → Discord IPC.",
            THEME,
        )

        if callable(on_open_patch_notes):
            self.btn_patch_notes = ActionButton(
                footer,
                f"✦ Patch Notes · v{APP_VERSION}",
                command=on_open_patch_notes,
                variant="ghost",
                bg_override=THEME["bg_surface"],
                padx=8,
                pady=4,
            )
            self.btn_patch_notes.pack(fill="x", pady=(0, 8))
            ToolTip(self.btn_patch_notes, f"See what's new in Lang!ley v{APP_VERSION}", THEME)

        links = tk.Frame(footer, bg=THEME["bg_sidebar"])
        links.pack(fill="x", pady=(0, 8))
        for label, url, tip in (
            ("Support", SUPPORT_URL, f"Open Support ({SUPPORT_URL})"),
            ("Discord", DISCORD_URL, f"Lang!ley Discord & community ({DISCORD_URL})"),
            ("Docs", DOCS_URL, "asukaa.de/langley"),
        ):
            lbl = tk.Label(
                links,
                text=label,
                font=FONTS["small"],
                fg=THEME["text_muted"],
                bg=THEME["bg_sidebar"],
                cursor="hand2",
            )
            lbl.pack(side="left", expand=True)
            lbl.bind("<Button-1>", lambda _, u=url: webbrowser.open(u))
            lbl.bind("<Enter>", lambda _, w=lbl: w.configure(fg=THEME["text_primary"]))
            lbl.bind("<Leave>", lambda _, w=lbl: w.configure(fg=THEME["text_muted"]))
            ToolTip(lbl, tip, THEME)

        tk.Frame(footer, bg=THEME["border"], height=1).pack(fill="x", pady=(0, 8))

        util = tk.Frame(footer, bg=THEME["bg_sidebar"])
        util.pack(fill="x")
        ActionButton(
            util,
            "Hide to Tray",
            command=on_hide_tray,
            variant="ghost",
            bg_override=THEME["bg_sidebar"],
            padx=8,
            pady=5,
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ActionButton(
            util,
            "Quit",
            command=on_quit,
            variant="danger",
            padx=10,
            pady=5,
        ).pack(side="right")

        self._footer = footer
        self.set_active("dashboard")

    def set_active(self, tab_key):
        for k, item in self._nav_items.items():
            item.set_active(k == tab_key)

    def refresh(self, state, rpc, store_managed=False, updater=None):
        if state.update_available and not store_managed:
            if updater is not None and (getattr(updater, "downloading", False) or getattr(updater, "installing", False)):
                label = getattr(updater, "status_text", "") or "↻ Updating..."
                self.btn_update.configure(text=label[:24])
            else:
                ver = state.update_version or "New"
                self.btn_update.configure(text=f"↻ Update v{ver}")
            if not self.btn_update.winfo_ismapped():
                self.btn_update.pack(side="bottom", fill="x", pady=(0, 8), before=self._footer)
        else:
            if self.btn_update.winfo_ismapped():
                self.btn_update.pack_forget()

        if not state.active:
            dot_col = THEME["status_warn"]
            title_txt = "Discord Paused"
            sub_txt = "Presence hidden"
        elif state.discord_ok:
            dot_col = THEME["status_ok"]
            title_txt = "Discord Connected"
            uname = state.discord_username or state.discord_display_name
            sub_txt = f"@{uname}" if uname else "IPC active"
        else:
            retry_in = 0.0
            try:
                retry_in = float(rpc.next_retry_in())
            except Exception:
                retry_in = 0.0
            if retry_in > 0.2:
                dot_col = THEME["status_warn"]
                title_txt = "Reconnecting..."
                sub_txt = f"Retry in {int(retry_in) + 1}s"
            else:
                dot_col = THEME["status_err"]
                title_txt = "Discord Offline"
                sub_txt = "Click to manage IPC"

        self._lbl_conn_dot.configure(fg=dot_col)
        self._lbl_conn_title.configure(text=title_txt)
        self._lbl_conn_sub.configure(text=sub_txt[:24])

