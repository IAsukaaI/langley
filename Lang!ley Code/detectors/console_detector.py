import os
import re
import glob
import json
import time
import base64
import ctypes
import ctypes.wintypes
import calendar
import urllib.parse
import winreg
import threading
import requests
from core.config_manager import (
    USER_DATA_DIR,
    Reg,
    HTTP_HEADERS,
    XBOX_FALLBACK_LOGO,
    PSN_FALLBACK_LOGO,
    CONSOLE_FALLBACK_LOGO,
    lookup_known_game_icon,
)

try:
    from psnawp_api import PSNAWP  # type: ignore
    HAS_PSNAWP = True
except Exception:
    PSNAWP = None
    HAS_PSNAWP = False

CONSOLE_PLATFORMS = [
    "PS5",
    "PS4",
    "Xbox Series X|S",
    "Xbox One",
    "Nintendo Switch",
]

PS_REMOTE_PLAY_EXES = {
    "remoteplay.exe",
    "chiaki.exe",
    "chiaki-ng.exe",
    "psplay.exe",
    "pxplay.exe",
}

XBOX_STREAM_EXES = {
    "xboxpcapp.exe",
    "xboxpcappft.exe",
    "xboxapp.exe",
    "greenlight.exe",
    "xbplay.exe",
}

DEDICATED_CAPTURE_EXES = {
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
}

OBS_EXES = {
    "obs64.exe",
    "obs32.exe",
}

OBS_CONSOLE_KEYWORDS = (
    "ps5",
    "ps4",
    "playstation",
    "xbox",
    "switch",
    "nintendo",
    "capture",
    "elgato",
    "avermedia",
    "console",
    "remote play",
)

XBOX_STREAM_WIN_KEYWORDS = (
    "remote play",
    "cloud gaming",
    "console streaming",
    "xbox series",
    "xbox one",
    "playing on xbox",
)

XBOX_CONSOLE_DEVICE_MAP = {
    "scarlett": "Xbox Series X|S",
    "anaconda": "Xbox Series X|S",
    "lockhart": "Xbox Series X|S",
    "xboxseriesx": "Xbox Series X|S",
    "xboxseriess": "Xbox Series X|S",
    "durango": "Xbox One",
    "scorpio": "Xbox One",
    "xboxone": "Xbox One",
}

IGNORE_CONSOLE_TITLES = {
    "home",
    "xbox home",
    "xbox dashboard",
    "dashboard",
    "settings",
    "microsoft store",
    "store",
    "playstation store",
    "ps store",
    "xbox guide",
    "guide",
    "xbox app",
    "blu-ray player",
    "blu-ray",
    "media player",
    "media gallery",
    "captures",
    "parties & chats",
    "achievements",
    "trophies",
    "accessories",
    "xbox accessories",
    "xbox assist",
    "xbox insider hub",
    "insider hub",
    "xbox family settings",
    "microsoft rewards",
    "rewards",
    "game pass",
    "xbox game pass",
    "playstation plus",
    "ps plus",
    "ea play",
    "ubisoft+",
    "share factory",
    "sharefactory",
    "share factory studio",
    "youtube",
    "netflix",
    "twitch",
    "spotify",
    "disney+",
    "disney plus",
    "prime video",
    "amazon prime video",
    "apple tv",
    "apple tv+",
    "apple music",
    "crunchyroll",
    "hulu",
    "max",
    "hbo max",
    "peacock",
    "paramount+",
    "paramount plus",
    "plex",
    "kodi",
    "vlc",
    "movies & tv",
    "films & tv",
    "microsoft edge",
    "edge",
    "internet browser",
    "web browser",
    "discord",
    "soundcloud",
    "deezer",
    "tidal",
    "pandora",
    "tunein",
    "iheartradio",
    "dazn",
    "espn",
    "tiktok",
    "dolby access",
    "dts sound unbound",
    "wireless display",
    "airserver",
    "onedrive",
    "photos",
    "microsoft photos",
    "dev home",
    "dev mode",
    "retail mode",
    "playstation",
    "ps remote play",
    "remote play",
    "online",
    "idle",
    "explore",
    "welcome",
}


def _is_non_game_console_title(title: str) -> bool:
    t = re.sub(r"[®™©]", "", str(title or "")).strip().lower()
    if not t:
        return True
    if t in IGNORE_CONSOLE_TITLES or t.endswith(" home"):
        return True
    t_base = re.sub(r"\s*[-–—]\s*(?:xbox|windows|pc|ps5|ps4).*$", "", t).strip()
    t_base = re.sub(r"\s*\((?:xbox[^)]*|pc|ps5|ps4)\)\s*$", "", t_base).strip()
    if t_base in IGNORE_CONSOLE_TITLES:
        return True
    return False

_PSN_CLIENT_ID = "09515159-7237-4370-9b40-3806e67c0891"
_PSN_BASIC_AUTH = "MDk1MTUxNTktNzIzNy00MzcwLTliNDAtMzgwNmU2N2MwODkxOnVjUGprYTV0bnRCMktxc1A="
_PSN_REDIRECT_URI = "com.scee.psxandroid.scecompcall://redirect"
_PSN_SCOPE = "psn:mobile.v2.core psn:clientapp"
_PSN_AUTH_URL = "https://ca.account.sony.com/api/authz/v3/oauth/authorize"
_PSN_TOKEN_URL = "https://ca.account.sony.com/api/authz/v3/oauth/token"
_PSN_PRESENCE_URL = "https://m.np.playstation.com/api/userProfile/v1/internal/users/me/basicPresences?type=primary"
_PSN_PROFILE_URL = "https://m.np.playstation.com/api/userProfile/v1/internal/users/me/profiles"


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", ctypes.wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def _dpapi_decrypt(encrypted_bytes: bytes) -> bytes:
    if not encrypted_bytes:
        return b""
    try:
        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
        buf = ctypes.create_string_buffer(encrypted_bytes, len(encrypted_bytes))
        blob_in = _DATA_BLOB(
            len(encrypted_bytes),
            ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)),
        )
        blob_out = _DATA_BLOB()
        if crypt32.CryptUnprotectData(
            ctypes.byref(blob_in),
            None,
            None,
            None,
            None,
            0,
            ctypes.byref(blob_out),
        ):
            try:
                return ctypes.string_at(blob_out.pbData, blob_out.cbData)
            finally:
                kernel32.LocalFree(blob_out.pbData)
    except Exception:
        pass
    return b""


class ConsoleDetector:

    API_POLL_INTERVAL = 18.0
    RATE_LIMIT_BACKOFF = 60.0

    def __init__(self, state, xbox_helper, on_ui, on_push):
        self.state = state
        self.xbox_helper = xbox_helper
        self.on_ui = on_ui
        self.on_push = on_push
        self.http = requests.Session()
        self.http.headers.update(HTTP_HEADERS)
        self.lock = threading.RLock()
        self.tokens_path = os.path.join(USER_DATA_DIR, "console_tokens.json")
        self.tokens = self._load_tokens()
        self.icon_cache = {}
        self.titlehub_cache = {}

        self.last_api_poll_ts = 0.0
        self.backoff_until_ts = 0.0
        self.psn_auth_blocked_until = 0.0
        self.last_psn_status = ""
        self._api_polling = False
        self._last_xbox_rp_log_check_ts = 0.0
        self._cached_xbox_rp_log_active = False

        self.cached_api_presence = {
            "active": False,
            "title": "",
            "platform": "",
            "status": "",
            "icon": "",
            "source": "",
            "account_name": "",
        }
        self._sync_registry_xbox_identity()
        self._sync_token_flags_to_state()

    def _load_tokens(self):
        default_tok = {
            "psn_npsso": "",
            "psn_access_token": "",
            "psn_refresh_token": "",
            "psn_expires_at": 0,
            "psn_account_id": "",
            "psn_online_id": "",
            "xbl_api_key": "",
            "xbl_token": "",
            "xbl_xuid": "",
            "xbl_expires_at": 0,
            "xbl_tbres_file": "",
        }
        if os.path.exists(self.tokens_path):
            try:
                with open(self.tokens_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    default_tok.update(data)
            except Exception:
                pass
        return default_tok

    def _save_tokens(self):
        with self.lock:
            try:
                os.makedirs(os.path.dirname(self.tokens_path), exist_ok=True)
                with open(self.tokens_path, "w", encoding="utf-8") as f:
                    json.dump(self.tokens, f, indent=2)
            except OSError:
                pass

    def _sync_registry_xbox_identity(self):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\XboxLive") as key:
                try:
                    gtg, _ = winreg.QueryValueEx(key, "Gamertag")
                    if gtg and not self.state.xbox_gamertag:
                        self.state.xbox_gamertag = str(gtg).strip()
                        Reg.set("XboxGamertag", self.state.xbox_gamertag)
                except OSError:
                    pass
                try:
                    xuid, _ = winreg.QueryValueEx(key, "Xuid")
                    if xuid:
                        with self.lock:
                            if not self.tokens.get("xbl_xuid"):
                                self.tokens["xbl_xuid"] = str(xuid).strip()
                except OSError:
                    pass
        except OSError:
            pass

    def _sync_token_flags_to_state(self):
        with self.lock:
            has_npsso = bool(
                self.tokens.get("psn_npsso")
                or self.tokens.get("psn_refresh_token")
                or self.tokens.get("psn_access_token")
            )
            self.state.psn_npsso_configured = has_npsso
            saved_id = str(self.tokens.get("psn_online_id") or "").strip()
            if saved_id and not self.state.psn_online_id:
                self.state.psn_online_id = saved_id
                Reg.set("PSNOnlineId", saved_id)
            Reg.set("PSNNpssoConfigured", int(has_npsso), winreg.REG_DWORD)

    @staticmethod
    def platform_fallback_logo(platform_name):
        p_low = str(platform_name or "").lower()
        if "ps" in p_low or "playstation" in p_low:
            return PSN_FALLBACK_LOGO
        if "xbox" in p_low:
            return XBOX_FALLBACK_LOGO
        return CONSOLE_FALLBACK_LOGO

    def resolve_game_icon(self, game_title, platform_name=""):
        fallback = self.platform_fallback_logo(platform_name)
        title_clean = str(game_title or "").strip()
        if not title_clean:
            return fallback
        t_low = title_clean.lower()
        if (
            t_low in IGNORE_CONSOLE_TITLES
            or t_low.endswith(" home")
            or any(x in t_low for x in ("remote play", "capture session", "console capture"))
        ):
            return fallback
        cache_key = f"{t_low}:{platform_name}"
        if cache_key in self.icon_cache:
            return self.icon_cache[cache_key]
        known = lookup_known_game_icon(title_clean)
        if known:
            self.icon_cache[cache_key] = known
            return known
        if self.xbox_helper is not None:
            resolved = self.xbox_helper.resolve_cover_icon(title_clean, fallback=fallback)
            if resolved:
                self.icon_cache[cache_key] = resolved
                return resolved
        return fallback

    def _acquire_windows_xbox_token(self, force_refresh=False):
        now = time.time()
        if not force_refresh:
            with self.lock:
                cached_tok = str(self.tokens.get("xbl_token") or "").strip()
                expires_at = float(self.tokens.get("xbl_expires_at") or 0)
            if cached_tok and expires_at > now + 120:
                return cached_tok

        self._sync_registry_xbox_identity()

        cred_tok = self._try_read_windows_credman_xbl_token()
        if cred_tok:
            return cred_tok

        tb_tok = self._try_exchange_tokenbroker_xbox_token()
        if tb_tok:
            return tb_tok

        return ""

    def _try_read_windows_credman_xbl_token(self):
        try:
            advapi32 = ctypes.windll.advapi32

            class _FILETIME(ctypes.Structure):
                _fields_ = [
                    ("dwLowDateTime", ctypes.wintypes.DWORD),
                    ("dwHighDateTime", ctypes.wintypes.DWORD),
                ]

            class _CREDENTIALW(ctypes.Structure):
                _fields_ = [
                    ("Flags", ctypes.wintypes.DWORD),
                    ("Type", ctypes.wintypes.DWORD),
                    ("TargetName", ctypes.wintypes.LPWSTR),
                    ("Comment", ctypes.wintypes.LPWSTR),
                    ("LastWritten", _FILETIME),
                    ("CredentialBlobSize", ctypes.wintypes.DWORD),
                    ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                    ("Persist", ctypes.wintypes.DWORD),
                    ("AttributeCount", ctypes.wintypes.DWORD),
                    ("Attributes", ctypes.c_void_p),
                    ("TargetAlias", ctypes.wintypes.LPWSTR),
                    ("UserName", ctypes.wintypes.LPWSTR),
                ]

            PCREDENTIALW = ctypes.POINTER(_CREDENTIALW)
            count = ctypes.wintypes.DWORD()
            pcreds = ctypes.POINTER(PCREDENTIALW)()
            if not advapi32.CredEnumerateW("Xbl*", 0, ctypes.byref(count), ctypes.byref(pcreds)):
                return ""

            try:
                now = time.time()
                for i in range(count.value):
                    c = pcreds[i].contents
                    target = c.TargetName or ""
                    if "Xtoken" not in target or "http://xboxlive.com" not in target:
                        continue
                    if c.CredentialBlobSize <= 0 or not c.CredentialBlob:
                        continue
                    raw = ctypes.string_at(c.CredentialBlob, c.CredentialBlobSize)
                    text = raw.decode("utf-16-le", errors="ignore").strip("\x00")
                    if not text.startswith("{"):
                        text = raw.decode("utf-8", errors="ignore").strip("\x00")
                    if not text.startswith("{"):
                        continue
                    data = json.loads(text)
                    token_data = data.get("TokenData") or {}
                    not_after = str(token_data.get("NotAfter") or "")
                    if not_after:
                        m = re.match(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})", not_after)
                        if m:
                            exp_ts = calendar.timegm(time.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S"))
                            if exp_ts <= now + 120:
                                continue
                    tok = str(token_data.get("Token") or "").strip()
                    xui = ((token_data.get("DisplayClaims") or {}).get("xui")) or []
                    if tok and xui and isinstance(xui, list):
                        uhs = str(xui[0].get("uhs") or "").strip()
                        xid = str(xui[0].get("xid") or "").strip()
                        gtg = str(xui[0].get("gtg") or "").strip()
                        if uhs:
                            full_tok = f"XBL3.0 x={uhs};{tok}"
                            with self.lock:
                                self.tokens["xbl_token"] = full_tok
                                self.tokens["xbl_expires_at"] = int(now) + 3600
                                if xid:
                                    self.tokens["xbl_xuid"] = xid
                                self._save_tokens()
                            if gtg and not self.state.xbox_gamertag:
                                self.state.xbox_gamertag = gtg
                                Reg.set("XboxGamertag", gtg)
                            return full_tok
            finally:
                advapi32.CredFree(pcreds)
        except Exception:
            pass
        return ""

    def _try_exchange_tokenbroker_xbox_token(self):
        local_appdata = os.environ.get("LOCALAPPDATA", "")
        if not local_appdata:
            return ""

        tb_dirs = [os.path.join(local_appdata, "Microsoft", "TokenBroker", "Cache")]
        tb_dirs.extend(
            glob.glob(os.path.join(local_appdata, "Packages", "Microsoft.GamingApp_*", "AC", "TokenBroker", "Cache"))
        )
        tb_dirs.extend(
            glob.glob(
                os.path.join(local_appdata, "Packages", "Microsoft.XboxGamingOverlay_*", "AC", "TokenBroker", "Cache")
            )
        )

        all_files = []
        for d in tb_dirs:
            if os.path.isdir(d):
                try:
                    for fn in os.listdir(d):
                        if fn.lower().endswith(".tbres"):
                            fp = os.path.join(d, fn)
                            try:
                                all_files.append((os.path.getmtime(fp), fp))
                            except OSError:
                                pass
                except OSError:
                    pass

        if not all_files:
            return ""

        all_files.sort(reverse=True)
        with self.lock:
            preferred_fn = str(self.tokens.get("xbl_tbres_file") or "")

        ordered_paths = []
        if preferred_fn:
            for _, fp in all_files:
                if os.path.basename(fp) == preferred_fn:
                    ordered_paths.append(fp)
        for _, fp in all_files:
            if fp not in ordered_paths:
                ordered_paths.append(fp)

        candidate_tickets = []
        seen_tokens = set()

        for fp in ordered_paths:
            try:
                with open(fp, "rb") as f:
                    raw = f.read()
                text = raw.decode("utf-16-le", errors="ignore").rstrip("\x00")
                idx = text.find("{")
                if idx < 0:
                    continue
                j = json.loads(text[idx:])
                rb_b64 = (
                    ((j.get("TBDataStoreObject") or {}).get("ObjectData") or {})
                    .get("SystemDefinedProperties", {})
                    .get("ResponseBytes", {})
                    .get("Value")
                )
                if not rb_b64:
                    continue
                dec = _dpapi_decrypt(base64.b64decode(rb_b64))
                if not dec:
                    continue

                pos = dec.find(b"WTRes_Token")
                if pos < 0:
                    continue
                window = dec[pos : pos + 6500]
                m = re.search(rb"(eyJhbGci[A-Za-z0-9._\-]+|Ew[A-Za-z0-9+/=_\-*]+)", window)
                if not m:
                    continue
                tok = m.group(1).decode("ascii", errors="ignore")
                if len(tok) < 80 or tok in seen_tokens:
                    continue
                seen_tokens.add(tok)
                priority = 0 if os.path.basename(fp) == preferred_fn else (1 if tok.startswith("eyJ") else 2)
                candidate_tickets.append((priority, fp, tok))
            except Exception:
                continue

        candidate_tickets.sort(key=lambda x: x[0])

        for _, fp, tok in candidate_tickets[:12]:
            prefixes = ("t=", "d=") if tok.startswith("eyJ") else ("d=", "t=")
            for pfx in prefixes:
                try:
                    r_user = self.http.post(
                        "https://user.auth.xboxlive.com/user/authenticate",
                        headers={
                            "Content-Type": "application/json",
                            "Accept": "application/json",
                            "x-xbl-contract-version": "1",
                        },
                        json={
                            "RelyingParty": "http://auth.xboxlive.com",
                            "TokenType": "JWT",
                            "Properties": {
                                "AuthMethod": "RPS",
                                "SiteName": "user.auth.xboxlive.com",
                                "RpsTicket": pfx + tok,
                            },
                        },
                        timeout=4.5,
                    )
                    if r_user.status_code != 200:
                        continue
                    utok = (r_user.json() or {}).get("Token")
                    if not utok:
                        continue

                    r_xsts = self.http.post(
                        "https://xsts.auth.xboxlive.com/xsts/authorize",
                        headers={
                            "Content-Type": "application/json",
                            "Accept": "application/json",
                            "x-xbl-contract-version": "1",
                        },
                        json={
                            "RelyingParty": "http://xboxlive.com",
                            "TokenType": "JWT",
                            "Properties": {
                                "SandboxId": "RETAIL",
                                "UserTokens": [utok],
                            },
                        },
                        timeout=4.5,
                    )
                    if r_xsts.status_code != 200:
                        continue

                    xdata = r_xsts.json() or {}
                    xtok = str(xdata.get("Token") or "").strip()
                    xui = ((xdata.get("DisplayClaims") or {}).get("xui")) or [{}]
                    uhs = str(xui[0].get("uhs") or "").strip()
                    xid = str(xui[0].get("xid") or "").strip()
                    gtg = str(xui[0].get("gtg") or "").strip()
                    if xtok and uhs:
                        full_tok = f"XBL3.0 x={uhs};{xtok}"
                        with self.lock:
                            self.tokens["xbl_token"] = full_tok
                            self.tokens["xbl_expires_at"] = int(time.time()) + 14400
                            self.tokens["xbl_tbres_file"] = os.path.basename(fp)
                            if xid:
                                self.tokens["xbl_xuid"] = xid
                            self._save_tokens()
                        if gtg and not self.state.xbox_gamertag:
                            self.state.xbox_gamertag = gtg
                            Reg.set("XboxGamertag", gtg)
                        return full_tok
                except Exception:
                    continue

        return ""

    @staticmethod
    def _clean_raw_npsso(raw_str: str) -> str:
        s = str(raw_str or "")
        s = s.replace("\ufeff", "").replace("\u200b", "").replace("\u200c", "").replace("\u200d", "")
        s = s.strip().strip("\"'`")
        if not s:
            return ""
        s = urllib.parse.unquote(s).strip()
        s = re.sub(r"^(?:cookie\s*:\s*)?npsso\s*=\s*", "", s, flags=re.I).strip()
        s = s.split(";")[0].strip().strip("\"'`")
        s = re.sub(r"\s+", "", s)
        return s

    @classmethod
    def _extract_npsso_or_id(cls, raw_value):
        s = str(raw_value or "").replace("\ufeff", "").replace("\u200b", "").strip()
        if not s:
            return "", ""

        if "npsso" in s.lower():
            try:
                j = json.loads(s)
                if isinstance(j, dict) and j.get("npsso"):
                    tok = cls._clean_raw_npsso(j.get("npsso"))
                    if re.fullmatch(r"[A-Za-z0-9_\-]{64}", tok) or re.fullmatch(r"[A-Za-z0-9_\-]{48,80}", tok):
                        return "", tok
            except Exception:
                pass
            m_json = re.search(r'["\']?npsso["\']?\s*[:=]\s*["\']?([A-Za-z0-9_\-]{48,80})["\']?', s, re.I)
            if m_json:
                return "", cls._clean_raw_npsso(m_json.group(1))

        cleaned_direct = cls._clean_raw_npsso(s)
        if re.fullmatch(r"[A-Za-z0-9_\-]{64}", cleaned_direct):
            return "", cleaned_direct

        online_id = ""
        npsso = ""
        if "|" in s or "," in s:
            parts = [p.strip() for p in re.split(r"[|,]+", s) if p.strip()]
            for p in parts:
                cand = cls._clean_raw_npsso(p)
                if re.fullmatch(r"[A-Za-z0-9_\-]{56,72}", cand) and not npsso:
                    npsso = cand
                elif not online_id:
                    online_id = p.strip("\"'` ")
            return online_id, npsso

        if re.fullmatch(r"[A-Za-z0-9_\-]{56,72}", cleaned_direct):
            return "", cleaned_direct

        if "playstation.com" in s.lower():
            tail = urllib.parse.unquote(s.rstrip("/").split("/")[-1].split("?")[0]).strip()
            if tail:
                s = tail

        clean_id = re.sub(r"[^A-Za-z0-9_\-]", "", s)[:24]
        return clean_id, ""

    def _classify_psn_error(self, text_or_resp, status_code=0):
        raw = ""
        if isinstance(text_or_resp, requests.Response):
            status_code = text_or_resp.status_code
            raw = f"{text_or_resp.headers.get('Location', '')} {text_or_resp.text[:500]}"
        else:
            raw = str(text_or_resp or "")
        low = raw.lower()
        if "captcha" in low or "arkose" in low or "challenge" in low:
            return "error", "PSN blocked by Captcha – sign in via browser first"
        if "2fa" in low or "two-step" in low or "mfa" in low or "verification" in low:
            return "error", "PSN 2FA check required – re-sign in via browser"
        if "invalid_grant" in low or "error_code=20" in low or '"error_code":20' in low or "error_code: 20" in low or status_code in (400, 401, 403):
            return "expired", "Token Expired – Re-link Required"
        if "timeout" in low or "timed out" in low or "connection" in low:
            return "warning", "PSN network timeout – retrying automatically"
        return "expired", "PSN auth failed – please paste a fresh npsso token"

    def link_psn(self, raw_value):
        online_id, npsso = self._extract_npsso_or_id(raw_value)
        if not online_id and not npsso:
            self.last_psn_status = "Please enter a valid 64-character npsso token or PSN Online ID."
            return self.detect_local_psn_account()

        with self.lock:
            self.psn_auth_blocked_until = 0.0
            if npsso:
                self.tokens["psn_npsso"] = npsso
                self.tokens["psn_access_token"] = ""
                self.tokens["psn_refresh_token"] = ""
                self.tokens["psn_expires_at"] = 0
            if online_id:
                self.tokens["psn_online_id"] = online_id
                self.state.psn_online_id = online_id
                Reg.set("PSNOnlineId", online_id)
            self._save_tokens()
            self._sync_token_flags_to_state()

        if npsso:
            tok = self._exchange_psn_npsso(force_npsso=True)
            if not tok:
                health = self.state.get_token_health("psn")
                self.last_psn_status = health.get("message") or "Token Expired – Re-link Required"
                self.on_ui()
                return False
            self._fetch_psn_profile_id(tok)
            if not self.state.psn_online_id:
                self.state.psn_online_id = "PSN Connected"
                Reg.set("PSNOnlineId", self.state.psn_online_id)
            self.state.set_token_health("psn", "ok", "Connected")
            self.last_psn_status = f"Connected as {self.state.psn_online_id}"
        elif online_id:
            self.state.set_token_health("psn", "ok", "Connected (ID Only)")
            self.last_psn_status = f"Linked PSN Online ID: {online_id}"

        self._maybe_trigger_api_poll(force=True)
        self.on_ui()
        self.on_push()
        return bool(self.state.psn_online_id or self.state.psn_npsso_configured)

    def unlink_psn(self):
        with self.lock:
            self.psn_auth_blocked_until = 0.0
            self.last_psn_status = ""
            self.tokens["psn_npsso"] = ""
            self.tokens["psn_access_token"] = ""
            self.tokens["psn_refresh_token"] = ""
            self.tokens["psn_expires_at"] = 0
            self.tokens["psn_account_id"] = ""
            self.tokens["psn_online_id"] = ""
            self._save_tokens()
            if self.cached_api_presence.get("source") == "psn_api":
                self.cached_api_presence = {
                    "active": False,
                    "title": "",
                    "platform": "",
                    "status": "",
                    "icon": "",
                    "source": "",
                    "account_name": "",
                }
        self.state.psn_online_id = ""
        self.state.psn_npsso_configured = False
        self.state.clear_token_health("psn")
        Reg.remove("PSNOnlineId")
        Reg.set("PSNNpssoConfigured", 0, winreg.REG_DWORD)
        self.on_ui()
        self.on_push()
        return True

    def link_xbox(self, raw_value):
        s = str(raw_value or "").strip()
        self._sync_registry_xbox_identity()
        if not s:
            ok = self.xbox_helper.detect_local_gamertag() if self.xbox_helper else False
            self._maybe_trigger_api_poll(force=True)
            self.on_ui()
            self.on_push()
            return bool(ok or self.state.xbox_gamertag)

        gamertag = s
        api_key = ""
        if "|" in s:
            parts = [p.strip() for p in s.split("|", 1)]
            gamertag = parts[0]
            api_key = parts[1] if len(parts) > 1 else ""
        elif re.fullmatch(r"[0-9a-fA-F\-]{32,48}", s):
            api_key = s
            gamertag = self.state.xbox_gamertag or ""

        if api_key:
            with self.lock:
                self.tokens["xbl_api_key"] = api_key
                self._save_tokens()

        ok = True
        if gamertag and self.xbox_helper:
            ok = self.xbox_helper.link_gamertag(gamertag)
        self._maybe_trigger_api_poll(force=True)
        self.on_ui()
        self.on_push()
        return bool(ok or api_key)

    def unlink_xbox(self):
        with self.lock:
            self.tokens["xbl_api_key"] = ""
            self.tokens["xbl_token"] = ""
            self.tokens["xbl_expires_at"] = 0
            self._save_tokens()
            if self.cached_api_presence.get("source") == "xbox_api":
                self.cached_api_presence = {
                    "active": False,
                    "title": "",
                    "platform": "",
                    "status": "",
                    "icon": "",
                    "source": "",
                    "account_name": "",
                }
        if self.xbox_helper:
            self.xbox_helper.unlink()
        self.state.clear_token_health("xbox")
        self.on_ui()
        self.on_push()
        return True

    def set_game_override(self, title="", platform_pref=""):
        clean_t = str(title or "").strip()[:64]
        self.state.console_game_override = clean_t
        Reg.set("ConsoleGameOverride", clean_t)
        if platform_pref and platform_pref in CONSOLE_PLATFORMS:
            self.state.console_platform_pref = platform_pref
            Reg.set("ConsolePlatformPref", platform_pref)
        self.on_ui()
        self.on_push()
        return True

    def detect_local_psn_account(self):
        local_app = os.environ.get("LOCALAPPDATA", os.path.expanduser(r"~\AppData\Local"))
        roaming_app = os.environ.get("APPDATA", os.path.expanduser(r"~\AppData\Roaming"))
        search_dirs = [
            os.path.join(local_app, "Sony Corporation", "PS Remote Play"),
            os.path.join(roaming_app, "Sony Corporation", "PS Remote Play"),
        ]
        re_psn = re.compile(r'"(?:onlineId|user_name|psnId|accountName)"\s*:\s*"([A-Za-z0-9_\-]{3,16})"', re.I)
        for sdir in search_dirs:
            if not os.path.isdir(sdir):
                continue
            try:
                for root, _, files in os.walk(sdir):
                    for fn in files[:20]:
                        if not fn.lower().endswith((".json", ".xml", ".cfg", ".ini", ".log", ".dat")):
                            continue
                        fp = os.path.join(root, fn)
                        try:
                            if os.path.getsize(fp) > 600_000:
                                continue
                            txt = open(fp, "r", encoding="utf-8", errors="ignore").read()
                            m = re_psn.search(txt)
                            if m:
                                found = m.group(1).strip()
                                if found and found.lower() not in ("null", "none", "default", "user"):
                                    self.state.psn_online_id = found
                                    Reg.set("PSNOnlineId", found)
                                    self.on_ui()
                                    return True
                        except OSError:
                            pass
            except OSError:
                pass
        return bool(self.state.psn_online_id)

    def detect_local_accounts(self):
        self._sync_registry_xbox_identity()
        xb_ok = self.xbox_helper.detect_local_gamertag() if self.xbox_helper else bool(self.state.xbox_gamertag)
        psn_ok = self.detect_local_psn_account()
        self._maybe_trigger_api_poll(force=True)
        return bool(xb_ok or psn_ok)

    def _fetch_psn_profile_id(self, access_tok):
        if not access_tok:
            return ""
        headers = {
            "Authorization": f"Bearer {access_tok}",
            "Accept-Language": "en-US",
            "User-Agent": "PlayStationApp/24.8.0 (Android 14)",
        }
        try:
            rp = requests.get(_PSN_PROFILE_URL, headers=headers, timeout=5.0)
            if rp.status_code == 200:
                pdata = rp.json() or {}
                oid = str(pdata.get("onlineId") or "").strip()
                if oid:
                    self.state.psn_online_id = oid
                    with self.lock:
                        self.tokens["psn_online_id"] = oid
                        self._save_tokens()
                    Reg.set("PSNOnlineId", oid)
                    return oid
        except Exception:
            pass
        return ""

    def _exchange_psn_npsso(self, force_npsso=False):
        with self.lock:
            npsso = self._clean_raw_npsso(self.tokens.get("psn_npsso") or "")
            refresh_tok = str(self.tokens.get("psn_refresh_token") or "").strip()
            access_tok = str(self.tokens.get("psn_access_token") or "").strip()
            expires_at = float(self.tokens.get("psn_expires_at") or 0)
            if npsso and npsso != self.tokens.get("psn_npsso"):
                self.tokens["psn_npsso"] = npsso
                self._save_tokens()

        now = time.time()
        if not force_npsso and access_tok and now < (expires_at - 45):
            return access_tok

        if not force_npsso and now < self.psn_auth_blocked_until:
            return ""

        oauth_headers = {
            "Accept": "application/json",
            "Accept-Language": "en-US,en;q=0.9",
            "User-Agent": "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36",
        }

        if not force_npsso and refresh_tok:
            try:
                r = requests.post(
                    _PSN_TOKEN_URL,
                    headers={
                        **oauth_headers,
                        "Authorization": f"Basic {_PSN_BASIC_AUTH}",
                        "Content-Type": "application/x-www-form-urlencoded",
                    },
                    data={
                        "grant_type": "refresh_token",
                        "refresh_token": refresh_tok,
                        "scope": _PSN_SCOPE,
                        "token_format": "jwt",
                    },
                    timeout=6.0,
                )
                if r.status_code == 200:
                    j = r.json() or {}
                    new_acc = str(j.get("access_token") or "").strip()
                    if new_acc:
                        with self.lock:
                            self.tokens["psn_access_token"] = new_acc
                            self.tokens["psn_refresh_token"] = str(j.get("refresh_token") or refresh_tok)
                            self.tokens["psn_expires_at"] = now + int(j.get("expires_in") or 3500)
                            self._save_tokens()
                        self.state.set_token_health("psn", "ok", "Connected")
                        return new_acc
                elif r.status_code in (400, 401, 403):
                    with self.lock:
                        self.tokens["psn_refresh_token"] = ""
                        self.tokens["psn_access_token"] = ""
                        self.tokens["psn_expires_at"] = 0
                        self._save_tokens()
            except requests.RequestException as exc:
                st, msg = self._classify_psn_error(exc)
                self.state.set_token_health("psn", st, msg)
                return ""

        if not npsso:
            return ""

        try:
            with requests.Session() as psn_sess:
                psn_sess.cookies.set("npsso", npsso, domain="ca.account.sony.com", path="/")
                params = {
                    "access_type": "offline",
                    "client_id": _PSN_CLIENT_ID,
                    "redirect_uri": _PSN_REDIRECT_URI,
                    "response_type": "code",
                    "scope": _PSN_SCOPE,
                }
                r_code = psn_sess.get(
                    _PSN_AUTH_URL,
                    params=params,
                    headers=oauth_headers,
                    allow_redirects=False,
                    timeout=6.0,
                )
                loc = r_code.headers.get("Location") or ""
                m_code = re.search(r"[?&]code=([^&]+)", loc)
                if not m_code:
                    st, msg = self._classify_psn_error(r_code)
                    self.state.set_token_health("psn", st, msg)
                    self.psn_auth_blocked_until = now + (300.0 if st == "expired" else 60.0)
                    return ""
                auth_code = urllib.parse.unquote(m_code.group(1)).strip()

                r_tok = psn_sess.post(
                    _PSN_TOKEN_URL,
                    headers={
                        **oauth_headers,
                        "Authorization": f"Basic {_PSN_BASIC_AUTH}",
                        "Content-Type": "application/x-www-form-urlencoded",
                    },
                    data={
                        "code": auth_code,
                        "redirect_uri": _PSN_REDIRECT_URI,
                        "grant_type": "authorization_code",
                        "token_format": "jwt",
                    },
                    timeout=6.0,
                )
                if r_tok.status_code == 200:
                    j = r_tok.json() or {}
                    new_acc = str(j.get("access_token") or "").strip()
                    if new_acc:
                        with self.lock:
                            self.tokens["psn_access_token"] = new_acc
                            self.tokens["psn_refresh_token"] = str(j.get("refresh_token") or "")
                            self.tokens["psn_expires_at"] = now + int(j.get("expires_in") or 3500)
                            self._save_tokens()
                        self.psn_auth_blocked_until = 0.0
                        self.state.set_token_health("psn", "ok", "Connected")
                        return new_acc
                st, msg = self._classify_psn_error(r_tok)
                self.state.set_token_health("psn", st, msg)
                self.psn_auth_blocked_until = now + (300.0 if st == "expired" else 60.0)
        except requests.RequestException as exc:
            st, msg = self._classify_psn_error(exc)
            self.state.set_token_health("psn", st, msg)
            self.psn_auth_blocked_until = now + 45.0
        except Exception:
            pass
        return ""

    def _poll_psn_api(self):
        if not self.state.console_psn_enabled:
            return None

        with self.lock:
            npsso_tok = self._clean_raw_npsso(self.tokens.get("psn_npsso") or "")
        if HAS_PSNAWP and npsso_tok and time.time() >= self.psn_auth_blocked_until:
            try:
                psnawp_client = PSNAWP(npsso_tok)
                me = psnawp_client.me()
                oid = str(getattr(me, "online_id", "") or "").strip()
                self.state.set_token_health("psn", "ok", "Connected")
                if oid and (not self.state.psn_online_id or self.state.psn_online_id == "PSN Connected"):
                    self.state.psn_online_id = oid
                    with self.lock:
                        self.tokens["psn_online_id"] = oid
                        self._save_tokens()
                    Reg.set("PSNOnlineId", oid)
                pres_data = me.get_presence() if hasattr(me, "get_presence") else {}
                pres = (pres_data.get("basicPresence") if isinstance(pres_data, dict) else None) or pres_data or {}
                if isinstance(pres, dict):
                    pinfo = pres.get("primaryPlatformInfo") or {}
                    raw_plat = str(pinfo.get("platform") or "PS5").upper()
                    plat = "PS4" if "PS4" in raw_plat else "PS5"
                    last_status = str(pres.get("customMessage") or "").strip()
                    titles = pres.get("gameTitleInfoList") or []
                    if titles and isinstance(titles[0], dict):
                        t0 = titles[0]
                        tname = str(t0.get("titleName") or "").strip()
                        tstatus = str(t0.get("gameStatus") or "").strip()
                        ticon = str(t0.get("npTitleIconUrl") or t0.get("conceptIconUrl") or "").strip()
                        tcat = str(t0.get("category") or "").strip().lower()
                        launch_plat = str(t0.get("format") or t0.get("launchPlatform") or raw_plat).upper()
                        if "PS4" in launch_plat and "PS5" not in raw_plat:
                            plat = "PS4"
                        elif "PS5" in launch_plat:
                            plat = "PS5"
                        is_media_cat = any(k in tcat for k in ("media", "app", "tv", "video", "music"))
                        if tname and not is_media_cat and not _is_non_game_console_title(tname):
                            return {
                                "active": True,
                                "title": tname,
                                "platform": plat,
                                "status": tstatus or last_status,
                                "icon": ticon if ticon.startswith("http") else "",
                                "source": "psn_api",
                                "account_name": self.state.psn_online_id,
                            }
                return None
            except Exception as exc:
                low_err = str(exc).lower()
                if any(k in low_err for k in ("invalid_grant", "error_code", "401", "403", "expired", "captcha", "2fa")):
                    st, msg = self._classify_psn_error(exc)
                    self.state.set_token_health("psn", st, msg)
                    self.psn_auth_blocked_until = time.time() + (300.0 if st == "expired" else 60.0)
                    return None

        access_tok = self._exchange_psn_npsso()
        if not access_tok:
            return None

        headers = {
            "Authorization": f"Bearer {access_tok}",
            "Accept-Language": "en-US",
            "User-Agent": "PlayStationApp/24.8.0 (Android 14)",
        }
        try:
            if not self.state.psn_online_id or self.state.psn_online_id == "PSN Connected":
                self._fetch_psn_profile_id(access_tok)

            r = requests.get(_PSN_PRESENCE_URL, headers=headers, timeout=5.0)
            if r.status_code == 429:
                self.backoff_until_ts = time.time() + self.RATE_LIMIT_BACKOFF
                return None
            if r.status_code in (401, 403):
                with self.lock:
                    self.tokens["psn_access_token"] = ""
                    self.tokens["psn_expires_at"] = 0
                self.state.set_token_health("psn", "expired", "Token Expired – Re-link Required")
                return None
            if r.status_code != 200:
                return None

            self.state.set_token_health("psn", "ok", "Connected")
            data = r.json() or {}
            pres = data.get("basicPresence") or data
            pinfo = pres.get("primaryPlatformInfo") or {}
            raw_plat = str(pinfo.get("platform") or "PS5").upper()
            plat = "PS4" if "PS4" in raw_plat else "PS5"
            last_status = str(pres.get("customMessage") or "").strip()

            titles = pres.get("gameTitleInfoList") or []
            if titles and isinstance(titles[0], dict):
                t0 = titles[0]
                tname = str(t0.get("titleName") or "").strip()
                tstatus = str(t0.get("gameStatus") or "").strip()
                ticon = str(t0.get("npTitleIconUrl") or t0.get("conceptIconUrl") or "").strip()
                tcat = str(t0.get("category") or "").strip().lower()
                launch_plat = str(t0.get("format") or t0.get("launchPlatform") or raw_plat).upper()
                if "PS4" in launch_plat and "PS5" not in raw_plat:
                    plat = "PS4"
                elif "PS5" in launch_plat:
                    plat = "PS5"
                is_media_cat = any(k in tcat for k in ("media", "app", "tv", "video", "music"))
                if tname and not is_media_cat and not _is_non_game_console_title(tname):
                    return {
                        "active": True,
                        "title": tname,
                        "platform": plat,
                        "status": tstatus or last_status,
                        "icon": ticon if ticon.startswith("http") else "",
                        "source": "psn_api",
                        "account_name": self.state.psn_online_id,
                    }
        except requests.RequestException as exc:
            st, msg = self._classify_psn_error(exc)
            self.state.set_token_health("psn", st, msg)
        except Exception:
            pass
        return None

    @staticmethod
    def _clean_console_rich_presence(raw_status: str, game_title: str = "", platform_label: str = "") -> str:
        s = re.sub(r"\s+", " ", str(raw_status or "")).strip()
        if not s:
            return ""
        gt = str(game_title or "").strip()
        if gt:
            s = re.sub(rf"^{re.escape(gt)}\s*[-–—:|•]\s*", "", s, flags=re.I).strip()
        pl = str(platform_label or "").strip()
        if pl:
            s = re.sub(rf"^(?:Playing\s+on\s+)?{re.escape(pl)}\s*[-–—:|•]\s*", "", s, flags=re.I).strip()
        s_low = s.lower()
        if s_low in (
            "",
            "online",
            "active",
            "playing",
            "in game",
            "in-game",
            "home",
            "idle",
            gt.lower(),
            pl.lower(),
            f"playing {gt.lower()}",
            f"playing on {pl.lower()}",
        ):
            return ""
        return s[:96]

    @staticmethod
    def _upgrade_xbox_image_https(url: str) -> str:
        u = str(url or "").strip()
        if not u:
            return ""
        if u.startswith("http://store-images.s-microsoft.com/"):
            u = "https://" + u[len("http://") :]
        elif u.startswith("http://images-eds.xboxlive.com/"):
            u = "https://images-eds-ssl.xboxlive.com/" + u[len("http://images-eds.xboxlive.com/") :]
        elif u.startswith("http://"):
            u = "https://" + u[len("http://") :]
        if "store-images.s-microsoft.com/" in u and "?" not in u:
            u = f"{u}?w=512&h=512"
        return u

    def _fetch_xbox_titlehub_meta(self, title_id: str, xbl_tok: str, xuid: str) -> dict:
        tid = str(title_id or "").strip()
        if not tid or not xbl_tok:
            return {}
        if tid in self.titlehub_cache:
            return self.titlehub_cache[tid]

        meta = {"type": "", "icon": "", "name": ""}
        try:
            target = f"xuid({xuid})" if xuid else "me"
            url = f"https://titlehub.xboxlive.com/users/{target}/titles/titleid({tid})/decoration/image,detail"
            r = self.http.get(
                url,
                headers={
                    "Authorization": xbl_tok,
                    "x-xbl-contract-version": "2",
                    "Accept": "application/json",
                    "Accept-Language": "en-US",
                },
                timeout=3.8,
            )
            if r.status_code == 200:
                titles = (r.json() or {}).get("titles") or []
                if titles and isinstance(titles[0], dict):
                    t0 = titles[0]
                    meta["type"] = str(t0.get("type") or "").strip()
                    meta["name"] = str(t0.get("name") or "").strip()
                    disp = self._upgrade_xbox_image_https(t0.get("displayImage") or "")
                    images = t0.get("images") or []
                    by_type = {}
                    if isinstance(images, list):
                        for img in images:
                            if isinstance(img, dict):
                                itype = str(img.get("type") or "").strip()
                                iurl = self._upgrade_xbox_image_https(img.get("url") or "")
                                if itype and iurl and itype not in by_type:
                                    by_type[itype] = iurl
                    best_icon = (
                        by_type.get("BoxArt")
                        or by_type.get("FeaturePromotionalSquareArt")
                        or disp
                        or by_type.get("Logo")
                        or by_type.get("Poster")
                        or by_type.get("TitledHeroArt")
                        or ""
                    )
                    meta["icon"] = best_icon
                    self.titlehub_cache[tid] = meta
        except Exception:
            pass
        return meta

    def _poll_xbox_console_api(self):
        if not self.state.console_xbox_enabled:
            return None

        with self.lock:
            api_key = str(self.tokens.get("xbl_api_key") or "").strip()

        if api_key:
            try:
                r = self.http.get(
                    "https://xbl.io/api/v2/player/summary",
                    headers={"X-Authorization": api_key, "Accept": "application/json"},
                    timeout=3.5,
                )
                if r.status_code == 429:
                    self.backoff_until_ts = time.time() + self.RATE_LIMIT_BACKOFF
                elif r.status_code in (401, 403):
                    self.state.set_token_health("xbox", "expired", "Token Expired – Re-link Required")
                elif r.status_code == 200:
                    self.state.set_token_health("xbox", "ok", "Connected")
                    people = (r.json() or {}).get("people") or []
                    if people and isinstance(people[0], dict):
                        p0 = people[0]
                        gt = str(p0.get("gamertag") or self.state.xbox_gamertag or "").strip()
                        if gt and not self.state.xbox_gamertag:
                            self.state.xbox_gamertag = gt
                            Reg.set("XboxGamertag", gt)
                        p_state = str(p0.get("presenceState") or "").lower()
                        p_text = str(p0.get("presenceText") or "").strip()
                        p_dev = str(p0.get("presenceDevices") or "Xbox Series X|S")
                        plat = (
                            "Xbox One"
                            if "one" in p_dev.lower() or "durango" in p_dev.lower()
                            else "Xbox Series X|S"
                        )
                        if p_state == "online" and p_text and not _is_non_game_console_title(p_text):
                            parts = [x.strip() for x in p_text.split(" - ", 1)]
                            gtitle = parts[0]
                            gstat = parts[1] if len(parts) > 1 else ""
                            if not _is_non_game_console_title(gtitle):
                                return {
                                    "active": True,
                                    "title": gtitle,
                                    "platform": plat,
                                    "status": gstat,
                                    "icon": "",
                                    "source": "xbox_api",
                                    "account_name": gt,
                                }
            except Exception:
                pass

        xbl_tok = self._acquire_windows_xbox_token(force_refresh=False)
        if xbl_tok:
            try:
                with self.lock:
                    xuid = str(self.tokens.get("xbl_xuid") or "").strip()
                target = f"xuid({xuid})" if xuid else "me"
                url = f"https://userpresence.xboxlive.com/users/{target}?level=all"
                headers = {
                    "Authorization": xbl_tok,
                    "x-xbl-contract-version": "3",
                    "Accept": "application/json",
                    "Accept-Language": "en-US",
                }
                r = self.http.get(url, headers=headers, timeout=4.5)
                if r.status_code in (401, 403):
                    xbl_tok = self._acquire_windows_xbox_token(force_refresh=True)
                    if xbl_tok:
                        headers["Authorization"] = xbl_tok
                        with self.lock:
                            xuid = str(self.tokens.get("xbl_xuid") or "").strip()
                        target = f"xuid({xuid})" if xuid else "me"
                        url = f"https://userpresence.xboxlive.com/users/{target}?level=all"
                        r = self.http.get(url, headers=headers, timeout=4.5)
                    if r.status_code in (401, 403):
                        self.state.set_token_health("xbox", "expired", "Token Expired – Re-link Required")

                if r.status_code == 200:
                    self.state.set_token_health("xbox", "ok", "Connected")
                    data = r.json() or {}
                    if isinstance(data, list) and data:
                        data = data[0]
                    state_low = str(data.get("state") or "").lower()
                    if state_low and state_low != "online":
                        return None

                    best_game = None

                    for dev in data.get("devices") or []:
                        dtype = str(dev.get("type") or "").lower()
                        if dtype not in XBOX_CONSOLE_DEVICE_MAP:
                            continue
                        plat = XBOX_CONSOLE_DEVICE_MAP[dtype]
                        titles = dev.get("titles") or []

                        for t in titles:
                            tid = str(t.get("id") or "").strip()
                            tname = str(t.get("name") or "").strip()
                            tstate = str(t.get("state") or "Active").lower()
                            tplace = str(t.get("placement") or "Full").lower()
                            if not tname or tstate != "active":
                                continue
                            if _is_non_game_console_title(tname):
                                continue

                            th_meta = self._fetch_xbox_titlehub_meta(tid, xbl_tok, xuid)
                            th_type = str(th_meta.get("type") or "").strip().lower()
                            if th_type and th_type != "game":
                                continue

                            clean_title = re.sub(
                                r"\s*[-–—]\s*Xbox(?:\s+Series\s+X\|S|\s+One)?$",
                                "",
                                tname,
                                flags=re.I,
                            ).strip() or tname
                            raw_rich = str(
                                ((t.get("activity") or {}).get("richPresence"))
                                or t.get("richPresence")
                                or dev.get("richPresence")
                                or ""
                            ).strip()
                            rich = self._clean_console_rich_presence(raw_rich, clean_title, plat)
                            cand = {
                                "active": True,
                                "title": clean_title,
                                "platform": plat,
                                "status": rich,
                                "icon": th_meta.get("icon") or "",
                                "source": "xbox_api",
                                "account_name": self.state.xbox_gamertag,
                                "_full": tplace == "full",
                            }
                            if tplace == "full" or best_game is None:
                                best_game = cand
                                if tplace == "full":
                                    break

                        if best_game and best_game.get("_full"):
                            best_game.pop("_full", None)
                            return best_game

                    if best_game:
                        best_game.pop("_full", None)
                        return best_game
            except Exception:
                pass

        return None

    def _api_poll_worker(self):
        try:
            res = None
            if self.state.console_psn_enabled:
                res = self._poll_psn_api()
            if (not res or not res.get("active")) and self.state.console_xbox_enabled:
                xb_res = self._poll_xbox_console_api()
                if xb_res and xb_res.get("active"):
                    res = xb_res

            new_cache = res or {
                "active": False,
                "title": "",
                "platform": "",
                "status": "",
                "icon": "",
                "source": "",
                "account_name": "",
            }
            with self.lock:
                changed = new_cache != self.cached_api_presence
                self.cached_api_presence = new_cache
            if changed:
                self.on_ui()
                self.on_push()
        except Exception:
            pass
        finally:
            self._api_polling = False

    def _maybe_trigger_api_poll(self, force=False):
        now = time.time()
        if now < self.backoff_until_ts or self._api_polling:
            return
        if not force and (now - self.last_api_poll_ts) < self.API_POLL_INTERVAL:
            return
        has_psn_creds = bool(
            self.state.console_psn_enabled
            and (
                self.tokens.get("psn_npsso")
                or self.tokens.get("psn_refresh_token")
                or self.tokens.get("psn_access_token")
            )
        )
        has_xbl_enabled = bool(self.state.console_xbox_enabled)
        if not has_psn_creds and not has_xbl_enabled:
            return
        self.last_api_poll_ts = now
        self._api_polling = True
        threading.Thread(target=self._api_poll_worker, daemon=True).start()

    def _is_xbox_app_remote_play_active(self):
        now = time.time()
        if (now - self._last_xbox_rp_log_check_ts) < 3.0:
            return self._cached_xbox_rp_log_active
        self._last_xbox_rp_log_check_ts = now

        active = False
        try:
            local_appdata = os.environ.get("LOCALAPPDATA", "")
            if local_appdata:
                wcf_dirs = glob.glob(
                    os.path.join(local_appdata, "Packages", "Microsoft.GamingApp_*", "LocalState", "wcf.data")
                )
                for wdir in wcf_dirs:
                    web_log = os.path.join(wdir, "xbox.webclient.log.0.txt")
                    if not os.path.isfile(web_log):
                        continue
                    if (now - os.path.getmtime(web_log)) > 21600:
                        continue
                    with open(web_log, "rb") as f:
                        f.seek(0, os.SEEK_END)
                        fsize = f.tell()
                        f.seek(max(0, fsize - 49152), os.SEEK_SET)
                        tail = f.read().decode("utf-8", errors="ignore")

                    nav_matches = re.findall(r"New source:\s*(\S+)", tail)
                    if nav_matches and "/remoteplay/" in nav_matches[-1].lower():
                        gs_log = os.path.join(wdir, "gamestreaming_log_0.txt")
                        if os.path.isfile(gs_log) and (now - os.path.getmtime(gs_log)) < 3600:
                            with open(gs_log, "rb") as gf:
                                gf.seek(0, os.SEEK_END)
                                gsize = gf.tell()
                                gf.seek(max(0, gsize - 16384), os.SEEK_SET)
                                gtail = gf.read().decode("utf-8", errors="ignore")
                            last_conn = max(
                                gtail.rfind("state:Connected"),
                                gtail.rfind("Stream is starting"),
                                gtail.rfind("Stream takes full window"),
                            )
                            last_closed = gtail.rfind("state:Closed (7)")
                            if last_closed > last_conn and (now - os.path.getmtime(gs_log)) > 20:
                                active = False
                            else:
                                active = True
                        else:
                            active = True
                        break
        except Exception:
            pass

        self._cached_xbox_rp_log_active = active
        return active

    @staticmethod
    def _extract_title_from_window(win_title, prefixes_to_strip=()):
        clean = str(win_title or "").strip()
        for pref in prefixes_to_strip:
            clean = re.sub(rf"^{re.escape(pref)}[\s\-–—:|]*", "", clean, flags=re.I).strip()
            clean = re.sub(rf"[\s\-–—:|]*{re.escape(pref)}$", "", clean, flags=re.I).strip()
        if not clean or clean.lower() in IGNORE_CONSOLE_TITLES or len(clean) < 2:
            return ""
        return clean[:64]

    def _detect_local_layer_b(self, snapshot):
        if not self.state.console_remote_capture_enabled or snapshot is None:
            return None

        procs, _, windows, windows_by_pid = snapshot
        override_title = str(self.state.console_game_override or "").strip()
        pref_plat = str(self.state.console_platform_pref or "PS5").strip()

        api_is_psn = bool(
            self.cached_api_presence.get("active")
            and self.cached_api_presence.get("source") == "psn_api"
        )
        for p in procs:
            pname = p.get("name") or ""
            if pname not in PS_REMOTE_PLAY_EXES:
                continue
            pid = p.get("pid")
            win_titles = windows_by_pid.get(pid) or []
            if not p.get("has_visible_window", False) and not win_titles:
                continue
            joined_w = " ".join(win_titles).lower()
            plat = (
                "PS4"
                if "ps4" in joined_w
                else ("PS5" if "ps5" in joined_w else (pref_plat if "PS" in pref_plat else "PS5"))
            )
            win_game = ""
            for wt in win_titles:
                cand = self._extract_title_from_window(
                    wt, ("PS Remote Play", "Remote Play", "Chiaki", "PXPlay", "PSPlay")
                )
                if cand and cand.lower() not in ("ps5", "ps4", "connected") and not _is_non_game_console_title(cand):
                    win_game = cand
                    break
            if self.state.console_psn_enabled and self.state.psn_npsso_configured and not (api_is_psn or win_game or override_title):
                continue
            return {
                "kind": "remote_play",
                "platform": plat,
                "title": win_game,
                "pid": pid or 0,
                "app": "PS Remote Play",
            }

        api_is_xbox = bool(
            self.cached_api_presence.get("active")
            and self.cached_api_presence.get("source") == "xbox_api"
        )
        for w in windows:
            pname = w.get("pname") or ""
            t_low = w.get("title_lower") or ""
            title_raw = w.get("title") or ""
            if pname in XBOX_STREAM_EXES:
                is_dedicated_xb_rp = pname in ("greenlight.exe", "xbplay.exe")
                is_streaming_win = any(k in t_low for k in XBOX_STREAM_WIN_KEYWORDS)
                is_rp_log_active = self._is_xbox_app_remote_play_active()
                has_xbox_override = bool(override_title and "xbox" in pref_plat.lower())
                win_game = self._extract_title_from_window(
                    title_raw, ("Xbox", "Xbox Remote Play", "Xbox Cloud Gaming", "Cloud Gaming", "Greenlight", "XBPlay")
                )
                if win_game and _is_non_game_console_title(win_game):
                    win_game = ""
                if (is_dedicated_xb_rp or is_streaming_win or is_rp_log_active) and (
                    api_is_xbox or win_game or has_xbox_override
                ):
                    plat = "Xbox One" if "xbox one" in t_low else "Xbox Series X|S"
                    return {
                        "kind": "remote_play",
                        "platform": plat,
                        "title": win_game,
                        "pid": w.get("pid") or 0,
                        "app": "Xbox Remote Play",
                    }
            elif "xbox cloud gaming" in t_low or ("xbox.com" in t_low and "play" in t_low):
                win_game = self._extract_title_from_window(
                    title_raw,
                    ("Xbox Cloud Gaming", "Xbox", "Google Chrome", "Microsoft Edge", "Mozilla Firefox", "Brave"),
                )
                if win_game and not _is_non_game_console_title(win_game):
                    return {
                        "kind": "remote_play",
                        "platform": "Xbox Series X|S",
                        "title": win_game,
                        "pid": w.get("pid") or 0,
                        "app": "Xbox Cloud Gaming",
                    }

        for p in procs:
            pname = p.get("name") or ""
            if pname not in DEDICATED_CAPTURE_EXES:
                continue
            pid = p.get("pid")
            win_titles = windows_by_pid.get(pid) or []
            if not p.get("has_visible_window", False) and not win_titles:
                continue
            joined_w = " ".join(win_titles).lower()
            plat = pref_plat or "PS5"
            for cand_p in CONSOLE_PLATFORMS:
                if cand_p.lower() in joined_w:
                    plat = cand_p
                    break
            return {
                "kind": "capture_card",
                "platform": plat,
                "title": "",
                "pid": pid or 0,
                "app": "Capture Card",
            }

        for p in procs:
            pname = p.get("name") or ""
            if pname not in OBS_EXES:
                continue
            pid = p.get("pid")
            win_titles = windows_by_pid.get(pid) or []
            if not p.get("has_visible_window", False) and not win_titles:
                continue
            joined_w = " ".join(win_titles).lower()
            has_console_kw = any(k in joined_w for k in OBS_CONSOLE_KEYWORDS)
            if not override_title and not has_console_kw:
                continue
            plat = pref_plat or "PS5"
            if "ps5" in joined_w:
                plat = "PS5"
            elif "ps4" in joined_w:
                plat = "PS4"
            elif "xbox one" in joined_w:
                plat = "Xbox One"
            elif "xbox" in joined_w:
                plat = "Xbox Series X|S"
            elif "switch" in joined_w or "nintendo" in joined_w:
                plat = "Nintendo Switch"
            return {
                "kind": "capture_card",
                "platform": plat,
                "title": "",
                "pid": pid or 0,
                "app": "OBS Capture",
            }

        return None

    def poll(self, snapshot=None):
        if not self.state.console_enabled:
            if self.state.console_running:
                self.state.console_running = False
                self.state.console_game_name = ""
                self.state.console_game_state = ""
                self.state.console_platform = ""
                self.state.console_source = ""
                self.state.console_remote_active = False
                self.state.console_capture_active = False
                return True
            return False

        self._maybe_trigger_api_poll(force=False)

        with self.lock:
            api_pres = dict(self.cached_api_presence)

        api_active = bool(api_pres.get("active"))
        if api_active:
            src = api_pres.get("source")
            if src == "psn_api" and not self.state.console_psn_enabled:
                api_active = False
            elif src == "xbox_api" and not self.state.console_xbox_enabled:
                api_active = False

        layer_b = self._detect_local_layer_b(snapshot)
        override_title = str(self.state.console_game_override or "").strip()

        if not api_active and layer_b is None and not override_title:
            if self.state.console_running:
                self.state.console_running = False
                self.state.console_game_name = ""
                self.state.console_game_state = ""
                self.state.console_platform = ""
                self.state.console_source = ""
                self.state.console_remote_active = False
                self.state.console_capture_active = False
                return True
            return False

        is_remote = bool(layer_b and layer_b.get("kind") == "remote_play")
        is_capture = bool(layer_b and layer_b.get("kind") == "capture_card")

        if api_active:
            platform_label = api_pres.get("platform") or self.state.console_platform_pref or "PS5"
            api_title = api_pres.get("title") or f"{platform_label} Game"
            game_title = override_title or api_title
            api_status = self._clean_console_rich_presence(
                api_pres.get("status") or "", game_title, platform_label
            )
            if is_remote:
                base_state = f"on {platform_label} (Remote Play)"
            elif is_capture:
                base_state = f"on {platform_label} (Capture Card)"
            else:
                base_state = f"on {platform_label}"
            game_state = f"{base_state} • {api_status}" if api_status else base_state
            source_tag = api_pres.get("source") or "api"
            game_icon = (
                (self.resolve_game_icon(override_title, platform_label) if override_title else "")
                or api_pres.get("icon")
                or self.resolve_game_icon(game_title, platform_label)
            )
        elif layer_b is not None:
            platform_label = (layer_b.get("platform") if layer_b else "") or self.state.console_platform_pref or "PS5"
            b_title = (layer_b.get("title") if layer_b else "") or ""
            mode_label = "Remote Play" if is_remote else "Capture Card"
            if override_title:
                game_title = override_title
            elif b_title:
                game_title = b_title
            else:
                game_title = f"{platform_label} Remote Play" if is_remote else f"{platform_label} Capture Session"
            game_state = f"on {platform_label} ({mode_label})"
            source_tag = "remote_play" if is_remote else "capture_card"
            game_icon = self.resolve_game_icon(game_title, platform_label)
        else:
            platform_label = self.state.console_platform_pref or "PS5"
            game_title = override_title
            game_state = f"on {platform_label}"
            source_tag = "manual_override"
            game_icon = self.resolve_game_icon(game_title, platform_label)

        if layer_b and layer_b.get("pid"):
            self.state.active_game_pid = int(layer_b["pid"])

        is_new_session = (
            not self.state.console_running
            or self.state.console_game_name != game_title
            or self.state.console_platform != platform_label
        )
        changed = (
            is_new_session
            or self.state.console_game_state != game_state
            or self.state.console_game_icon != game_icon
            or self.state.console_remote_active != is_remote
            or self.state.console_capture_active != is_capture
        )

        if is_new_session:
            self.state.console_start_ts = int(time.time())

        self.state.console_running = True
        self.state.console_platform = platform_label
        self.state.console_game_name = game_title
        self.state.console_game_state = game_state
        self.state.console_game_icon = game_icon
        self.state.console_source = source_tag
        self.state.console_remote_active = is_remote
        self.state.console_capture_active = is_capture
        return changed


ConsoleClient = ConsoleDetector

