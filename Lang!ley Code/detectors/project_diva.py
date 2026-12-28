import difflib
import re
import time
import ctypes
import ctypes.wintypes
import threading
import psutil

from PIL import Image, ImageChops, ImageOps

from core.config_manager import CUSTOM_FALLBACK_LOGO, lookup_known_game_icon
from core.ocr_helper import SHARED_OCR, get_window_physical_rect, grab_region_pil


DIVA_EXE_NAMES = {"divamegamix.exe", "divamegamix+.exe", "diva.exe"}
DIVA_GAME_TITLE = "Hatsune Miku: Project DIVA Mega Mix+"
DIVA_STEAM_APPID = 1761390
DIVA_DEFAULT_ICON = "https://cdn.cloudflare.steamstatic.com/steam/apps/1761390/header.jpg"

KNOWN_DIVA_SONGS = (
    "1/6 -out of the gravity-",
    "1925",
    "2D Dream Fever",
    "39",
    "39 Music!",
    "A Single Red Leaf",
    "Absolunote",
    "ACUTE",
    "Adolescence",
    "AFTER BURNER",
    "Ageage Again",
    "Ai Kotoba",
    "Akatsuki Arrival",
    "Alien Alien",
    "Amatsu Kitsune",
    "Arifureta Sekai Seifuku",
    "Ashes to Ashes",
    "Auto Pilot",
    "Betty the Liar",
    "Beware of the Miku Miku Germs♪",
    "Black Gold",
    "Black★Rock Shooter",
    "Blackjack",
    "Bless Your Breath",
    "break;down",
    "Break It, Break It!",
    "Bring It On",
    "Butterfly on Your Right Shoulder",
    "Butterfly on Your Right Shoulder -39's Giving Day Edition-",
    "Caged Flower",
    "Cantarella",
    "Cantarella ~Grace Edition~",
    "Catch the Wave",
    "Cat Food",
    "Cendrillon",
    "Cendrillon 10th Anniversary",
    "Change Me",
    "Close and Open, Demons and The Dead",
    "Clover♣Club",
    "Color of Drops",
    "Colorful × Melody",
    "Colorful × Sexy",
    "Common World Domination",
    "Continuing Dream",
    "Creator",
    "Dance of Many",
    "DYE",
    "Dear",
    "Dear Cocoa Girls",
    "Decorator",
    "Deep Sea City Underground",
    "Deep Sea Girl",
    "Denparadigm",
    "Disruptive Diva",
    "Double Lariat",
    "Doubleganger",
    "Dramaturgy",
    "Dream-Eating Monochrome Baku",
    "Dreamin Chuchu",
    "Dreaming Leaf",
    "Electric Angel",
    "Electro Saturator",
    "Envy Cat Walk",
    "Equation+**",
    "Erase or Zero",
    "Far Away",
    "Finder (DSLR remix - re:edit)",
    "Fire◎Flower",
    "First Sound",
    "Francisca",
    "Freely Tomorrow",
    "From Y to Y",
    "Gaikotsu Gakudan to Riria",
    "Gemini",
    "Ghost Rule",
    "Gigantic Girl",
    "Glasses",
    "Glory 3usi9",
    "God-Tier Tune",
    "Gothic and Loneliness ~I'm the very DIVA~",
    "Greenlights Serenade",
    "Grumpy Waltz",
    "Hanamai Tsukuyomi Tan",
    "Hand in Hand",
    "Happiness and Peace of Mind Committee",
    "Hato",
    "*Hello, Planet.",
    "Hello, Worker",
    "Hibana -Reloaded-",
    "Hibikase",
    "High School Days - DIVA EDIT",
    "Hisokana",
    "Hm? Ah, Yes.",
    "Holy Star -2010 DIVA mix-",
    "How'd It Get To Be Like This?",
    "I'll Miku-Miku You♪ (For Reals)",
    "Ievan Polkka",
    "Innocence",
    "Interviewer",
    "Iroha Uta",
    "Iya Iya Seijin",
    "Jigsaw Puzzle",
    "Jitterbug",
    "Just Be Friends",
    "Kagerou Daze",
    "Kagamine HachiHachi Flower Fight",
    "Karakuri Pierrot",
    "Kimi no Taion",
    "Kipple Industry Inc.",
    "Knife",
    "Knight of Light",
    "Kocchi Muite Baby",
    "Kokoro",
    "Koneko no Paya Paya",
    "Leia",
    "Luka Luka ★ Night Fever",
    "Love Is War",
    "Love-Colored Ward",
    "Lovers Suicide Oblivion",
    "Liar Betty",
    "Like, Dislike",
    "Look This Way, Baby",
    "Lost One's Weeping",
    "Love List Updating?",
    "Love Song",
    "Magical Sound Shower",
    "Magnet",
    "Marginal",
    "Master of Puppets",
    "Melt",
    "Meltdown",
    "Melancholic",
    "Meteor",
    "Miku Miku ni Shite Ageru♪",
    "Mikusabbath",
    "Miracle Paint",
    "Moon",
    "Musunde Hiraite Rasetsu to Mukuro",
    "NegaPosi*Continues",
    "NekoMimi Switch",
    "Nice to Meet You, Mr. Earthling",
    "Nightmare☆Party Night",
    "No Logic",
    "Nostalogic",
    "Nostalogic (MEIKO-SAN mix)",
    "Nyan Cat",
    "ODDS&ENDS",
    "Oha-Yo-Del!!",
    "Ohedo Julia-Night",
    "On the Rocks",
    "One-Sided Love Samba",
    "Out of Eden",
    "Packaged",
    "Palette",
    "Pane dhiria",
    "Paradichlorobenzene",
    "Paris Cinema Girl",
    "Perico Space Shipper",
    "Piano × Forte × Scandal",
    "PianoxFortexScandal",
    "Pinky Swear",
    "PoPiPo",
    "Promise",
    "Puzzle",
    "Quartet of Multiple Futures",
    "Quirky Medley - Giga-Remix -",
    "Rain With A Chance of Sweet*Drops",
    "Raspberry*Monster",
    "Remote Controller",
    "Requiem for the Phantasma",
    "Rettou Joutou",
    "Right×Left",
    "Rin-chan Now!",
    "ROKI",
    "Rolling Girl",
    "Romeo and Cinderella",
    "Rosary Pale",
    "Roshin Yuukai",
    "Sadistic.Music∞Factory",
    "Saihate",
    "Sakura Rain",
    "Sand Planet",
    "Saturation",
    "Sayonara Goodbye",
    "Secret Police",
    "Senbonzakura",
    "Senbonzakura -F edition-",
    "Shake It!",
    "Sharing The World",
    "Singing Passion",
    "Skeleton Orchestra and Lilia",
    "Skipper",
    "Slump",
    "Snowman",
    "So Much Loving You★",
    "Soiyassa!!",
    "Solitude's End",
    "Solitude's End -Extend Edition-",
    "Song of Life",
    "Song of Wastelands, Forests, and Magic",
    "Sound",
    "Soundless Voice",
    "Space-Time Theology",
    "Starduster",
    "StargazeR",
    "Star Story",
    "Stay With Me",
    "Step Forward",
    "Streaming Heart",
    "Strobe Nights",
    "Suki Kirai",
    "Summer Idol",
    "Sweet Devil",
    "Sweet Magic",
    "Systematic Love",
    "Tears",
    "Tell Your World",
    "Tengaku",
    "Teo",
    "That One Second in Slow Motion",
    "The Disappearance of Hatsune Miku",
    "The Endless Love",
    "The First Sound",
    "The Intense Voice of Hatsune Miku",
    "The MMORPG Addict's Anthem",
    "The Name of the Sin",
    "The Secret Garden",
    "The Snow White Princess is...",
    "The Star Maker",
    "The World is Mine",
    "Thousand Year Solo (DIVA edit)",
    "Time Limit",
    "Time Machine",
    "To Beyond a Duodecillion",
    "Tokyo Teddy Bear",
    "Transparent Watercolors",
    "Tricolore Airline",
    "Two Breaths Walking",
    "Two-Sided Lovers",
    "Ura-Omote Lovers",
    "Unhappy Refrain",
    "Unfragment",
    "Velvet Arabesque",
    "Vilk",
    "VOiCE -DIVA MIX-",
    "Weekender Girl",
    "What Do You Mean!?",
    "White Dove",
    "White Flame",
    "Wintry Winds",
    "World is Mine",
    "World's End Dancehall",
    "World's End Dancehall -Live Dance Edition-",
    "World's End Umbrella",
    "Yellow",
    "Yubikiri",
    "Yume Yume",
    "Your Diva",
    "ZIGG-ZAGG",
)

_DIFFICULTY_PATTERNS = (
    (re.compile(r"\bex[\s\-]*ex[t7]r[e3]m[e3]\b", re.I), "ExExtreme"),
    (re.compile(r"\bex[\s\-]*ext", re.I), "ExExtreme"),
    (re.compile(r"\b[e3]x[t7]r[e3]m[e3]\b", re.I), "Extreme"),
    (re.compile(r"\bh[a4]rd\b", re.I), "Hard"),
    (re.compile(r"\bn[o0]rm[a4][li1]\b", re.I), "Normal"),
    (re.compile(r"\b[e3][a4][s5]y\b", re.I), "Easy"),
)

_CLEAR_RANK_PATTERNS = (
    (re.compile(r"\bp[e3]rf[e3]c[t7]\b", re.I), "PERFECT"),
    (re.compile(r"\b[e3]xc[e3][li1]{2}[e3]n[t7]\b", re.I), "EXCELLENT"),
    (re.compile(r"\bgr[e3][a4][t7]\b", re.I), "GREAT"),
    (re.compile(r"\b[s5][t7][a4]nd[a4]rd\b", re.I), "STANDARD"),
    (re.compile(r"\bch[e3][a4]p\b", re.I), "CHEAP"),
    (re.compile(r"\bmi[s5]{2}\s*x\s*[t7][a4]k[e3]\b", re.I), "MISS x TAKE"),
    (re.compile(r"\bn[o0][t7]\s*c[li1][e3][a4]r\b", re.I), "NOT CLEAR"),
)

_MENU_NOISE_WORDS = {
    "rhythm game",
    "customization",
    "customize",
    "gallery",
    "options",
    "pv photo",
    "playlists",
    "song select",
    "future sound",
    "colorful tone",
    "extra",
    "mega mix",
    "mega mix+",
    "project diva",
    "hatsune miku",
    "hatsune miku: project diva mega mix+",
    "press any button",
    "now loading",
    "loading",
    "pause",
    "resume",
    "restart",
    "give up",
    "clear",
    "result",
    "results",
    "achievement",
    "score",
    "cool",
    "fine",
    "safe",
    "sad",
    "worst",
    "combo",
    "max combo",
    "life",
    "hold",
    "slide",
    "chance time",
    "challenge time",
    "practice",
    "no fail",
    "arcade",
    "mix mode",
}


def _norm_song_key(text: str) -> str:
    s = str(text or "").lower()
    s = s.replace("0", "o").replace("1", "l").replace("5", "s").replace("•", " ").replace("·", " ")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


_KNOWN_SONG_INDEX = [(title, _norm_song_key(title)) for title in KNOWN_DIVA_SONGS]

_LUT_BRIGHT_R = [255 if i >= 185 else 0 for i in range(256)]
_LUT_BRIGHT_G = [255 if i >= 170 else 0 for i in range(256)]

_MENU_STATE_PATTERNS = (
    (
        re.compile(
            r"\b(?:song\s*select|select\s*song|future\s*sound|colorful\s*tone|all\s*songs|"
            r"no\s*fail\s*mode|clear\s*status|hi[\-\s]?score|arcade\s*mode|mix\s*mode|"
            r"practice\s*mode|favorites|recommended)\b",
            re.I,
        ),
        "Selecting a Song",
    ),
    (
        re.compile(
            r"\b(?:customization|customize|hairstyle|accessories|edit\s*t[\-\s]?shirt|t[\-\s]?shirt|module)\b",
            re.I,
        ),
        "Customizing",
    ),
    (
        re.compile(r"\b(?:gallery|pv\s*photo|sound\s*test|art\s*gallery|music\s*video)\b", re.I),
        "In Gallery",
    ),
    (
        re.compile(r"\b(?:playlists?)\b", re.I),
        "In Playlists",
    ),
    (
        re.compile(r"\b(?:game\s*config|sound\s*config|key\s*config|display\s*settings|options)\b", re.I),
        "In Options",
    ),
    (
        re.compile(r"\b(?:rhythm\s*game|press\s*any\s*button|main\s*menu)\b", re.I),
        "In Main Menu",
    ),
)

_COMBO_EXPLICIT_BEFORE = re.compile(r"(\d{1,4})\s*c[o0]mb[o0]\b", re.I)
_COMBO_EXPLICIT_AFTER = re.compile(r"\bc[o0]mb[o0][\s:x\-+!.]{0,4}(\d{1,4})\b", re.I)
_COMBO_JUDGMENT_AFTER = re.compile(
    r"\b(?:[cg]?[o0q]{2}[li1]|c[o0]{2}|f?[i1l]n[e3f]|f[i1l]n|g[o0]{2}d)[\s:x\-+!.,★☆*]{0,4}(\d{1,4})\b",
    re.I,
)
_COMBO_JUDGMENT_BEFORE = re.compile(
    r"\b(\d{1,4})[\s:x\-+!.,]{0,3}(?:c[o0q]{2}[li1]|f[i1l]n[e3]|g[o0]{2}d)\b",
    re.I,
)
_COMBO_BREAK_RE = re.compile(r"\b(?:[S5]AFE|SAD|W[O0]RST)\b")


class ProjectDivaDetector:
    HUD_INTERVAL = 0.85
    COMBO_INTERVAL = 0.18
    RPC_COMBO_INTERVAL = 0.85
    SUMMARY_HOLD_SECONDS = 25.0

    def __init__(self, state, on_ui, on_push):
        self.state = state
        self.on_ui = on_ui
        self.on_push = on_push
        self.lock = threading.RLock()
        self._stopping = False
        self._worker_thread = None
        self._active = False
        self._active_pid = 0
        self._fg_pid_cache = (0, False)
        self._last_hud_ts = 0.0
        self._last_combo_ts = 0.0
        self._last_combo_hit_ts = 0.0
        self._last_rpc_push_ts = 0.0
        self._pending_rpc_push = False
        self._in_song = False
        self._is_paused = False
        self._no_hud_streak = 0
        self._menu_state = ""
        self._song_title = ""
        self._song_is_known = False
        self._pending_song_title = ""
        self._pending_song_hits = 0
        self._pending_combo_spike = 0
        self._pending_lower_combo = 0
        self._pending_lower_ts = 0.0
        self._difficulty = ""
        self._combo = 0
        self._max_combo = 0
        self._summary_text = ""
        self._summary_until = 0.0
        self._in_results = False

    def stop(self):
        self._stopping = True
        self._active = False
        self._active_pid = 0
        SHARED_OCR.stop()

    def notify_settings_changed(self):
        if getattr(self.state, "diva_enabled", True) and getattr(self.state, "diva_hud_ocr_enabled", False):
            if self._active or self.state.diva_running:
                self._ensure_live_worker()

    def _reset_session(self):
        with self.lock:
            self._in_song = False
            self._is_paused = False
            self._no_hud_streak = 0
            self._menu_state = ""
            self._song_title = ""
            self._song_is_known = False
            self._pending_song_title = ""
            self._pending_song_hits = 0
            self._pending_combo_spike = 0
            self._pending_lower_combo = 0
            self._pending_lower_ts = 0.0
            self._difficulty = ""
            self._combo = 0
            self._max_combo = 0
            self._summary_text = ""
            self._summary_until = 0.0
            self._in_results = False
            self._pending_rpc_push = False

    def _clear_song_locked(self, menu_label: str = ""):
        changed = bool(
            self._in_song
            or self._song_title
            or self._difficulty
            or self._combo
            or self._max_combo
            or self._menu_state != menu_label
        )
        self._in_song = False
        self._is_paused = False
        self._song_title = ""
        self._song_is_known = False
        self._pending_song_title = ""
        self._pending_song_hits = 0
        self._pending_combo_spike = 0
        self._pending_lower_combo = 0
        self._pending_lower_ts = 0.0
        self._difficulty = ""
        self._combo = 0
        self._max_combo = 0
        self._menu_state = menu_label
        return changed

    @staticmethod
    def _upscale_crop(img_pil, scale=2):
        if img_pil is None:
            return None
        try:
            rgb = img_pil.convert("RGB")
            if scale > 1:
                return rgb.resize((rgb.width * scale, rgb.height * scale), Image.BICUBIC)
            return rgb
        except Exception:
            return img_pil

    @staticmethod
    def _downscale_playfield(img_pil, max_w=960):
        if img_pil is None:
            return None
        try:
            rgb = img_pil.convert("RGB")
            if rgb.width > max_w:
                new_h = max(120, int(round(rgb.height * (max_w / float(rgb.width)))))
                return rgb.resize((max_w, new_h), Image.BILINEAR)
            return rgb
        except Exception:
            return img_pil

    @staticmethod
    def _isolate_bright_popup(img_pil):
        if img_pil is None:
            return None
        try:
            rgb = img_pil.convert("RGB")
            r, g, _ = rgb.split()
            bright = ImageChops.darker(r.point(_LUT_BRIGHT_R), g.point(_LUT_BRIGHT_G))
            return ImageOps.invert(bright).convert("RGB")
        except Exception:
            return None

    @staticmethod
    def _has_life_bar(hud_img) -> bool:
        if hud_img is None:
            return False
        try:
            hw, hh = hud_img.size
            if hw < 120 or hh < 24:
                return False
            lbl = hud_img.crop((int(hw * 0.021), int(hh * 0.63), int(hw * 0.118), hh)).convert("RGB")
            bar = hud_img.crop((int(hw * 0.118), int(hh * 0.65), int(hw * 0.945), int(hh * 0.94))).convert("RGB")

            def _green_ratio(im) -> float:
                raw = im.tobytes()
                total = len(raw) // 3
                if total <= 0:
                    return 0.0
                step = 6 if total > 2000 else 3
                hits = 0
                sampled = 0
                for idx in range(0, len(raw) - 2, step):
                    r_v, g_v, b_v = raw[idx], raw[idx + 1], raw[idx + 2]
                    sampled += 1
                    if g_v >= 95 and g_v > r_v + 22 and g_v > b_v + 22:
                        hits += 1
                return (hits / sampled) if sampled else 0.0

            return _green_ratio(lbl) >= 0.06 or _green_ratio(bar) >= 0.10
        except Exception:
            return False

    @staticmethod
    def _detect_menu_state(raw_text: str) -> str:
        if not raw_text:
            return ""
        for rx, label in _MENU_STATE_PATTERNS:
            if rx.search(raw_text):
                return label
        return ""

    @staticmethod
    def _match_known_song(candidate: str) -> str:
        raw = str(candidate or "").strip()
        if not raw:
            return ""
        variants = [raw]
        stripped_lead = re.sub(r"^[O0oQ@•·*♪♫\[\(\)\d]+\s*(?=[A-Z0-9])", "", raw).strip()
        if stripped_lead and stripped_lead != raw:
            variants.append(stripped_lead)
        for v in list(variants):
            if "Q" in v:
                variants.append(v.replace("Q", "Lo"))
                variants.append(v.replace("Q", "O"))
            spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", v)
            if spaced != v:
                variants.append(spaced)

        best_title = ""
        best_score = 0.0
        sub_matches = []
        for v in variants:
            nv = _norm_song_key(v)
            if len(nv) < 3:
                continue
            nv_compact = nv.replace(" ", "")
            for title, nt in _KNOWN_SONG_INDEX:
                if nv == nt:
                    return title
                nt_compact = nt.replace(" ", "")
                if nv_compact == nt_compact:
                    return title
                if len(nv_compact) >= 10 and nv_compact in nt_compact:
                    cov = len(nv_compact) / float(len(nt_compact))
                    if cov >= 0.55:
                        sub_matches.append((cov, title))
                min_len = min(len(nv_compact), len(nt_compact))
                max_len = max(len(nv_compact), len(nt_compact))
                if max_len > 0 and (min_len / max_len) < 0.65:
                    continue
                r1 = difflib.SequenceMatcher(None, nv, nt).ratio()
                r2 = difflib.SequenceMatcher(None, nv_compact, nt_compact).ratio()
                score = max(r1, r2)
                if score > best_score:
                    best_score = score
                    best_title = title

        if best_score >= 0.74:
            return best_title
        if sub_matches:
            sub_matches.sort(key=lambda item: item[0], reverse=True)
            return sub_matches[0][1]
        return ""

    @staticmethod
    def _binarize_hud_text(img_pil):
        if img_pil is None:
            return None
        try:
            gray = img_pil.convert("L")
            hist = gray.histogram()
            total = sum(hist)
            if total <= 0:
                return None
            target = int(total * 0.30)
            acc = 0
            bg = 40
            for val, cnt in enumerate(hist):
                acc += cnt
                if acc >= target:
                    bg = val
                    break
            thresh = min(215, max(38, bg + 24))
            lut = [0 if i >= thresh else 255 for i in range(256)]
            return gray.point(lut).convert("RGB")
        except Exception:
            return None

    @staticmethod
    def _is_plausible_raw_title(line: str) -> bool:
        words = re.findall(r"[A-Za-z0-9]+", line)
        if not words:
            return False
        max_len = max(len(w) for w in words)
        if max_len < 3:
            return False
        if len(words) >= 3:
            short_cnt = sum(1 for w in words if len(w) <= 2)
            avg_len = sum(len(w) for w in words) / float(len(words))
            if short_cnt >= (len(words) + 1) // 2 and max_len <= 3:
                return False
            if all(w.islower() for w in words) and avg_len < 3.1 and max_len <= 4:
                return False
        if len(words) >= 2 and all(w.islower() and len(w) <= 2 for w in words):
            return False
        return True

    @classmethod
    def _parse_song_title(cls, raw_text: str):
        if not raw_text:
            return "", False

        def _sanitize_line(txt: str) -> str:
            line = re.sub(r"[\x00-\x1f]", " ", txt)
            for rx, _ in _DIFFICULTY_PATTERNS:
                line = rx.sub(" ", line)
            line = re.sub(r"\b\d+(?:\.\d+)?\s*(?:%|pts?|bpm)\b", " ", line, flags=re.I)
            line = re.sub(r"\b(?:score|life|clear|hold|combo|cool|fine|safe|sad|worst|resume\s*game|retry)\b", " ", line, flags=re.I)
            line = re.sub(r"[★☆♪♫■□◆◇▶▷◀◁|_=]+", " ", line)
            line = re.sub(r"\s+", " ", line).strip(" -:|/•.,()")
            return line

        joined = _sanitize_line(" ".join(raw_text.splitlines()))
        if len(joined) >= 2 and joined.lower() not in _MENU_NOISE_WORDS:
            matched_joined = cls._match_known_song(joined)
            if matched_joined:
                return matched_joined, True

        best_clean = ""
        for raw_line in raw_text.splitlines():
            line = _sanitize_line(raw_line)
            if len(line) < 2 or len(line) > 54:
                continue
            low = line.lower()
            if low in _MENU_NOISE_WORDS:
                continue
            if re.fullmatch(r"[\d\s.,:%/+\-]+", line):
                continue
            letter_cnt = sum(1 for c in line if c.isalpha())
            if letter_cnt < 2:
                continue

            matched = cls._match_known_song(line)
            if matched:
                return matched, True

            line = re.sub(r"^[O0Q@•·\)\(]\s*(?=[A-Z]{2}|[A-Z][a-z])", "", line).strip()
            if cls._is_plausible_raw_title(line) and len(line) > len(best_clean):
                best_clean = line
        return best_clean, False

    @classmethod
    def _clean_song_title(cls, raw_text: str) -> str:
        title, _ = cls._parse_song_title(raw_text)
        return title

    @staticmethod
    def _parse_difficulty(raw_text: str) -> str:
        if not raw_text:
            return ""
        for rx, label in _DIFFICULTY_PATTERNS:
            if rx.search(raw_text):
                return label
        return ""

    @staticmethod
    def _parse_combo_and_break(raw_text: str):
        if not raw_text:
            return 0, False
        low = raw_text.lower()
        if "safe" in low and "sad" in low and "worst" in low:
            return 0, False

        m = _COMBO_EXPLICIT_BEFORE.search(raw_text) or _COMBO_EXPLICIT_AFTER.search(raw_text)
        if m:
            val = int(m.group(1))
            if 1 <= val <= 3000:
                return val, False

        hits = []
        for rx in (_COMBO_JUDGMENT_AFTER, _COMBO_JUDGMENT_BEFORE):
            for jm in rx.finditer(raw_text):
                val = int(jm.group(1))
                if 1 <= val <= 3000:
                    hits.append(val)
        if hits:
            return max(hits), False

        if _COMBO_BREAK_RE.search(raw_text):
            return 0, True

        return 0, False

    @classmethod
    def _parse_combo(cls, raw_text: str) -> int:
        val, _ = cls._parse_combo_and_break(raw_text)
        return val

    @staticmethod
    def _parse_results(raw_text: str, tracked_max_combo: int) -> str:
        if not raw_text:
            return ""
        low = raw_text.lower()
        rank = ""
        for rx, label in _CLEAR_RANK_PATTERNS:
            if rx.search(raw_text):
                rank = label
                break

        acc_match = re.search(r"\b(100(?:\.0{1,2})?|\d{1,2}\.\d{1,2})\s*%", raw_text)
        acc_str = f"{acc_match.group(1)}%" if acc_match else ""

        mc_match = re.search(r"max\s*c[o0]mb[o0]\D{0,12}(\d{1,4})", low)
        max_combo = int(mc_match.group(1)) if mc_match else tracked_max_combo
        if max_combo > 5000:
            max_combo = tracked_max_combo

        has_results_cue = bool(
            rank
            or ("achievement" in low and acc_str)
            or ("max combo" in low and (acc_str or max_combo > 0))
            or ("result" in low and (acc_str or rank))
        )
        if not has_results_cue:
            return ""

        parts = []
        if rank:
            parts.append(f"Rank: {rank}")
        if acc_str:
            parts.append(acc_str)
        if max_combo > 0:
            parts.append(f"Max Combo: {max_combo}")
        return " | ".join(parts)

    def _find_diva_hwnd(self, diva_pid: int, windows=None):
        try:
            user32 = ctypes.windll.user32
            fg = user32.GetForegroundWindow()
            if fg and user32.IsWindowVisible(fg) and not user32.IsIconic(fg):
                fg_pid_c = ctypes.c_ulong()
                user32.GetWindowThreadProcessId(fg, ctypes.byref(fg_pid_c))
                fg_pid = int(fg_pid_c.value)
                if diva_pid and fg_pid == int(diva_pid):
                    return fg

                tlen = user32.GetWindowTextLengthW(fg)
                if tlen > 0:
                    buf = ctypes.create_unicode_buffer(tlen + 1)
                    user32.GetWindowTextW(fg, buf, tlen + 1)
                    t_low = (buf.value or "").lower()
                    if "project diva" in t_low or ("hatsune miku" in t_low and "mega mix" in t_low):
                        if fg_pid and not self._active_pid:
                            self._active_pid = fg_pid
                        return fg

                if fg_pid:
                    cached_pid, cached_ok = self._fg_pid_cache
                    if fg_pid != cached_pid:
                        is_diva = False
                        try:
                            pname = (psutil.Process(fg_pid).name() or "").lower()
                            is_diva = pname in DIVA_EXE_NAMES or "divamegamix" in pname
                        except Exception:
                            is_diva = False
                        self._fg_pid_cache = (fg_pid, is_diva)
                        cached_ok = is_diva
                    if cached_ok:
                        self._active_pid = fg_pid
                        return fg

                for w in (windows or []):
                    if w.get("hwnd") == fg and (
                        (w.get("pname") or "") in DIVA_EXE_NAMES
                        or "project diva" in (w.get("title_lower") or "")
                        or "hatsune miku" in (w.get("title_lower") or "")
                    ):
                        return fg
        except Exception:
            pass
        return 0

    def _ensure_live_worker(self):
        if self._stopping:
            return
        t = self._worker_thread
        if t is not None and t.is_alive():
            return
        self._worker_thread = threading.Thread(target=self._live_loop, daemon=True)
        self._worker_thread.start()

    def _apply_combo_locked(self, combo: int, broke: bool, now: float):
        if combo > 0:
            recent = (now - self._last_combo_hit_ts) <= 5.0

            if self._combo > 0 and combo < self._combo:
                if combo >= (self._combo - 12):
                    return False, False
                low_cap = max(35, self._combo // 2)
                if (
                    self._pending_lower_combo > 0
                    and (now - self._pending_lower_ts) <= 3.0
                    and self._pending_lower_combo < combo <= (self._pending_lower_combo + 30)
                    and self._pending_lower_combo <= low_cap
                ):
                    self._pending_lower_combo = 0
                    self._pending_lower_ts = 0.0
                    self._pending_combo_spike = 0
                    self._last_combo_hit_ts = now
                    self._in_results = False
                    self._summary_text = ""
                    self._combo = combo
                    return True, True
                if combo <= low_cap:
                    self._pending_lower_combo = combo
                    self._pending_lower_ts = now
                return False, False

            if self._combo > 0 and recent and combo > (self._combo + 90):
                if combo == self._pending_combo_spike:
                    self._pending_combo_spike = 0
                else:
                    self._pending_combo_spike = combo
                    return False, False
            else:
                self._pending_combo_spike = 0

            self._pending_lower_combo = 0
            self._pending_lower_ts = 0.0
            self._last_combo_hit_ts = now
            self._in_results = False
            self._summary_text = ""
            was_zero = self._combo == 0
            changed = combo != self._combo
            if changed:
                self._combo = combo
            if combo > self._max_combo:
                self._max_combo = combo
            return changed, (changed and was_zero)

        if broke and self._combo != 0:
            self._combo = 0
            self._pending_combo_spike = 0
            self._pending_lower_combo = 0
            self._pending_lower_ts = 0.0
            self._last_combo_hit_ts = now
            return True, True
        return False, False

    def _sync_state_locked(self, now: float) -> bool:
        if self._in_results and now >= self._summary_until:
            self._in_results = False
            self._summary_text = ""
            self._max_combo = 0
        song = self._song_title
        diff = self._difficulty
        combo = self._combo
        max_combo = self._max_combo
        summary = self._summary_text if (self._in_results and now < self._summary_until) else ""
        menu_state = self._menu_state if (not summary and not song and not diff) else ""

        if summary:
            parts = [p for p in (song, diff, summary) if p]
            state_txt = " | ".join(parts)
        elif song:
            parts = [song]
            if diff:
                parts.append(diff)
            parts.append(f"Combo: {combo}")
            state_txt = " | ".join(parts)
        elif diff:
            state_txt = f"{diff} | Combo: {combo}"
        elif combo > 0:
            state_txt = f"Combo: {combo}"
        elif menu_state:
            state_txt = menu_state
        else:
            state_txt = ""

        icon = lookup_known_game_icon(DIVA_GAME_TITLE, fallback=DIVA_DEFAULT_ICON) or CUSTOM_FALLBACK_LOGO
        is_new = not self.state.diva_running
        changed = (
            is_new
            or self.state.diva_song_title != song
            or self.state.diva_difficulty != diff
            or self.state.diva_combo != combo
            or self.state.diva_summary_text != summary
            or self.state.diva_menu_state != menu_state
            or self.state.diva_state_text != state_txt
        )
        if is_new:
            self.state.diva_start_ts = int(now)
        self.state.diva_running = True
        self.state.diva_song_title = song
        self.state.diva_difficulty = diff
        self.state.diva_combo = combo
        self.state.diva_max_combo = max_combo
        self.state.diva_summary_text = summary
        self.state.diva_menu_state = menu_state
        self.state.diva_state_text = state_txt
        self.state.diva_icon = icon
        return changed

    def _notify_after_scan(self, changed: bool, important: bool, now: float):
        if changed:
            self.on_ui()
            if important or (now - self._last_rpc_push_ts) >= self.RPC_COMBO_INTERVAL:
                self._last_rpc_push_ts = now
                self._pending_rpc_push = False
                self.on_push()
            else:
                self._pending_rpc_push = True
        elif self._pending_rpc_push and (now - self._last_rpc_push_ts) >= self.RPC_COMBO_INTERVAL:
            self._last_rpc_push_ts = now
            self._pending_rpc_push = False
            self.on_push()

    def _scan_hud_and_screen(self, rect, hwnd: int = 0):
        bx, by, w, h = rect
        if w < 640 or h < 360:
            return

        hud_w = int(w * 0.720)
        hud_h = int(h * 0.086)
        hud_img = grab_region_pil(bx, by, hud_w, hud_h, hwnd=hwnd, rel_x=0, rel_y=0)
        diff_text = ""
        title_text = ""
        song_top = ""
        song_is_known = False
        has_life_bar = False
        if hud_img is not None:
            hw, hh = hud_img.size
            has_life_bar = self._has_life_bar(hud_img)
            diff_crop = hud_img.crop((0, 0, int(hw * (0.110 / 0.720)), int(hh * (0.056 / 0.086))))
            title_crop = hud_img.crop((int(hw * (0.132 / 0.720)), 0, int(hw * (0.715 / 0.720)), int(hh * (0.056 / 0.086))))
            diff_text = SHARED_OCR.recognize(self._upscale_crop(diff_crop, scale=2), psm=6)
            title_up = self._upscale_crop(title_crop, scale=2)
            title_text = SHARED_OCR.recognize(title_up, psm=6)
            song_top, song_is_known = self._parse_song_title(title_text)
            if not song_is_known and (has_life_bar or diff_text):
                bin_img = self._binarize_hud_text(title_up)
                bin_text = SHARED_OCR.recognize(bin_img, psm=6) if bin_img is not None else ""
                if bin_text:
                    b_song, b_known = self._parse_song_title(bin_text)
                    if b_known or (b_song and not song_top):
                        song_top, song_is_known = b_song, b_known
                        title_text = bin_text

        mid_rx, mid_ry = int(w * 0.06), int(h * 0.10)
        mid_img = grab_region_pil(bx + mid_rx, by + mid_ry, int(w * 0.88), int(h * 0.78), hwnd=hwnd, rel_x=mid_rx, rel_y=mid_ry)
        mid_s = self._downscale_playfield(mid_img, max_w=960)
        raw_mid = SHARED_OCR.recognize(mid_s, psm=6) if mid_s is not None else ""
        mid_low = raw_mid.lower()

        is_paused = bool(
            "resume game" in mid_low
            or ("retry" in mid_low and ("give up" in mid_low or "return to" in mid_low))
        )
        summary = "" if (is_paused or has_life_bar) else self._parse_results(raw_mid, self._max_combo)

        diff_top = self._parse_difficulty(diff_text) or self._parse_difficulty(title_text)
        in_song_hud = bool(has_life_bar or is_paused or (diff_top and song_top))
        menu_label = (
            ""
            if (in_song_hud or summary)
            else self._detect_menu_state(f"{diff_text}\n{title_text}\n{raw_mid}")
        )

        combo = 0
        broke = False
        if in_song_hud and not is_paused and not summary:
            combo, broke = self._parse_combo_and_break(raw_mid)
            if combo == 0 and not broke and mid_s is not None:
                bright_img = self._isolate_bright_popup(mid_s)
                bright_txt = SHARED_OCR.recognize(bright_img, psm=6)
                if bright_txt:
                    combo, broke = self._parse_combo_and_break(bright_txt)

        now = time.time()
        changed = False
        important = False
        with self.lock:
            if summary:
                self._no_hud_streak = 0
                self._in_song = False
                self._is_paused = False
                self._menu_state = ""
                if not self._in_results or summary != self._summary_text:
                    self._summary_text = summary
                    self._summary_until = now + self.SUMMARY_HOLD_SECONDS
                    self._in_results = True
                    self._combo = 0
                    changed = True
                    important = True
            elif menu_label and not in_song_hud:
                self._no_hud_streak = 2
                if self._in_results:
                    self._in_results = False
                    self._summary_text = ""
                    changed = True
                    important = True
                if self._clear_song_locked(menu_label):
                    changed = True
                    important = True
            elif in_song_hud:
                self._no_hud_streak = 0
                self._in_song = True
                self._is_paused = is_paused
                if self._menu_state:
                    self._menu_state = ""
                    changed = True
                    important = True
                if self._in_results:
                    self._in_results = False
                    self._summary_text = ""
                    self._combo = 0
                    self._max_combo = 0
                    changed = True
                    important = True

                if song_top:
                    if song_top == self._song_title:
                        if song_is_known:
                            self._song_is_known = True
                        self._pending_song_title = ""
                        self._pending_song_hits = 0
                    elif song_is_known and (not self._song_title or not self._song_is_known):
                        self._song_title = song_top
                        self._song_is_known = True
                        self._pending_song_title = ""
                        self._pending_song_hits = 0
                        changed = True
                        important = True
                    else:
                        needed = 3 if (self._song_is_known and not song_is_known) else 2
                        if song_top == self._pending_song_title:
                            self._pending_song_hits += 1
                        else:
                            self._pending_song_title = song_top
                            self._pending_song_hits = 1
                        if self._pending_song_hits >= needed:
                            switching = bool(self._song_title)
                            self._song_title = song_top
                            self._song_is_known = song_is_known
                            self._pending_song_title = ""
                            self._pending_song_hits = 0
                            if switching:
                                self._combo = 0
                                self._max_combo = 0
                            changed = True
                            important = True

                if diff_top and diff_top != self._difficulty:
                    self._difficulty = diff_top
                    changed = True
                    important = True

                if not is_paused:
                    c_chg, c_imp = self._apply_combo_locked(combo, broke, now)
                    if c_chg:
                        changed = True
                    if c_imp:
                        important = True
            else:
                self._is_paused = False
                if self._in_results and now < self._summary_until:
                    pass
                else:
                    if self._in_results:
                        self._in_results = False
                        self._summary_text = ""
                        self._max_combo = 0
                        changed = True
                        important = True
                    self._no_hud_streak += 1
                    if self._no_hud_streak >= 2:
                        if self._clear_song_locked(self._menu_state or "In Menu"):
                            changed = True
                            important = True

            if self._sync_state_locked(now):
                changed = True

        self._notify_after_scan(changed, important, now)

    def _scan_combo_fast(self, rect, hwnd: int = 0):
        bx, by, w, h = rect
        if w < 640 or h < 360:
            return
        mid_rx, mid_ry = int(w * 0.06), int(h * 0.10)
        mid_img = grab_region_pil(bx + mid_rx, by + mid_ry, int(w * 0.88), int(h * 0.78), hwnd=hwnd, rel_x=mid_rx, rel_y=mid_ry)
        if mid_img is None:
            return
        mid_s = self._downscale_playfield(mid_img, max_w=960)

        bright_img = self._isolate_bright_popup(mid_s)
        bright_txt = SHARED_OCR.recognize(bright_img, psm=6) if bright_img is not None else ""
        combo, broke = self._parse_combo_and_break(bright_txt)

        if combo == 0 and not broke:
            raw_txt = SHARED_OCR.recognize(mid_s, psm=6)
            if raw_txt:
                low = raw_txt.lower()
                if "resume game" in low:
                    with self.lock:
                        self._is_paused = True
                    return
                combo, broke = self._parse_combo_and_break(raw_txt)

        now = time.time()
        changed = False
        important = False
        with self.lock:
            if not self._in_song or self._is_paused or self._in_results:
                return
            c_chg, c_imp = self._apply_combo_locked(combo, broke, now)
            if c_chg:
                changed = True
            if c_imp:
                important = True
            if changed and self._sync_state_locked(now):
                changed = True
        self._notify_after_scan(changed, important, now)

    def _live_loop(self):
        while not self._stopping:
            if not self._active or not getattr(self.state, "diva_enabled", True) or not getattr(self.state, "diva_hud_ocr_enabled", False):
                time.sleep(0.5)
                continue
            if not SHARED_OCR.is_available():
                time.sleep(1.5)
                continue

            hwnd = self._find_diva_hwnd(self._active_pid)
            if not hwnd:
                time.sleep(0.4)
                continue

            rect = get_window_physical_rect(hwnd)
            if not rect:
                time.sleep(0.4)
                continue

            now = time.monotonic()
            hud_interval = 0.35 if (self._in_song and not self._song_is_known) else self.HUD_INTERVAL
            try:
                if (now - self._last_hud_ts) >= hud_interval:
                    self._last_hud_ts = now
                    self._scan_hud_and_screen(rect, hwnd=hwnd)
                    self._last_combo_ts = time.monotonic()
                elif self._in_song and not self._is_paused and not self._in_results and (now - self._last_combo_ts) >= self.COMBO_INTERVAL:
                    self._last_combo_ts = now
                    self._scan_combo_fast(rect, hwnd=hwnd)
                elif self._pending_rpc_push:
                    self._notify_after_scan(False, False, time.time())
            except Exception:
                pass

            time.sleep(0.06 if (self._in_song and not self._is_paused and not self._in_results) else 0.18)

    def poll(self, snapshot=None) -> bool:
        if not getattr(self.state, "diva_enabled", True):
            self._active = False
            self._active_pid = 0
            if self.state.diva_running:
                self._reset_session()
                self.state.diva_running = False
                self.state.diva_song_title = ""
                self.state.diva_difficulty = ""
                self.state.diva_combo = 0
                self.state.diva_max_combo = 0
                self.state.diva_summary_text = ""
                self.state.diva_menu_state = ""
                self.state.diva_state_text = ""
                return True
            return False

        procs = snapshot[0] if snapshot is not None else []
        windows = snapshot[2] if snapshot is not None else []

        diva_pid = 0
        for p in procs:
            pname = (p.get("name") or "").lower()
            if pname in DIVA_EXE_NAMES or "divamegamix" in pname:
                diva_pid = int(p.get("pid") or 0)
                break

        if not diva_pid:
            for w in windows:
                t_low = w.get("title_lower") or ""
                if "project diva" in t_low or ("hatsune miku" in t_low and "mega mix" in t_low):
                    diva_pid = int(w.get("pid") or 0)
                    break

        if not diva_pid:
            for p in procs:
                exe_low = (p.get("exe_lower") or "")
                if "project diva mega mix" in exe_low and (p.get("name") or "").lower().endswith(".exe"):
                    diva_pid = int(p.get("pid") or 0)
                    break

        is_steam_diva = bool(
            self.state.steam_running
            and (
                int(self.state.steam_appid or 0) == DIVA_STEAM_APPID
                or "project diva" in (self.state.steam_game_name or "").lower()
            )
        )

        if not diva_pid and not is_steam_diva:
            self._active = False
            self._active_pid = 0
            if self.state.diva_running:
                self._reset_session()
                self.state.diva_running = False
                self.state.diva_song_title = ""
                self.state.diva_difficulty = ""
                self.state.diva_combo = 0
                self.state.diva_max_combo = 0
                self.state.diva_summary_text = ""
                self.state.diva_menu_state = ""
                self.state.diva_state_text = ""
                return True
            return False

        self._active = True
        if diva_pid:
            self._active_pid = diva_pid
            self.state.active_game_pid = diva_pid
        if getattr(self.state, "diva_hud_ocr_enabled", False):
            self._ensure_live_worker()

        now = time.time()
        with self.lock:
            return self._sync_state_locked(now)

