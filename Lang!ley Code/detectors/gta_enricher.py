import os
import re
import glob
import time
import ctypes
import ctypes.wintypes
import threading
import requests

from core.config_manager import (
    HTTP_HEADERS,
    lookup_known_game_icon,
    CUSTOM_FALLBACK_LOGO,
)
from core.ocr_helper import SHARED_OCR, get_window_physical_rect, grab_region_pil

try:
    import mss  # type: ignore
    HAS_MSS = True
except Exception:
    mss = None
    HAS_MSS = False

try:
    import cv2 # type: ignore
    import numpy as np  # type: ignore
    HAS_CV2 = True
except Exception:
    cv2 = None
    np = None
    HAS_CV2 = False

try:
    import pytesseract # type: ignore
    HAS_PYTESSERACT = True
except Exception:
    pytesseract = None
    HAS_PYTESSERACT = False

try:
    from PIL import Image, ImageGrab, ImageOps
    HAS_PIL_GRAB = True
except Exception:
    Image = None
    ImageGrab = None
    ImageOps = None
    HAS_PIL_GRAB = False

KNOWN_GTA_LOCATIONS = (
    "State of Leonida",
    "Leonida Keys",
    "Gator Keys",
    "Lake Leonida",
    "Vice City",
    "Downtown Vice City",
    "Vice Beach",
    "South Beach",
    "Ocean Beach",
    "Ocean Drive",
    "Ocean View",
    "Washington Beach",
    "Vice Point",
    "Starfish Island",
    "Prawn Island",
    "Venetian Islands",
    "Little Haiti",
    "Little Havana",
    "Viceport",
    "Vice City Port",
    "Escobar International",
    "Vice City International",
    "Leaf Links",
    "Stockyard",
    "Watson Bay",
    "Biscayne Bay",
    "Port Gellhorn",
    "Gellhorn",
    "Ambrosia",
    "Sundown",
    "Copperhead",
    "Yorktown",
    "Grassrivers",
    "Everglades",
    "Waning Sands",
    "Redhill",
    "Mount Kalaga",
    "Kalaga National Park",
    "Domed Hills",
    "Hamlet",
    "Homestead",
    "Vice-Dale County",
    "Kelly County",
    "Mariana County",
    "Leonard County",
    "Fairyland",
    "Catalina Hotel",
    "Nine1Nine",
    "Club Jack",
    "Vinewood Hills",
    "Downtown Vinewood",
    "West Vinewood",
    "East Vinewood",
    "Vinewood Racetrack",
    "Rockford Hills",
    "Richman",
    "Richman Glen",
    "Morningwood",
    "Pacific Bluffs",
    "Del Perro",
    "Del Perro Pier",
    "Del Perro Beach",
    "Vespucci",
    "Vespucci Beach",
    "Vespucci Canals",
    "Puerto Del Sol",
    "Little Seoul",
    "Downtown Los Santos",
    "Pillbox Hill",
    "Legion Square",
    "Mission Row",
    "Textile City",
    "Strawberry",
    "Davis",
    "Chamberlain Hills",
    "Rancho",
    "Cypress Flats",
    "La Mesa",
    "Mirror Park",
    "Murrieta Heights",
    "El Burro Heights",
    "Elysian Island",
    "Terminal",
    "Port of South Los Santos",
    "Los Santos International",
    "LSIA",
    "La Puerta",
    "Maze Bank Arena",
    "Burton",
    "Hawick",
    "Alta",
    "Banham Canyon",
    "Chumash",
    "North Chumash",
    "Tongva Hills",
    "Tongva Valley",
    "Tataviam Mountains",
    "Palomino Highlands",
    "Sandy Shores",
    "Grand Senora Desert",
    "Harmony",
    "Grapeseed",
    "Mount Gordo",
    "Mount Josiah",
    "Mount Chiliad",
    "Paleto Bay",
    "Paleto Forest",
    "Paleto Cove",
    "Raton Canyon",
    "Cassidy Creek",
    "Alamo Sea",
    "Fort Zancudo",
    "Lago Zancudo",
    "Zancudo River",
    "Humane Labs",
    "Cayo Perico",
    "Diamond Casino",
    "Algonquin",
    "Star Junction",
    "Middle Park",
    "The Triangle",
    "Castle Gardens",
    "Chinatown",
    "Little Italy",
    "Northwood",
    "North Holland",
    "East Holland",
    "Varsity Heights",
    "Lancaster",
    "Purgatory",
    "Westminster",
    "Meat Quarter",
    "Suffolk",
    "City Hall",
    "Exchange",
    "Happiness Island",
    "Broker",
    "Hove Beach",
    "Firefly Island",
    "Outlook",
    "East Hook",
    "BOABO",
    "Downtown",
    "Schottler",
    "Beechwood City",
    "Dukes",
    "East Island City",
    "Steinway",
    "Meadows Park",
    "Willis",
    "Francis International",
    "Bohan",
    "South Bohan",
    "Chase Point",
    "Fortside",
    "Northern Gardens",
    "Alderney",
    "Alderney City",
    "Acter",
    "Tudor",
    "Port Tudor",
    "Westdyke",
    "Leftwood",
)

CONSOLE_STREAM_CAPTURE_EXES = {
    "remoteplay.exe",
    "chiaki.exe",
    "chiaki-ng.exe",
    "psplay.exe",
    "pxplay.exe",
    "xboxpcapp.exe",
    "xboxpcappft.exe",
    "xboxapp.exe",
    "greenlight.exe",
    "xbplay.exe",
    "4kcaptureutility.exe",
    "elgatocapture.exe",
    "gamecapture.exe",
    "elgatostudio.exe",
    "recentcentral.exe",
    "recentral.exe",
    "recentral4.exe",
    "averrec.exe",
    "avermedia.exe",
    "genkiarcade.exe",
    "shadowcast.exe",
    "amarectv.exe",
    "obs64.exe",
    "obs32.exe",
}

GTA_Standalone_EXES = {
    "gta5.exe": ("Grand Theft Auto V", "Rockstar Games"),
    "gta5_enhanced.exe": ("Grand Theft Auto V Enhanced", "Rockstar Games"),
    "playgtav.exe": ("Grand Theft Auto V", "Rockstar Games"),
    "gtaiv.exe": ("Grand Theft Auto IV", "Rockstar Games"),
    "playgtaiv.exe": ("Grand Theft Auto IV", "Rockstar Games"),
    "eflc.exe": ("GTA: Episodes from Liberty City", "Rockstar Games"),
    "gtasa.exe": ("Grand Theft Auto: San Andreas", "Rockstar Games"),
    "gta-sa.exe": ("Grand Theft Auto: San Andreas", "Rockstar Games"),
    "sanandreas.exe": ("Grand Theft Auto: San Andreas", "Rockstar Games"),
    "gtavc.exe": ("Grand Theft Auto: Vice City", "Rockstar Games"),
    "gta-vc.exe": ("Grand Theft Auto: Vice City", "Rockstar Games"),
    "gta3.exe": ("Grand Theft Auto III", "Rockstar Games"),
    "gta-iii.exe": ("Grand Theft Auto III", "Rockstar Games"),
    "rdr2.exe": ("Red Dead Redemption 2", "Rockstar Games"),
    "playrdr2.exe": ("Red Dead Redemption 2", "Rockstar Games"),
}


class GTAFiveMEnricher:

    FIVEM_LOG_POLL_INTERVAL = 8.0
    FIVEM_API_POLL_INTERVAL = 24.0
    ROCKSTAR_LOG_POLL_INTERVAL = 6.0
    OCR_POLL_INTERVAL = 4.5

    def __init__(self, state, xbox_helper, on_ui, on_push):
        self.state = state
        self.xbox_helper = xbox_helper
        self.on_ui = on_ui
        self.on_push = on_push
        self.http = requests.Session()
        self.http.headers.update(HTTP_HEADERS)
        self.lock = threading.RLock()

        self._last_fivem_log_ts = 0.0
        self._last_fivem_api_ts = 0.0
        self._last_rockstar_log_ts = 0.0
        self._last_ocr_ts = 0.0
        self._ocr_running = False
        self._fivem_api_running = False

        self._cached_cfx_code = ""
        self._cached_direct_addr = ""
        self._cached_fivem_server = ""
        self._cached_fivem_players = ""
        self._cached_fivem_map = ""
        self._cached_rockstar_mode = ""
        self._cached_ocr_location = ""
        self._tesseract_checked = False
        self._tesseract_available = False

    def ocr_dependency_status(self) -> str:
        if not (HAS_MSS or HAS_PIL_GRAB):
            return "Screen Grab Unavailable"
        if not HAS_PYTESSERACT:
            return "Optional (Install pytesseract + mss)"
        return "Ready (0% Invasive HUD OCR)"

    def _ensure_tesseract_path(self) -> bool:
        if self._tesseract_checked:
            return self._tesseract_available
        self._tesseract_checked = True
        if not HAS_PYTESSERACT:
            self._tesseract_available = False
            return False
        candidates = [
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Tesseract-OCR", "tesseract.exe"),
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Tesseract-OCR", "tesseract.exe"),
        ]
        for c in candidates:
            if c and os.path.isfile(c):
                pytesseract.pytesseract.tesseract_cmd = c
                self._tesseract_available = True
                return True
        try:
            pytesseract.get_tesseract_version()
            self._tesseract_available = True
        except Exception:
            self._tesseract_available = False
        return self._tesseract_available

    @staticmethod
    def _strip_fivem_colors(text: str) -> str:
        clean = re.sub(r"\^[0-9a-zA-Z]", "", str(text or ""))
        clean = re.sub(r"~[a-zA-Z]+~", "", clean)
        clean = re.sub(r"\s+", " ", clean).strip()
        return clean

    @staticmethod
    def _is_gta_title(title: str) -> bool:
        t = str(title or "").lower()
        return any(
            k in t
            for k in (
                "grand theft auto",
                "gta ",
                "gta:",
                "fivem",
                "redm",
                "red dead redemption",
            )
        )

    def _scan_fivem_local_logs(self):
        now = time.time()
        if (now - self._last_fivem_log_ts) < self.FIVEM_LOG_POLL_INTERVAL:
            return
        self._last_fivem_log_ts = now

        local_app = os.environ.get("LOCALAPPDATA", "")
        roaming_app = os.environ.get("APPDATA", "")
        cfx_code = ""
        direct_addr = ""

        try:
            if local_app:
                log_dir = os.path.join(local_app, "FiveM", "FiveM.app", "logs")
                if os.path.isdir(log_dir):
                    logs = sorted(
                        glob.glob(os.path.join(log_dir, "CitizenFX_log_*.log")),
                        key=os.path.getmtime,
                        reverse=True,
                    )
                    if logs:
                        latest = logs[0]
                        with open(latest, "rb") as f:
                            f.seek(0, os.SEEK_END)
                            fsize = f.tell()
                            f.seek(max(0, fsize - 49152), os.SEEK_SET)
                            tail = f.read().decode("utf-8", errors="ignore")
                        m_cfx = re.findall(r"cfx\.re/join/([a-zA-Z0-9]{5,12})", tail)
                        if m_cfx:
                            cfx_code = m_cfx[-1].lower()
                        m_ip = re.findall(
                            r"(?:Connecting to|ConnectTo)\s+(?:https?://)?([0-9]{1,3}(?:\.[0-9]{1,3}){3}:[0-9]{2,5})",
                            tail,
                        )
                        if m_ip:
                            direct_addr = m_ip[-1]

            if not cfx_code and not direct_addr and roaming_app:
                cfg_path = os.path.join(roaming_app, "CitizenFX", "fivem.cfg")
                if os.path.isfile(cfg_path):
                    with open(cfg_path, "r", encoding="utf-8", errors="ignore") as f:
                        cfg_txt = f.read(16384)
                    m_cfx = re.search(r"cfx\.re/join/([a-zA-Z0-9]{5,12})", cfg_txt)
                    if m_cfx:
                        cfx_code = m_cfx.group(1).lower()
        except Exception:
            pass

        with self.lock:
            if cfx_code and cfx_code != self._cached_cfx_code:
                self._cached_cfx_code = cfx_code
                self._last_fivem_api_ts = 0.0
            if direct_addr and direct_addr != self._cached_direct_addr:
                self._cached_direct_addr = direct_addr
                self._last_fivem_api_ts = 0.0

    def _trigger_fivem_api_poll(self):
        now = time.time()
        if self._fivem_api_running or (now - self._last_fivem_api_ts) < self.FIVEM_API_POLL_INTERVAL:
            return
        with self.lock:
            cfx_code = self._cached_cfx_code
            direct_addr = self._cached_direct_addr
        if not cfx_code and not direct_addr:
            return
        self._last_fivem_api_ts = now
        self._fivem_api_running = True
        threading.Thread(
            target=self._fivem_api_worker,
            args=(cfx_code, direct_addr),
            daemon=True,
        ).start()

    def _fivem_api_worker(self, cfx_code: str, direct_addr: str):
        try:
            srv_name = ""
            players_txt = ""
            map_txt = ""

            if cfx_code:
                r = self.http.get(
                    f"https://servers-frontend.fivem.net/api/servers/single/{cfx_code}",
                    timeout=3.0,
                )
                if r.status_code == 200:
                    data = (r.json() or {}).get("Data") or {}
                    srv_name = self._strip_fivem_colors(data.get("hostname") or "")[:48]
                    clients = data.get("clients")
                    max_c = data.get("sv_maxclients")
                    if clients is not None and max_c:
                        players_txt = f"{clients}/{max_c} Players"
                    map_txt = self._strip_fivem_colors(data.get("mapname") or data.get("gametype") or "")[:32]

            if not srv_name and direct_addr:
                r_dyn = self.http.get(f"http://{direct_addr}/dynamic.json", timeout=2.0)
                if r_dyn.status_code == 200:
                    ddata = r_dyn.json() or {}
                    srv_name = self._strip_fivem_colors(ddata.get("hostname") or "")[:48]
                    clients = ddata.get("clients")
                    max_c = ddata.get("sv_maxclients")
                    if clients is not None and max_c:
                        players_txt = f"{clients}/{max_c} Players"
                    map_txt = self._strip_fivem_colors(ddata.get("mapname") or ddata.get("gametype") or "")[:32]

            with self.lock:
                if srv_name:
                    self._cached_fivem_server = srv_name
                self._cached_fivem_players = players_txt
                self._cached_fivem_map = map_txt
        except Exception:
            pass
        finally:
            self._fivem_api_running = False

    def _scan_rockstar_local_logs(self):
        now = time.time()
        if (now - self._last_rockstar_log_ts) < self.ROCKSTAR_LOG_POLL_INTERVAL:
            return
        self._last_rockstar_log_ts = now

        user_prof = os.environ.get("USERPROFILE", os.path.expanduser("~"))
        local_app = os.environ.get("LOCALAPPDATA", "")
        candidates = [
            os.path.join(user_prof, "Documents", "Rockstar Games", "GTA V", "launcher.log"),
            os.path.join(user_prof, "Documents", "Rockstar Games", "Launcher", "launcher.log"),
            os.path.join(local_app, "Rockstar Games", "Launcher", "Logs", "launcher.log") if local_app else "",
        ]

        mode_found = ""
        for fp in candidates:
            if not fp or not os.path.isfile(fp):
                continue
            try:
                if (now - os.path.getmtime(fp)) > 86400:
                    continue
                with open(fp, "rb") as f:
                    f.seek(0, os.SEEK_END)
                    fsize = f.tell()
                    f.seek(max(0, fsize - 32768), os.SEEK_SET)
                    tail = f.read().decode("utf-8", errors="ignore").lower()
                last_online = max(tail.rfind("gtaonline"), tail.rfind("freemode"), tail.rfind("multiplayer"))
                last_story = max(tail.rfind("storymode"), tail.rfind("singleplayer"), tail.rfind("sp_session"))
                if last_online > last_story and last_online >= 0:
                    mode_found = "GTA Online"
                    break
                elif last_story > last_online and last_story >= 0:
                    mode_found = "Story Mode"
                    break
            except Exception:
                pass

        with self.lock:
            self._cached_rockstar_mode = mode_found
    def _maybe_trigger_hud_ocr(self, allowed_pids: set):
        if not getattr(self.state, "gta_hud_ocr_enabled", False):
            with self.lock:
                self._cached_ocr_location = ""
            return

        now = time.time()
        if self._ocr_running or (now - self._last_ocr_ts) < self.OCR_POLL_INTERVAL:
            return

        if not SHARED_OCR.is_available() and not self._ensure_tesseract_path():
            return

        target_rect = None
        try:
            user32 = ctypes.windll.user32
            fg_hwnd = user32.GetForegroundWindow()
            if fg_hwnd and allowed_pids:
                fg_pid = ctypes.wintypes.DWORD()
                user32.GetWindowThreadProcessId(fg_hwnd, ctypes.byref(fg_pid))
                if fg_pid.value and fg_pid.value not in allowed_pids:
                    return
                target_rect = get_window_physical_rect(fg_hwnd)
        except Exception:
            pass

        self._last_ocr_ts = now
        self._ocr_running = True
        threading.Thread(target=self._hud_ocr_worker, args=(target_rect,), daemon=True).start()

    def _grab_region_pil(self, left: int, top: int, width: int, height: int):
        return grab_region_pil(left, top, width, height)

    def _ocr_single_image(self, img_pil) -> str:
        if img_pil is None:
            return ""
        txt = SHARED_OCR.recognize(img_pil, psm=6)
        if txt:
            return txt
        try:
            if HAS_PYTESSERACT and pytesseract is not None:
                if HAS_CV2 and np is not None:
                    arr = np.array(img_pil)
                    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
                    _, thresh = cv2.threshold(gray, 180, 255, cv2.THRESH_BINARY)
                    return pytesseract.image_to_string(thresh, config="--psm 6")
                gray = ImageOps.grayscale(img_pil)
                return pytesseract.image_to_string(gray, config="--psm 6")
        except Exception:
            pass
        return ""

    def _hud_ocr_worker(self, target_rect=None):
        try:
            if target_rect:
                base_x, base_y, w, h = target_rect
            elif HAS_MSS:
                with mss.mss() as sct:
                    mon = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
                    base_x, base_y, w, h = int(mon["left"]), int(mon["top"]), int(mon["width"]), int(mon["height"])
            else:
                user32 = ctypes.windll.user32
                base_x, base_y, w, h = 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)

            if w < 640 or h < 360:
                return

            br_img = self._grab_region_pil(
                int(base_x + w * 0.68),
                int(base_y + h * 0.78),
                int(w * 0.30),
                int(h * 0.19),
            )
            br_text = self._ocr_single_image(br_img)
            matched_loc = self._match_known_gta_location(br_text)

            if not matched_loc:
                bl_img = self._grab_region_pil(
                    int(base_x + w * 0.02),
                    int(base_y + h * 0.74),
                    int(w * 0.32),
                    int(h * 0.23),
                )
                bl_text = self._ocr_single_image(bl_img)
                matched_loc = self._match_known_gta_location(bl_text)

            if matched_loc:
                with self.lock:
                    self._cached_ocr_location = matched_loc
        except Exception:
            pass
        finally:
            self._ocr_running = False

    @staticmethod
    def _match_known_gta_location(raw_ocr_text: str) -> str:
        if not raw_ocr_text:
            return ""
        cleaned = re.sub(r"[^A-Za-z0-9\s\-']", " ", raw_ocr_text)
        cleaned_low = re.sub(r"\s+", " ", cleaned).strip().lower()
        if len(cleaned_low) < 3:
            return ""

        for loc in sorted(KNOWN_GTA_LOCATIONS, key=len, reverse=True):
            loc_low = loc.lower()
            if re.search(rf"(?:^|\b){re.escape(loc_low)}(?:\b|$)", cleaned_low):
                return loc

        geo_pattern = re.compile(
            r"\b([A-Z][a-zA-Z]{2,14}(?:\s+[A-Z][a-zA-Z]{2,14}){0,2}?\s+"
            r"(?:Beach|Island|Islands|Keys|Key|County|Hills|Hill|Bay|Port|Drive|Ave|Avenue|Street|St|Blvd|Boulevard|Way|Road|Rd|Park|Heights|Harbor|Harbour|Airport|Ridge|Valley|Creek|Shores|Gardens|Square|Point|Canyon))\b",
            re.I,
        )
        for line in raw_ocr_text.splitlines():
            line_clean = re.sub(r"[^A-Za-z\s]", " ", line)
            line_clean = re.sub(r"\s+", " ", line_clean).strip()
            m = geo_pattern.search(line_clean)
            if m:
                candidate = m.group(1).strip().title()
                words = candidate.split()
                if 2 <= len(words) <= 4 and all(re.search(r"[aeiouyAEIOUY]", w) for w in words[:-1]):
                    return candidate[:36]
        return ""

    def poll(self, snapshot=None) -> bool:
        if not getattr(self.state, "gta_enrich_enabled", True):
            changed = bool(self.state.gta_location_text or self.state.gta_standalone_running)
            self.state.gta_location_text = ""
            self.state.gta_standalone_running = False
            self.state.gta_standalone_name = ""
            self.state.gta_standalone_state = ""
            return changed

        procs, _, windows, windows_by_pid = snapshot if snapshot is not None else ([], {}, [], {})

        fivem_proc = None
        redm_proc = None
        standalone_gta_proc = None
        standalone_gta_title = ""
        allowed_ocr_pids = set()
        if self.state.active_game_pid:
            allowed_ocr_pids.add(int(self.state.active_game_pid))

        for p in procs:
            pname = (p.get("name") or "").lower()
            pid = p.get("pid") or 0
            if not pname:
                continue
            if pname in CONSOLE_STREAM_CAPTURE_EXES and pid:
                allowed_ocr_pids.add(int(pid))
            if pname == "fivem.exe" or (pname.startswith("fivem") and "gtaprocess" in pname):
                fivem_proc = p
                if pid:
                    allowed_ocr_pids.add(int(pid))
                break
            if pname == "redm.exe" or (pname.startswith("redm") and "gameprocess" in pname):
                redm_proc = p
                if pid:
                    allowed_ocr_pids.add(int(pid))
                break
            if pname in GTA_Standalone_EXES and p.get("has_visible_window", False):
                standalone_gta_proc = p
                standalone_gta_title = GTA_Standalone_EXES[pname][0]
                if pid:
                    allowed_ocr_pids.add(int(pid))

        other_gta_active = False
        active_gta_pid = self.state.active_game_pid or 0
        for running_flag, title_val in (
            (self.state.steam_running, self.state.steam_game_name),
            (self.state.epic_game_running, self.state.epic_game_name),
            (self.state.xbox_running, self.state.xbox_game_name),
            (self.state.console_running, self.state.console_game_name),
            (self.state.custom_app_running, self.state.custom_app_name),
        ):
            if running_flag and self._is_gta_title(title_val):
                other_gta_active = True
                break

        is_any_gta = bool(fivem_proc or redm_proc or standalone_gta_proc or other_gta_active)
        if not is_any_gta:
            was_active = bool(self.state.gta_location_text or self.state.gta_standalone_running)
            self.state.gta_location_text = ""
            self.state.gta_standalone_running = False
            self.state.gta_standalone_name = ""
            self.state.gta_standalone_state = ""
            with self.lock:
                self._cached_ocr_location = ""
            return was_active

        enrichment_parts = []
        standalone_running = False
        standalone_name = ""
        standalone_state = ""
        standalone_icon = CUSTOM_FALLBACK_LOGO

        if fivem_proc or redm_proc:
            proc_obj = fivem_proc or redm_proc
            pid = proc_obj.get("pid") or 0
            active_gta_pid = pid
            app_label = "FiveM (GTA V RP)" if fivem_proc else "RedM (RDR2 RP)"

            win_server = ""
            for wt in (windows_by_pid.get(pid) or []):
                if " - " in wt:
                    parts = [x.strip() for x in wt.split(" - ", 1)]
                    if len(parts) == 2 and parts[1].lower() not in ("fivem", "redm", "cfx.re"):
                        win_server = self._strip_fivem_colors(parts[1])[:46]
                        break

            self._scan_fivem_local_logs()
            self._trigger_fivem_api_poll()

            with self.lock:
                srv = self._cached_fivem_server or win_server
                players = self._cached_fivem_players
                fmap = self._cached_fivem_map

            if srv:
                enrichment_parts.append(f"{srv} ({players})" if players else srv)
            else:
                enrichment_parts.append("Connected to Cfx.re Server")
            if fmap and fmap.lower() not in (srv or "").lower():
                enrichment_parts.append(fmap)

            if not other_gta_active:
                standalone_running = True
                standalone_name = "FiveM" if fivem_proc else "RedM"
                standalone_icon = lookup_known_game_icon("grand theft auto v", fallback=CUSTOM_FALLBACK_LOGO)

        else:
            if standalone_gta_proc:
                active_gta_pid = standalone_gta_proc.get("pid") or 0
                if active_gta_pid:
                    allowed_ocr_pids.add(int(active_gta_pid))
            is_console_only_gta = bool(
                self.state.console_running
                and self._is_gta_title(self.state.console_game_name)
                and not (
                    self.state.steam_running
                    or self.state.epic_game_running
                    or self.state.xbox_running
                    or standalone_gta_proc
                )
            )
            if not is_console_only_gta:
                self._scan_rockstar_local_logs()
                with self.lock:
                    r_mode = self._cached_rockstar_mode
                if r_mode:
                    enrichment_parts.append(r_mode)

            if standalone_gta_proc and not other_gta_active:
                standalone_running = True
                standalone_name = standalone_gta_title or "Grand Theft Auto V"
                standalone_icon = (
                    lookup_known_game_icon(standalone_name)
                    or (self.xbox_helper.resolve_cover_icon(standalone_name) if self.xbox_helper else "")
                    or CUSTOM_FALLBACK_LOGO
                )

        self._maybe_trigger_hud_ocr(allowed_ocr_pids)
        with self.lock:
            ocr_loc = self._cached_ocr_location
        if ocr_loc:
            enrichment_parts.append(f"📍 {ocr_loc}")

        new_loc_text = " • ".join(p for p in enrichment_parts if p)
        standalone_state = new_loc_text or "In Game (Rockstar Games)"

        changed = (
            new_loc_text != self.state.gta_location_text
            or standalone_running != self.state.gta_standalone_running
            or standalone_name != self.state.gta_standalone_name
            or standalone_state != self.state.gta_standalone_state
        )

        if standalone_running and (
            not self.state.gta_standalone_running or self.state.gta_standalone_name != standalone_name
        ):
            self.state.gta_standalone_start_ts = int(time.time())

        self.state.gta_location_text = new_loc_text
        self.state.gta_standalone_running = standalone_running
        self.state.gta_standalone_name = standalone_name
        self.state.gta_standalone_state = standalone_state
        self.state.gta_standalone_icon = standalone_icon
        if standalone_running and active_gta_pid:
            self.state.active_game_pid = int(active_gta_pid)

        return changed

