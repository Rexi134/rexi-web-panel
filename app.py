#!/usr/bin/env python3
import os, re, time, random, threading, hashlib, uuid
from flask import Flask, render_template_string, request, jsonify, session, redirect, url_for
from igrapiweb import make_ig_web_socket

app = Flask(__name__)
app.secret_key = "REXI_SUPER_SECRET"
ACCESS_KEY = "Rexi_Master_Penal"

# ─────────────────────── CONFIG ───────────────────────
SOCKETS_PER_GC   = 3
SLOW_INTERVAL    = 8.0
NC_INTERVAL      = 5.0
NC_NAME          = "𝗥𝗘𝗫𝗜 𝗘𝗥𝗔 >> ꒰ ⚡ ꒱  <<"
CONNECT_TIMEOUT  = 6.0
FAIL_THRESHOLD   = 5
COOLDOWN_BASE    = 3.0
COOLDOWN_MAX     = 30.0

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
]

CONNECT_MODES = [
    {"dm_receive": "iris", "send": "graphql", "keep_alive": True},
    {"dm_receive": "dgw",  "send": "graphql", "keep_alive": True},
    {"dm_receive": "both", "send": "graphql", "keep_alive": False},
    {"dm_receive": "dgw",  "send": "ws",      "keep_alive": False},
]

FLAG_EMOJIS = ["🎗️", "💀", "🔥", "😈", "⚠️", "☠️", "🩸", "⚡", "🕷️", "💢", "🌀", "💣", "🪓", "❄️", "🤬", "👹", "👺", "😡", "🤡", "👿", "🖤", "❤️‍🔥", "💔", "🗡️", "🔪", "⛓️", "🕸️", "🌑", "🌪️", "🌋", "💥", "☄️", "🌩️"]

DEFAULT_PAYLOAD = """{hater} τεરί ɱλλ κλ Ʋɖτλ ßħΘȘɖλ {e1}







{hater} τεરί ɱλλ κλ Ʋɖτλ ßħΘȘɖλ {e1}







{hater} τεરί ɱλλ κλ Ʋɖτλ ßħΘȘɖλ {e1}"""

DEFAULT_NC_PAYLOAD = "{hater} तेरी बहन की चूत || {e1} ||"

DEFAULT_SOCKET_CUSTOM = {
    "enabled": False,
    "dm_receive": "auto",
    "send": "auto",
    "keep_alive": "auto",
    "user_agent": "",
}

user_states = {}

# ─────────────────────── HELPERS ───────────────────────
def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*a, **kw):
        if not session.get('logged_in'):
            return redirect(url_for('login'))
        return f(*a, **kw)
    return decorated

def get_state():
    if 'browser_id' not in session:
        session['browser_id'] = str(uuid.uuid4())
    bid = session['browser_id']
    if bid not in user_states:
        user_states[bid] = {
            "sessions": {},
            "workers": [],
            "nc_threads": [],
            "target": "",
            "gc_link": "",
            "thread_id": "",
            "socket_pool": SOCKETS_PER_GC,
            "payload": DEFAULT_PAYLOAD,
            "nc_payload": DEFAULT_NC_PAYLOAD,
            "socket_custom": dict(DEFAULT_SOCKET_CUSTOM),
            "running": False,
            "slowmode": False,
            "total_sent": 0,
            "wdt_saves": 0,
            "logs": [],
        }
    return user_states[bid]

def add_log(st, msg, log_type="OK"):
    ts = time.strftime("%H:%M:%S")
    st["logs"].insert(0, {"time": ts, "type": log_type, "msg": msg})
    if len(st["logs"]) > 100:
        st["logs"].pop()

def obfuscate_text(text):
    chars = list(text)
    for _ in range(random.randint(5, 15)):
        chars.insert(random.randint(0, len(chars) - 1), random.choice(['\u200b', '\u200c', '\u200d', '\u2060']))
    return "".join(chars)

def build_message(payload, target, emoji):
    raw = payload.replace("{hater}", target).replace("{e1}", emoji)
    return obfuscate_text(raw)

def sid_label(sid):
    return sid[:14] + "…" + sid[-6:] if len(sid) > 22 else sid

def extract_thread_id(url):
    m = re.search(r"/direct/t/(\d+)", url or "")
    if m:
        return m.group(1)
    m = re.search(r"threadid=(\d+)", url or "")
    if m:
        return m.group(1)
    if (url or "").strip().isdigit() and len(url.strip()) >= 10:
        return url.strip()
    return ""

def is_delivered(res):
    if res is None:
        return True
    if not isinstance(res, dict):
        return False
    if res.get("ok") is True:
        return True
    if res.get("transport") == "ws":
        return False
    if res.get("ok") is False or res.get("error"):
        return False
    response = res.get("response")
    if isinstance(response, dict):
        if response.get("status") == "ok":
            return True
        data = response.get("data")
        if isinstance(data, dict):
            for _, v in list(data.items())[:10]:
                if "message_id" in str(v):
                    return True
    return False

def is_rename_ok(res):
    if res is None or res is True:
        return True
    if not isinstance(res, dict):
        return False
    if res.get("ok") is True:
        return True
    if res.get("ok") is False or res.get("error"):
        return False
    return True

def build_modes(custom_cfg):
    """Return ordered list of connect modes. Custom mode first if enabled."""
    if not custom_cfg or not custom_cfg.get("enabled"):
        return list(CONNECT_MODES)

    dm = custom_cfg.get("dm_receive", "auto")
    send = custom_cfg.get("send", "auto")
    ka = custom_cfg.get("keep_alive", "auto")

    base = {"dm_receive": "iris", "send": "graphql", "keep_alive": True}
    if dm in ("iris", "dgw", "both"):
        base["dm_receive"] = dm
    if send in ("graphql", "ws"):
        base["send"] = send
    if ka in ("true", "True", True):
        base["keep_alive"] = True
    elif ka in ("false", "False", False):
        base["keep_alive"] = False

    modes = [base]
    for m in CONNECT_MODES:
        if m != base:
            modes.append(m)
    return modes

# ─────────────────────── SOCKET CONN ───────────────────────
class SocketConn:
    def __init__(self, sid, slot_idx, custom_cfg=None):
        self.sid = sid
        self.slot_idx = slot_idx
        self.custom_cfg = custom_cfg or {}

        h = hashlib.md5(f"{sid}:{slot_idx}".encode()).hexdigest()
        self.ua = USER_AGENTS[int(h, 16) % len(USER_AGENTS)]

        if self.custom_cfg.get("enabled"):
            cua = (self.custom_cfg.get("user_agent") or "").strip()
            if cua:
                self.ua = cua

        self.modes = build_modes(self.custom_cfg)
        self.mode_idx = 0 if self.custom_cfg.get("enabled") else (slot_idx % len(self.modes))

        self.sock = None
        self.lock = threading.RLock()
        self.alive = False
        self.fail_count = 0
        self.total_sent = 0
        self.connecting = False

    def connect(self):
        if self.connecting:
            return False
        self.connecting = True
        try:
            for attempt in range(len(self.modes)):
                mode = self.modes[(self.mode_idx + attempt) % len(self.modes)]
                try:
                    self._safe_disconnect()
                    self.sock = make_ig_web_socket(sessionid=self.sid, user_agent=self.ua)
                    try:
                        self.sock.connect(**mode)
                    except Exception:
                        self._safe_disconnect()
                        continue
                    for _ in range(15):
                        if self._pipe_open():
                            self.alive = True
                            self.fail_count = 0
                            self.mode_idx = (self.mode_idx + attempt) % len(self.modes)
                            return True
                        time.sleep(0.1)
                    self._safe_disconnect()
                except Exception:
                    self._safe_disconnect()
            self.alive = False
            return False
        finally:
            self.connecting = False

    def _pipe_open(self):
        try:
            h = self.sock.health() or {}
            return bool(h.get("dgw_lightspeed") or h.get("edge_chat"))
        except Exception:
            return False

    def send(self, thread_id, msg):
        if not self.alive or not self.sock:
            return False
        try:
            with self.lock:
                res = self.sock.send_message(thread_id, {"text": msg})
            if is_delivered(res):
                self.fail_count = 0
                self.total_sent += 1
                return True
            self.fail_count += 1
            return False
        except Exception:
            self.fail_count += 1
            return False

    def rename(self, thread_id, name):
        if not self.alive or not self.sock:
            return False
        try:
            with self.lock:
                res = self.sock.rename_group(thread_id, name)
            return is_rename_ok(res)
        except Exception:
            return False

    def _safe_disconnect(self):
        if self.sock:
            try:
                self.sock.disconnect()
            except Exception:
                pass
            self.sock = None

    def disconnect(self):
        self.alive = False
        self._safe_disconnect()

# ─────────────────────── FAST WORKER ───────────────────────
class FastWorker(threading.Thread):
    def __init__(self, st, sid, slot_idx, gen):
        super().__init__(daemon=True, name=f"fast{slot_idx}")
        self.st = st
        self.sid = sid
        self.gen = gen
        self.sc = SocketConn(sid, slot_idx, st.get("socket_custom"))
        self.running = True
        self.emoji_offset = random.randint(0, len(FLAG_EMOJIS) - 1)
        self.next_retry = 0.0
        self.cooldown = COOLDOWN_BASE

    def _running(self):
        s = self.st["sessions"].get(self.sid)
        return bool(self.running and self.st["running"] and s and s.get("generation") == self.gen and not self.st["slowmode"])

    def run(self):
        time.sleep(random.uniform(0.02, 0.15))
        if not self.sc.connect():
            self.next_retry = time.time() + self.cooldown
        while self._running():
            tid = self.st.get("thread_id")
            if not self.sc.alive:
                now = time.time()
                if now >= self.next_retry:
                    if self.sc.connect():
                        self.cooldown = COOLDOWN_BASE
                        self.st["wdt_saves"] += 1
                    else:
                        self.cooldown = min(COOLDOWN_MAX, self.cooldown * 2)
                        self.next_retry = time.time() + self.cooldown
                time.sleep(0.15)
                continue

            emoji = FLAG_EMOJIS[self.emoji_offset % len(FLAG_EMOJIS)]
            self.emoji_offset += 1
            msg = build_message(self.st["payload"], self.st["target"], emoji)

            ok = self.sc.send(tid, msg)
            if ok:
                self.st["total_sent"] += 1
                s = self.st["sessions"].get(self.sid)
                if s:
                    s["sent"] += 1
                    s["last_activity"] = time.time()
            else:
                if self.sc.fail_count >= FAIL_THRESHOLD:
                    self.sc.alive = False
                    add_log(self.st, f"@{sid_label(self.sid)} socket dropped — reconnecting", "WARN")

            time.sleep(random.uniform(0.0, 0.03))

        self.sc.disconnect()

# ─────────────────────── SLOW WORKER ───────────────────────
class SlowWorker(threading.Thread):
    def __init__(self, st, sid, gen):
        super().__init__(daemon=True, name="slow")
        self.st = st
        self.sid = sid
        self.gen = gen
        self.sc = SocketConn(sid, 777, st.get("socket_custom"))
        self.running = True
        self.emoji_offset = random.randint(0, len(FLAG_EMOJIS) - 1)
        self.next_retry = 0.0
        self.cooldown = COOLDOWN_BASE

    def _running(self):
        s = self.st["sessions"].get(self.sid)
        return bool(self.running and self.st["running"] and s and s.get("generation") == self.gen and self.st["slowmode"])

    def _sleep_checked(self, seconds):
        end = time.time() + seconds
        while time.time() < end and self._running():
            time.sleep(0.2)

    def run(self):
        time.sleep(0.5)
        if not self.sc.connect():
            self.next_retry = time.time() + self.cooldown

        while self._running():
            tid = self.st.get("thread_id")
            if not self.sc.alive:
                now = time.time()
                if now >= self.next_retry:
                    if self.sc.connect():
                        self.cooldown = COOLDOWN_BASE
                        add_log(self.st, f"@{sid_label(self.sid)} slow socket connected", "OK")
                    else:
                        self.cooldown = min(COOLDOWN_MAX, self.cooldown * 2)
                        self.next_retry = time.time() + self.cooldown
                time.sleep(0.25)
                continue

            emoji = FLAG_EMOJIS[self.emoji_offset % len(FLAG_EMOJIS)]
            self.emoji_offset += 1
            msg = build_message(self.st["payload"], self.st["target"], emoji)

            ok = self.sc.send(tid, msg)
            if ok:
                self.st["total_sent"] += 1
                s = self.st["sessions"].get(self.sid)
                if s:
                    s["sent"] += 1
                    s["last_activity"] = time.time()
                add_log(self.st, f"[slow] @{sid_label(self.sid)} sent 1 msg", "OK")
            else:
                add_log(self.st, f"[slow] @{sid_label(self.sid)} send failed", "WARN")
                if self.sc.fail_count >= FAIL_THRESHOLD:
                    self.sc.alive = False

            self._sleep_checked(SLOW_INTERVAL)

        self.sc.disconnect()

# ─────────────────────── NC THREAD ───────────────────────
class NCThread(threading.Thread):
    def __init__(self, st, sid, gen):
        super().__init__(daemon=True, name="nc")
        self.st = st
        self.sid = sid
        self.gen = gen
        self.sc = SocketConn(sid, 999, st.get("socket_custom"))
        self.running = True
        self.next_retry = 0.0
        self.cooldown = COOLDOWN_BASE

    def _running(self):
        s = self.st["sessions"].get(self.sid)
        return bool(self.running and self.st["running"] and s and s.get("generation") == self.gen)

    def run(self):
        time.sleep(1.0)
        if not self.sc.connect():
            self.next_retry = time.time() + self.cooldown

        while self._running():
            tid = self.st.get("thread_id")
            if not self.sc.alive:
                now = time.time()
                if now >= self.next_retry:
                    if self.sc.connect():
                        self.cooldown = COOLDOWN_BASE
                        add_log(self.st, f"@{sid_label(self.sid)} nc socket connected", "OK")
                    else:
                        self.cooldown = min(COOLDOWN_MAX, self.cooldown * 2)
                        self.next_retry = time.time() + self.cooldown
                time.sleep(0.25)
                continue

            nc = (self.st.get("nc_payload") or DEFAULT_NC_PAYLOAD)
            nc = nc.replace("{hater}", self.st["target"]).replace("{e1}", random.choice(FLAG_EMOJIS))
            nc = (nc[:240] + "\u200b" * random.randint(2, 6))[:255]
            if self.sc.rename(tid, nc):
                add_log(self.st, f"@{sid_label(self.sid)} NC renamed", "OK")
            else:
                add_log(self.st, f"@{sid_label(self.sid)} NC failed", "WARN")

            end = time.time() + NC_INTERVAL
            while time.time() < end and self._running():
                time.sleep(0.2)

        self.sc.disconnect()

# ─────────────────────── SPAWN / WATCHDOG ───────────────────────
def spawn_workers(st, sid):
    s = st["sessions"][sid]
    s["generation"] = s.get("generation", 0) + 1
    gen = s["generation"]
    st["workers"] = [w for w in st.get("workers", []) if w.is_alive()]

    if st["slowmode"]:
        w = SlowWorker(st, sid, gen)
        w.start()
        st["workers"].append(w)
        add_log(st, f"@{sid_label(sid)} slow worker spawned (1 msg/{int(SLOW_INTERVAL)}s)", "OK")
    else:
        pool = max(1, min(10, int(st.get("socket_pool", SOCKETS_PER_GC))))
        for i in range(pool):
            w = FastWorker(st, sid, i, gen)
            w.start()
            st["workers"].append(w)
        add_log(st, f"@{sid_label(sid)} {pool} fast sockets spawned", "OK")

    nc = NCThread(st, sid, gen)
    nc.start()
    st["nc_threads"].append(nc)

def watchdog_loop(st):
    while st["running"]:
        time.sleep(3)
        if not st["running"]:
            break
        now = time.time()
        for sid, s in list(st["sessions"].items()):
            if now - s.get("last_activity", now) > 30:
                s["wdt_saves"] += 1
                st["wdt_saves"] += 1
                s["last_activity"] = now
                add_log(st, f"🐕 Watchdog: @{sid_label(sid)} restart", "WARN")
                spawn_workers(st, sid)

# ─────────────────────── ROUTES ───────────────────────
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        if request.form.get('key') == ACCESS_KEY:
            session['logged_in'] = True
            return render_template_string(UNLOCK_TEMPLATE)
        return render_template_string(LOGIN_TEMPLATE, error="Invalid Access Key")
    return render_template_string(LOGIN_TEMPLATE)

@app.route('/logout')
def logout():
    session.pop('logged_in', None)
    session.pop('browser_id', None)
    return redirect(url_for('login'))

@app.route('/')
@login_required
def index():
    return render_template_string(HTML_TEMPLATE)

@app.route('/api/state')
@login_required
def api_state():
    st = get_state()
    safe = {sid: {"sent": v["sent"], "wdt_saves": v["wdt_saves"]} for sid, v in st["sessions"].items()}
    alive_sockets = sum(1 for w in st.get("workers", []) if getattr(w, "sc", None) and w.sc.alive)
    return jsonify({
        "sessions": safe,
        "target": st["target"],
        "gc_link": st["gc_link"],
        "socket_pool": st["socket_pool"],
        "payload": st["payload"],
        "nc_payload": st["nc_payload"],
        "socket_custom": st.get("socket_custom", DEFAULT_SOCKET_CUSTOM),
        "running": st["running"],
        "slowmode": st["slowmode"],
        "total_sent": st["total_sent"],
        "wdt_saves": st["wdt_saves"],
        "sockets_alive": alive_sockets,
        "logs": st["logs"],
    })

@app.route('/api/add_session', methods=['POST'])
@login_required
def api_add_session():
    st = get_state()
    raw = request.json.get("session_id", "").strip()
    if not raw:
        return jsonify({"success": False, "error": "Empty session"})
    try:
        sock = make_ig_web_socket(sessionid=raw, user_agent=USER_AGENTS[0])
        health = sock.session_health()
        try:
            sock.disconnect()
        except Exception:
            pass
        if not isinstance(health, dict):
            return jsonify({"success": False, "error": "Invalid response from IG"})
        if health.get("logged_out"):
            return jsonify({"success": False, "error": "Session logged out"})
        if health.get("web") == "walled":
            return jsonify({"success": False, "error": "Session walled/blocked"})
    except Exception as e:
        return jsonify({"success": False, "error": f"validate failed: {str(e)[:70]}"})

    if raw in st["sessions"]:
        return jsonify({"success": False, "error": "Already added"})
    st["sessions"][raw] = {"sid": raw, "sent": 0, "wdt_saves": 0, "last_activity": time.time(), "generation": 0}
    add_log(st, f"Session {sid_label(raw)} added (igrapiweb)", "OK")
    return jsonify({"success": True})

@app.route('/api/remove_session', methods=['POST'])
@login_required
def api_remove_session():
    st = get_state()
    sid = request.json.get("sid")
    if sid in st["sessions"]:
        st["sessions"][sid]["generation"] = -1
        del st["sessions"][sid]
        add_log(st, f"Removed {sid_label(sid)}", "WARN")
    return jsonify({"success": True})

@app.route('/api/save_config', methods=['POST'])
@login_required
def api_save_config():
    st = get_state()
    d = request.json
    st["target"] = d.get("target", "")
    st["gc_link"] = d.get("gc_link", "")
    st["payload"] = d.get("payload", DEFAULT_PAYLOAD)
    st["nc_payload"] = d.get("nc_payload", DEFAULT_NC_PAYLOAD)
    st["socket_pool"] = max(1, min(10, int(d.get("socket_pool", SOCKETS_PER_GC))))
    st["thread_id"] = extract_thread_id(st["gc_link"])
    return jsonify({"success": True})

@app.route('/api/save_socket', methods=['POST'])
@login_required
def api_save_socket():
    st = get_state()
    d = request.json
    sc = st.get("socket_custom", dict(DEFAULT_SOCKET_CUSTOM))
    sc["enabled"] = bool(d.get("enabled"))
    sc["dm_receive"] = d.get("dm_receive", "auto")
    sc["send"] = d.get("send", "auto")
    sc["keep_alive"] = d.get("keep_alive", "auto")
    sc["user_agent"] = (d.get("user_agent") or "").strip()
    st["socket_custom"] = sc

    if sc["enabled"]:
        add_log(st, f"Custom socket ON — dm={sc['dm_receive']} send={sc['send']} ka={sc['keep_alive']}", "OK")
    else:
        add_log(st, "Custom socket OFF — using default rotation", "WARN")

    if st["running"]:
        for sid in list(st["sessions"].keys()):
            st["sessions"][sid]["last_activity"] = time.time()
            spawn_workers(st, sid)

    return jsonify({"success": True})

@app.route('/api/toggle', methods=['POST'])
@login_required
def api_toggle():
    st = get_state()
    if request.json.get("running"):
        if not st["sessions"]:
            return jsonify({"success": False, "error": "No sessions"})
        if not st["target"] or not st["thread_id"]:
            return jsonify({"success": False, "error": "Missing target/gc"})
        st["running"] = True
        mode = "SLOW (1 msg/8s)" if st["slowmode"] else f"FAST ({st['socket_pool']} sockets/gc)"
        add_log(st, f"ENGINE ON — {mode}", "OK")
        threading.Thread(target=watchdog_loop, args=(st,), daemon=True).start()
        for sid in list(st["sessions"].keys()):
            st["sessions"][sid]["last_activity"] = time.time()
            spawn_workers(st, sid)
    else:
        st["running"] = False
        add_log(st, "ENGINE OFF", "ERR")
    return jsonify({"success": True})

@app.route('/api/slowmode', methods=['POST'])
@login_required
def api_slowmode():
    st = get_state()
    st["slowmode"] = bool(request.json.get("slowmode"))
    add_log(st, f"SLOW MODE {'ON' if st['slowmode'] else 'OFF'}", "OK")
    if st["running"]:
        for sid in list(st["sessions"].keys()):
            st["sessions"][sid]["last_activity"] = time.time()
            spawn_workers(st, sid)
    return jsonify({"success": True})

@app.route('/api/clear_logs', methods=['POST'])
@login_required
def api_clear_logs():
    get_state()["logs"] = []
    return jsonify({"success": True})

# ─────────────────────── TEMPLATES ───────────────────────
LOGIN_TEMPLATE = """
<!DOCTYPE html>
<html lang="en"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>REXI — Access</title>
<script src="https://cdn.tailwindcss.com"></script>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono&display=swap" rel="stylesheet">
<style>
*{font-family:'Inter',sans-serif}
body{background:#0d1117;color:#c9d1d9;overflow:hidden}
.grid-bg{position:fixed;inset:0;background-image:linear-gradient(#161b22 1px,transparent 1px),linear-gradient(90deg,#161b22 1px,transparent 1px);background-size:36px 36px;mask-image:radial-gradient(circle at center,#000 30%,transparent 70%)}
.glow{box-shadow:0 0 40px rgba(88,166,255,.08),0 0 80px rgba(88,166,255,.04)}
.scanline{position:fixed;left:0;right:0;height:1px;background:linear-gradient(90deg,transparent,#58a6ff,transparent);animation:scan 3s linear infinite}
@keyframes scan{0%{top:-2%}100%{top:102%}}
input{transition:all .18s}
input:focus{outline:none;border-color:#58a6ff;box-shadow:0 0 0 3px rgba(88,166,255,.12)}
@keyframes shake{0%,100%{transform:translateX(0)}20%,60%{transform:translateX(-4px)}40%,80%{transform:translateX(4px)}}
.err{animation:shake .3s}
</style>
</head>
<body class="flex items-center justify-center h-screen">
<div class="grid-bg"></div>
<div class="scanline"></div>
<div class="relative z-10 bg-[#161b22] border border-[#30363d] rounded-2xl p-10 w-full max-w-sm glow">
  <div class="flex justify-center mb-6">
    <div class="w-14 h-14 rounded-xl bg-[#0d1117] border border-[#30363d] flex items-center justify-center">
      <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#58a6ff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M12 2L4 6v6c0 5 3.5 9.5 8 10 4.5-.5 8-5 8-10V6l-8-4z"/>
        <path d="M9 12l2 2 4-4"/>
      </svg>
    </div>
  </div>
  <h1 class="text-xl font-semibold text-center text-white mb-1">Restricted Access</h1>
  <p class="text-xs text-center text-[#7d8590] mb-7">Enter master key to continue</p>
  {% if error %}
  <div class="err bg-[#f8514910] border border-[#f8514940] text-[#f85149] text-xs p-3 rounded-lg mb-5 text-center font-medium">{{ error }}</div>
  {% endif %}
  <form method="POST" id="form">
    <div class="mb-5">
      <input type="password" name="key" id="keyInput" placeholder="Master Key" autocomplete="off"
        class="w-full bg-[#0d1117] border border-[#30363d] rounded-lg px-4 py-3 text-[#c9d1d9] text-sm font-mono tracking-wider text-center placeholder-[#484f58]" required>
    </div>
    <button type="submit" class="w-full bg-[#238636] hover:bg-[#2ea043] text-white font-semibold py-3 rounded-lg text-sm transition-all active:scale-[0.98]">
      VERIFY
    </button>
  </form>
  <div class="mt-6 flex items-center justify-center gap-2 text-[10px] text-[#484f58] font-mono">
    <div class="w-1.5 h-1.5 rounded-full bg-[#3fb950] animate-pulse"></div>
    SECURE CHANNEL
  </div>
</div>
<script>
let _ac = null;
function playClick(freq=1600) {
  try {
    if(!_ac) _ac = new (window.AudioContext || window.webkitAudioContext)();
    if(_ac.state === 'suspended') _ac.resume();
    const t = _ac.currentTime;
    const o = _ac.createOscillator();
    const g = _ac.createGain();
    o.type = 'triangle';
    o.frequency.setValueAtTime(freq, t);
    o.frequency.exponentialRampToValueAtTime(freq * 0.55, t + 0.012);
    g.gain.setValueAtTime(0.055, t);
    g.gain.exponentialRampToValueAtTime(0.0001, t + 0.028);
    o.connect(g); g.connect(_ac.destination);
    o.start(t); o.stop(t + 0.032);
  } catch(e){}
}
document.getElementById('keyInput').addEventListener('keydown', () => playClick(1800));
document.getElementById('form').addEventListener('submit', () => playClick(1400));
</script>
</body></html>
"""

UNLOCK_TEMPLATE = """
<!DOCTYPE html>
<html lang="en"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>REXI — Unlocking</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{background:#0d1117;color:#c9d1d9;overflow:hidden;height:100vh;display:flex;align-items:center;justify-content:center;font-family:'JetBrains Mono',ui-monospace,monospace}
.grid{position:fixed;inset:0;background-image:linear-gradient(#161b22 1px,transparent 1px),linear-gradient(90deg,#161b22 1px,transparent 1px);background-size:36px 36px;mask-image:radial-gradient(circle at center,#000 30%,transparent 75%)}
.scan{position:fixed;left:0;right:0;height:2px;background:linear-gradient(90deg,transparent,#58a6ff,transparent);animation:scan 1.6s ease-in-out infinite}
@keyframes scan{0%{top:0}50%{top:100%}100%{top:0}}
.center{position:relative;z-index:10;display:flex;flex-direction:column;align-items:center}
.ring{width:110px;height:110px;border-radius:50%;border:2px solid #58a6ff;display:flex;align-items:center;justify-content:center;position:relative;animation:ringPulse 1.5s ease-out}
@keyframes ringPulse{
  0%{transform:scale(.3);opacity:0;box-shadow:0 0 0 rgba(88,166,255,0)}
  55%{opacity:1;box-shadow:0 0 60px rgba(88,166,255,.7)}
  100%{transform:scale(1);opacity:1;box-shadow:0 0 40px rgba(88,166,255,.4)}
}
.ring::before{content:'';position:absolute;inset:-10px;border-radius:50%;border:1px solid rgba(88,166,255,.25);animation:ringPulse 1.5s ease-out}
.ring svg{animation:lockOpen 1.4s ease-out .2s both}
@keyframes lockOpen{0%{transform:scale(.6) rotate(-15deg);opacity:0}60%{transform:scale(1.05) rotate(0)}100%{transform:scale(1);opacity:1}}
.granted{margin-top:36px;font-size:13px;letter-spacing:10px;color:#3fb950;opacity:0;animation:fadeUp .9s ease-out .5s forwards}
@keyframes fadeUp{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:translateY(0)}}
.bar{width:300px;height:2px;background:#21262d;margin-top:28px;border-radius:2px;overflow:hidden;position:relative}
.bar::after{content:'';position:absolute;inset:0;background:linear-gradient(90deg,#58a6ff,#3fb950);width:0;animation:fill 1.6s cubic-bezier(.4,0,.2,1) .4s forwards}
@keyframes fill{to{width:100%}}
.status{margin-top:16px;font-size:10px;color:#484f58;letter-spacing:3px;opacity:0;animation:fadeUp .6s ease-out .9s forwards}
</style>
</head>
<body>
<div class="grid"></div>
<div class="scan"></div>
<div class="center">
  <div class="ring">
    <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="#58a6ff" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
      <path d="M12 2L4 6v6c0 5 3.5 9.5 8 10 4.5-.5 8-5 8-10V6l-8-4z"/>
      <path d="M9 12l2 2 4-4"/>
    </svg>
  </div>
  <div class="granted">ACCESS GRANTED</div>
  <div class="bar"></div>
  <div class="status">INITIALIZING SESSION...</div>
</div>
<script>
try {
  const ctx = new (window.AudioContext || window.webkitAudioContext)();
  const notes = [523.25, 659.25, 783.99, 1046.50];
  notes.forEach((f, i) => {
    const t = ctx.currentTime + i * 0.09;
    const o = ctx.createOscillator();
    const g = ctx.createGain();
    o.type = 'sine';
    o.frequency.value = f;
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(0.08, t + 0.02);
    g.gain.exponentialRampToValueAtTime(0.0001, t + 0.3);
    o.connect(g); g.connect(ctx.destination);
    o.start(t); o.stop(t + 0.35);
  });
} catch(e){}
setTimeout(() => location.href = '/', 2300);
</script>
</body></html>
"""

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>REXI — Control Panel</title>
<script src="https://cdn.tailwindcss.com"></script>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono&display=swap" rel="stylesheet">
<style>
*{font-family:'Inter',sans-serif}
.font-mono,*[class*="font-mono"]{font-family:'JetBrains Mono',ui-monospace,monospace}
body{background:#0d1117;color:#c9d1d9}
.grid-bg{background-image:linear-gradient(#161b22 1px,transparent 1px),linear-gradient(90deg,#161b22 1px,transparent 1px);background-size:40px 40px;background-attachment:fixed}
.card{background:#161b22;border:1px solid #30363d;border-radius:12px}
.card-hover:hover{border-color:#484f58}
.field{width:100%;background:#0d1117;border:1px solid #30363d;border-radius:8px;padding:9px 12px;color:#c9d1d9;font-size:12px;font-family:'JetBrains Mono',monospace;transition:all .15s}
.field:focus{outline:none;border-color:#58a6ff;box-shadow:0 0 0 3px rgba(88,166,255,.12)}
.field::placeholder{color:#484f58}
select.field option{background:#161b22;color:#c9d1d9}
.btn{background:#238636;color:#fff;padding:9px 18px;border-radius:8px;font-weight:600;font-size:12px;transition:all .12s;border:1px solid #2ea043}
.btn:hover{background:#2ea043}
.btn:active{transform:scale(.97)}
.btn-secondary{background:#21262d;color:#c9d1d9;border:1px solid #30363d;padding:8px 14px;border-radius:8px;font-size:12px;font-weight:500;transition:all .12s}
.btn-secondary:hover{background:#30363d;border-color:#484f58}
.switch{position:relative;display:inline-block;width:52px;height:28px}
.switch input{opacity:0;width:0;height:0}
.slider{position:absolute;inset:0;background:#21262d;border:1px solid #30363d;border-radius:34px;cursor:pointer;transition:.25s}
.slider:before{content:"";position:absolute;height:20px;width:20px;left:3px;bottom:3px;background:#7d8590;border-radius:50%;transition:.25s}
input:checked + .slider{background:#238636;border-color:#2ea043}
input:checked + .slider:before{transform:translateX(24px);background:#fff}
.pulse-dot{width:6px;height:6px;border-radius:50%;background:#3fb950;box-shadow:0 0 0 0 rgba(63,185,80,.7);animation:pulse 2s infinite}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(63,185,80,.7)}70%{box-shadow:0 0 0 8px rgba(63,185,80,0)}100%{box-shadow:0 0 0 0 rgba(63,185,80,0)}}
.pulse-dot-red{width:6px;height:6px;border-radius:50%;background:#f85149;animation:pulse-red 1.5s infinite}
@keyframes pulse-red{0%{box-shadow:0 0 0 0 rgba(248,81,73,.7)}70%{box-shadow:0 0 0 8px rgba(248,81,73,0)}100%{box-shadow:0 0 0 0 rgba(248,81,73,0)}}
.pulse-dot-amber{width:6px;height:6px;border-radius:50%;background:#d29922;box-shadow:0 0 0 0 rgba(210,153,34,.7);animation:pulse-amber 2s infinite}
@keyframes pulse-amber{0%{box-shadow:0 0 0 0 rgba(210,153,34,.7)}70%{box-shadow:0 0 0 8px rgba(210,153,34,0)}100%{box-shadow:0 0 0 0 rgba(210,153,34,0)}}
::-webkit-scrollbar{width:6px}
::-webkit-scrollbar-track{background:#0d1117}
::-webkit-scrollbar-thumb{background:#30363d;border-radius:3px}
::-webkit-scrollbar-thumb:hover{background:#484f58}
.log-line{animation:slideIn .12s ease-out}
@keyframes slideIn{from{opacity:0;transform:translateX(-4px)}to{opacity:1;transform:translateX(0)}}
</style>
</head>
<body class="min-h-screen pb-12 grid-bg">
<div class="max-w-6xl mx-auto px-4 md:px-8 py-8 space-y-6">

  <header class="flex items-center justify-between border-b border-[#30363d] pb-5">
    <div class="flex items-center gap-3">
      <div class="w-10 h-10 rounded-lg bg-[#161b22] border border-[#30363d] flex items-center justify-center">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#58a6ff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M12 2L4 6v6c0 5 3.5 9.5 8 10 4.5-.5 8-5 8-10V6l-8-4z"/>
          <path d="M9 12l2 2 4-4"/>
        </svg>
      </div>
      <div>
        <div class="text-white font-semibold text-lg leading-tight">REXI Panel</div>
        <div class="text-[#7d8590] text-xs font-mono">igrapiweb sockets · custom socket · v8</div>
      </div>
    </div>
    <a href="/logout" class="btn-secondary">Sign Out</a>
  </header>

  <div class="grid grid-cols-2 md:grid-cols-4 gap-4">
    <div class="card p-5">
      <div class="text-[#7d8590] text-[10px] font-mono uppercase tracking-wider mb-2">Dispatched</div>
      <div id="stat_total" class="text-3xl font-bold text-white">0</div>
    </div>
    <div class="card p-5">
      <div class="text-[#7d8590] text-[10px] font-mono uppercase tracking-wider mb-2">Accounts</div>
      <div id="stat_live" class="text-3xl font-bold text-white">0</div>
    </div>
    <div class="card p-5">
      <div class="text-[#7d8590] text-[10px] font-mono uppercase tracking-wider mb-2">Revivals</div>
      <div id="stat_wdt" class="text-3xl font-bold text-white">0</div>
    </div>
    <div class="card p-5">
      <div class="text-[#7d8590] text-[10px] font-mono uppercase tracking-wider mb-2">Live Sockets</div>
      <div id="stat_sockets" class="text-3xl font-bold text-white">0</div>
    </div>
  </div>

  <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
    <div class="card p-6">
      <div class="flex items-center gap-2 mb-5">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#58a6ff" stroke-width="2">
          <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/>
          <circle cx="12" cy="7" r="4"/>
        </svg>
        <h2 class="text-white text-sm font-semibold">Sessions</h2>
      </div>
      <div class="flex gap-2 mb-4">
        <input id="session_input" class="field" placeholder="Paste sessionid...">
        <button onclick="addSession()" class="btn flex-shrink-0">Add</button>
      </div>
      <div id="session_list" class="space-y-2 max-h-56 overflow-y-auto"></div>
    </div>

    <div class="card p-6">
      <div class="flex items-center gap-2 mb-5">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#58a6ff" stroke-width="2">
          <circle cx="12" cy="12" r="3"/>
          <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>
        </svg>
        <h2 class="text-white text-sm font-semibold">Engine Config</h2>
      </div>
      <div class="space-y-3">
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="block text-[10px] font-mono text-[#7d8590] mb-1">TARGET</label>
            <input id="cfg_target" class="field" placeholder="TEST" onchange="saveConfig()">
          </div>
          <div>
            <label class="block text-[10px] font-mono text-[#7d8590] mb-1">SOCKETS/GC</label>
            <input id="cfg_sockets" type="number" min="1" max="10" class="field" onchange="saveConfig()">
          </div>
        </div>
        <div>
          <label class="block text-[10px] font-mono text-[#7d8590] mb-1">GC LINK</label>
          <input id="cfg_gc" class="field" placeholder="https://instagram.com/direct/t/..." onchange="saveConfig()">
        </div>
      </div>
    </div>
  </div>

  <!-- CUSTOM SOCKET CARD -->
  <div class="card p-6">
    <div class="flex items-center justify-between mb-5">
      <div class="flex items-center gap-2">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#58a6ff" stroke-width="2">
          <path d="M5 12h14"/><path d="M12 5l7 7-7 7"/>
        </svg>
        <h2 class="text-white text-sm font-semibold">Custom Socket</h2>
      </div>
      <div class="flex items-center gap-3">
        <span id="csock_status" class="text-xs font-mono text-[#7d8590]">OFF</span>
        <label class="switch"><input type="checkbox" id="csock_enabled" onchange="saveSocket()"><span class="slider"></span></label>
      </div>
    </div>

    <div class="grid grid-cols-1 md:grid-cols-3 gap-4 mb-4">
      <div>
        <label class="block text-[10px] font-mono text-[#7d8590] mb-1">DM RECEIVE</label>
        <select id="csock_dm" class="field" onchange="saveSocket()">
          <option value="auto">auto (default rotation)</option>
          <option value="iris">iris</option>
          <option value="dgw">dgw</option>
          <option value="both">both</option>
        </select>
      </div>
      <div>
        <label class="block text-[10px] font-mono text-[#7d8590] mb-1">SEND MODE</label>
        <select id="csock_send" class="field" onchange="saveSocket()">
          <option value="auto">auto (default rotation)</option>
          <option value="graphql">graphql</option>
          <option value="ws">ws</option>
        </select>
      </div>
      <div>
        <label class="block text-[10px] font-mono text-[#7d8590] mb-1">KEEP ALIVE</label>
        <select id="csock_ka" class="field" onchange="saveSocket()">
          <option value="auto">auto (default rotation)</option>
          <option value="true">true</option>
          <option value="false">false</option>
        </select>
      </div>
    </div>

    <div class="mb-4">
      <label class="block text-[10px] font-mono text-[#7d8590] mb-1">CUSTOM USER-AGENT (optional)</label>
      <input id="csock_ua" class="field" placeholder="Leave empty to use random UA" onchange="saveSocket()">
    </div>

    <div class="flex justify-between items-center">
      <div class="text-xs font-mono text-[#7d8590]">custom mode tried first · falls back to default rotation on failure</div>
      <button onclick="saveSocket()" class="btn">Save Socket</button>
    </div>
  </div>

  <div class="card p-6">
    <div class="flex items-center gap-2 mb-5">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#58a6ff" stroke-width="2">
        <polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/>
      </svg>
      <h2 class="text-white text-sm font-semibold">Payload Studio</h2>
    </div>
    <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
      <div>
        <label class="block text-[10px] font-mono text-[#7d8590] mb-1">SPAM PAYLOAD</label>
        <textarea id="cfg_payload" class="field h-32 resize-y" onchange="saveConfig()"></textarea>
      </div>
      <div>
        <label class="block text-[10px] font-mono text-[#7d8590] mb-1">NC PAYLOAD</label>
        <textarea id="cfg_nc_payload" class="field h-32 resize-y" onchange="saveConfig()"></textarea>
      </div>
    </div>
    <div class="flex justify-between items-center">
      <div class="text-xs font-mono text-[#7d8590]">vars: <span class="text-[#58a6ff]">{hater}</span> · <span class="text-[#58a6ff]">{e1}</span></div>
      <button onclick="saveConfig()" class="btn">Save</button>
    </div>
  </div>

  <div class="card p-6 flex items-center justify-between">
    <div class="flex items-center gap-3">
      <div id="engine_dot" class="pulse-dot"></div>
      <div>
        <div class="text-white font-semibold text-base">Dispatch Engine</div>
        <div class="text-xs text-[#7d8590] font-mono mt-0.5">igrapiweb sockets · NC every 5s · zero sleep fast mode</div>
      </div>
    </div>
    <div class="flex items-center gap-4">
      <span id="engine_status" class="text-sm font-semibold text-[#7d8590] font-mono">STANDBY</span>
      <label class="switch"><input type="checkbox" id="engine_toggle" onchange="toggleEngine()"><span class="slider"></span></label>
    </div>
  </div>

  <div class="card p-6 flex items-center justify-between">
    <div class="flex items-center gap-3">
      <div id="slow_dot" class="pulse-dot-amber"></div>
      <div>
        <div class="text-white font-semibold text-base">Slow Mode</div>
        <div class="text-xs text-[#7d8590] font-mono mt-0.5">1 msg / 8s · single socket · gentler pacing</div>
      </div>
    </div>
    <div class="flex items-center gap-4">
      <span id="slow_status" class="text-sm font-semibold text-[#7d8590] font-mono">OFF</span>
      <label class="switch"><input type="checkbox" id="slow_toggle" onchange="toggleSlow()"><span class="slider"></span></label>
    </div>
  </div>

  <div class="card overflow-hidden">
    <div class="px-5 py-3 bg-[#0d1117] border-b border-[#30363d] flex justify-between items-center">
      <div class="flex items-center gap-2 text-white text-xs font-semibold uppercase tracking-wider">
        <div class="pulse-dot-red"></div> Live Logs
      </div>
      <button onclick="clearLogs()" class="btn-secondary text-[10px]">Clear</button>
    </div>
    <div id="log_container" class="p-4 space-y-1 h-64 overflow-y-auto bg-[#0a0e14] text-[11px] font-mono"></div>
  </div>
</div>

<script>
const $ = id => document.getElementById(id);

let _ac = null;
function playClick(freq = 1500) {
  try {
    if (!_ac) _ac = new (window.AudioContext || window.webkitAudioContext)();
    if (_ac.state === 'suspended') _ac.resume();
    const t = _ac.currentTime;
    const o = _ac.createOscillator();
    const g = _ac.createGain();
    o.type = 'triangle';
    o.frequency.setValueAtTime(freq, t);
    o.frequency.exponentialRampToValueAtTime(freq * 0.55, t + 0.010);
    g.gain.setValueAtTime(0.05, t);
    g.gain.exponentialRampToValueAtTime(0.0001, t + 0.026);
    o.connect(g); g.connect(_ac.destination);
    o.start(t); o.stop(t + 0.03);
  } catch (e) {}
}
document.addEventListener('click', e => {
  if (e.target.tagName === 'BUTTON' || e.target.closest('button')) playClick();
});
document.addEventListener('keydown', e => {
  if (e.key === 'Enter' && e.target.tagName === 'INPUT') playClick(1700);
});

function updateUI(d) {
  $('stat_total').innerText = d.total_sent;
  $('stat_wdt').innerText = d.wdt_saves;
  $('stat_sockets').innerText = d.sockets_alive;
  $('stat_live').innerText = Object.keys(d.sessions).length;

  $('engine_toggle').checked = !!d.running;
  $('engine_status').innerText = d.running ? 'ACTIVE' : 'STANDBY';
  $('engine_status').className = 'text-sm font-semibold font-mono ' + (d.running ? 'text-[#3fb950]' : 'text-[#7d8590]');
  $('engine_dot').className = d.running ? 'pulse-dot' : 'pulse-dot-red';

  $('slow_toggle').checked = !!d.slowmode;
  $('slow_status').innerText = d.slowmode ? 'ON' : 'OFF';
  $('slow_status').className = 'text-sm font-semibold font-mono ' + (d.slowmode ? 'text-[#d29922]' : 'text-[#7d8590]');
  $('slow_dot').className = d.slowmode ? 'pulse-dot-amber' : 'pulse-dot';

  const sc = d.socket_custom || {};
  $('csock_enabled').checked = !!sc.enabled;
  $('csock_status').innerText = sc.enabled ? 'ON' : 'OFF';
  $('csock_status').className = 'text-xs font-mono ' + (sc.enabled ? 'text-[#3fb950]' : 'text-[#7d8590]');
  if (document.activeElement !== $('csock_dm')) $('csock_dm').value = sc.dm_receive || 'auto';
  if (document.activeElement !== $('csock_send')) $('csock_send').value = sc.send || 'auto';
  if (document.activeElement !== $('csock_ka')) $('csock_ka').value = sc.keep_alive || 'auto';
  if (document.activeElement !== $('csock_ua')) $('csock_ua').value = sc.user_agent || '';

  if (document.activeElement !== $('cfg_target')) $('cfg_target').value = d.target || '';
  if (document.activeElement !== $('cfg_gc')) $('cfg_gc').value = d.gc_link || '';
  if (document.activeElement !== $('cfg_payload')) $('cfg_payload').value = d.payload || '';
  if (document.activeElement !== $('cfg_nc_payload')) $('cfg_nc_payload').value = d.nc_payload || '';
  if (document.activeElement !== $('cfg_sockets')) $('cfg_sockets').value = d.socket_pool;

  const list = $('session_list');
  list.innerHTML = '';
  for (const [sid, s] of Object.entries(d.sessions)) {
    const label = sid.length > 22 ? sid.slice(0,14) + '…' + sid.slice(-6) : sid;
    list.innerHTML += `
      <div class="flex justify-between items-center px-3 py-2 bg-[#0d1117] border border-[#30363d] rounded-lg">
        <div class="min-w-0">
          <div class="text-[#58a6ff] text-xs font-semibold font-mono truncate">${label}</div>
          <div class="text-[10px] text-[#7d8590] font-mono mt-0.5">${s.sent} sent · ${s.wdt_saves} revivals</div>
        </div>
        <button onclick="removeSession('${sid}')" class="text-[#7d8590] hover:text-[#f85149] text-lg leading-none px-2 transition-colors flex-shrink-0">✕</button>
      </div>`;
  }

  const c = $('log_container');
  c.innerHTML = '';
  (d.logs || []).forEach(l => {
    const col = l.type === 'OK' ? 'text-[#3fb950]' : l.type === 'WARN' ? 'text-[#d29922]' : 'text-[#f85149]';
    c.innerHTML += `<div class="log-line flex gap-3 py-0.5">
      <span class="text-[#484f58]">${l.time}</span>
      <span class="${col} font-semibold w-9">${l.type}</span>
      <span class="text-[#c9d1d9]">${l.msg}</span>
    </div>`;
  });
  c.scrollTop = c.scrollHeight;
}

function saveConfig() {
  const payload = {
    target: $('cfg_target').value,
    gc_link: $('cfg_gc').value,
    socket_pool: $('cfg_sockets').value,
    payload: $('cfg_payload').value,
    nc_payload: $('cfg_nc_payload').value,
  };
  fetch('/api/save_config', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload) });
}

function saveSocket() {
  const payload = {
    enabled: $('csock_enabled').checked,
    dm_receive: $('csock_dm').value,
    send: $('csock_send').value,
    keep_alive: $('csock_ka').value,
    user_agent: $('csock_ua').value,
  };
  fetch('/api/save_socket', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload) });
}

function addSession() {
  const v = $('session_input').value.trim();
  if (!v) return;
  $('session_input').value = 'Validating…';
  fetch('/api/add_session', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({session_id: v}) })
    .then(r => r.json()).then(res => {
      $('session_input').value = '';
      if (!res.success) alert(res.error);
    });
}

function removeSession(sid) {
  fetch('/api/remove_session', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({sid: sid}) });
}

function toggleEngine() {
  const r = $('engine_toggle').checked;
  fetch('/api/toggle', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({running: r}) })
    .then(r => r.json()).then(res => {
      if (!res.success) { alert(res.error); $('engine_toggle').checked = !r; }
    });
}

function toggleSlow() {
  const r = $('slow_toggle').checked;
  fetch('/api/slowmode', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({slowmode: r}) })
    .then(r => r.json());
}

function clearLogs() {
  fetch('/api/clear_logs', { method: 'POST' });
}

setInterval(() => fetch('/api/state').then(r => r.json()).then(updateUI), 800);
fetch('/api/state').then(r => r.json()).then(updateUI);
</script>
</body></html>
"""

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"[+] REXI on 0.0.0.0:{port} · backend=igrapiweb sockets · custom socket enabled", flush=True)
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)
