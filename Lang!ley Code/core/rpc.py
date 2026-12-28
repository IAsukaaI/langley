import os
import json
import time
import struct
import ctypes
import msvcrt
import threading
from ctypes import wintypes
from core.config_manager import Reg, MEDAL_PROCS

_k32 = ctypes.windll.kernel32


class _RPCCommandError(Exception):
    pass

COMPETING_OVERLAY_PROCS = MEDAL_PROCS | {
    "overwolf.exe",
    "overwolfbrowser.exe",
    "nvidia overlay.exe",
    "nvidia share.exe",
    "steelseriesgg.exe",
    "steelseriesengine.exe",
    "razercortex.exe",
    "gamebar.exe",
    "xboxgamebar.exe",
    "premid.exe",
    "rpc-bridge.exe",
}


def _parse_str_list(raw):
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x).strip()]
    if isinstance(raw, str) and raw.strip():
        try:
            data = json.loads(raw)
            if isinstance(data, list):
                return [str(x).strip() for x in data if str(x).strip()]
        except Exception:
            pass
    return []


class DiscordRPC:
    BACKOFF_STEPS = (2.0, 5.0, 15.0, 30.0)

    def __init__(self, cid, state=None):
        self.cid = str(cid)
        self.state = state
        self.pipe = None
        self.pipe_index = -1
        self.lock = threading.Lock()
        self.connected = False
        self.last_activity = None
        self.nonce_seq = 0
        self.last_pulse_ts = 0.0
        self._closing = False
        self._last_connect_fail_ts = 0.0
        self._connect_backoff = 0.0
        self._backoff_step = 0
        self._last_disconnect_ts = 0.0

    def request_abort(self):
        self._closing = True

    def _interruptible_sleep(self, duration):
        deadline = time.time() + max(0.0, duration)
        while time.time() < deadline and not self._closing:
            time.sleep(min(0.04, max(0.0, deadline - time.time())))

    def reset_backoff(self):
        self._last_connect_fail_ts = 0.0
        self._connect_backoff = 0.0
        self._backoff_step = 0

    def next_retry_in(self):
        if not self._last_connect_fail_ts or not self._connect_backoff:
            return 0.0
        return max(0.0, self._connect_backoff - (time.time() - self._last_connect_fail_ts))

    def connect(self):
        if self._closing:
            return False
        now = time.time()
        if self._last_connect_fail_ts and (now - self._last_connect_fail_ts) < self._connect_backoff:
            return False
        if self._last_disconnect_ts and (now - self._last_disconnect_ts) < 0.85:
            return False
        with self.lock:
            if self._closing:
                return False
            self._close(record_disconnect=False)
            for i in range(10):
                if self._closing:
                    return False
                p = rf"\\.\pipe\discord-ipc-{i}"
                try:
                    if not _k32.WaitNamedPipeW(p, 100) and _k32.GetLastError() == 2:
                        continue
                except Exception:
                    if not os.path.exists(p):
                        continue
                try:
                    self.pipe = open(p, "r+b", buffering=0)
                    self._send(0, {"v": 1, "client_id": self.cid}, timeout=4.0)
                    self.pipe_index = i
                    self.connected = True
                    self.reset_backoff()
                    self.sync_social(self.state)
                    return True
                except Exception:
                    self._close(record_disconnect=False)
            self._last_connect_fail_ts = time.time()
            idx = min(self._backoff_step, len(self.BACKOFF_STEPS) - 1)
            self._connect_backoff = self.BACKOFF_STEPS[idx]
            self._backoff_step = min(self._backoff_step + 1, len(self.BACKOFF_STEPS) - 1)
            return False

    def _capture_ipc_user(self, user_obj):
        if not isinstance(user_obj, dict):
            return
        uid = str(user_obj.get("id") or "").strip()
        uname = str(user_obj.get("username") or "").strip()
        gname = str(user_obj.get("global_name") or uname).strip()
        if self.state is not None:
            if uid:
                self.state.discord_user_id = uid
                Reg.set("DiscordUserId", uid)
            if uname:
                self.state.discord_username = uname
                Reg.set("DiscordUsername", uname)
            if gname:
                self.state.discord_display_name = gname
                Reg.set("DiscordDisplayName", gname)

    def _wait_pipe_bytes(self, handle, needed, deadline):
        avail = wintypes.DWORD(0)
        while time.time() < deadline:
            if self._closing:
                raise OSError("Discord IPC closing")
            ok = _k32.PeekNamedPipe(wintypes.HANDLE(handle), None, 0, None, ctypes.byref(avail), None)
            if not ok:
                raise OSError(f"Discord IPC PeekNamedPipe failed ({_k32.GetLastError()})")
            if avail.value >= needed:
                return True
            time.sleep(0.015)
        raise OSError("Discord IPC read timeout")

    def _read_frame(self, timeout=3.0):
        if not self.pipe:
            raise OSError("Discord IPC pipe not open")
        handle = msvcrt.get_osfhandle(self.pipe.fileno())
        deadline = time.time() + max(0.2, timeout)
        self._wait_pipe_bytes(handle, 8, deadline)
        hdr = self.pipe.read(8)
        if not hdr or len(hdr) < 8:
            raise OSError("Discord IPC short header")
        resp_op, size = struct.unpack("<II", hdr)
        body = b""
        if size > 0:
            self._wait_pipe_bytes(handle, size, deadline)
            body = self.pipe.read(size)
        return resp_op, body

    def _send(self, op, data, timeout=7.0):
        if not self.pipe:
            raise OSError("Discord IPC pipe not open")
        raw = json.dumps(data).encode("utf-8")
        self.pipe.write(struct.pack("<II", op, len(raw)) + raw)
        self.pipe.flush()

        want_nonce = data.get("nonce") if isinstance(data, dict) else None
        deadline = time.time() + max(0.3, timeout)
        while True:
            rem = max(0.2, deadline - time.time())
            resp_op, body = self._read_frame(timeout=rem)
            if resp_op == 2:
                raise OSError("Discord IPC closed by remote")
            if body:
                try:
                    parsed = json.loads(body.decode("utf-8", errors="ignore"))
                    if isinstance(parsed, dict):
                        d_block = parsed.get("data")
                        if isinstance(d_block, dict) and isinstance(d_block.get("user"), dict):
                            self._capture_ipc_user(d_block["user"])
                        resp_nonce = parsed.get("nonce")
                        if want_nonce and resp_nonce != want_nonce:
                            if time.time() < deadline:
                                continue
                        if parsed.get("evt") == "ERROR":
                            if op == 0:
                                raise OSError(f"Discord IPC handshake error: {parsed.get('data')}")
                            raise _RPCCommandError(f"Discord IPC error: {parsed.get('data')}")
                except ValueError:
                    pass
            return

    def sync_social(self, state=None):
        st = state or self.state
        if st is None:
            return False
        appdata = os.environ.get("APPDATA", os.path.expanduser(r"~\AppData\Roaming"))
        if not st.discord_username:
            for client_dir in ("discord", "discordptb", "discordcanary"):
                scope_path = os.path.join(appdata, client_dir, "sentry", "scope_v3.json")
                if os.path.exists(scope_path):
                    try:
                        with open(scope_path, "r", encoding="utf-8", errors="ignore") as f:
                            raw = json.load(f)
                        u = (raw.get("scope") or {}).get("user") or raw.get("user") or {}
                        if isinstance(u, dict) and (u.get("username") or u.get("id")):
                            self._capture_ipc_user(u)
                            break
                    except Exception:
                        pass

        friends = []
        seen = set()

        def add_entry(name, status, online=True, badge="●"):
            clean = (name or "").strip()
            if not clean:
                return
            k = clean.lower()
            if k in seen:
                return
            seen.add(k)
            friends.append({"name": clean, "status": status, "online": online, "badge": badge})

        for peer in st.peers:
            add_entry(peer, "★ In Your Lang!ley Squad / Active Party", online=True, badge="★")

        for ef in st.friends_list:
            if ef.get("in_party") or ef.get("is_langley"):
                add_entry(ef["name"], f"★ {ef.get('status') or 'In Party'} (Epic / Discord)", online=True, badge="★")
        for rf in st.riot_friends:
            if rf.get("online"):
                add_entry(rf["name"], f"● {rf.get('status') or 'Online on Riot'}", online=True, badge="●")
        for sf in st.steam_friends[:8]:
            if sf.get("in_game"):
                add_entry(sf["name"], f"★ {sf.get('status') or 'In-Game on Steam'}", online=True, badge="★")

        tracked_list = _parse_str_list(Reg.get("DiscordTrackedFriends", ""))
        for fname in tracked_list:
            add_entry(fname, "Discord Friend (Pinned)", online=self.connected, badge="●" if self.connected else "○")

        st.discord_friends = friends
        return True

    def add_tracked_friend(self, username, state=None):
        st = state or self.state
        uname = str(username or "").strip()
        if not uname:
            return False
        tracked = _parse_str_list(Reg.get("DiscordTrackedFriends", ""))
        if uname.lower() not in [x.lower() for x in tracked]:
            tracked.append(uname)
            Reg.set("DiscordTrackedFriends", json.dumps(tracked))
        self.sync_social(st)
        return True

    def remove_tracked_friend(self, username, state=None):
        st = state or self.state
        uname = str(username or "").strip().lower()
        tracked = [x for x in _parse_str_list(Reg.get("DiscordTrackedFriends", "")) if x.lower() != uname]
        Reg.set("DiscordTrackedFriends", json.dumps(tracked))
        self.sync_social(st)
        return True

    def _next_nonce(self):
        self.nonce_seq += 1
        return f"langley-prio-{int(time.time() * 1000)}-{self.nonce_seq}"

    def _target_pid(self):
        return os.getpid()

    def update(self, activity, promote=False):
        with self.lock:
            if not self.connected:
                return False
            if isinstance(activity, dict):
                enriched = dict(activity)
                enriched.setdefault("type", 0)
                if enriched.get("type", 0) == 0:
                    enriched.setdefault("instance", True)
                self.last_activity = enriched
            else:
                enriched = None
                self.last_activity = None

            pid = self._target_pid()
            try:
                if promote and enriched is not None:
                    now = time.time()
                    if now - self.last_pulse_ts >= 2.0:
                        self.last_pulse_ts = now
                        try:
                            self._send(
                                1,
                                {
                                    "cmd": "SET_ACTIVITY",
                                    "args": {"pid": pid, "activity": None},
                                    "nonce": self._next_nonce(),
                                },
                                timeout=2.0,
                            )
                        except _RPCCommandError:
                            pass
                        self._interruptible_sleep(0.18)
                        if self._closing:
                            return False
                msg = {
                    "cmd": "SET_ACTIVITY",
                    "args": {"pid": pid, "activity": enriched},
                    "nonce": self._next_nonce(),
                }
                try:
                    self._send(1, msg, timeout=7.0)
                except _RPCCommandError:
                    if isinstance(enriched, dict):
                        fb1 = {
                            k: v
                            for k, v in enriched.items()
                            if k not in ("details_url", "buttons", "status_display_type")
                        }
                        if isinstance(fb1.get("assets"), dict):
                            assets1 = dict(fb1["assets"])
                            assets1.pop("large_url", None)
                            assets1.pop("small_url", None)
                            fb1["assets"] = assets1
                        try:
                            self._send(
                                1,
                                {
                                    "cmd": "SET_ACTIVITY",
                                    "args": {"pid": pid, "activity": fb1},
                                    "nonce": self._next_nonce(),
                                },
                                timeout=2.5,
                            )
                            return True
                        except _RPCCommandError:
                            fb2 = dict(fb1)
                            if isinstance(fb2.get("assets"), dict):
                                assets2 = dict(fb2["assets"])
                                if str(assets2.get("large_image") or "").startswith("http"):
                                    assets2["large_image"] = "asukaa_logo"
                                fb2["assets"] = assets2
                            try:
                                self._send(
                                    1,
                                    {
                                        "cmd": "SET_ACTIVITY",
                                        "args": {"pid": pid, "activity": fb2},
                                        "nonce": self._next_nonce(),
                                    },
                                    timeout=2.5,
                                )
                            except _RPCCommandError:
                                pass
                    return True
                return True
            except OSError:
                self._close()
                return False

    def _bump_activity(self, act):
        if not isinstance(act, dict):
            return act
        if act.get("type", 0) != 0:
            return act
        out = dict(act)
        assets = dict(out.get("assets") or {})
        self._parity = not getattr(self, "_parity", False)
        base = str(assets.get("small_text") or "Lang!ley • asukaa.de").replace(" · ", " • ")
        if base.endswith(" ·") or base.endswith(" •"):
            base = base[:-2]
        if self._parity:
            cand = base.replace(" • ", " · ") if " • " in base else f"{base} ·"
        else:
            cand = base if " • " in base else f"{base} •"
        assets["small_text"] = cand[:128]
        out["assets"] = assets
        return out

    def reassert_priority(self, promote=False):
        with self.lock:
            if not self.connected or not self.last_activity:
                return False
            pid = self._target_pid()
            try:
                now = time.time()
                if promote and (now - self.last_pulse_ts >= 2.0):
                    self.last_pulse_ts = now
                    try:
                        self._send(
                            1,
                            {
                                "cmd": "SET_ACTIVITY",
                                "args": {"pid": pid, "activity": None},
                                "nonce": self._next_nonce(),
                            },
                            timeout=2.0,
                        )
                    except _RPCCommandError:
                        pass
                    self._interruptible_sleep(0.05)
                    if self._closing:
                        return False
                refreshed = self._bump_activity(self.last_activity)
                msg = {
                    "cmd": "SET_ACTIVITY",
                    "args": {"pid": pid, "activity": refreshed},
                    "nonce": self._next_nonce(),
                }
                try:
                    self._send(1, msg, timeout=7.0)
                except _RPCCommandError:
                    return True
                return True
            except OSError:
                self._close()
                return False

    def clear(self):
        return self.update(None)

    def _close(self, record_disconnect=True):
        if record_disconnect and self.connected:
            self._last_disconnect_ts = time.time()
        self.connected = False
        self.pipe_index = -1
        if self.pipe:
            try:
                self.pipe.close()
            except Exception:
                pass
            self.pipe = None

    def close(self):
        self._closing = True
        acquired = self.lock.acquire(timeout=0.5)
        try:
            if self.connected and self.pipe:
                try:
                    raw = json.dumps(
                        {
                            "cmd": "SET_ACTIVITY",
                            "args": {"pid": os.getpid(), "activity": None},
                            "nonce": "0",
                        }
                    ).encode("utf-8")
                    self.pipe.write(struct.pack("<II", 1, len(raw)) + raw)
                    self.pipe.flush()
                except Exception:
                    pass
            self._close()
        finally:
            if acquired:
                self.lock.release()


class MedalRPCGuard:

    REASSERT_INTERVAL_ACTIVE = 6.0
    PROMOTE_PULSE_INTERVAL = 35.0
    _GAME_WIN_TOKENS = (
        "fortniteclient-",
        "cs2.exe",
        "dota2.exe",
        "robloxplayerbeta.exe",
        "valorant",
        "league of legends",
        "genshinimpact.exe",
        "starrail.exe",
        "zenlesszonezero.exe",
        "wuthering",
        "javaw.exe",
        "divamegamix.exe",
        "remoteplay.exe",
        "4kcaptureutility.exe",
        "elgatocapture.exe",
    )

    def __init__(self, state, rpc):
        self.state = state
        self.rpc = rpc
        self.last_reassert_ts = 0.0
        self.last_promote_ts = 0.0
        self.prev_competing_running = False
        self.prev_encoder_active = False
        self.seen_game_pids = set()

    def poll(self, snapshot):
        procs, _, windows, _ = snapshot
        competing_run = False
        encoder_run = False
        live_pids = set()
        for p in procs:
            if p.get("pid"):
                live_pids.add(p["pid"])
            pname = p["name"]
            if pname in COMPETING_OVERLAY_PROCS:
                competing_run = True
                if pname == "medalencoder.exe":
                    encoder_run = True
            elif "\\medal\\" in p["exe_lower"] or "\\overwolf\\" in p["exe_lower"]:
                competing_run = True
                if "encoder" in pname:
                    encoder_run = True

        if not competing_run:
            for w in windows:
                if w["pname"] in COMPETING_OVERLAY_PROCS or w["title_lower"].startswith("medal"):
                    competing_run = True
                    break

        self.seen_game_pids &= live_pids
        cur_game_pids = {
            w.get("pid") or 0
            for w in windows
            if w.get("pid") and any(tok in (w.get("pname") or "") for tok in self._GAME_WIN_TOKENS)
        }
        game_win_opened = bool(cur_game_pids - self.seen_game_pids)
        self.seen_game_pids |= cur_game_pids

        changed = (competing_run != self.state.medal_running) or (
            encoder_run != self.state.medal_encoder_active
        )
        medal_started = (
            (competing_run and not self.prev_competing_running)
            or (encoder_run and not self.prev_encoder_active)
        )
        transitioned_on = medal_started or game_win_opened
        self.prev_competing_running = competing_run
        self.prev_encoder_active = encoder_run
        self.state.medal_running = competing_run
        self.state.medal_encoder_active = encoder_run
        return changed, transitioned_on

    def enforce_priority(self, active_platform, immediate=False):
        if not self.state.active or active_platform in ("paused", "idle"):
            return False
        if not self.state.medal_priority_enabled:
            return False
        now = time.time()
        if immediate and (now - self.last_reassert_ts < 2.5):
            immediate = False
        if immediate or (now - self.last_reassert_ts >= self.REASSERT_INTERVAL_ACTIVE):
            if self.rpc.reassert_priority(promote=False):
                self.last_reassert_ts = now
                self.state.medal_reassertions += 1
                return True
        return False

