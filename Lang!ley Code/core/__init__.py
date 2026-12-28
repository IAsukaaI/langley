from core.config_manager import (
    CFG,
    Reg,
    CLIENT_ID,
    APP_TITLE,
    APP_VERSION,
    IS_MS_STORE,
    REG_NAME,
    GSI_PORT,
    WEB_URL,
    LANGLEY_URL,
    HTTP_HEADERS,
    LICENSE_TEXT,
    set_app_id,
    is_packaged_msix,
    detect_msix_startup_activation,
    get_app_icon,
    make_roblox_fallback_thumb,
    kill_old_procs,
)
from core.scanner import ProcessWindowScanner
from core.state import SessionState
from core.rpc import DiscordRPC, MedalRPCGuard
from core.media import MediaController
from core.updater import AutoUpdater


def __getattr__(name):
    if name == "Engine":
        from core.engine import Engine

        return Engine
    raise AttributeError(f"module 'core' has no attribute {name!r}")

__all__ = [
    "CFG",
    "Reg",
    "CLIENT_ID",
    "APP_TITLE",
    "APP_VERSION",
    "IS_MS_STORE",
    "REG_NAME",
    "GSI_PORT",
    "WEB_URL",
    "LANGLEY_URL",
    "HTTP_HEADERS",
    "LICENSE_TEXT",
    "set_app_id",
    "is_packaged_msix",
    "detect_msix_startup_activation",
    "get_app_icon",
    "make_roblox_fallback_thumb",
    "kill_old_procs",
    "ProcessWindowScanner",
    "SessionState",
    "DiscordRPC",
    "MedalRPCGuard",
    "MediaController",
    "AutoUpdater",
    "Engine",
]

