import time
import ctypes
from ctypes import wintypes
import threading
import psutil


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", _RECT),
        ("rcWork", _RECT),
        ("dwFlags", wintypes.DWORD),
    ]


GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
MONITOR_DEFAULTTONEAREST = 2

_SHELL_PROCS = {
    "explorer.exe",
    "shellexperiencehost.exe",
    "searchhost.exe",
    "startmenuexperiencehost.exe",
    "lockapp.exe",
    "applicationframehost.exe",
}

IGNORE_WINDOW_TITLES = {
    "default ime",
    "msctfime ui",
    "gdi+ window",
    "mediacontextnotificationwindow",
    "program manager",
    "windows input experience",
    "settings",
}


class ProcessWindowScanner:
    def __init__(self, ttl=1.2):
        self.ttl = ttl
        self.lock = threading.Lock()
        self.last_ts = 0.0
        self.procs = []
        self.proc_by_pid = {}
        self.windows = []
        self.windows_by_pid = {}
        self.visible_pids = set()

    def has_visible_window(self, pid):
        return pid in self.visible_pids

    def get_foreground_fullscreen_info(self, proc_by_pid=None):
        try:
            user32 = ctypes.windll.user32
            hwnd = user32.GetForegroundWindow()
            if not hwnd or not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
                return 0, "", False

            pid_val = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_val))
            fg_pid = int(pid_val.value)
            if not fg_pid:
                return 0, "", False

            lookup = proc_by_pid if proc_by_pid is not None else self.proc_by_pid
            entry = lookup.get(fg_pid)
            pname = (entry.get("name") or "") if entry else ""
            if pname in _SHELL_PROCS:
                return fg_pid, pname, False

            rect = _RECT()
            if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return fg_pid, pname, False
            w_width = rect.right - rect.left
            w_height = rect.bottom - rect.top
            if w_width < 640 or w_height < 360:
                return fg_pid, pname, False

            hmon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
            mi = _MONITORINFO()
            mi.cbSize = ctypes.sizeof(_MONITORINFO)
            if hmon and user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                mon_w = mi.rcMonitor.right - mi.rcMonitor.left
                mon_h = mi.rcMonitor.bottom - mi.rcMonitor.top
            else:
                mon_w = user32.GetSystemMetrics(0)
                mon_h = user32.GetSystemMetrics(1)

            if mon_w > 0 and mon_h > 0:
                is_fs = (w_width >= int(mon_w * 0.95)) and (w_height >= int(mon_h * 0.95))
                return fg_pid, pname, is_fs
            return fg_pid, pname, False
        except Exception:
            return 0, "", False

    def get_snapshot(self, force=False):
        with self.lock:
            now = time.time()
            if not force and self.procs and (now - self.last_ts) < self.ttl:
                return self.procs, self.proc_by_pid, self.windows, self.windows_by_pid

            procs = []
            proc_by_pid = {}
            try:
                for p in psutil.process_iter(["pid", "name", "exe"]):
                    try:
                        info = p.info
                        pid = info.get("pid")
                        raw_name = info.get("name") or ""
                        name_low = raw_name.lower()
                        if not pid or not name_low:
                            continue
                        exe = info.get("exe") or ""
                        exe_low = exe.lower()
                        cmd_str = ""
                        if name_low in (
                            "javaw.exe",
                            "java.exe",
                            "robloxplayerbeta.exe",
                            "windows10universal.exe",
                        ):
                            try:
                                cmd_list = p.cmdline() or []
                                cmd_str = " ".join(cmd_list) if isinstance(cmd_list, (list, tuple)) else str(cmd_list or "")
                            except Exception:
                                cmd_str = ""
                        entry = {
                            "pid": pid,
                            "name": name_low,
                            "raw_name": raw_name,
                            "exe": exe,
                            "exe_lower": exe_low,
                            "cmdline": cmd_str,
                            "cmdline_lower": cmd_str.lower(),
                            "has_visible_window": False,
                        }
                        procs.append(entry)
                        proc_by_pid[pid] = entry
                    except (psutil.NoSuchProcess, psutil.AccessDenied, Exception):
                        continue
            except Exception:
                pass

            windows = []
            windows_by_pid = {}
            visible_pids = set()
            try:
                user32 = ctypes.windll.user32
                WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

                def enum_cb(hwnd, _):
                    try:
                        if not user32.IsWindowVisible(hwnd):
                            return True
                        iconic = bool(user32.IsIconic(hwnd))
                        ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                        if ex_style & WS_EX_TOOLWINDOW:
                            return True

                        rect = _RECT()
                        w_width, w_height = 0, 0
                        if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                            w_width = rect.right - rect.left
                            w_height = rect.bottom - rect.top
                        if not iconic and (w_width < 80 or w_height < 60):
                            return True

                        length = user32.GetWindowTextLengthW(hwnd)
                        if length < 2:
                            return True
                        buf = ctypes.create_unicode_buffer(length + 1)
                        user32.GetWindowTextW(hwnd, buf, length + 1)
                        title = buf.value.strip()
                        if not title or title.lower() in IGNORE_WINDOW_TITLES:
                            return True

                        pid_val = ctypes.c_ulong()
                        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_val))
                        wpid = int(pid_val.value)
                        p_entry = proc_by_pid.get(wpid)
                        pname = p_entry["name"] if p_entry else ""

                        is_active_window = not iconic and w_width >= 80 and w_height >= 60
                        w_item = {
                            "hwnd": hwnd,
                            "pid": wpid,
                            "pname": pname,
                            "title": title,
                            "title_lower": title.lower(),
                            "visible": is_active_window,
                            "iconic": iconic,
                            "width": w_width,
                            "height": w_height,
                        }
                        if is_active_window:
                            windows.append(w_item)
                            windows_by_pid.setdefault(wpid, []).append(title)
                            visible_pids.add(wpid)
                            if p_entry is not None:
                                p_entry["has_visible_window"] = True
                        elif pname == "spotify.exe":
                            windows.append(w_item)
                    except Exception:
                        pass
                    return True

                user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
            except Exception:
                pass

            self.procs = procs
            self.proc_by_pid = proc_by_pid
            self.windows = windows
            self.windows_by_pid = windows_by_pid
            self.visible_pids = visible_pids
            self.last_ts = now
            return self.procs, self.proc_by_pid, self.windows, self.windows_by_pid

