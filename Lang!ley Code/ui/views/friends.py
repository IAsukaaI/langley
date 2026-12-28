import tkinter as tk
from ui.theme import THEME, FONTS
from ui.widgets import (
    ActionButton,
    Card,
    ScrollableView,
    SectionHeader,
    StatusBadge,
    TextInput,
)


class FriendsView(ScrollableView):
    PLATFORMS = (
        ("epic", "Epic"),
        ("steam", "Steam"),
        ("roblox", "Roblox"),
        ("xbox", "Xbox Live"),
        ("discord", "Discord"),
        ("riot", "Riot"),
        ("ea", "EA App"),
        ("ubisoft", "Ubisoft"),
        ("gog", "GOG"),
        ("battlenet", "Battle.net"),
    )

    TRACK_HINTS = {
        "epic": "Epic Display Name",
        "xbox": "Xbox Gamertag",
        "discord": "Discord Username",
        "riot": "Riot ID (Name#TAG)",
        "ea": "EA ID",
        "ubisoft": "Ubisoft Username",
        "gog": "GOG Username",
        "battlenet": "BattleTag (Name#1234)",
    }

    def __init__(self, parent, app):
        super().__init__(parent, bg=THEME["bg_app"], padx=22, pady=18)
        self.app = app
        self.platform = "epic"
        self.filter_online = False
        self._plat_btns = {}
        self._build()

    def _build(self):
        bg = THEME["bg_app"]

        hdr = SectionHeader(
            self.body,
            "Friends",
            "Track squad members and online friends across connected gaming networks",
            bg=bg,
        )
        hdr.pack(fill="x", pady=(0, 14))
        self.btn_filter = ActionButton(
            hdr.right,
            "Filter: All",
            command=self._toggle_filter,
            variant="secondary",
            padx=12,
            pady=6,
        )
        self.btn_filter.pack(side="right")

        plat_bar = Card(self.body, padx=10, pady=8)
        plat_bar.pack(fill="x", pady=(0, 12))
        grid = tk.Frame(plat_bar, bg=THEME["bg_surface"])
        grid.pack(fill="x")
        for idx, (pkey, plbl) in enumerate(self.PLATFORMS):
            r, c = divmod(idx, 5)
            grid.grid_columnconfigure(c, weight=1, uniform="fp")
            b = ActionButton(
                grid,
                plbl,
                command=lambda k=pkey: self.set_platform(k),
                variant="primary" if pkey == self.platform else "secondary",
                padx=8,
                pady=5,
            )
            b.grid(row=r, column=c, sticky="ew", padx=2, pady=2)
            self._plat_btns[pkey] = b

        self.add_card = Card(self.body, padx=14, pady=10)
        self.add_card.pack(fill="x", pady=(0, 12))
        add_row = tk.Frame(self.add_card, bg=THEME["bg_surface"])
        add_row.pack(fill="x")
        self.lbl_add_hint = tk.Label(
            add_row,
            text="Pin Epic Display Name:",
            font=FONTS["small_bold"],
            fg=THEME["text_secondary"],
            bg=THEME["bg_surface"],
        )
        self.lbl_add_hint.pack(side="left", padx=(0, 8))
        self.ent_add = TextInput(add_row)
        self.ent_add.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.ent_add.entry.bind("<Return>", lambda _: self._add_action())
        ActionButton(
            add_row, "+ Add Friend", command=self._add_action, variant="primary", padx=12, pady=5
        ).pack(side="right")

        self.list_card = Card(self.body, padx=14, pady=12)
        self.list_card.pack(fill="x")
        list_hdr = tk.Frame(self.list_card, bg=THEME["bg_surface"])
        list_hdr.pack(fill="x", pady=(0, 8))
        self.lbl_hdr = tk.Label(
            list_hdr,
            text="EPIC FRIENDS",
            font=FONTS["card_title"],
            fg=THEME["text_primary"],
            bg=THEME["bg_surface"],
        )
        self.lbl_hdr.pack(side="left")
        StatusBadge(list_hdr, "★ In-Game / Squad", "ok").pack(side="right")

        self.list_frame = tk.Frame(self.list_card, bg=THEME["bg_surface"])
        self.list_frame.pack(fill="x")

        self.set_platform("epic")

    def _toggle_filter(self):
        self.filter_online = not self.filter_online
        self.btn_filter.configure(text="Filter: Online" if self.filter_online else "Filter: All")
        self.render_list()

    def set_platform(self, plat_key):
        self.platform = plat_key
        for k, b in self._plat_btns.items():
            b.set_variant("primary" if k == plat_key else "secondary")
        if plat_key in self.TRACK_HINTS:
            self.lbl_add_hint.configure(text=f"Pin {self.TRACK_HINTS[plat_key]}:")
            if not self.add_card.winfo_ismapped():
                self.add_card.pack(fill="x", pady=(0, 12), before=self.list_card)
        else:
            if self.add_card.winfo_ismapped():
                self.add_card.pack_forget()
        self.render_list()

    def _add_action(self):
        val = self.ent_add.get().strip()
        if not val:
            return
        self.app._add_friend_for_platform(self.platform, val)
        self.ent_add.delete(0, "end")
        self.render_list()

    def _render_rows(self, friends, plat_key, empty_msg):
        filtered = (
            [f for f in friends if f.get("online") or f.get("in_game")]
            if self.filter_online
            else list(friends)
        )
        if not filtered:
            tk.Label(
                self.list_frame,
                text=empty_msg,
                font=FONTS["small"],
                fg=THEME["text_muted"],
                bg=THEME["bg_surface"],
                justify="center",
                pady=26,
            ).pack(fill="x")
            return
        for f in filtered:
            in_game = bool(f.get("in_game") or f.get("in_party"))
            online = bool(f.get("online"))
            row_bg = THEME["bg_surface_alt"] if (in_game or online) else THEME["bg_input"]
            row = tk.Frame(self.list_frame, bg=row_bg, padx=12, pady=7)
            row.pack(fill="x", pady=2)
            name_fg = THEME["status_ok"] if in_game else (THEME["text_primary"] if online else THEME["text_muted"])
            tk.Label(
                row,
                text=str(f.get("name", ""))[:36],
                font=FONTS["body_bold"],
                fg=name_fg,
                bg=row_bg,
                anchor="w",
            ).pack(side="left")

            if f.get("tracked"):
                ActionButton(
                    row,
                    "✕",
                    command=lambda fn=f["name"], pk=plat_key: self.app._remove_friend_action(pk, fn),
                    variant="ghost",
                    bg_override=row_bg,
                    padx=6,
                    pady=1,
                ).pack(side="right", padx=(6, 0))

            status_txt = str(f.get("status") or ("In-Game" if in_game else ("Online" if online else "Offline")))
            variant = "ok" if in_game else ("warn" if online else "muted")
            StatusBadge(row, status_txt[:36], variant).pack(side="right")

    def render_list(self):
        s = self.app.state
        for child in self.list_frame.winfo_children():
            child.destroy()

        plat = self.platform
        if plat == "epic":
            friends = s.friends_list
            if not s.epic_ok and not friends:
                self.lbl_hdr.configure(text="EPIC FRIENDS (NOT LINKED)")
                tk.Label(
                    self.list_frame,
                    text="Link your Epic Games account in Integrations or pin a friend above.",
                    font=FONTS["small"], fg=THEME["text_muted"], bg=THEME["bg_surface"], pady=26,
                ).pack(fill="x")
            else:
                in_party = sum(1 for f in friends if f.get("in_party"))
                online = sum(1 for f in friends if f.get("in_party") or f.get("online"))
                self.lbl_hdr.configure(text=f"EPIC • Party: {in_party} • Online: {online} • Total: {len(friends)}")
                shown = [f for f in friends if f.get("in_party") or f.get("online")] if self.filter_online else friends
                normalized = []
                for f in shown:
                    tag = "★ Lang!ley Squad" if (f.get("in_party") and f.get("is_langley")) else (
                        "● In Party" if f.get("in_party") else (f.get("status") or ("Online" if f.get("online") else "Offline"))
                    )
                    normalized.append({
                        "name": f.get("name", ""),
                        "status": tag,
                        "online": bool(f.get("online")),
                        "in_game": bool(f.get("in_party")),
                        "tracked": bool(f.get("tracked")),
                    })
                self._render_rows(normalized, "epic", "No Epic friends match the current filter.")
        elif plat == "steam":
            sf = s.steam_friends
            on = sum(1 for f in sf if f.get("online") or f.get("in_game"))
            self.lbl_hdr.configure(text=f"STEAM • Online / In-Game: {on} • Total: {len(sf)}")
            self._render_rows(sf, "steam", "No Steam friends found for the current filter.")
        elif plat == "roblox":
            rf = s.roblox_friends
            on = sum(1 for f in rf if f.get("online"))
            self.lbl_hdr.configure(text=f"ROBLOX • Online: {on} • Total: {len(rf)}")
            if not s.roblox_user_id:
                tk.Label(
                    self.list_frame,
                    text="Link your Roblox username in Integrations to view your Roblox friends.",
                    font=FONTS["small"], fg=THEME["text_muted"], bg=THEME["bg_surface"], pady=26,
                ).pack(fill="x")
            else:
                self._render_rows(rf, "roblox", "No Roblox friends match the current filter.")
        elif plat == "xbox":
            gt = s.xbox_gamertag or "Not Linked"
            xf = s.xbox_friends
            on = sum(1 for f in xf if f.get("online") or f.get("in_game"))
            self.lbl_hdr.configure(text=f"XBOX LIVE ({gt}) • Active: {on} • Total: {len(xf)}")
            self._render_rows(xf, "xbox", "No Xbox Live friends cached yet. Pin a Gamertag above to track them.")
        elif plat == "discord":
            d_user = s.discord_display_name or s.discord_username or ("Connected" if s.discord_ok else "Offline")
            df = s.discord_friends
            self.lbl_hdr.configure(text=f"DISCORD ({d_user}) • Active Peers: {len(df)}")
            me = tk.Frame(self.list_frame, bg=THEME["accent_soft"], padx=12, pady=8)
            me.pack(fill="x", pady=(0, 4))
            tk.Label(
                me, text=f"★ You ({d_user[:24]})", font=FONTS["body_bold"],
                fg=THEME["status_ok"] if s.discord_ok else THEME["status_warn"], bg=THEME["accent_soft"],
            ).pack(side="left")
            StatusBadge(me, f"Broadcasting: {s.rpc_headline[:26]}", "accent").pack(side="right")
            self._render_rows(df, "discord", "No pinned Discord friends yet. Use the box above to pin one.")
        elif plat == "riot":
            rf = s.riot_friends
            on = sum(1 for f in rf if f.get("online") or f.get("in_game"))
            self.lbl_hdr.configure(text=f"RIOT GAMES • Active: {on} • Total: {len(rf)}")
            self._render_rows(rf, "riot", "No Riot friends detected yet. Open Riot Client or pin a Riot ID above.")
        elif plat == "ea":
            ef = s.ea_friends
            self.lbl_hdr.configure(text=f"EA APP • Total: {len(ef)}")
            self._render_rows(ef, "ea", "No EA App friends cached yet. Pin an EA ID above.")
        elif plat == "ubisoft":
            uf = s.ubisoft_friends
            self.lbl_hdr.configure(text=f"UBISOFT CONNECT • Total: {len(uf)}")
            self._render_rows(uf, "ubisoft", "No Ubisoft Connect friends cached yet. Pin a username above.")
        elif plat == "gog":
            gf = s.gog_friends
            self.lbl_hdr.configure(text=f"GOG GALAXY • Total: {len(gf)}")
            self._render_rows(gf, "gog", "No GOG Galaxy friends cached yet. Pin a username above.")
        elif plat == "battlenet":
            bf = s.battlenet_friends
            on = sum(1 for f in bf if f.get("online") or f.get("in_game"))
            self.lbl_hdr.configure(text=f"BATTLE.NET • Active: {on} • Total: {len(bf)}")
            self._render_rows(bf, "battlenet", "No Battle.net friends cached yet. Pin a BattleTag above.")

        self.update_scroll()

    def refresh(self):
        self.render_list()

