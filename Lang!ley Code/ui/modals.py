import os
import tkinter as tk
from tkinter import filedialog, ttk
from core.config_manager import APP_VERSION, LICENSE_TEXT, CFG
from ui.theme import THEME, FONTS, apply_dark_titlebar
from ui.widgets import ActionButton, StatusBadge, TextInput, ensure_ttk_styles


def _merge_pal(pal):
    merged = dict(THEME)
    if isinstance(pal, dict):
        merged.update(pal)
    return merged


def apply_window_icon(win, parent):
    try:
        ico_path = getattr(parent, "_ico_path", None)
        if ico_path and os.path.exists(ico_path):
            win.iconbitmap(ico_path)
    except Exception:
        pass
    try:
        photos = [
            p
            for p in (
                getattr(parent, "_ico_64", None),
                getattr(parent, "_ico_32", None),
                getattr(parent, "_ico_16", None),
            )
            if p is not None
        ]
        if photos:
            win.wm_iconphoto(False, *photos)
    except Exception:
        pass


class ToolTip:
    def __init__(self, widget, text, pal=None):
        self.widget = widget
        self.text = text
        self.pal = _merge_pal(pal)
        self.tip_win = None
        widget.bind("<Enter>", self._on_enter, add="+")
        widget.bind("<Leave>", self._on_leave, add="+")
        widget.bind("<ButtonPress>", self._on_leave, add="+")

    def _on_enter(self, _=None):
        if self.tip_win or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + 10
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            self.tip_win = tw = tk.Toplevel(self.widget)
            tw.wm_overrideredirect(True)
            tw.wm_attributes("-topmost", True)
            p = self.pal
            frame = tk.Frame(
                tw,
                bg=p["bg_surface_alt"],
                highlightbackground=p["border_strong"],
                highlightthickness=1,
                padx=10,
                pady=6,
            )
            frame.pack()
            tk.Label(
                frame,
                text=self.text,
                font=FONTS["small"],
                fg=p["text_primary"],
                bg=p["bg_surface_alt"],
                justify="left",
                wraplength=300,
            ).pack()
            tw.update_idletasks()
            scr_w = tw.winfo_screenwidth()
            scr_h = tw.winfo_screenheight()
            req_w = tw.winfo_reqwidth()
            req_h = tw.winfo_reqheight()
            if x + req_w + 12 > scr_w:
                x = max(8, scr_w - req_w - 16)
            if y + req_h + 12 > scr_h:
                y = max(8, self.widget.winfo_rooty() - req_h - 6)
            tw.wm_geometry(f"+{x}+{y}")
        except Exception:
            self._on_leave()

    def _on_leave(self, _=None):
        if self.tip_win:
            try:
                self.tip_win.destroy()
            except Exception:
                pass
            self.tip_win = None


def _center_on_parent(win, parent, width, height):
    win.update_idletasks()
    parent.update_idletasks()
    pw = max(width, parent.winfo_width())
    ph = max(height, parent.winfo_height())
    x = parent.winfo_rootx() + (pw - width) // 2
    y = parent.winfo_rooty() + (ph - height) // 2
    scr_w = win.winfo_screenwidth()
    scr_h = win.winfo_screenheight()
    x = max(12, min(x, scr_w - width - 12))
    y = max(12, min(y, scr_h - height - 12))
    win.geometry(f"{width}x{height}+{x}+{y}")


class LicenseModal(tk.Toplevel):
    def __init__(self, parent, pal=None):
        super().__init__(parent)
        self.parent = parent
        self.pal = _merge_pal(pal)
        self.title("Lang!ley — License & Disclaimer")
        self.resizable(False, False)
        self.configure(bg=self.pal["bg_app"])
        self.transient(parent)
        apply_window_icon(self, parent)
        apply_dark_titlebar(self)
        self.grab_set()
        self._build()
        self._fit_window()
        self.bind("<Escape>", lambda _: self.destroy())

    def _fit_window(self):
        self.update_idletasks()
        w = 620
        req_h = max(320, self.wrap.winfo_reqheight() + 28)
        _center_on_parent(self, self.parent, w, req_h)

    def _build(self):
        p = self.pal
        self.wrap = tk.Frame(
            self,
            bg=p["bg_surface"],
            highlightbackground=p["border"],
            highlightthickness=1,
            padx=20,
            pady=18,
        )
        self.wrap.pack(fill="both", expand=True, padx=14, pady=14)

        hdr = tk.Frame(self.wrap, bg=p["bg_surface"])
        hdr.pack(fill="x", pady=(0, 12))
        tk.Label(
            hdr,
            text="License & Disclaimer",
            font=FONTS["subheading"],
            fg=p["text_primary"],
            bg=p["bg_surface"],
        ).pack(side="left")
        StatusBadge(hdr, f"v{APP_VERSION}", "accent").pack(side="right")

        box = tk.Frame(
            self.wrap,
            bg=p["bg_input"],
            highlightbackground=p["border"],
            highlightthickness=1,
            padx=14,
            pady=12,
        )
        box.pack(fill="both", expand=True, pady=(0, 14))
        tk.Label(
            box,
            text=LICENSE_TEXT,
            font=FONTS["mono"],
            fg=p["text_secondary"],
            bg=p["bg_input"],
            justify="left",
            anchor="nw",
        ).pack(fill="x")

        bar = tk.Frame(self.wrap, bg=p["bg_surface"])
        bar.pack(fill="x")
        ActionButton(bar, "Close", command=self.destroy, variant="secondary", padx=20, pady=6).pack(
            side="right"
        )


class UpdatePromptModal(tk.Toplevel):
    def __init__(self, parent, pal, state, updater, on_shutdown):
        super().__init__(parent)
        self.parent = parent
        self.pal = _merge_pal(pal)
        self.state = state
        self.updater = updater
        self.on_shutdown = on_shutdown
        self.title("Lang!ley — Update Available")
        self.resizable(False, False)
        self.configure(bg=self.pal["bg_app"])
        self.transient(parent)
        apply_window_icon(self, parent)
        apply_dark_titlebar(self)
        self.grab_set()
        self._build()
        self._fit_window()
        self.bind("<Escape>", lambda _: self.destroy())

    def _fit_window(self):
        self.update_idletasks()
        w = 500
        req_h = max(280, self.wrap.winfo_reqheight() + 28)
        _center_on_parent(self, self.parent, w, req_h)

    def _build(self):
        p = self.pal
        self.wrap = tk.Frame(
            self,
            bg=p["bg_surface"],
            highlightbackground=p["border"],
            highlightthickness=1,
            padx=20,
            pady=18,
        )
        self.wrap.pack(fill="both", expand=True, padx=14, pady=14)

        hdr = tk.Frame(self.wrap, bg=p["bg_surface"])
        hdr.pack(fill="x", pady=(0, 8))
        tk.Label(
            hdr,
            text="Update Available",
            font=FONTS["subheading"],
            fg=p["text_primary"],
            bg=p["bg_surface"],
        ).pack(side="left")
        ver_txt = f"v{self.state.update_version}" if self.state.update_version else "New"
        StatusBadge(hdr, ver_txt, "ok").pack(side="right")

        tk.Label(
            self.wrap,
            text="A new version of Lang!ley is ready to download and install.",
            font=FONTS["body"],
            fg=p["text_secondary"],
            bg=p["bg_surface"],
            justify="left",
            anchor="w",
            wraplength=420,
        ).pack(fill="x", pady=(0, 12))

        notes_box = tk.Frame(
            self.wrap,
            bg=p["bg_input"],
            highlightbackground=p["border"],
            highlightthickness=1,
            padx=12,
            pady=10,
        )
        notes_box.pack(fill="x", pady=(0, 14))
        tk.Label(
            notes_box,
            text="WHAT'S NEW",
            font=FONTS["micro"],
            fg=p["accent_text"],
            bg=p["bg_input"],
            anchor="w",
        ).pack(fill="x", pady=(0, 4))
        tk.Label(
            notes_box,
            text=self.state.update_changelog or "Bugfixes and stability improvements.",
            font=FONTS["small"],
            fg=p["text_primary"],
            bg=p["bg_input"],
            justify="left",
            anchor="nw",
            wraplength=400,
        ).pack(fill="x")

        self.prog_frame = tk.Frame(self.wrap, bg=p["bg_surface"])
        self.lbl_prog = tk.Label(
            self.prog_frame,
            text="Preparing download...",
            font=FONTS["small_bold"],
            fg=p["status_ok"],
            bg=p["bg_surface"],
            anchor="w",
        )
        self.lbl_prog.pack(fill="x", pady=(0, 5))
        self.prog_cv = tk.Canvas(
            self.prog_frame, height=8, bg=p["bg_input"], highlightthickness=0
        )
        self.prog_cv.pack(fill="x", pady=(0, 12))

        self.bar = tk.Frame(self.wrap, bg=p["bg_surface"])
        self.bar.pack(fill="x")
        self.btn_install = ActionButton(
            self.bar,
            "Install Update Now",
            command=self._start_install,
            variant="primary",
            padx=16,
            pady=7,
        )
        self.btn_install.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.btn_later = ActionButton(
            self.bar,
            "Later",
            command=self.destroy,
            variant="secondary",
            padx=16,
            pady=7,
        )
        self.btn_later.pack(side="right", fill="x", expand=True, padx=(6, 0))

    def _start_install(self):
        self.btn_install.config(state="disabled", text="Downloading...")
        self.btn_later.config(state="disabled")
        self.prog_frame.pack(fill="x", before=self.bar)
        self._fit_window()

        def _on_update_shutdown():
            try:
                with CFG.lock:
                    CFG.settings["ui_choice_prompted_version"] = ""
                    CFG.save_settings()
            except Exception:
                pass
            self.after(0, self.on_shutdown)

        self.updater.download_and_install(
            on_progress=lambda pct, txt: self.after(0, lambda: self._update_prog(pct, txt)),
            on_error=lambda err: self.after(0, lambda: self._on_err(err)),
            on_shutdown=_on_update_shutdown,
        )

    def _update_prog(self, pct, txt):
        if not self.winfo_exists():
            return
        self.lbl_prog.config(text=txt, fg=self.pal["status_ok"])
        self.prog_cv.delete("all")
        w = max(10, self.prog_cv.winfo_width())
        fill_w = int(w * min(1.0, max(0.0, pct / 100.0)))
        self.prog_cv.create_rectangle(0, 0, fill_w, 8, fill=self.pal["status_ok"], outline="")

    def _on_err(self, err):
        if not self.winfo_exists():
            return
        self.lbl_prog.config(text=f"Update failed: {err[:60]}", fg=self.pal["status_err"])
        self.btn_install.config(state="normal", text="Retry Update")
        self.btn_later.config(state="normal")


class PatchNotesModal(tk.Toplevel):
    def __init__(self, parent, pal=None):
        super().__init__(parent)
        self.parent = parent
        self.pal = _merge_pal(pal)
        self.title(f"Lang!ley — Patch Notes (v{APP_VERSION})")
        self.resizable(False, False)
        self.configure(bg=self.pal["bg_app"])
        self.transient(parent)
        apply_window_icon(self, parent)
        apply_dark_titlebar(self)
        ensure_ttk_styles(self)
        self.grab_set()
        self._build()
        _center_on_parent(self, parent, 560, 520)
        self.bind("<Escape>", lambda _: self.destroy())

    def _build(self):
        p = self.pal
        self.wrap = tk.Frame(
            self,
            bg=p["bg_surface"],
            highlightbackground=p["border"],
            highlightthickness=1,
            padx=20,
            pady=18,
        )
        self.wrap.pack(fill="both", expand=True, padx=14, pady=14)

        hdr = tk.Frame(self.wrap, bg=p["bg_surface"])
        hdr.pack(fill="x", pady=(0, 12))
        tk.Label(
            hdr,
            text="Patch Notes & Changelog",
            font=FONTS["subheading"],
            fg=p["text_primary"],
            bg=p["bg_surface"],
        ).pack(side="left")
        StatusBadge(hdr, f"Current: v{APP_VERSION}", "ok").pack(side="right")

        list_wrap = tk.Frame(
            self.wrap,
            bg=p["bg_app"],
            highlightbackground=p["border"],
            highlightthickness=1,
        )
        list_wrap.pack(fill="both", expand=True, pady=(0, 12))

        self.canvas = tk.Canvas(list_wrap, bg=p["bg_app"], highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(
            list_wrap,
            orient="vertical",
            command=self.canvas.yview,
            style="Langley.Vertical.TScrollbar",
        )
        self.inner = tk.Frame(self.canvas, bg=p["bg_app"], padx=10, pady=10)
        self.inner.bind(
            "<Configure>",
            lambda _: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas_win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.bind(
            "<Configure>",
            lambda e: self.canvas.itemconfig(self.canvas_win, width=e.width),
        )
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        data = CFG.get_patch_notes()
        releases = data.get("releases", []) if isinstance(data, dict) else []
        for idx, rel in enumerate(releases):
            ver = rel.get("version", "1.0.0")
            date_str = rel.get("date", "")
            title = rel.get("title", "")
            highlights = rel.get("highlights", [])
            is_latest = idx == 0

            card = tk.Frame(
                self.inner,
                bg=p["bg_surface"],
                highlightbackground=p["accent"] if is_latest else p["border"],
                highlightthickness=1,
                padx=12,
                pady=10,
            )
            card.pack(fill="x", pady=(0, 8))

            top = tk.Frame(card, bg=p["bg_surface"])
            top.pack(fill="x", pady=(0, 4))
            StatusBadge(
                top,
                f"v{ver} • LATEST" if is_latest else f"v{ver}",
                "ok" if is_latest else "accent",
            ).pack(side="left")
            if date_str:
                tk.Label(
                    top,
                    text=date_str,
                    font=FONTS["small"],
                    fg=p["text_muted"],
                    bg=p["bg_surface"],
                ).pack(side="right")

            if title:
                tk.Label(
                    card,
                    text=title,
                    font=FONTS["body_bold"],
                    fg=p["text_primary"],
                    bg=p["bg_surface"],
                    anchor="w",
                    justify="left",
                    wraplength=440,
                ).pack(fill="x", pady=(0, 4))

            for item in highlights:
                tk.Label(
                    card,
                    text=f"•  {item}",
                    font=FONTS["small"],
                    fg=p["text_secondary"],
                    bg=p["bg_surface"],
                    anchor="w",
                    justify="left",
                    wraplength=440,
                ).pack(fill="x", pady=1)

        bar = tk.Frame(self.wrap, bg=p["bg_surface"])
        bar.pack(fill="x")
        ActionButton(bar, "Close", command=self.destroy, variant="secondary", padx=20, pady=6).pack(
            side="right"
        )

    def on_mousewheel(self, event):
        try:
            if self.canvas.winfo_exists():
                self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        except Exception:
            pass


class AddCustomAppModal(tk.Toplevel):
    def __init__(self, parent, pal, on_save):
        super().__init__(parent)
        self.parent = parent
        self.pal = _merge_pal(pal)
        self.on_save = on_save
        self.title("Lang!ley — Add Custom Application")
        self.resizable(False, False)
        self.configure(bg=self.pal["bg_app"])
        self.transient(parent)
        apply_window_icon(self, parent)
        apply_dark_titlebar(self)
        self.grab_set()
        self._build()
        self._fit_window()
        self.bind("<Escape>", lambda _: self.destroy())

    def _fit_window(self):
        self.update_idletasks()
        w = 480
        req_h = max(360, self.wrap.winfo_reqheight() + 28)
        _center_on_parent(self, self.parent, w, req_h)

    def _build(self):
        p = self.pal
        self.wrap = tk.Frame(
            self,
            bg=p["bg_surface"],
            highlightbackground=p["border"],
            highlightthickness=1,
            padx=20,
            pady=18,
        )
        self.wrap.pack(fill="both", expand=True, padx=14, pady=14)

        hdr = tk.Frame(self.wrap, bg=p["bg_surface"])
        hdr.pack(fill="x", pady=(0, 12))
        tk.Label(
            hdr,
            text="Add Custom App / Game (.exe)",
            font=FONTS["subheading"],
            fg=p["text_primary"],
            bg=p["bg_surface"],
        ).pack(side="left")

        box = tk.Frame(self.wrap, bg=p["bg_surface"])
        box.pack(fill="x", pady=(0, 10))

        tk.Label(
            box,
            text="Executable File (.exe)",
            font=FONTS["small_bold"],
            fg=p["text_secondary"],
            bg=p["bg_surface"],
            anchor="w",
        ).pack(fill="x")
        exe_row = tk.Frame(box, bg=p["bg_surface"])
        exe_row.pack(fill="x", pady=(4, 10))
        self.ent_exe = TextInput(exe_row)
        self.ent_exe.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ActionButton(
            exe_row,
            "Browse...",
            command=self._browse_exe,
            variant="secondary",
            padx=12,
            pady=5,
        ).pack(side="right")

        tk.Label(
            box,
            text="Display Name on Discord",
            font=FONTS["small_bold"],
            fg=p["text_secondary"],
            bg=p["bg_surface"],
            anchor="w",
        ).pack(fill="x")
        self.ent_name = TextInput(box)
        self.ent_name.pack(fill="x", pady=(4, 10))

        tk.Label(
            box,
            text="Custom Activity Text (Optional)",
            font=FONTS["small_bold"],
            fg=p["text_secondary"],
            bg=p["bg_surface"],
            anchor="w",
        ).pack(fill="x")
        self.ent_status = TextInput(box)
        self.ent_status.insert(0, "Playing Custom Game")
        self.ent_status.pack(fill="x", pady=(4, 10))

        tk.Label(
            box,
            text="Custom Icon URL (Optional PNG/JPG)",
            font=FONTS["small_bold"],
            fg=p["text_secondary"],
            bg=p["bg_surface"],
            anchor="w",
        ).pack(fill="x")
        self.ent_icon = TextInput(box)
        self.ent_icon.pack(fill="x", pady=(4, 2))

        self.lbl_err = tk.Label(
            self.wrap,
            text="Saved to custom_apps.json — detected when running with a visible window.",
            font=FONTS["small"],
            fg=p["text_muted"],
            bg=p["bg_surface"],
            anchor="w",
        )
        self.lbl_err.pack(fill="x", pady=(4, 14))

        bar = tk.Frame(self.wrap, bg=p["bg_surface"])
        bar.pack(fill="x")
        ActionButton(
            bar,
            "Save App",
            command=self._save,
            variant="primary",
            padx=16,
            pady=6,
        ).pack(side="left", fill="x", expand=True, padx=(0, 6))
        ActionButton(
            bar,
            "Cancel",
            command=self.destroy,
            variant="secondary",
            padx=16,
            pady=6,
        ).pack(side="right", fill="x", expand=True, padx=(6, 0))

    def _browse_exe(self):
        path = filedialog.askopenfilename(
            parent=self,
            title="Select Application or Game Executable (.exe)",
            filetypes=[("Executable Files", "*.exe"), ("All Files", "*.*")],
        )
        if path:
            self.ent_exe.delete(0, "end")
            self.ent_exe.insert(0, path)
            if not self.ent_name.get().strip():
                stem = os.path.splitext(os.path.basename(path))[0]
                clean = stem.replace("-Win64-Shipping", "").replace("_", " ").strip()
                self.ent_name.insert(0, clean)

    def _save(self):
        exe_val = self.ent_exe.get().strip()
        name_val = self.ent_name.get().strip()
        status_val = self.ent_status.get().strip() or "Active Session"
        icon_val = self.ent_icon.get().strip()
        if not exe_val:
            self.lbl_err.config(
                text="Please select or enter an .exe file first.",
                fg=self.pal["status_err"],
            )
            return
        if callable(self.on_save):
            self.on_save(exe_val, name_val, status_val, icon_val)
        self.destroy()


class UIChoiceModal(tk.Toplevel):
    def __init__(self, parent, pal=None, current_mode="modern", on_choose=None):
        super().__init__(parent)
        self.parent = parent
        self.pal = _merge_pal(pal)
        self.current_mode = "legacy" if str(current_mode).lower() == "legacy" else "modern"
        self.on_choose = on_choose
        self._chosen = False

        self.title(f"Lang!ley v{APP_VERSION} — Choose Your Interface")
        self.resizable(False, False)
        self.configure(bg=self.pal["bg_app"])
        self.transient(parent)
        apply_window_icon(self, parent)
        apply_dark_titlebar(self)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._dismiss)
        self.bind("<Escape>", lambda _: self._dismiss())
        self._build()
        self._fit_window()

    def _fit_window(self):
        self.update_idletasks()
        w = 640
        req_h = max(310, self.wrap.winfo_reqheight() + 28)
        _center_on_parent(self, self.parent, w, req_h)

    def _build(self):
        p = self.pal
        self.wrap = tk.Frame(
            self,
            bg=p["bg_surface"],
            highlightbackground=p["border"],
            highlightthickness=1,
            padx=22,
            pady=20,
        )
        self.wrap.pack(fill="both", expand=True, padx=14, pady=14)

        hdr = tk.Frame(self.wrap, bg=p["bg_surface"])
        hdr.pack(fill="x", pady=(0, 6))
        tk.Label(
            hdr,
            text="Choose Your Lang!ley Interface",
            font=FONTS["subheading"],
            fg=p["text_primary"],
            bg=p["bg_surface"],
        ).pack(side="left")
        StatusBadge(hdr, f"v{APP_VERSION}", "accent").pack(side="right")

        tk.Label(
            self.wrap,
            text="Pick the layout you prefer. You can switch between Modern UI and Legacy UI anytime in Settings.",
            font=FONTS["body"],
            fg=p["text_muted"],
            bg=p["bg_surface"],
            anchor="w",
            justify="left",
            wraplength=560,
        ).pack(fill="x", pady=(0, 16))

        grid = tk.Frame(self.wrap, bg=p["bg_surface"])
        grid.pack(fill="x")
        grid.grid_columnconfigure(0, weight=1, uniform="uic")
        grid.grid_columnconfigure(1, weight=1, uniform="uic")

        modern_card = tk.Frame(
            grid,
            bg=p["bg_surface_alt"],
            highlightbackground=p["accent"] if self.current_mode == "modern" else p["border_strong"],
            highlightthickness=2 if self.current_mode == "modern" else 1,
            padx=16,
            pady=14,
        )
        modern_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        m_top = tk.Frame(modern_card, bg=p["bg_surface_alt"])
        m_top.pack(fill="x", pady=(0, 6))
        tk.Label(
            m_top,
            text="Modern UI",
            font=FONTS["card_title"],
            fg=p["text_primary"],
            bg=p["bg_surface_alt"],
        ).pack(side="left")
        StatusBadge(m_top, "Recommended", "ok").pack(side="right")

        tk.Label(
            modern_card,
            text="Spacious resizable dark desktop app (1040×680) with a persistent left sidebar, Discord Rich Presence preview card, Integrations, and Detectors & OCR views.",
            font=FONTS["small"],
            fg=p["text_secondary"],
            bg=p["bg_surface_alt"],
            anchor="w",
            justify="left",
            wraplength=245,
        ).pack(fill="x", pady=(0, 14))

        ActionButton(
            modern_card,
            "Use Modern UI",
            command=lambda: self._select("modern"),
            variant="primary",
            padx=14,
            pady=7,
        ).pack(side="bottom", fill="x")

        legacy_card = tk.Frame(
            grid,
            bg=p["bg_surface_alt"],
            highlightbackground=p["accent"] if self.current_mode == "legacy" else p["border_strong"],
            highlightthickness=2 if self.current_mode == "legacy" else 1,
            padx=16,
            pady=14,
        )
        legacy_card.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        l_top = tk.Frame(legacy_card, bg=p["bg_surface_alt"])
        l_top.pack(fill="x", pady=(0, 6))
        tk.Label(
            l_top,
            text="Legacy UI",
            font=FONTS["card_title"],
            fg=p["text_primary"],
            bg=p["bg_surface_alt"],
        ).pack(side="left")
        StatusBadge(l_top, "Classic", "warn").pack(side="right")

        tk.Label(
            legacy_card,
            text="Original compact 500×616 warm-olive utility window with horizontal tab bar, live telemetry rows, and bottom quick-action strip.",
            font=FONTS["small"],
            fg=p["text_secondary"],
            bg=p["bg_surface_alt"],
            anchor="w",
            justify="left",
            wraplength=245,
        ).pack(fill="x", pady=(0, 14))

        ActionButton(
            legacy_card,
            "Use Legacy UI",
            command=lambda: self._select("legacy"),
            variant="secondary",
            padx=14,
            pady=7,
        ).pack(side="bottom", fill="x")

    def _select(self, mode):
        if self._chosen:
            return
        self._chosen = True
        self.destroy()
        if callable(self.on_choose):
            self.on_choose(mode)

    def _dismiss(self):
        self._select(self.current_mode)

