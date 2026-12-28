import io
import os
import time
import tempfile
import threading
import webbrowser
import winreg
import requests
import pystray
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageTk

from core.config_manager import (
    APP_TITLE,
    APP_VERSION,
    REG_NAME,
    WEB_URL,
    HTTP_HEADERS,
    ROBLOX_FALLBACK_LOGO,
    GACHA_SUB_GAME_DEFS,
    CFG,
    Reg,
    get_app_icon,
    make_roblox_fallback_thumb,
    make_game_fallback_thumb,
)
from core.state import SessionState
from core.engine import Engine
from detectors.console_detector import CONSOLE_PLATFORMS
from ui.theme import THEME, apply_dark_titlebar, make_rounded_thumb
from ui.sidebar import Sidebar
from ui.legacy_view import LEGACY_PAL, LegacyShell
from ui.modals import (
    ToolTip,
    LicenseModal,
    UpdatePromptModal,
    PatchNotesModal,
    AddCustomAppModal,
    UIChoiceModal,
)
from ui.views import (
    DashboardView,
    IntegrationsView,
    DetectorsView,
    SettingsView,
    LibraryView,
    FriendsView,
)
from soryu.ui.frame import SoryuFrame
from soryu.ui.mini_player import MiniPlayerWindow
from soryu.ui.overlay import DesktopOverlayWindow
from shikinami.ui import ShikinamiFrame


class LangleyApp(tk.Tk):
    PAL = dict(THEME)

    PRIORITY_ORDER = [
        "auto",
        "fortnite",
        "minecraft",
        "gacha",
        "riot",
        "ea",
        "ubisoft",
        "gog",
        "battlenet",
        "steam",
        "roblox",
        "xbox",
        "console",
        "custom_apps",
    ]

    def _safe_after(self, cb):
        if getattr(self, "_shutting_down", False):
            return
        try:
            if self.winfo_exists():
                self.after(0, cb)
        except Exception:
            pass

    def __init__(self, minimized=False):
        super().__init__()
        self._shutting_down = False
        self._switching_ui = False
        self.state = SessionState()
        self.engine = Engine(
            self.state,
            on_ui=lambda: self._safe_after(self.refresh_ui),
            on_update_found=lambda: self._safe_after(self._notify_update_available),
        )
        self.tray = None
        self.update_modal = None
        self.license_modal = None
        self.patch_notes_modal = None
        self.add_custom_modal = None
        self.ui_choice_modal = None
        self._soryu_mini_win = None
        self._soryu_overlay_win = None
        self._soryu_float_after_id = None

        saved_mode = str(CFG.settings.get("ui_mode") or "modern").strip().lower()
        self.ui_mode = "legacy" if saved_mode == "legacy" else "modern"
        self.PAL = dict(LEGACY_PAL if self.ui_mode == "legacy" else THEME)
        self._pending_ui_choice_prompt = (
            str(CFG.settings.get("ui_choice_prompted_version") or "").strip() != APP_VERSION
        )

        self.current_tab = "dashboard"
        self._active_shell = None
        self.sidebar = None
        self.views = {}
        self.legacy_shell = None

        self.thumb_cache = {}
        self.current_thumb_url = ""
        self._tk_preview_thumb = None
        self._ico_path = None
        self._ico_16 = None
        self._ico_32 = None
        self._ico_64 = None
        self._tk_ico_hdr = None
        self._tk_ico_hdr_legacy = None
        self._tk_default_thumb = None
        self._tk_default_thumb_legacy = None

        self.title(APP_TITLE)
        self.pil_icon = get_app_icon()
        self._setup_icons()
        self._init_toggle_vars()
        self._build_layout()
        self._init_tray()

        self.bind_all("<MouseWheel>", self._on_mousewheel)
        self._bind_shortcuts()
        self.protocol("WM_DELETE_WINDOW", self._on_window_close)

        self.engine.start()
        self.after(60, self._reapply_titlebar_icon)
        self.after(1000, self._tick)
        self.refresh_ui()

        if minimized:
            self.withdraw()
        else:
            self.deiconify()
            self.lift()
            try:
                self.attributes("-topmost", True)
                self.after(200, lambda: self.attributes("-topmost", False))
            except Exception:
                pass
            if self._pending_ui_choice_prompt:
                self.after(220, self._maybe_show_ui_choice_modal)

    def _tip(self, widget, text):
        ToolTip(widget, text, self.PAL)
        return widget

    def _setup_icons(self):
        try:
            sizes = [16, 24, 32, 48, 64]
            pil_sizes = [self.pil_icon.resize((s, s), Image.LANCZOS) for s in sizes]
            self._ico_16 = ImageTk.PhotoImage(pil_sizes[0])
            self._ico_32 = ImageTk.PhotoImage(pil_sizes[2])
            self._ico_64 = ImageTk.PhotoImage(pil_sizes[4])

            self._ico_path = os.path.join(
                tempfile.gettempdir(), "langley_window_icon_v112.ico"
            )
            pil_sizes[4].save(
                self._ico_path,
                format="ICO",
                sizes=[(s, s) for s in sizes],
                append_images=[pil_sizes[3], pil_sizes[2], pil_sizes[1], pil_sizes[0]],
            )
            self.iconbitmap(self._ico_path)
            self.wm_iconphoto(True, self._ico_64, self._ico_32, self._ico_16)
        except Exception:
            pass

        try:
            buf_hdr = io.BytesIO()
            self.pil_icon.resize((28, 28), Image.LANCZOS).save(buf_hdr, format="PNG")
            self._tk_ico_hdr = tk.PhotoImage(data=buf_hdr.getvalue())
        except Exception:
            self._tk_ico_hdr = None

        try:
            buf_leg = io.BytesIO()
            self.pil_icon.resize((22, 22), Image.LANCZOS).save(buf_leg, format="PNG")
            self._tk_ico_hdr_legacy = tk.PhotoImage(data=buf_leg.getvalue())
        except Exception:
            self._tk_ico_hdr_legacy = None

        try:
            rounded = make_rounded_thumb(
                self.pil_icon, size=80, radius=14, border_col=THEME["border_discord"]
            )
            self._tk_default_thumb = ImageTk.PhotoImage(rounded)
        except Exception:
            self._tk_default_thumb = None

        try:
            leg_thumb = self.pil_icon.resize((52, 52), Image.LANCZOS)
            self._tk_default_thumb_legacy = ImageTk.PhotoImage(leg_thumb)
        except Exception:
            self._tk_default_thumb_legacy = None

    def _reapply_titlebar_icon(self):
        try:
            if self._ico_path and os.path.exists(self._ico_path):
                self.iconbitmap(self._ico_path)
            if self._ico_64 and self._ico_32 and self._ico_16:
                self.wm_iconphoto(True, self._ico_64, self._ico_32, self._ico_16)
        except Exception:
            pass

    def _init_toggle_vars(self):
        self.v_modern_ui = tk.BooleanVar(value=(self.ui_mode == "modern"))
        self.v_auto = tk.BooleanVar(value=Reg.has_autostart())
        self.v_mini = tk.BooleanVar(value=bool(Reg.get("StartMinimized", 1)))
        self.v_close_to_tray = tk.BooleanVar(value=bool(CFG.settings.get("close_to_tray", True)))
        self.v_smart_fs = tk.BooleanVar(value=self.state.smart_fullscreen_focus)
        self.v_medal_prio = tk.BooleanVar(value=self.state.medal_priority_enabled)
        self.v_music_ingame_rpc = tk.BooleanVar(value=self.state.show_music_in_game_rpc)
        self.v_lyrics_ingame_rpc = tk.BooleanVar(value=self.state.show_lyrics_in_game_rpc)
        self.v_music_rpc = tk.BooleanVar(value=self.state.show_music_rpc)
        self.v_lyrics_rpc = tk.BooleanVar(value=self.state.show_lyrics_rpc)
        self.v_video_rpc = tk.BooleanVar(value=self.state.show_video_rpc)
        self.v_video_ingame_rpc = tk.BooleanVar(value=self.state.show_video_in_game_rpc)
        self.shikinami_rpc_vars = {
            "video": self.v_video_rpc,
            "video_in_game": self.v_video_ingame_rpc,
        }
        self.v_overlay_locked = tk.BooleanVar(
            value=bool(self.engine.soryu.config.get("overlay_locked", False))
        )
        try:
            raw_op_cfg = self.engine.soryu.config.get("overlay_opacity", 0.90)
            init_op_pct = max(
                0,
                min(100, int(round((0.90 if raw_op_cfg is None else float(raw_op_cfg)) * 100))),
            )
        except (TypeError, ValueError):
            init_op_pct = 90
        self.v_overlay_opacity = tk.IntVar(value=init_op_pct)
        self.v_overlay_trans_bg = tk.BooleanVar(
            value=bool(self.engine.soryu.config.get("overlay_transparent_bg", False))
        )
        self.v_media_rpc = self.v_music_ingame_rpc
        self.soryu_rpc_vars = {
            "music_in_game": self.v_music_ingame_rpc,
            "lyrics_in_game": self.v_lyrics_ingame_rpc,
            "music": self.v_music_rpc,
            "lyrics": self.v_lyrics_rpc,
        }

        self.v_fortnite_en = tk.BooleanVar(value=self.state.fortnite_enabled)
        self.v_steam_en = tk.BooleanVar(value=self.state.steam_enabled)
        self.v_roblox_en = tk.BooleanVar(value=self.state.roblox_enabled)
        self.v_xbox_en = tk.BooleanVar(value=self.state.xbox_enabled)
        self.v_console_en = tk.BooleanVar(value=self.state.console_enabled)
        self.v_console_xbox_en = tk.BooleanVar(value=self.state.console_xbox_enabled)
        self.v_console_psn_en = tk.BooleanVar(value=self.state.console_psn_enabled)
        self.v_console_remote_en = tk.BooleanVar(value=self.state.console_remote_capture_enabled)
        self.v_gta_enrich_en = tk.BooleanVar(value=self.state.gta_enrich_enabled)
        self.v_gta_ocr_en = tk.BooleanVar(value=self.state.gta_hud_ocr_enabled)
        self.v_diva_en = tk.BooleanVar(value=self.state.diva_enabled)
        self.v_diva_ocr_en = tk.BooleanVar(value=self.state.diva_hud_ocr_enabled)
        self.v_gacha_en = tk.BooleanVar(value=self.state.gacha_enabled)
        self.v_custom_en = tk.BooleanVar(value=self.state.custom_apps_enabled)

        self.v_riot_en = tk.BooleanVar(value=self.state.riot_enabled)
        self.v_ea_en = tk.BooleanVar(value=self.state.ea_enabled)
        self.v_ubisoft_en = tk.BooleanVar(value=self.state.ubisoft_enabled)
        self.v_gog_en = tk.BooleanVar(value=self.state.gog_enabled)
        self.v_battlenet_en = tk.BooleanVar(value=self.state.battlenet_enabled)

        self.v_mc_en = tk.BooleanVar(value=self.state.minecraft_enabled)
        self.v_mc_lunar = tk.BooleanVar(value=self.state.mc_lunar_enabled)
        self.v_mc_badlion = tk.BooleanVar(value=self.state.mc_badlion_enabled)
        self.v_mc_feather = tk.BooleanVar(value=self.state.mc_feather_enabled)
        self.v_mc_labymod = tk.BooleanVar(value=self.state.mc_labymod_enabled)
        self.v_mc_prism = tk.BooleanVar(value=self.state.mc_prism_vanilla_enabled)

        self.v_gacha_sub = {
            g["key"]: tk.BooleanVar(value=bool(self.state.gacha_sub_enabled.get(g["key"], True)))
            for g in GACHA_SUB_GAME_DEFS
        }

    def _build_layout(self):
        if self._active_shell is not None:
            try:
                self._active_shell.destroy()
            except Exception:
                pass
        self._active_shell = None
        self.sidebar = None
        self.views = {}
        self.legacy_shell = None
        self.current_thumb_url = ""

        if self.ui_mode == "legacy":
            self.PAL = dict(LEGACY_PAL)
            self.resizable(False, False)
            self.minsize(500, 616)
            self.geometry("500x616")
            self.configure(bg=LEGACY_PAL["outer_bg"])
            shell = LegacyShell(self, self)
            shell.pack(fill="both", expand=True)
            self._active_shell = shell
            self.legacy_shell = shell
            shell.switch_tab(self.current_tab)
            self.current_tab = shell.current_tab
        else:
            self.PAL = dict(THEME)
            self.resizable(True, True)
            self.minsize(860, 560)
            self.geometry("1040x680")
            self.configure(bg=THEME["bg_app"])
            apply_dark_titlebar(self)

            shell = tk.Frame(self, bg=THEME["bg_app"])
            shell.pack(fill="both", expand=True)
            self._active_shell = shell

            self.sidebar = Sidebar(
                shell,
                icon_photo=self._tk_ico_hdr,
                on_select_tab=self._switch_tab,
                on_open_ipc=lambda: self._switch_tab("settings"),
                on_hide_tray=self.withdraw,
                on_quit=self.shutdown,
                on_open_update=self._show_update_modal,
                on_open_patch_notes=self._show_patch_notes_modal,
            )
            self.sidebar.pack(side="left", fill="y")

            content = tk.Frame(shell, bg=THEME["bg_app"])
            content.pack(side="left", fill="both", expand=True)

            self.views = {
                "dashboard": DashboardView(content, self),
                "soryu": SoryuFrame(
                    content,
                    self.engine.soryu,
                    rpc_toggle_vars=self.soryu_rpc_vars,
                    on_rpc_toggles_changed=self._toggle_music_lyrics_rpc,
                    on_toggle_mini=self.toggle_soryu_mini_player,
                    on_toggle_overlay=self.toggle_soryu_overlay,
                    embedded=True,
                    overlay_locked_var=self.v_overlay_locked,
                    on_toggle_overlay_lock=self.toggle_soryu_overlay_lock,
                    overlay_opacity_var=self.v_overlay_opacity,
                    on_set_overlay_opacity=self.set_soryu_overlay_opacity,
                    overlay_trans_bg_var=self.v_overlay_trans_bg,
                    on_set_overlay_trans_bg=self.set_soryu_overlay_transparent_bg,
                ),
                "shikinami": ShikinamiFrame(
                    content,
                    self.engine.shikinami,
                    rpc_toggle_vars=self.shikinami_rpc_vars,
                    on_rpc_toggles_changed=self._toggle_video_rpc,
                ),
                "integrations": IntegrationsView(content, self),
                "detectors": DetectorsView(content, self),
                "settings": SettingsView(content, self),
                "library": LibraryView(content, self),
                "friends": FriendsView(content, self),
            }
            self._switch_tab(self.current_tab)

    def _switch_tab(self, tab_key):
        alias = {
            "accounts": "integrations",
            "media": "soryu",
            "music": "soryu",
            "video": "shikinami",
            "watching": "shikinami",
            "shiki": "shikinami",
            "gamehub": "library",
            "steam": "library",
            "launchers": "library",
        }
        if self.ui_mode == "legacy":
            legacy_target = "media" if tab_key in ("soryu", "music") else tab_key
            self.current_tab = legacy_target
            if self.legacy_shell is not None:
                self.legacy_shell.switch_tab(legacy_target)
            return

        key = alias.get(tab_key, tab_key)
        if key not in self.views:
            key = "dashboard"
        self.current_tab = key
        if self.sidebar is not None:
            self.sidebar.set_active(key)

        for k, view in self.views.items():
            if k == key:
                view.pack(fill="both", expand=True)
            else:
                view.pack_forget()

        active_view = self.views[key]
        if hasattr(active_view, "refresh"):
            active_view.refresh()
        if hasattr(active_view, "update_scroll"):
            active_view.update_scroll()

    def _toggle_ui_mode(self):
        if self._switching_ui:
            return
        target = "modern" if bool(self.v_modern_ui.get()) else "legacy"
        self._set_ui_mode(target, mark_prompted=True)

    def _set_ui_mode(self, mode, mark_prompted=False):
        norm = "legacy" if str(mode).strip().lower() == "legacy" else "modern"
        with CFG.lock:
            CFG.settings["ui_mode"] = norm
            if mark_prompted:
                CFG.settings["ui_choice_prompted_version"] = APP_VERSION
            CFG.save_settings()

        prev_switching = self._switching_ui
        self._switching_ui = True
        try:
            self.v_modern_ui.set(norm == "modern")
            if norm != self.ui_mode:
                self.ui_mode = norm
                self._build_layout()
                self._reapply_titlebar_icon()
            self.refresh_ui()
        finally:
            self._switching_ui = prev_switching

    def _maybe_show_ui_choice_modal(self):
        if getattr(self, "_shutting_down", False) or not self._pending_ui_choice_prompt:
            return
        if self.ui_choice_modal and self.ui_choice_modal.winfo_exists():
            self.ui_choice_modal.lift()
            return
        self.ui_choice_modal = UIChoiceModal(
            self,
            self.PAL,
            current_mode=self.ui_mode,
            on_choose=self._on_ui_choice_selected,
        )

    def _on_ui_choice_selected(self, mode):
        self._pending_ui_choice_prompt = False
        self._set_ui_mode(mode, mark_prompted=True)

    def _bind_shortcuts(self):
        def _in_text_input():
            try:
                w = self.focus_get()
            except Exception:
                return False
            if w is None:
                return False
            return w.winfo_class() in ("Entry", "Text", "TEntry", "TCombobox")

        def _on_pause(_e=None):
            if _in_text_input():
                return
            self._pause_action()

        def _on_rescan(_e=None):
            if _in_text_input():
                return
            threading.Thread(target=self.engine.rescan, daemon=True).start()

        def _make_tab_handler(tab_key):
            def _handler(_e=None):
                if _in_text_input():
                    return
                self._switch_tab(tab_key)
            return _handler

        self.bind_all("<Control-p>", _on_pause)
        self.bind_all("<Control-P>", _on_pause)
        self.bind_all("<Control-r>", _on_rescan)
        self.bind_all("<Control-R>", _on_rescan)
        for idx, key in enumerate(("dashboard", "soryu", "shikinami", "integrations", "detectors", "settings"), start=1):
            self.bind_all(f"<Control-Key-{idx}>", _make_tab_handler(key))

    def _on_mousewheel(self, event):
        if self.patch_notes_modal and self.patch_notes_modal.winfo_exists():
            self.patch_notes_modal.on_mousewheel(event)
            return
        if self.ui_mode == "legacy":
            if self.legacy_shell is not None:
                self.legacy_shell.scroll_wheel(event.delta)
            return
        view = self.views.get(self.current_tab)
        if view is not None and hasattr(view, "scroll_wheel"):
            view.scroll_wheel(event.delta)

    def _on_window_close(self):
        if bool(self.v_close_to_tray.get()):
            self.withdraw()
        else:
            self.shutdown()

    def _init_tray(self):
        img = self.pil_icon.resize((64, 64), Image.LANCZOS)
        items = [
            pystray.MenuItem(f"Open {APP_TITLE}", lambda *_: self.after(0, self._show), default=True),
            pystray.MenuItem("Pause / Resume Discord RPC", lambda *_: self._safe_after(self._pause_action)),
            pystray.MenuItem("Play / Pause Media", lambda *_: self.engine.media_play_pause()),
            pystray.MenuItem("Next Track", lambda *_: self.engine.media_next_track()),
            pystray.MenuItem("Show / Hide Lyrics Overlay", lambda *_: self._safe_after(self.toggle_soryu_overlay)),
            pystray.MenuItem("Lock / Unlock Lyrics Overlay", lambda *_: self._safe_after(self.toggle_soryu_overlay_lock)),
            pystray.MenuItem(
                "Re-Assert RPC Priority (Medal Guard)",
                lambda *_: threading.Thread(target=self.engine.force_reassert_rpc, daemon=True).start(),
            ),
        ]
        if not getattr(self.engine.updater, "STORE_MANAGED", False):
            items.append(
                pystray.MenuItem(
                    "Check for Updates",
                    lambda *_: threading.Thread(
                        target=lambda: self.engine.updater.check_now(manual=True),
                        daemon=True,
                    ).start(),
                )
            )
        items.extend([
            pystray.MenuItem(
                "Refresh Stats Now",
                lambda *_: threading.Thread(target=self.engine.rescan, daemon=True).start(),
            ),
            pystray.MenuItem("Visit asukaa.de", lambda *_: webbrowser.open(WEB_URL)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit Completely", self.shutdown),
        ])
        self.tray = pystray.Icon(REG_NAME, img, APP_TITLE, pystray.Menu(*items))

        def _safe_tray_run():
            try:
                self.tray.run()
            except Exception:
                pass

        threading.Thread(target=_safe_tray_run, daemon=True).start()

    def _show(self):
        self.deiconify()
        self.lift()
        self.focus_force()
        self._reapply_titlebar_icon()
        if self.ui_mode == "modern":
            apply_dark_titlebar(self)
        if self._pending_ui_choice_prompt:
            self.after(150, self._maybe_show_ui_choice_modal)

    def shutdown(self, *_):
        if getattr(self, "_shutting_down", False):
            return
        self._shutting_down = True
        if self._soryu_float_after_id is not None:
            try:
                self.after_cancel(self._soryu_float_after_id)
            except Exception:
                pass
            self._soryu_float_after_id = None
        for attr in ("_soryu_mini_win", "_soryu_overlay_win"):
            win = getattr(self, attr, None)
            setattr(self, attr, None)
            if win is not None:
                try:
                    win.destroy()
                except Exception:
                    pass

        def _bg_stop():
            try:
                if self.tray:
                    self.tray.stop()
            except Exception:
                pass
            try:
                self.engine.stop()
            except Exception:
                pass

        threading.Thread(target=_bg_stop, daemon=True).start()

        def _begin_ui_close():
            try:
                self.withdraw()
            except Exception:
                pass
            self.after(300, self._finalize_destroy)

        try:
            self.after(0, _begin_ui_close)
        except Exception:
            self._finalize_destroy()

    def _finalize_destroy(self):
        try:
            self.quit()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass

    @staticmethod
    def _fmt_sec(sec):
        sec = max(0, int(sec))
        m, s = divmod(sec, 60)
        return f"{m:02d}:{s:02d}"

    def _current_media_click_url(self) -> str:
        s = self.state
        plat = s.active_platform()
        if s.listening_rpc_active or (plat == "idle" and s.media_title):
            return self.engine.soryu.current_track_url()
        if s.watching_rpc_active or (plat == "idle" and s.video_title):
            item = self.engine.shikinami.snapshot().item
            if item and item.video_url and item.video_url.startswith(("http://", "https://")):
                return item.video_url
        return ""

    def _open_current_media_url(self, _event=None) -> str:
        url = self._current_media_click_url()
        if url:
            try:
                webbrowser.open(url)
                return url
            except Exception:
                return ""
        return ""

    def _apply_preview_thumb_widget(self, tk_img):
        self._tk_preview_thumb = tk_img
        if self.ui_mode == "legacy":
            if self.legacy_shell is not None:
                self.legacy_shell.set_preview_thumb(tk_img)
        else:
            dash = self.views.get("dashboard")
            if dash is not None and hasattr(dash, "lbl_rpc_thumb"):
                dash.lbl_rpc_thumb.configure(image=tk_img)

    def _request_thumbnail(self, url):
        mode = self.ui_mode
        plat = self.state.active_platform()
        headline = self.state.rpc_headline or ""
        details = (self.state.rpc_details or "")[:36]
        raw_len = 0
        if self.state.listening_rpc_active:
            rb = getattr(self.engine.soryu.snapshot().track, "album_art_bytes", None)
            raw_len = len(rb) if rb else 0
        elif self.state.watching_rpc_active:
            rb = getattr(self.engine.shikinami.snapshot().item, "thumb_bytes", None)
            raw_len = len(rb) if rb else 0
        cache_key = f"{mode}::{url}::{plat}::{headline[:24]}::{details}::{raw_len}"
        if (not url and not raw_len) or cache_key == self.current_thumb_url:
            return
        self.current_thumb_url = cache_key
        if cache_key in self.thumb_cache:
            self._apply_preview_thumb_widget(self.thumb_cache[cache_key])
            return
        threading.Thread(
            target=self._fetch_thumb_worker,
            args=(url, cache_key, plat, headline, mode),
            daemon=True,
        ).start()

    def _fetch_thumb_worker(self, url, cache_key, plat, headline, mode):
        pil_img = None
        clean_title = (headline or "").replace(" with Lang!ley", "").strip()
        target_size = 52 if mode == "legacy" else 80

        def _format_thumb(raw_im):
            if mode == "legacy":
                im = raw_im.convert("RGBA")
                w, h = im.size
                if w != h:
                    side = min(w, h)
                    im = im.crop(((w - side) // 2, (h - side) // 2, (w - side) // 2 + side, (h - side) // 2 + side))
                im = im.resize((52, 52), Image.LANCZOS)
                framed = Image.new("RGBA", (56, 56), LEGACY_PAL["border_dark"])
                framed.paste(im, (2, 2), im)
                return framed
            return make_rounded_thumb(raw_im, size=80, radius=14, border_col=THEME["border_discord"])

        try:
            if self.state.listening_rpc_active:
                tr = self.engine.soryu.snapshot().track
                raw_bytes = getattr(tr, "album_art_bytes", None)
                if raw_bytes:
                    raw = Image.open(io.BytesIO(raw_bytes)).convert("RGBA")
                    pil_img = _format_thumb(raw)
                elif tr is not None and tr.uri:
                    local_im = self.engine.soryu.art.load_local_cover(tr.uri)
                    if local_im is not None:
                        pil_img = _format_thumb(local_im)
            elif self.state.watching_rpc_active:
                raw_bytes = getattr(self.engine.shikinami.snapshot().item, "thumb_bytes", None)
                if raw_bytes:
                    raw = Image.open(io.BytesIO(raw_bytes)).convert("RGBA")
                    pil_img = _format_thumb(raw)
            if pil_img is None and url and url.startswith("http") and not (url == ROBLOX_FALLBACK_LOGO and "wikimedia" in url):
                r = requests.get(url, headers=HTTP_HEADERS, timeout=4.5)
                if r.status_code == 200 and r.content:
                    raw = Image.open(io.BytesIO(r.content)).convert("RGBA")
                    pil_img = _format_thumb(raw)
        except Exception:
            pil_img = None

        if pil_img is None:
            is_roblox = (
                url == ROBLOX_FALLBACK_LOGO
                or "roblox" in (url or "").lower()
                or plat == "roblox"
            )
            try:
                fb = (
                    make_roblox_fallback_thumb(target_size, clean_title)
                    if is_roblox
                    else make_game_fallback_thumb(plat, clean_title, target_size)
                )
                pil_img = fb if mode == "legacy" else make_rounded_thumb(fb, size=80, radius=14, border_col=THEME["border_discord"])
            except Exception:
                pil_img = None

        if pil_img is not None:
            self._safe_after(lambda: self._apply_thumb(cache_key, pil_img))

    def _apply_thumb(self, cache_key, pil_img):
        if getattr(self, "_shutting_down", False) or not self.winfo_exists():
            return
        try:
            tk_img = ImageTk.PhotoImage(pil_img)
            if len(self.thumb_cache) > 64:
                self.thumb_cache.clear()
            self.thumb_cache[cache_key] = tk_img
            if self.current_thumb_url == cache_key:
                self._apply_preview_thumb_widget(tk_img)
        except Exception:
            pass

    def _tick(self):
        if getattr(self, "_shutting_down", False):
            return
        try:
            if not self.winfo_exists():
                return
            if self.ui_mode == "legacy":
                if self.legacy_shell is not None:
                    self.legacy_shell.tick()
            else:
                if self.sidebar is not None:
                    self.sidebar.refresh(self.state, self.engine.rpc, updater=self.engine.updater)
                view = self.views.get(self.current_tab)
                if view is not None and hasattr(view, "tick"):
                    view.tick()
            self.after(1000, self._tick)
        except Exception:
            pass

    def refresh_ui(self):
        if getattr(self, "_shutting_down", False):
            return
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return

        self._request_thumbnail(self.state.rpc_image_url)
        if self.ui_mode == "legacy":
            if self.legacy_shell is not None:
                self.legacy_shell.refresh()
            return

        if self.sidebar is not None:
            self.sidebar.refresh(self.state, self.engine.rpc, updater=self.engine.updater)

        for key in ("dashboard", "integrations", "detectors", "settings"):
            view = self.views.get(key)
            if view is not None and hasattr(view, "refresh"):
                view.refresh()

        if self.current_tab == "library" and "library" in self.views:
            self.views["library"].refresh()
        elif self.current_tab == "friends" and "friends" in self.views:
            self.views["friends"].refresh()

    def _show_license_modal(self):
        if self.license_modal and self.license_modal.winfo_exists():
            self.license_modal.lift()
            return
        self.license_modal = LicenseModal(self, self.PAL)

    def _show_patch_notes_modal(self):
        if self.patch_notes_modal and self.patch_notes_modal.winfo_exists():
            self.patch_notes_modal.lift()
            return
        self.patch_notes_modal = PatchNotesModal(self, self.PAL)

    def _show_add_custom_modal(self):
        if self.add_custom_modal and self.add_custom_modal.winfo_exists():
            self.add_custom_modal.lift()
            return
        self.add_custom_modal = AddCustomAppModal(
            self, self.PAL, on_save=self._save_custom_app_callback
        )

    def _save_custom_app_callback(self, exe_path, name, status_text, icon_url):
        self.engine.custom_apps.add_app(exe_path, name, status_text, icon_url)
        if self.ui_mode == "legacy" and self.legacy_shell is not None:
            self.legacy_shell.render_custom_apps()
            self.legacy_shell.render_games()
        else:
            if "detectors" in self.views:
                self.views["detectors"].render_custom_apps()
            if self.current_tab == "library" and "library" in self.views:
                self.views["library"].render_games()
        self.refresh_ui()

    def _notify_update_available(self):
        if getattr(self.engine.updater, "STORE_MANAGED", False):
            return
        self.refresh_ui()
        ver = self.state.update_version or "latest"
        if self.tray:
            try:
                self.tray.notify(
                    f"Downloading and installing Lang!ley v{ver} automatically. It will restart when finished.",
                    f"{APP_TITLE} Auto-Update",
                )
            except Exception:
                pass
        self._start_auto_update()

    def _start_auto_update(self):
        updater = getattr(self.engine, "updater", None)
        if updater is None or getattr(updater, "STORE_MANAGED", False):
            return
        if not self.state.update_available:
            return
        started = updater.download_and_install(
            on_progress=lambda pct, txt: self._safe_after(lambda: self._on_auto_update_progress(pct, txt)),
            on_error=lambda err: self._safe_after(lambda: self._on_auto_update_error(err)),
            on_shutdown=lambda: self._safe_after(self.shutdown),
        )
        if started:
            self.refresh_ui()

    def _on_auto_update_progress(self, _pct, txt):
        if getattr(self, "_shutting_down", False):
            return
        if self.ui_mode == "legacy" and self.legacy_shell is not None:
            self.legacy_shell.set_update_status(txt)
        elif self.sidebar is not None:
            self.sidebar.refresh(self.state, self.engine.rpc, updater=self.engine.updater)

    def _on_auto_update_error(self, _err):
        if getattr(self, "_shutting_down", False):
            return
        self.refresh_ui()

    def _show_update_modal(self):
        if getattr(self.engine.updater, "STORE_MANAGED", False) or not self.state.update_available:
            return
        self._start_auto_update()

    def _browse_custom_exe_inline(self):
        path = filedialog.askopenfilename(
            parent=self,
            title="Select Application or Game Executable (.exe)",
            filetypes=[("Executable Files", "*.exe"), ("All Files", "*.*")],
        )
        if not path:
            return
        stem = os.path.splitext(os.path.basename(path))[0]
        clean = stem.replace("-Win64-Shipping", "").replace("_", " ").strip()
        if self.ui_mode == "legacy" and self.legacy_shell is not None:
            self.legacy_shell.set_custom_inline_exe(path, clean)
        elif "detectors" in self.views:
            det = self.views["detectors"]
            det.ent_custom_exe.delete(0, "end")
            det.ent_custom_exe.insert(0, path)
            if not det.ent_custom_name.get().strip():
                det.ent_custom_name.insert(0, clean)

    def _add_custom_exe_inline(self):
        if self.ui_mode == "legacy" and self.legacy_shell is not None:
            exe_path, name, st, icon = self.legacy_shell.get_custom_inline_fields()
            if not exe_path:
                self._browse_custom_exe_inline()
                exe_path, name, st, icon = self.legacy_shell.get_custom_inline_fields()
                if not exe_path:
                    return
            self.engine.custom_apps.add_app(exe_path, name, st, icon)
            self.legacy_shell.clear_custom_inline_fields()
            self.legacy_shell.render_custom_apps()
            self.legacy_shell.render_games()
            self.refresh_ui()
            return

        det = self.views["detectors"]
        exe_path = det.ent_custom_exe.get().strip()
        if not exe_path:
            self._browse_custom_exe_inline()
            exe_path = det.ent_custom_exe.get().strip()
            if not exe_path:
                return
        name = det.ent_custom_name.get().strip()
        st = det.ent_custom_state.get().strip() or "In Game"
        icon = det.ent_custom_icon.get().strip()
        self.engine.custom_apps.add_app(exe_path, name, st, icon)
        det.ent_custom_exe.delete(0, "end")
        det.ent_custom_name.delete(0, "end")
        det.ent_custom_icon.delete(0, "end")
        det.render_custom_apps()
        if self.current_tab == "library":
            self.views["library"].render_games()
        self.refresh_ui()

    def _remove_custom_exe_action(self, exe_key):
        self.engine.custom_apps.remove_app(exe_key)
        if self.ui_mode == "legacy" and self.legacy_shell is not None:
            self.legacy_shell.render_custom_apps()
            self.legacy_shell.render_games()
        else:
            if "detectors" in self.views:
                self.views["detectors"].render_custom_apps()
            if self.current_tab == "library" and "library" in self.views:
                self.views["library"].render_games()
        self.refresh_ui()

    def _set_account_pending_badge(self, plat, text):
        if self.ui_mode == "legacy" and self.legacy_shell is not None:
            self.legacy_shell.set_account_badge(plat, text, "status_warn")
        elif "integrations" in self.views:
            badge = self.views["integrations"].badges.get(plat)
            if badge is not None:
                badge.set(text, "warn")

    def _epic_action(self):
        self.state.auth_pending["epic"] = True
        self.refresh_ui()

        def _done():
            self.state.auth_pending["epic"] = False
            self.engine.sync_rpc(force=True)

        self.engine.epic.login(done_cb=_done)

    def _browser_login_action(self, plat):
        if plat == "epic":
            self._epic_action()
            return
        self.state.auth_pending[plat] = True
        self.refresh_ui()
        self.engine.auth.start_browser_login(plat)
        if plat == "psn":
            self._start_psn_clipboard_watch()

    def _start_psn_clipboard_watch(self):
        try:
            self._psn_clip_baseline = self.clipboard_get()
        except Exception:
            self._psn_clip_baseline = ""
        self._psn_clip_deadline = time.time() + 90.0
        self.after(1200, self._poll_psn_clipboard)

    def _poll_psn_clipboard(self):
        if getattr(self, "_shutting_down", False):
            return
        if not self.state.auth_pending.get("psn") or time.time() > getattr(self, "_psn_clip_deadline", 0.0):
            return
        try:
            clip = self.clipboard_get()
        except Exception:
            clip = ""
        if clip and clip != getattr(self, "_psn_clip_baseline", ""):
            _, npsso = self.engine.console._extract_npsso_or_id(clip)
            if npsso:
                self._psn_clip_baseline = clip
                if self.ui_mode == "legacy" and self.legacy_shell is not None:
                    self.legacy_shell.set_psn_input(npsso)
                elif "integrations" in self.views:
                    self.views["integrations"].set_psn_input(npsso)
                self._validate_and_link_psn(npsso)
                return
        self.after(1200, self._poll_psn_clipboard)

    def _validate_and_link_psn(self, raw_val):
        val = str(raw_val or "").strip()
        if not val:
            return
        self._set_account_pending_badge("psn", "⏳ Validating PSN...")

        def _work():
            ok = self.engine.console.link_psn(val)
            self.state.auth_pending["psn"] = False
            if ok:
                self.engine.rescan()
            else:
                self._safe_after(self.refresh_ui)

        threading.Thread(target=_work, daemon=True).start()

    def _paste_link_psn_action(self):
        try:
            clip = self.clipboard_get().strip()
        except Exception:
            clip = ""
        if not clip:
            messagebox.showinfo(
                f"{APP_TITLE} — PlayStation",
                "Clipboard is empty. Sign in to PlayStation, open ssocookie, copy the token, then click Paste Token.",
                parent=self,
            )
            return
        if self.ui_mode == "legacy" and self.legacy_shell is not None:
            self.legacy_shell.set_psn_input(clip)
        elif "integrations" in self.views:
            self.views["integrations"].set_psn_input(clip)
        self._validate_and_link_psn(clip)

    def _auto_detect_account_action(self, plat):
        self._set_account_pending_badge(plat, "⏳ Scanning PC...")

        def _work():
            if plat == "epic":
                self.engine.epic.load()
            elif plat == "steam":
                self.engine.steam.reset_steam_account()
            elif plat == "gacha":
                self.engine.gacha.reset_profile()
            elif plat.startswith("gacha_"):
                gkey = plat.replace("gacha_", "", 1)
                self.engine.gacha.detect_game_account(gkey, from_browser_callback=False)
            elif plat == "battlenet":
                self.engine.battlenet.detect_local_account()
            elif plat == "riot":
                self.engine.riot.detect_local_account()
            elif plat == "roblox":
                self.engine.roblox.detect_local_account()
            elif plat == "xbox":
                self.engine.xbox.reset_gamertag()
                self.engine.console.detect_local_accounts()
            elif plat == "psn":
                self.engine.console.detect_local_psn_account()
            elif plat == "ea":
                self.engine.ea.detect_local_account()
            elif plat == "ubisoft":
                self.engine.ubisoft.detect_local_account()
            elif plat == "gog":
                self.engine.gog.detect_local_account()
            elif plat == "minecraft":
                self.engine.minecraft.detect_local_account()
            self.engine.sync_rpc(force=True)

        threading.Thread(target=_work, daemon=True).start()

    def _unlink_account_action(self, plat):
        self.state.auth_pending[plat] = False
        self.state.clear_token_health(plat)
        if plat == "epic":
            self.engine.epic.unlink()
        elif plat == "steam":
            self.engine.steam.unlink_steam()
        elif plat == "gacha":
            self.engine.gacha.unlink()
        elif plat.startswith("gacha_"):
            gkey = plat.replace("gacha_", "", 1)
            self.engine.gacha.unlink_game(gkey)
        elif plat == "battlenet":
            self.engine.battlenet.unlink()
        elif plat == "riot":
            self.engine.riot.unlink()
        elif plat == "roblox":
            self.engine.roblox.unlink()
        elif plat == "xbox":
            self.engine.console.unlink_xbox()
        elif plat == "psn":
            self.engine.console.unlink_psn()
        elif plat == "ea":
            self.engine.ea.unlink()
        elif plat == "ubisoft":
            self.engine.ubisoft.unlink()
        elif plat == "gog":
            self.engine.gog.unlink()
        elif plat == "minecraft":
            self.engine.minecraft.unlink()

        if self.ui_mode == "legacy" and self.legacy_shell is not None:
            self.legacy_shell.clear_account_input(plat)
        elif "integrations" in self.views:
            inp = self.views["integrations"].inputs.get(plat)
            if inp is not None:
                inp.delete(0, "end")
        self.refresh_ui()
        threading.Thread(target=lambda: self.engine.sync_rpc(force=True), daemon=True).start()

    def _manual_link_account_action(self, plat):
        if self.ui_mode == "legacy" and self.legacy_shell is not None:
            val = self.legacy_shell.get_account_input(plat)
        elif "integrations" in self.views:
            inp = self.views["integrations"].inputs.get(plat)
            val = inp.get().strip() if inp is not None else ""
        else:
            val = ""

        if plat == "psn":
            if not val:
                self._paste_link_psn_action()
            else:
                self._validate_and_link_psn(val)
            return
        if not val:
            if plat == "gacha" or plat.startswith("gacha_"):
                self._auto_detect_account_action(plat)
            return
        self._set_account_pending_badge(plat, "⏳ Linking...")

        def _work():
            self.engine.auth.link_platform_value(plat, val)
            self.engine.sync_rpc(force=True)

        threading.Thread(target=_work, daemon=True).start()

    def _reset_account_settings_action(self):
        confirmed = messagebox.askyesno(
            f"{APP_TITLE} — Reset Account Settings",
            "This will clear all stored account tokens, cookies, PSN/Xbox sessions, and linked platform profiles from %APPDATA%\\Lang!ley and unlink all active sessions.\n\nContinue?",
            parent=self,
        )
        if not confirmed:
            return
        self.engine.reset_all_accounts()
        if self.ui_mode == "legacy" and self.legacy_shell is not None:
            self.legacy_shell.clear_account_inputs()
            self.legacy_shell.clear_console_override()
        else:
            if "integrations" in self.views:
                self.views["integrations"].clear_inputs()
            if "detectors" in self.views:
                self.views["detectors"].clear_override_input()
        self.refresh_ui()

    def _save_cfg(self):
        Reg.update_startup(self.v_auto.get(), self.v_mini.get())
        self.refresh_ui()

    def _save_close_to_tray(self):
        with CFG.lock:
            CFG.settings["close_to_tray"] = bool(self.v_close_to_tray.get())
            CFG.save_settings()
        self.refresh_ui()

    def _reconnect_discord_action(self):
        def _work():
            rpc = self.engine.rpc
            rpc.reset_backoff()
            try:
                rpc._close(record_disconnect=False)
            except Exception:
                pass
            ok = rpc.connect()
            self.state.discord_ok = bool(ok)
            if ok:
                if self.state.active_platform() == "idle":
                    self.engine.soryu.force_republish_presence()
                    self.engine.shikinami.force_republish_presence()
                self.engine.sync_rpc(force=True)
            self._safe_after(self.refresh_ui)

        threading.Thread(target=_work, daemon=True).start()

    def _pause_action(self):
        self.state.active = not self.state.active
        if self.state.active:
            threading.Thread(target=lambda: self.engine.sync_rpc(force=True), daemon=True).start()
        else:
            threading.Thread(target=self.engine.clear_rpc, daemon=True).start()
        self.refresh_ui()

    def _toggle_smart_fullscreen(self):
        val = bool(self.v_smart_fs.get())
        self.state.smart_fullscreen_focus = val
        Reg.set("SmartFullscreenFocus", int(val), winreg.REG_DWORD)
        if not val:
            self.state.fullscreen_focus_active = False
        self.refresh_ui()
        threading.Thread(target=lambda: self.engine.sync_rpc(force=True), daemon=True).start()

    def _toggle_music_lyrics_rpc(self):
        mi = bool(self.v_music_ingame_rpc.get())
        li = bool(self.v_lyrics_ingame_rpc.get())
        m = bool(self.v_music_rpc.get())
        ly = bool(self.v_lyrics_rpc.get())
        self.state.show_music_in_game_rpc = mi
        self.state.show_lyrics_in_game_rpc = li
        self.state.show_music_rpc = m
        self.state.show_lyrics_rpc = ly
        self.state.show_media_rpc = mi
        Reg.set("ShowMusicInGameRPC", int(mi), winreg.REG_DWORD)
        Reg.set("ShowLyricsInGameRPC", int(li), winreg.REG_DWORD)
        Reg.set("ShowMusicRPC", int(m), winreg.REG_DWORD)
        Reg.set("ShowLyricsRPC", int(ly), winreg.REG_DWORD)
        Reg.set("ShowMediaRPC", int(mi), winreg.REG_DWORD)
        self.engine.soryu.notify_rpc_settings_changed()
        self.refresh_ui()
        threading.Thread(target=lambda: self.engine.sync_rpc(force=True), daemon=True).start()

    def _toggle_media_rpc(self):
        self._toggle_music_lyrics_rpc()

    def _toggle_video_rpc(self):
        vid = bool(self.v_video_rpc.get())
        vid_ig = bool(self.v_video_ingame_rpc.get())
        self.state.show_video_rpc = vid
        self.state.show_video_in_game_rpc = vid_ig
        Reg.set("ShowVideoRPC", int(vid), winreg.REG_DWORD)
        Reg.set("ShowVideoInGameRPC", int(vid_ig), winreg.REG_DWORD)
        self.engine.shikinami.notify_rpc_settings_changed()
        self.refresh_ui()
        threading.Thread(target=lambda: self.engine.sync_rpc(force=True), daemon=True).start()

    def toggle_soryu_mini_player(self):
        if self._soryu_mini_win is not None and self._soryu_mini_win.winfo_exists():
            self._soryu_mini_win.close()
            self._soryu_mini_win = None
            return
        self._soryu_mini_win = MiniPlayerWindow(
            self,
            self.engine.soryu,
            on_close=lambda: setattr(self, "_soryu_mini_win", None),
            on_prev=self.engine.media_prev_track,
            on_toggle=self.engine.media_play_pause,
            on_next=self.engine.media_next_track,
        )
        self._ensure_soryu_float_tick()

    def _on_overlay_opacity_changed(self, alpha):
        pct = max(0, min(100, int(round(float(alpha) * 100))))
        if int(self.v_overlay_opacity.get()) != pct:
            self.v_overlay_opacity.set(pct)

    def set_soryu_overlay_opacity(self, pct):
        val = max(0, min(100, int(round(float(pct)))))
        alpha = round(val / 100.0, 2)
        self.engine.soryu.config.set("overlay_opacity", alpha)
        if int(self.v_overlay_opacity.get()) != val:
            self.v_overlay_opacity.set(val)
        if self._soryu_overlay_win is not None and self._soryu_overlay_win.winfo_exists():
            self._soryu_overlay_win.set_opacity(alpha)

    def set_soryu_overlay_transparent_bg(self, enabled):
        flag = bool(enabled)
        self.engine.soryu.config.set("overlay_transparent_bg", flag)
        if bool(self.v_overlay_trans_bg.get()) != flag:
            self.v_overlay_trans_bg.set(flag)
        if self._soryu_overlay_win is not None and self._soryu_overlay_win.winfo_exists():
            self._soryu_overlay_win.set_transparent_bg(flag)

    def _on_overlay_lock_changed(self, locked):
        flag = bool(locked)
        if bool(self.v_overlay_locked.get()) != flag:
            self.v_overlay_locked.set(flag)
        self.refresh_ui()

    def set_soryu_overlay_locked(self, locked):
        flag = bool(locked)
        self.engine.soryu.config.set("overlay_locked", flag)
        if bool(self.v_overlay_locked.get()) != flag:
            self.v_overlay_locked.set(flag)
        if self._soryu_overlay_win is not None and self._soryu_overlay_win.winfo_exists():
            self._soryu_overlay_win.set_locked(flag)
        self.refresh_ui()

    def toggle_soryu_overlay_lock(self):
        self.set_soryu_overlay_locked(not bool(self.v_overlay_locked.get()))

    def toggle_soryu_overlay(self):
        if self._soryu_overlay_win is not None and self._soryu_overlay_win.winfo_exists():
            self._soryu_overlay_win.close()
            self._soryu_overlay_win = None
            return
        self._soryu_overlay_win = DesktopOverlayWindow(
            self,
            self.engine.soryu,
            on_close=lambda: setattr(self, "_soryu_overlay_win", None),
            on_lock_changed=lambda v: self._safe_after(lambda val=v: self._on_overlay_lock_changed(val)),
            on_opacity_changed=lambda a: self._safe_after(lambda av=a: self._on_overlay_opacity_changed(av)),
        )
        self._ensure_soryu_float_tick()

    def _ensure_soryu_float_tick(self):
        if self._soryu_float_after_id is not None or getattr(self, "_shutting_down", False):
            return
        self._tick_soryu_floats()

    def _tick_soryu_floats(self):
        self._soryu_float_after_id = None
        if getattr(self, "_shutting_down", False):
            return
        mini_alive = self._soryu_mini_win is not None and self._soryu_mini_win.winfo_exists()
        ov_alive = self._soryu_overlay_win is not None and self._soryu_overlay_win.winfo_exists()
        if not mini_alive and not ov_alive:
            return
        snap = self.engine.soryu.snapshot()
        if mini_alive:
            self._soryu_mini_win.refresh(snap)
        if ov_alive:
            self._soryu_overlay_win.refresh(snap)
        try:
            self._soryu_float_after_id = self.after(200, self._tick_soryu_floats)
        except Exception:
            pass

    def _toggle_medal_priority(self):
        val = bool(self.v_medal_prio.get())
        self.state.medal_priority_enabled = val
        Reg.set("MedalPriorityRPC", int(val), winreg.REG_DWORD)
        self.refresh_ui()
        if val:
            threading.Thread(target=self.engine.force_reassert_rpc, daemon=True).start()
        else:
            threading.Thread(target=lambda: self.engine.sync_rpc(force=True), daemon=True).start()

    def _set_priority_mode(self, mode_key):
        nxt = mode_key if mode_key in self.PRIORITY_ORDER else "auto"
        self.state.platform_priority = nxt
        Reg.set("PlatformPriority", nxt)
        self.refresh_ui()
        threading.Thread(target=lambda: self.engine.sync_rpc(force=True), daemon=True).start()

    def _cycle_priority(self):
        cur = self.state.platform_priority if self.state.platform_priority in self.PRIORITY_ORDER else "auto"
        nxt = self.PRIORITY_ORDER[(self.PRIORITY_ORDER.index(cur) + 1) % len(self.PRIORITY_ORDER)]
        self._set_priority_mode(nxt)

    def _set_all_rpcs(self, enabled):
        flag = bool(enabled)
        for v in (
            self.v_fortnite_en, self.v_mc_en, self.v_gacha_en,
            self.v_riot_en, self.v_ea_en, self.v_ubisoft_en, self.v_gog_en,
            self.v_battlenet_en, self.v_steam_en, self.v_roblox_en,
            self.v_xbox_en, self.v_console_en, self.v_console_xbox_en,
            self.v_console_psn_en, self.v_console_remote_en, self.v_custom_en,
            self.v_mc_lunar, self.v_mc_badlion, self.v_mc_feather,
            self.v_mc_labymod, self.v_mc_prism,
        ):
            v.set(flag)
        for gv in self.v_gacha_sub.values():
            gv.set(flag)

        self.state.fortnite_enabled = flag
        self.state.minecraft_enabled = flag
        self.state.gacha_enabled = flag
        self.state.riot_enabled = flag
        self.state.ea_enabled = flag
        self.state.ubisoft_enabled = flag
        self.state.gog_enabled = flag
        self.state.battlenet_enabled = flag
        self.state.steam_enabled = flag
        self.state.roblox_enabled = flag
        self.state.xbox_enabled = flag
        self.state.console_enabled = flag
        self.state.console_xbox_enabled = flag
        self.state.console_psn_enabled = flag
        self.state.console_remote_capture_enabled = flag
        self.state.custom_apps_enabled = flag
        self.state.mc_lunar_enabled = flag
        self.state.mc_badlion_enabled = flag
        self.state.mc_feather_enabled = flag
        self.state.mc_labymod_enabled = flag
        self.state.mc_prism_vanilla_enabled = flag
        for gdef in GACHA_SUB_GAME_DEFS:
            self.state.gacha_sub_enabled[gdef["key"]] = flag

        ival = int(flag)
        for reg_k in (
            "FortniteEnabled", "MinecraftEnabled", "GachaEnabled",
            "RiotEnabled", "EAEnabled", "UbisoftEnabled", "GOGEnabled",
            "BattleNetEnabled", "SteamEnabled", "RobloxEnabled",
            "XboxEnabled", "ConsoleEnabled", "ConsoleXboxEnabled",
            "ConsolePSNEnabled", "ConsoleRemoteCaptureEnabled",
            "CustomAppsEnabled", "MCLunarEnabled", "MCBadlionEnabled",
            "MCFeatherEnabled", "MCLabyModEnabled", "MCPrismVanillaEnabled",
        ):
            Reg.set(reg_k, ival, winreg.REG_DWORD)
        for gdef in GACHA_SUB_GAME_DEFS:
            Reg.set(gdef["reg_toggle"], ival, winreg.REG_DWORD)
        self.refresh_ui()
        threading.Thread(target=self.engine.rescan, daemon=True).start()

    def _toggle_fortnite_rpc(self):
        val = bool(self.v_fortnite_en.get())
        self.state.fortnite_enabled = val
        Reg.set("FortniteEnabled", int(val), winreg.REG_DWORD)
        self.refresh_ui()
        threading.Thread(target=lambda: self.engine.sync_rpc(force=True), daemon=True).start()

    def _toggle_gacha_rpc(self):
        val = bool(self.v_gacha_en.get())
        self.state.gacha_enabled = val
        Reg.set("GachaEnabled", int(val), winreg.REG_DWORD)
        for gdef in GACHA_SUB_GAME_DEFS:
            gk = gdef["key"]
            gf = bool(self.v_gacha_sub[gk].get())
            self.state.gacha_sub_enabled[gk] = gf
            Reg.set(gdef["reg_toggle"], int(gf), winreg.REG_DWORD)
        self.refresh_ui()
        threading.Thread(target=self.engine.rescan, daemon=True).start()

    def _toggle_custom_rpc(self):
        val = bool(self.v_custom_en.get())
        self.state.custom_apps_enabled = val
        Reg.set("CustomAppsEnabled", int(val), winreg.REG_DWORD)
        self.refresh_ui()
        threading.Thread(target=self.engine.rescan, daemon=True).start()

    def _toggle_steam_rpc(self):
        val = bool(self.v_steam_en.get())
        self.state.steam_enabled = val
        Reg.set("SteamEnabled", int(val), winreg.REG_DWORD)
        self.refresh_ui()
        threading.Thread(target=lambda: self.engine.sync_rpc(force=True), daemon=True).start()

    def _toggle_roblox_rpc(self):
        val = bool(self.v_roblox_en.get())
        self.state.roblox_enabled = val
        Reg.set("RobloxEnabled", int(val), winreg.REG_DWORD)
        self.refresh_ui()
        threading.Thread(target=lambda: self.engine.sync_rpc(force=True), daemon=True).start()

    def _toggle_xbox_rpc(self):
        val = bool(self.v_xbox_en.get())
        self.state.xbox_enabled = val
        Reg.set("XboxEnabled", int(val), winreg.REG_DWORD)
        self.refresh_ui()
        threading.Thread(target=lambda: self.engine.sync_rpc(force=True), daemon=True).start()

    def _toggle_console_rpc(self):
        gta_ocr = bool(self.v_gta_ocr_en.get())
        if gta_ocr and not bool(self.v_gta_enrich_en.get()):
            self.v_gta_enrich_en.set(True)
        diva_ocr = bool(self.v_diva_ocr_en.get())
        if diva_ocr and not bool(self.v_diva_en.get()):
            self.v_diva_en.set(True)

        self.state.console_enabled = bool(self.v_console_en.get())
        self.state.console_xbox_enabled = bool(self.v_console_xbox_en.get())
        self.state.console_psn_enabled = bool(self.v_console_psn_en.get())
        self.state.console_remote_capture_enabled = bool(self.v_console_remote_en.get())
        self.state.gta_enrich_enabled = bool(self.v_gta_enrich_en.get())
        self.state.gta_hud_ocr_enabled = gta_ocr
        self.state.diva_enabled = bool(self.v_diva_en.get())
        self.state.diva_hud_ocr_enabled = diva_ocr
        Reg.set("ConsoleEnabled", int(self.state.console_enabled), winreg.REG_DWORD)
        Reg.set("ConsoleXboxEnabled", int(self.state.console_xbox_enabled), winreg.REG_DWORD)
        Reg.set("ConsolePSNEnabled", int(self.state.console_psn_enabled), winreg.REG_DWORD)
        Reg.set("ConsoleRemoteCaptureEnabled", int(self.state.console_remote_capture_enabled), winreg.REG_DWORD)
        Reg.set("GTAEnrichEnabled", int(self.state.gta_enrich_enabled), winreg.REG_DWORD)
        Reg.set("GTAHudOcrEnabled", int(self.state.gta_hud_ocr_enabled), winreg.REG_DWORD)
        Reg.set("DivaEnabled", int(self.state.diva_enabled), winreg.REG_DWORD)
        Reg.set("DivaHudOcrEnabled", int(self.state.diva_hud_ocr_enabled), winreg.REG_DWORD)
        try:
            self.engine.project_diva.notify_settings_changed()
        except Exception:
            pass
        self.refresh_ui()
        threading.Thread(target=self.engine.rescan, daemon=True).start()

    def _toggle_launcher_rpc(self):
        self.state.riot_enabled = bool(self.v_riot_en.get())
        self.state.ea_enabled = bool(self.v_ea_en.get())
        self.state.ubisoft_enabled = bool(self.v_ubisoft_en.get())
        self.state.gog_enabled = bool(self.v_gog_en.get())
        self.state.battlenet_enabled = bool(self.v_battlenet_en.get())
        Reg.set("RiotEnabled", int(self.state.riot_enabled), winreg.REG_DWORD)
        Reg.set("EAEnabled", int(self.state.ea_enabled), winreg.REG_DWORD)
        Reg.set("UbisoftEnabled", int(self.state.ubisoft_enabled), winreg.REG_DWORD)
        Reg.set("GOGEnabled", int(self.state.gog_enabled), winreg.REG_DWORD)
        Reg.set("BattleNetEnabled", int(self.state.battlenet_enabled), winreg.REG_DWORD)
        self.refresh_ui()
        threading.Thread(target=self.engine.rescan, daemon=True).start()

    def _toggle_mc_rpc(self):
        self.state.minecraft_enabled = bool(self.v_mc_en.get())
        self.state.mc_lunar_enabled = bool(self.v_mc_lunar.get())
        self.state.mc_badlion_enabled = bool(self.v_mc_badlion.get())
        self.state.mc_feather_enabled = bool(self.v_mc_feather.get())
        self.state.mc_labymod_enabled = bool(self.v_mc_labymod.get())
        self.state.mc_prism_vanilla_enabled = bool(self.v_mc_prism.get())
        Reg.set("MinecraftEnabled", int(self.state.minecraft_enabled), winreg.REG_DWORD)
        Reg.set("MCLunarEnabled", int(self.state.mc_lunar_enabled), winreg.REG_DWORD)
        Reg.set("MCBadlionEnabled", int(self.state.mc_badlion_enabled), winreg.REG_DWORD)
        Reg.set("MCFeatherEnabled", int(self.state.mc_feather_enabled), winreg.REG_DWORD)
        Reg.set("MCLabyModEnabled", int(self.state.mc_labymod_enabled), winreg.REG_DWORD)
        Reg.set("MCPrismVanillaEnabled", int(self.state.mc_prism_vanilla_enabled), winreg.REG_DWORD)
        self.refresh_ui()
        threading.Thread(target=self.engine.rescan, daemon=True).start()

    def _cycle_console_platform_pref(self):
        cur = self.state.console_platform_pref
        idx = (CONSOLE_PLATFORMS.index(cur) + 1) % len(CONSOLE_PLATFORMS) if cur in CONSOLE_PLATFORMS else 0
        nxt = CONSOLE_PLATFORMS[idx]
        if self.ui_mode == "legacy" and self.legacy_shell is not None:
            ov = self.legacy_shell.get_console_override()
        elif "detectors" in self.views:
            ov = self.views["detectors"].ent_console_override.get().strip()
        else:
            ov = self.state.console_game_override
        self.engine.console.set_game_override(title=ov, platform_pref=nxt)
        self.refresh_ui()
        threading.Thread(target=self.engine.rescan, daemon=True).start()

    def _apply_console_override_action(self):
        if self.ui_mode == "legacy" and self.legacy_shell is not None:
            val = self.legacy_shell.get_console_override()
        elif "detectors" in self.views:
            val = self.views["detectors"].ent_console_override.get().strip()
        else:
            val = ""
        self.engine.console.set_game_override(title=val)
        threading.Thread(target=self.engine.rescan, daemon=True).start()

    def _clear_console_override_action(self):
        if self.ui_mode == "legacy" and self.legacy_shell is not None:
            self.legacy_shell.clear_console_override()
        elif "detectors" in self.views:
            self.views["detectors"].clear_override_input()
        self.engine.console.set_game_override(title="")
        threading.Thread(target=self.engine.rescan, daemon=True).start()

    def _install_gsi_action(self):
        targets = self.engine.steam.install_gsi_configs()
        txt = f"✓ GSI: {', '.join(targets)}" if targets else "No CS2 / Dota Found"
        if self.ui_mode == "legacy" and self.legacy_shell is not None:
            self.legacy_shell.set_gsi_button_text(txt)
        elif "library" in self.views:
            self.views["library"].btn_install_gsi.configure(text=txt)
        self.refresh_ui()

    def _rescan_steam_library(self):
        def _worker():
            self.engine.epic.scan_installed_games()
            self.engine.steam.scan_installed_games()
            self.engine.steam.detect_local_steam_user()
            self.engine.xbox.scan_installed_xbox_games()
            self.engine.gacha.scan_installed_games()
            self.engine.riot.scan_installed_games()
            self.engine.ea.scan_installed_games()
            self.engine.ubisoft.scan_installed_games()
            self.engine.gog.scan_installed_games()
            self.engine.battlenet.scan_installed_games()

            def _ui_done():
                if self.ui_mode == "legacy" and self.legacy_shell is not None:
                    self.legacy_shell.render_games()
                elif "library" in self.views:
                    self.views["library"].render_games()
                self.refresh_ui()

            self._safe_after(_ui_done)

        threading.Thread(target=_worker, daemon=True).start()

    def _add_friend_for_platform(self, plat, val):
        if plat == "epic":
            self.engine.epic.add_tracked_friend(val)
        elif plat == "xbox":
            self.engine.xbox.add_tracked_friend(val)
        elif plat == "discord":
            self.engine.rpc.add_tracked_friend(val, self.state)
        elif plat == "riot":
            self.engine.riot.add_tracked_friend(val)
        elif plat == "ea":
            self.engine.ea.add_tracked_friend(val)
        elif plat == "ubisoft":
            self.engine.ubisoft.add_tracked_friend(val)
        elif plat == "gog":
            self.engine.gog.add_tracked_friend(val)
        elif plat == "battlenet":
            self.engine.battlenet.add_tracked_friend(val)

    def _remove_friend_action(self, plat, name):
        if plat == "epic":
            self.engine.epic.remove_tracked_friend(name)
        elif plat == "xbox":
            self.engine.xbox.remove_tracked_friend(name)
        elif plat == "discord":
            self.engine.rpc.remove_tracked_friend(name, self.state)
        elif plat == "riot":
            self.engine.riot.remove_tracked_friend(name)
        elif plat == "ea":
            self.engine.ea.remove_tracked_friend(name)
        elif plat == "ubisoft":
            self.engine.ubisoft.remove_tracked_friend(name)
        elif plat == "gog":
            self.engine.gog.remove_tracked_friend(name)
        elif plat == "battlenet":
            self.engine.battlenet.remove_tracked_friend(name)
        if self.ui_mode == "legacy" and self.legacy_shell is not None:
            self.legacy_shell.render_friends()
        elif "friends" in self.views:
            self.views["friends"].render_list()

