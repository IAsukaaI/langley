from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

from . import APP_NAME, DEFAULT_WS_PORT, DISCORD_APP_ID

DEFAULT_INSTRUMENTAL = "♪ ─ ─ ─ ─ ─ ─ ─ ─ ♪"

DEFAULTS: dict[str, Any] = {
    "rpc_enabled": True,
    "show_paused_rpc": False,
    "status_shows_song": False,
    "link_track": True,
    "listen_button": True,
    "custom_image": "",
    "instrumental_text": DEFAULT_INSTRUMENTAL,
    "global_offset_ms": 0,
    "track_offsets": {},
    "lrclib_fallback": True,
    "subline_mode": "off",  # "off" | "romanise" | "translate" | "both"
    "translate_lang": "en",
    "blacklist": [],  # list of lowercase terms
    "save_history": True,
    "close_to_tray": True,
    "always_on_top": False,
    "ws_port": DEFAULT_WS_PORT,
    "source_smtc_enabled": True,
    "source_browser_ws_enabled": True,
    "source_spotify_ws_enabled": True,
    "source_ytmusic_pear_enabled": True,
    "source_ytmusic_ytmd_enabled": True,
    "ytmd_token": "",
    "smtc_allowed_apps": [],  # empty = allow all known music/browser apps
    "smtc_allow_all_media": False,
    "overlay_show_next": True,
    "overlay_font_size": 20,
    "overlay_opacity": 0.90,
    "overlay_transparent_bg": False,
    "overlay_locked": False,
    "overlay_x": -1,
    "overlay_y": -1,
    "mini_x": -1,
    "mini_y": -1,
}


def resolve_data_dir() -> Path:
    env_dir = os.environ.get("SORYU_DATA_DIR", "").strip()
    if env_dir:
        p = Path(env_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p

    local_data = Path(__file__).resolve().parent.parent / "data"
    if local_data.exists() and (local_data / "soryu.json").exists():
        return local_data

    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    p = base / APP_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p


class ConfigStore:

    def __init__(self, data_dir: Path | None = None):
        self.data_dir = data_dir or resolve_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.data_dir / "soryu.json"
        self._lock = threading.RLock()
        self._data: dict[str, Any] = dict(DEFAULTS)
        self.load()

    def load(self) -> None:
        with self._lock:
            self._data = dict(DEFAULTS)
            if self.path.exists():
                try:
                    raw = json.loads(self.path.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        self._data.update(raw)
                except Exception:
                    pass
            self._data.pop("discord_app_id", None)
            self._data.pop("discord_profiles", None)
            if not isinstance(self._data.get("track_offsets"), dict):
                self._data["track_offsets"] = {}
            if not isinstance(self._data.get("blacklist"), list):
                self._data["blacklist"] = []
            if not isinstance(self._data.get("smtc_allowed_apps"), list):
                self._data["smtc_allowed_apps"] = []
            if not self._data.get("_migrated_listening_app_name"):
                self._data["status_shows_song"] = False
                self._data["_migrated_listening_app_name"] = True
                if self.path.exists():
                    try:
                        self.save()
                    except Exception:
                        pass

    def save(self) -> None:
        with self._lock:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)

    def get(self, key: str, default: Any = None) -> Any:
        if key == "discord_app_id":
            return DISCORD_APP_ID
        with self._lock:
            return self._data.get(key, DEFAULTS.get(key, default))

    def set(self, key: str, value: Any, *, persist: bool = True) -> None:
        if key in ("discord_app_id", "discord_profiles"):
            return
        with self._lock:
            self._data[key] = value
            if persist:
                self.save()

    def update(self, mapping: dict[str, Any]) -> None:
        clean = {k: v for k, v in mapping.items() if k not in ("discord_app_id", "discord_profiles")}
        with self._lock:
            self._data.update(clean)
            self.save()

    def all(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._data)

    def offset_key(self, uri: str) -> str:
        return uri.rsplit(":", 1)[-1] if uri else ""

    def offset_ms_for(self, uri: str) -> int:
        with self._lock:
            global_ms = int(self._data.get("global_offset_ms", 0) or 0)
            if not uri:
                return global_ms
            key = self.offset_key(uri)
            raw = self._data.get("track_offsets", {}).get(key)
            if raw is None or raw == "":
                return global_ms
            try:
                return int(raw)
            except (TypeError, ValueError):
                return global_ms

    def set_track_offset(self, uri: str, offset_ms: int | None) -> None:
        if not uri:
            return
        key = self.offset_key(uri)
        with self._lock:
            offsets = dict(self._data.get("track_offsets", {}))
            if offset_ms is None:
                offsets.pop(key, None)
            else:
                offsets[key] = max(-5000, min(5000, int(offset_ms)))
            self._data["track_offsets"] = offsets
            self.save()

    def is_blacklisted(self, artist: str, title: str) -> bool:
        haystack = f"{artist} {title}".lower()
        with self._lock:
            terms = self._data.get("blacklist", [])
            return any(t.strip().lower() in haystack for t in terms if isinstance(t, str) and t.strip())

