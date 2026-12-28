import os
import re
import sys
import time
import tempfile
import subprocess
import threading
import requests
from core.config_manager import (
    APP_VERSION,
    BASE_DIR,
    CFG,
    UPDATE_JSON_URL,
    DEFAULT_SETUP_URL,
    HTTP_HEADERS,
    ver_tuple,
)


class AutoUpdater:
    def __init__(self, state, on_update_found):
        self.state = state
        self.on_update_found = on_update_found
        self.stop_evt = threading.Event()
        self._lock = threading.Lock()
        self.notified_version = None
        self.downloading = False
        self.installing = False
        self.status_text = ""

    def start(self):
        threading.Thread(target=self._worker, daemon=True).start()

    def stop(self):
        self.stop_evt.set()

    def _worker(self):
        if self.stop_evt.wait(2.5):
            return
        while not self.stop_evt.is_set():
            self.check_now(manual=False)
            if self.stop_evt.wait(1800.0):
                break

    def check_now(self, manual=False):
        try:
            r = requests.get(f"{UPDATE_JSON_URL}?t={int(time.time())}", headers=HTTP_HEADERS, timeout=5.0)
            if r.status_code != 200:
                return False
            data = r.json() or {}
            rem_ver = str(data.get("version") or "").strip()
            if not rem_ver:
                return False
            pn_ver = str((CFG.get_patch_notes() or {}).get("current_version") or APP_VERSION).strip()
            local_ver_t = max(ver_tuple(APP_VERSION), ver_tuple(pn_ver))
            if ver_tuple(rem_ver) > local_ver_t:
                self.state.update_available = True
                self.state.update_version = rem_ver
                self.state.update_url = str(data.get("download_url") or data.get("url") or DEFAULT_SETUP_URL).strip()
                self.state.update_changelog = str(
                    data.get("changelog") or data.get("notes") or "• Bugfixes, stability improvements & new features."
                ).strip()
                if manual or self.notified_version != rem_ver:
                    self.notified_version = rem_ver
                    if callable(self.on_update_found):
                        self.on_update_found()
                return True
            self.state.update_available = False
            self.state.update_version = ""
        except Exception:
            pass
        return False

    @staticmethod
    def _get_relaunch_command():
        if getattr(sys, "frozen", False):
            exe_path = os.path.abspath(sys.executable)
            return f'"{exe_path}"', os.path.basename(exe_path)
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        pyw_cand = os.path.join(exe_dir, "pythonw.exe")
        py_exec = pyw_cand if os.path.exists(pyw_cand) else os.path.abspath(sys.executable)
        script_path = os.path.abspath(os.path.join(BASE_DIR, "Lang!ley.py"))
        if not os.path.exists(script_path):
            cand_main = os.path.abspath(os.path.join(BASE_DIR, "main.py"))
            script_path = cand_main if os.path.exists(cand_main) else os.path.abspath(sys.argv[0])
        return f'"{py_exec}" "{script_path}"', ""

    def _build_update_script(self, setup_path, relaunch_cmd, exe_name, current_pid):
        safe_ver = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(self.state.update_version or "latest"))
        bat_path = os.path.join(tempfile.gettempdir(), f"langley_auto_update_{safe_ver}.cmd")
        lines = [
            "@echo off",
            "setlocal EnableExtensions",
            "timeout /t 1 /nobreak >nul",
            "set /a tries=0",
            ":wait_exit",
            f'tasklist /FI "PID eq {current_pid}" /NH 2>nul | find "{current_pid}" >nul',
            "if errorlevel 1 goto run_setup",
            "set /a tries+=1",
            "if %tries% GEQ 10 goto run_setup",
            "timeout /t 1 /nobreak >nul",
            "goto wait_exit",
            ":run_setup",
            f'start /wait "" "{setup_path}" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS',
            "timeout /t 1 /nobreak >nul",
        ]
        if exe_name:
            lines.extend([
                f'tasklist /FI "IMAGENAME eq {exe_name}" /NH 2>nul | find /I "{exe_name}" >nul',
                "if errorlevel 1 (",
                f'    start "" {relaunch_cmd}',
                ")",
            ])
        else:
            lines.append(f'start "" {relaunch_cmd}')
        lines.extend([
            f'del /f /q "{setup_path}" >nul 2>&1',
            'del /f /q "%~f0" >nul 2>&1',
            "",
        ])
        with open(bat_path, "w", encoding="utf-8") as f:
            f.write("\r\n".join(lines))
        return bat_path

    def _launch_installer_and_relaunch(self, setup_path):
        try:
            with CFG.lock:
                CFG.settings["ui_choice_prompted_version"] = ""
                CFG.save_settings()
        except Exception:
            pass

        relaunch_cmd, exe_name = self._get_relaunch_command()
        bat_path = self._build_update_script(setup_path, relaunch_cmd, exe_name, os.getpid())

        creationflags = (
            getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
        )
        subprocess.Popen(
            ["cmd.exe", "/c", bat_path],
            close_fds=True,
            creationflags=creationflags,
        )
        return bat_path

    def download_and_install(self, on_progress=None, on_error=None, on_shutdown=None):
        with self._lock:
            if self.downloading or self.installing:
                return False
            self.downloading = True
            self.status_text = f"Updating to v{self.state.update_version or 'latest'}..."
        threading.Thread(
            target=self._download_thread,
            args=(on_progress, on_error, on_shutdown),
            daemon=True,
        ).start()
        return True

    def _download_thread(self, on_progress, on_error, on_shutdown):
        try:
            url = self.state.update_url or DEFAULT_SETUP_URL
            safe_ver = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(self.state.update_version or "latest"))
            setup_path = os.path.join(tempfile.gettempdir(), f"Langley_Setup_{safe_ver}.exe")
            with requests.get(url, headers=HTTP_HEADERS, stream=True, timeout=20) as r:
                r.raise_for_status()
                total = int(r.headers.get("content-length") or 0)
                downloaded = 0
                with open(setup_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=65536):
                        if not chunk:
                            continue
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total > 0:
                            pct = min(99, int((downloaded / total) * 100))
                            msg = f"Updating... {pct}%"
                        else:
                            mb = downloaded / (1024 * 1024)
                            pct = 50
                            msg = f"Updating... {mb:.1f} MB"
                        self.status_text = msg
                        if callable(on_progress):
                            on_progress(pct, msg)

            if not os.path.exists(setup_path) or os.path.getsize(setup_path) <= 0:
                raise OSError("Downloaded installer is empty")

            with self._lock:
                self.downloading = False
                self.installing = True
                self.status_text = "Installing update & restarting..."
            if callable(on_progress):
                on_progress(100, self.status_text)

            self._launch_installer_and_relaunch(setup_path)
            time.sleep(0.25)
            if callable(on_shutdown):
                on_shutdown()
        except Exception as e:
            with self._lock:
                self.downloading = False
                self.installing = False
                self.status_text = ""
            if callable(on_error):
                on_error(str(e))

