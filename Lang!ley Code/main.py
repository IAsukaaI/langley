import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if not getattr(sys, "frozen", False):
    for _cand_dir in (
        BASE_DIR,
        os.path.join(os.path.dirname(BASE_DIR), "Lang!ley App", "Lang!ley Code"),
        os.path.join(os.path.dirname(BASE_DIR), "Lang!ley App"),
    ):
        if os.path.isdir(os.path.join(_cand_dir, "core")) and _cand_dir not in sys.path:
            sys.path.insert(0, _cand_dir)

from core.config_manager import (
    APP_TITLE,
    APP_VERSION,
    CLIENT_ID,
    CFG,
    Reg,
    set_app_id,
    detect_msix_startup_activation,
    kill_old_procs,
)
from core.scanner import ProcessWindowScanner
from core.state import SessionState
from core.rpc import DiscordRPC, MedalRPCGuard
from core.media import MediaController
from core.updater import AutoUpdater
from core.engine import Engine
from detectors import (
    Cosmetics,
    EpicClient,
    SteamClient,
    RobloxClient,
    XboxClient,
    RiotClient,
    EAClient,
    UbisoftClient,
    GOGClient,
    BattleNetClient,
    MinecraftClient,
    GachaClient,
    CustomAppsClient,
    ConsoleDetector,
    ProjectDivaDetector,
)
from ui.app import LangleyApp
from ui.modals import (
    ToolTip,
    LicenseModal,
    UpdatePromptModal,
    PatchNotesModal,
    AddCustomAppModal,
)


def main():
    set_app_id()
    kill_old_procs()
    start_hidden = (
        ("--minimized" in sys.argv) or detect_msix_startup_activation()
    ) and bool(Reg.get("StartMinimized", 1))
    app = LangleyApp(minimized=start_hidden)
    app.mainloop()


if __name__ == "__main__":
    main()
