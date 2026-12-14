import os, re, time, random, threading, hashlib, uuid
import requests
from flask import Flask, render_template_string, request, jsonify, session, redirect, url_for
from instagrapi import Client
from instagrapi.exceptions import (
    ChallengeRequired, ClientError, FeedbackRequired,
    LoginRequired, PleaseWaitFewMinutes, RateLimitError
)

app = Flask(__name__)
app.secret_key = "REXI_SUPER_SECRET"

# ─────────────────────── CONFIG & AUTH ───────────────────────
ACCESS_KEY = "REXI_WEB_PANEL_SECRET"
SOCKET_POOL = 10 # 10 Sockets per account
FAST_DELAY = 0.1 # 0.1s delay

def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('logged_in'):
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# ─────────────────────── YOUR EXACT PAYLOAD ───────────────────────
DEFAULT_PAYLOAD = """{hater} τεરί ɱλλ κλ Ʋɖτλ ßħΘȘɖλ {e1}







{hater} τεરί ɱλλ κλ Ʋɖτλ ßħΘȘɖλ {e1}







{hater} τεરί ɱλλ κλ Ʋɖτλ ßħΘȘɖλ {e1}







{hater} τεરί ɱλλ κλ Ʋɖτλ ßħΘȘɖλ {e1}







{hater} τεરί ɱλλ κλ Ʋɖτλ ßħΘȘɖλ {e1}"""

DEFAULT_NC_PAYLOAD = "{hater} तेरी बहन की चूत || {e1} ||"

FLAG_EMOJIS = ["🎗️", "💀", "🔥", "😈", "⚠️", "☠️", "🩸", "⚡", "🕷️", "💢", "🌀", "💣", "🪓", "❄️", "🤬", "👹", "👺", "😡", "🤡", "👿", "🖤", "❤️‍🔥", "💔", "🗡️", "🔪", "⛓️", "🕸️", "🌑", "🌪️", "🌋", "💥", "☄️", "🌩️"]

# ─────────────────────── MULTI-USER STATE ───────────────────────
user_states = {}

def get_state():
    if 'browser_id' not in session:
        session['browser_id'] = str(uuid.uuid4())
    
    bid = session['browser_id']
    if bid not in user_states:
        user_states[bid] = {
            "sessions": {}, 
            "proxy": "", 
            "target": "",
            "gc_link": "",
            "thread_id": "",
            "delay": FAST_DELAY, 
            "payload": DEFAULT_PAYLOAD,
            "nc_payload": DEFAULT_NC_PAYLOAD,
            "running": False,
            "total_sent": 0,
            "wdt_saves": 0,
            "logs": []
        }
    return user_states[bid]

def add_log(st, msg, log_type="OK"):
    timestamp = time.strftime("%H:%M:%S")
    st["logs"].insert(0, {"time": timestamp, "type": log_type, "msg": msg})
    if len(st["logs"]) > 100:
        st["logs"].pop()

# ─────────────────────── ULTIMATE STEALTH OBFUSCATION ──────────────────────
def obfuscate_text(text):
    # Adds zero-width characters and random spacing to bypass regex filters
    chars = list(text)
    for _ in range(random.randint(5, 15)):
        chars.insert(random.randint(0, len(chars)-1), random.choice(['\u200b', '\u200c', '\u200d', '\u2060']))
    return "".join(chars)

# ─────────────────────── DEVICE SPOOFING ──────────────────────
DEVICES = [
    ("Xiaomi", "M2101K6G", "sweet", 31, "12", 440, "1080x2260"),
    ("samsung", "SM-A528B", "a52sxq", 33, "13", 420, "1080x2400"),
    ("OnePlus", "LE2101", "oneplusrt", 31, "12", 480, "1080x2260"),
    ("Google", "Pixel 6", "oriole", 33, "13", 420, "1080x2400"),
    ("realme", "RMX3360", "ree6942", 31, "12", 440, "1080x2400"),
    ("OPPO", "CPH2451", "OP5552L1", 33, "13", 450, "1080x2412"),
]

def build_client(sessionid, proxy=None):
    cl = Client()
    if proxy and proxy.strip():
        if not proxy.startswith("http"):
            proxy = "http://" + proxy
        cl.set_proxy(proxy)
    
    # Full random device spoofing per socket connection
    rng = random.Random(hashlib.sha256((sessionid + str(uuid.uuid4())).encode()).hexdigest())
    m, model, dev, av, ar, dpi, res = rng.choice(DEVICES)
    cl.set_device({
        "manufacturer": m, "model": model, "device": dev, 
        "android_version": av, "android_release": ar, 
        "dpi": f"{dpi}dpi", "resolution": res
    })
    cl.set_locale("en_US")
    return cl

# ─────────────────────── FORTRESS WORKER ENGINE ─────────────────────
class SpamThread(threading.Thread):
    def __init__(self, st, uname, thread_idx, gen):
        super().__init__(daemon=True)
        self.st = st
        self.uname = uname
        self.thread_idx = thread_idx
        self.gen = gen
        self.client = None

    def run(self):
        # Connect with fresh spoofed device
        try:
            s = self.st["sessions"][self.uname]
            self.client = build_client(s["sid"], self.st["proxy"])
            self.client.login_by_sessionid(s["sid"])
        except Exception as e:
            add_log(self.st, f"Socket {self.thread_idx} failed to connect @{self.uname}", "ERR")
            return

        while self.st["running"] and self.st["sessions"].get(self.uname, {}).get("generation") == self.gen:
            s = self.st["sessions"][self.uname]
            now = time.time()
            
            if now < s.get("cooldown_until", 0):
                time.sleep(1)
                continue
                
            try:
                emoji = random.choice(FLAG_EMOJIS)
                raw_msg = self.st["payload"].replace("{hater}", self.st["target"]).replace("{e1}", emoji)
                msg = obfuscate_text(raw_msg)
                
                # Random 10% chance to trigger NC (Name Change) instead of message
                if random.random() < 0.1 and self.st["nc_payload"]:
                    nc_emoji = random.choice(FLAG_EMOJIS)
                    nc_title = self.st["nc_payload"].replace("{hater}", self.st["target"]).replace("{e1}", nc_emoji)
                    self.client.direct_thread_update_title(int(self.st["thread_id"]), nc_title)
                    add_log(self.st, f"[Socket {self.thread_idx}] @{self.uname} NC SUCCESS", "WARN")
                else:
                    self.client.direct_send(msg, thread_ids=[int(self.st["thread_id"])])
                    self.st["total_sent"] += 1
                    s["sent"] += 1
                    s["last_activity"] = time.time()
                    add_log(self.st, f"[Socket {self.thread_idx}] @{self.uname} Sent.", "OK")
                
                # X.py fast delay + jitter
                actual_delay = self.st["delay"] + random.uniform(0.05, 0.15)
                time.sleep(actual_delay)
                
            except (RateLimitError, PleaseWaitFewMinutes, FeedbackRequired) as e:
                # THE 30 SECOND WAIT (to prevent hard ban)
                add_log(self.st, f"[Socket {self.thread_idx}] @{self.uname} Rate Limit. Cooling 30s.", "ERR")
                s["cooldown_until"] = time.time() + 30
            except Exception as e:
                # Reconnect on network drop
                time.sleep(1)
                try:
                    self.client = build_client(s["sid"], self.st["proxy"])
                    self.client.login_by_sessionid(s["sid"])
                except:
                    time.sleep(3)

def run_fortress(st, uname, gen):
    # Spawn 10 parallel sockets per account
    for i in range(SOCKET_POOL):
        thread = SpamThread(st, uname, i, gen)
        thread.start()
        time.sleep(0.2) # Stagger connection

# ─────────────────────── WATCHDOG ─────────────────────
def watchdog_loop(st):
    while st["running"]:
        time.sleep(5)
        if not st["running"]: break
        
        now = time.time()
        for uname, s in list(st["sessions"].items()):
            if now - s.get("last_activity", now) > 40:
                s["wdt_saves"] += 1
                st["wdt_saves"] += 1
                add_log(st, f"🐕 Watchdog: @{uname} frozen. Rebooting Fortress...", "WARN")
                s["generation"] = s.get("generation", 0) + 1
                s["last_activity"] = time.time()
                run_fortress(st, uname, s["generation"])

# ─────────────────────── FLASK ROUTES ────────────────────────
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        if request.form.get('key') == ACCESS_KEY:
            session['logged_in'] = True
            return redirect(url_for('index'))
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
def get_api_state():
    st = get_state()
    safe_sessions = {k: {"sent": v["sent"], "wdt_saves": v["wdt_saves"]} for k, v in st["sessions"].items()}
    return jsonify({
        "sessions": safe_sessions,
        "proxy": st["proxy"],
        "target": st["target"],
        "gc_link": st["gc_link"],
        "delay": st["delay"],
        "payload": st["payload"],
        "nc_payload": st["nc_payload"],
        "running": st["running"],
        "total_sent": st["total_sent"],
        "wdt_saves": st["wdt_saves"],
        "logs": st["logs"]
    })

@app.route('/api/add_session', methods=['POST'])
@login_required
def add_session():
    st = get_state()
    sid = request.json.get("session_id", "").strip()
    if not sid: return jsonify({"success": False, "error": "Empty session"})
    
    try:
        cl = build_client(sid, st["proxy"])
        cl.login_by_sessionid(sid)
        uname = cl.account_info().username
        
        if uname in st["sessions"]:
            return jsonify({"success": False, "error": "Session already added"})
            
        st["sessions"][uname] = {
            "sid": sid, "sent": 0, "wdt_saves": 0, 
            "last_activity": time.time(), "cooldown_until": 0, "generation": 0
        }
        add_log(st, f"Added session @{uname}", "OK")
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": f"Login Failed: {str(e)[:60]}"})

@app.route('/api/remove_session', methods=['POST'])
@login_required
def remove_session():
    st = get_state()
    uname = request.json.get("username")
    if uname in st["sessions"]:
        del st["sessions"][uname]
        add_log(st, f"Removed session @{uname}", "WARN")
    return jsonify({"success": True})

@app.route('/api/save_config', methods=['POST'])
@login_required
def save_config():
    st = get_state()
    data = request.json
    st["proxy"] = data.get("proxy", "")
    st["target"] = data.get("target", "")
    st["gc_link"] = data.get("gc_link", "")
    st["delay"] = float(data.get("delay", FAST_DELAY))
    st["payload"] = data.get("payload", DEFAULT_PAYLOAD)
    st["nc_payload"] = data.get("nc_payload", DEFAULT_NC_PAYLOAD)
    
    m = re.search(r"(\d{15,})", st["gc_link"])
    if m: st["thread_id"] = m.group(1)
    else: st["thread_id"] = ""
    
    return jsonify({"success": True})

@app.route('/api/toggle', methods=['POST'])
@login_required
def toggle():
    st = get_state()
    data = request.json
    
    if data.get("running"):
        if not st["sessions"]: return jsonify({"success": False, "error": "No sessions added"})
        if not st["target"] or not st["thread_id"]: return jsonify({"success": False, "error": "Config missing"})
        
        st["running"] = True
        add_log(st, f"FORTRESS ENGINE STARTED ({SOCKET_POOL} Sockets/Account)", "OK")
        
        threading.Thread(target=watchdog_loop, args=(st,), daemon=True).start()
        
        for uname, s in st["sessions"].items():
            s["generation"] = s.get("generation", 0) + 1
            s["last_activity"] = time.time()
            run_fortress(st, uname, s["generation"])
    else:
        st["running"] = False
        add_log(st, "Fortress Engine Stopped", "ERR")
        
    return jsonify({"success": True})

@app.route('/api/clear_logs', methods=['POST'])
@login_required
def clear_logs():
    st = get_state()
    st["logs"] = []
    return jsonify({"success": True})

# ─────────────────────── LOGIN TEMPLATE ───────────────────────
LOGIN_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>REXI FORTRESS LOGIN</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link href="https://fonts.googleapis.com/css2?family=Rajdhani:wght@500;700&display=swap" rel="stylesheet">
    <style> 
        body { font-family: 'Rajdhani', sans-serif; background-color: #050505; color: #fff; overflow: hidden; }
        .grid-bg { background-image: linear-gradient(#111 1px, transparent 1px), linear-gradient(90deg, #111 1px, transparent 1px); background-size: 30px 30px; }
        .glow { box-shadow: 0 0 20px rgba(255, 0, 0, 0.2); }
    </style>
</head>
<body class="flex items-center justify-center h-screen grid-bg">
    <div class="bg-[#0a0a0a] p-8 rounded-2xl border border-red-900/30 glow w-full max-w-sm z-10 relative">
        <div class="flex justify-center mb-6">
            <div class="w-16 h-16 bg-red-600/10 border border-red-500/50 rounded-xl flex items-center justify-center text-red-500 text-3xl shadow-[0_0_15px_rgba(239,68,68,0.5)]">
                <svg class="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z"></path></svg>
            </div>
        </div>
        <h1 class="text-2xl font-bold text-center tracking-widest text-red-500 mb-2 uppercase">Restricted Access</h1>
        <p class="text-xs text-center text-slate-500 mb-6 font-mono">Enter Key to Initialize</p>
        
        {% if error %}
        <div class="bg-red-900/20 text-red-500 text-xs p-3 rounded-lg mb-4 text-center border border-red-900/50 font-mono">{{ error }}</div>
        {% endif %}
        
        <form method="POST" id="loginForm">
            <input type="password" name="key" placeholder="ACCESS KEY" class="w-full bg-[#111] border border-slate-800 rounded-lg p-3 text-red-400 mb-4 text-sm focus:outline-none focus:border-red-500 transition font-mono tracking-widest text-center" required>
            <button type="submit" class="w-full bg-red-600 text-white font-bold py-3 rounded-lg hover:bg-red-500 transition shadow-[0_0_15px_rgba(239,68,68,0.4)] tracking-wider">VERIFY</button>
        </form>
    </div>
</body>
</html>
"""

# ─────────────────────── DASHBOARD TEMPLATE ───────────────────────
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>REXI FORTRESS</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link href="https://fonts.googleapis.com/css2?family=Rajdhani:wght@500;600;700&family=Fira+Code:wght@400;500&display=swap" rel="stylesheet">
    <style>
        body { font-family: 'Rajdhani', sans-serif; background-color: #050505; color: #e2e8f0; }
        .font-mono { font-family: 'Fira Code', monospace; }
        .grid-bg { background-image: linear-gradient(#111 1px, transparent 1px), linear-gradient(90deg, #111 1px, transparent 1px); background-size: 40px 40px; }
        .glass { background: rgba(15, 15, 15, 0.8); backdrop-filter: blur(10px); border: 1px solid #222; }
        .neon-text { text-shadow: 0 0 10px rgba(239, 68, 68, 0.5); }
        .neon-border { box-shadow: 0 0 15px rgba(239, 68, 68, 0.2); border-color: rgba(239, 68, 68, 0.4); }
        
        .input-field { width: 100%; background: #0a0a0a; border: 1px solid #333; border-radius: 6px; padding: 10px 14px; color: #ef4444; font-size: 13px; transition: all 0.2s; font-family: 'Fira Code', monospace; }
        .input-field:focus { outline: none; border-color: #ef4444; box-shadow: 0 0 10px rgba(239, 68, 68, 0.2); }
        
        .btn-primary { background: #dc2626; color: white; padding: 10px 18px; border-radius: 6px; font-weight: 700; font-size: 13px; transition: all 0.2s; box-shadow: 0 0 10px rgba(220, 38, 38, 0.4); text-transform: uppercase; letter-spacing: 1px;}
        .btn-primary:hover { background: #ef4444; transform: translateY(-1px); box-shadow: 0 0 15px rgba(239, 68, 68, 0.6); }
        
        .switch { position: relative; display: inline-block; width: 60px; height: 32px; }
        .switch input { opacity: 0; width: 0; height: 0; }
        .slider { position: absolute; cursor: pointer; top: 0; left: 0; right: 0; bottom: 0; background-color: #222; transition: .3s; border-radius: 34px; border: 1px solid #333; }
        .slider:before { position: absolute; content: ""; height: 24px; width: 24px; left: 4px; bottom: 3px; background-color: #555; transition: .3s; border-radius: 50%; }
        input:checked + .slider { background-color: #dc2626; border-color: #ef4444; box-shadow: 0 0 15px rgba(239, 68, 68, 0.6); }
        input:checked + .slider:before { transform: translateX(28px); background-color: white; }
        
        .log-entry { animation: slideIn 0.2s ease-out; }
        @keyframes slideIn { from { opacity: 0; transform: translateX(-10px); } to { opacity: 1; transform: translateX(0); } }
        ::-webkit-scrollbar { width: 6px; }
        ::-webkit-scrollbar-track { background: #050505; }
        ::-webkit-scrollbar-thumb { background: #333; border-radius: 3px; }
        ::-webkit-scrollbar-thumb:hover { background: #ef4444; }
    </style>
</head>
<body class="p-4 md:p-8 min-h-screen pb-20 grid-bg">
    <div class="max-w-5xl mx-auto space-y-6 relative z-10">

        <!-- Header -->
        <div class="flex justify-between items-end border-b border-gray-800 pb-4 mb-2">
            <div>
                <h1 class="text-3xl font-bold text-white tracking-widest uppercase flex items-center gap-3 neon-text">
                    <svg class="w-8 h-8 text-red-500" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"></path></svg>
                    Rexi Fortress <span class="text-[10px] bg-red-900/30 text-red-500 border border-red-900 px-2 py-0.5 rounded font-mono">v5.0</span>
                </h1>
                <p class="text-sm text-gray-500 mt-1 font-mono tracking-wider">Multi-Socket Anti-Ban Engine</p>
            </div>
            <a href="/logout" class="text-xs font-mono text-gray-500 hover:text-red-500 transition border border-gray-800 px-4 py-2 rounded-lg bg-black/50 hover:border-red-900">
                DISCONNECT
            </a>
        </div>

        <!-- Stats -->
        <div class="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div class="glass rounded-xl p-5 border-l-4 border-l-red-500">
                <div class="text-gray-500 text-[11px] font-mono tracking-wider mb-1">TOTAL DISPATCHED</div>
                <div id="stat_total" class="text-3xl font-bold text-white">0</div>
            </div>
            <div class="glass rounded-xl p-5 border-l-4 border-l-emerald-500">
                <div class="text-gray-500 text-[11px] font-mono tracking-wider mb-1">LIVE ACCOUNTS</div>
                <div id="stat_live" class="text-3xl font-bold text-white">0/0</div>
            </div>
            <div class="glass rounded-xl p-5 border-l-4 border-l-amber-500">
                <div class="text-gray-500 text-[11px] font-mono tracking-wider mb-1">WATCHDOG SAVES</div>
                <div id="stat_wdt" class="text-3xl font-bold text-white">0</div>
            </div>
            <div class="glass rounded-xl p-5 border-l-4 border-l-purple-500">
                <div class="text-gray-500 text-[11px] font-mono tracking-wider mb-1">SOCKETS</div>
                <div class="text-3xl font-bold text-white">10<span class="text-sm text-gray-600">/acc</span></div>
            </div>
        </div>

        <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
            <!-- Sessions -->
            <div class="glass rounded-xl p-6 flex flex-col neon-border">
                <div class="flex items-center gap-2 mb-4">
                    <svg class="w-5 h-5 text-red-500" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4.354a4 4 0 110 5.292M15 21H3v-1a6 6 0 0112 0v1zm0 0h6v-1a6 6 0 00-9-5.197M13 7a4 4 0 11-8 0 4 4 0 018 0z"></path></svg>
                    <h2 class="font-bold text-white text-sm uppercase tracking-widest">Target Sessions</h2>
                </div>
                <div class="flex gap-2 mb-4">
                    <input type="text" id="session_input" class="input-field" placeholder="Paste sessionid...">
                    <button onclick="addSession()" class="btn-primary flex-shrink-0">Add</button>
                </div>
                <div id="session_list" class="space-y-2 overflow-y-auto max-h-48 pr-1 font-mono text-xs"></div>
            </div>

            <!-- Config -->
            <div class="glass rounded-xl p-6">
                <div class="flex items-center gap-2 mb-4">
                    <svg class="w-5 h-5 text-red-500" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z"></path><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"></path></svg>
                    <h2 class="font-bold text-white text-sm uppercase tracking-widest">Engine Config</h2>
                </div>
                <div class="space-y-3">
                    <div>
                        <label class="block text-[11px] font-mono text-gray-500 uppercase tracking-wider mb-1">Proxy URL</label>
                        <input type="text" id="cfg_proxy" class="input-field" placeholder="http://user:pass@ip:port" onchange="saveConfig()">
                    </div>
                    <div class="grid grid-cols-2 gap-3">
                        <div>
                            <label class="block text-[11px] font-mono text-gray-500 uppercase tracking-wider mb-1">Target Name</label>
                            <input type="text" id="cfg_target" class="input-field" placeholder="TEST" onchange="saveConfig()">
                        </div>
                        <div>
                            <label class="block text-[11px] font-mono text-gray-500 uppercase tracking-wider mb-1">Spam Delay (Sec)</label>
                            <input type="number" id="cfg_delay" step="0.1" class="input-field" onchange="saveConfig()">
                        </div>
                    </div>
                    <div>
                        <label class="block text-[11px] font-mono text-gray-500 uppercase tracking-wider mb-1">GC Link / Thread ID</label>
                        <input type="text" id="cfg_gc" class="input-field" placeholder="https://www.instagram.com/direct/t/..." onchange="saveConfig()">
                    </div>
                </div>
            </div>
        </div>

        <!-- Payload Studio -->
        <div class="glass rounded-xl p-6 neon-border">
            <div class="flex justify-between items-center mb-4">
                <div class="flex items-center gap-2">
                    <svg class="w-5 h-5 text-red-500" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4"></path></svg>
                    <h2 class="font-bold text-white text-sm uppercase tracking-widest">Payload Studio</h2>
                </div>
            </div>
            
            <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-3">
                <div>
                    <label class="block text-[11px] font-mono text-gray-500 uppercase tracking-wider mb-1">Main Spam Payload</label>
                    <textarea id="cfg_payload" class="input-field h-32 resize-y" onchange="saveConfig()"></textarea>
                </div>
                <div>
                    <label class="block text-[11px] font-mono text-gray-500 uppercase tracking-wider mb-1">NC Payload (Name Change)</label>
                    <textarea id="cfg_nc_payload" class="input-field h-32 resize-y" onchange="saveConfig()"></textarea>
                </div>
            </div>

            <div class="flex justify-between items-center mt-2">
                <div class="text-xs font-mono text-gray-500">
                    Vars: <span class="text-red-400">{hater}</span> , <span class="text-red-400">{e1}</span>
                </div>
                <button onclick="saveConfig()" class="btn-primary text-xs py-2">Save Payloads</button>
            </div>
        </div>

        <!-- Dispatch Engine -->
        <div class="glass rounded-xl p-6 flex items-center justify-between border-gray-800">
            <div class="flex items-center gap-4">
                <div id="engine_icon_wrap" class="w-14 h-14 rounded-full bg-gray-900 border border-gray-700 flex items-center justify-center text-gray-500 transition-all duration-300">
                    <svg class="w-7 h-7" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"></path></svg>
                </div>
                <div>
                    <h2 class="font-bold text-white text-xl uppercase tracking-widest">Dispatch Engine</h2>
                    <p class="text-xs text-gray-500 font-mono mt-1">10 Threads / Account • 0.1s Speed</p>
                </div>
            </div>
            <div class="flex items-center gap-4">
                <span id="engine_status" class="text-sm font-bold text-gray-500 tracking-widest font-mono">STANDBY</span>
                <label class="switch">
                    <input type="checkbox" id="engine_toggle" onchange="toggleEngine()">
                    <span class="slider"></span>
                </label>
            </div>
        </div>

        <!-- Live Logs -->
        <div class="glass rounded-xl overflow-hidden border-gray-800">
            <div class="p-3 bg-[#0a0a0a] flex flex-wrap gap-2 justify-between items-center border-b border-gray-800">
                <div class="flex items-center gap-2 font-bold text-white text-xs uppercase tracking-widest pl-2">
                    <div class="w-2 h-2 rounded-full bg-red-500 animate-pulse"></div> Live Logs
                </div>
                <button onclick="clearLogs()" class="px-3 py-1.5 border border-gray-700 bg-gray-900 rounded hover:bg-gray-800 text-gray-400 font-mono text-[10px] transition">CLEAR</button>
            </div>
            <div id="log_container" class="p-4 space-y-1.5 h-64 overflow-y-auto bg-black text-[11px] font-mono"></div>
        </div>

        <div class="text-center text-[10px] font-mono text-gray-600 tracking-widest mt-8 pb-4">
            © 2026 REXI FORTRESS. ALL RIGHTS RESERVED.
        </div>
    </div>

    <script>
        // Sound Engine
        const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        function playSound(type) {
            if (audioCtx.state === 'suspended') audioCtx.resume();
            const osc = audioCtx.createOscillator();
            const gain = audioCtx.createGain();
            
            if (type === 'click') {
                osc.type = 'sine'; osc.frequency.setValueAtTime(800, audioCtx.currentTime);
                osc.frequency.exponentialRampToValueAtTime(300, audioCtx.currentTime + 0.05);
                gain.gain.setValueAtTime(0.05, audioCtx.currentTime);
                gain.gain.exponentialRampToValueAtTime(0.01, audioCtx.currentTime + 0.05);
            } else if (type === 'start') {
                osc.type = 'sawtooth'; osc.frequency.setValueAtTime(200, audioCtx.currentTime);
                osc.frequency.exponentialRampToValueAtTime(800, audioCtx.currentTime + 0.2);
                gain.gain.setValueAtTime(0.1, audioCtx.currentTime);
                gain.gain.linearRampToValueAtTime(0, audioCtx.currentTime + 0.3);
            } else if (type === 'stop') {
                osc.type = 'sawtooth'; osc.frequency.setValueAtTime(800, audioCtx.currentTime);
                osc.frequency.exponentialRampToValueAtTime(200, audioCtx.currentTime + 0.3);
                gain.gain.setValueAtTime(0.1, audioCtx.currentTime);
                gain.gain.linearRampToValueAtTime(0, audioCtx.currentTime + 0.4);
            }
            osc.connect(gain); gain.connect(audioCtx.destination);
            osc.start(); osc.stop(audioCtx.currentTime + 0.5);
        }

        document.addEventListener('click', (e) => {
            if (e.target.tagName === 'BUTTON' || e.target.closest('button')) playSound('click');
        });

        let allLogs = [];

        function updateUI(data) {
            document.getElementById('stat_total').innerText = data.total_sent;
            document.getElementById('stat_wdt').innerText = data.wdt_saves;
            
            const live = Object.keys(data.sessions).length;
            document.getElementById('stat_live').innerText = `${live}/${live}`;
            
            const toggle = document.getElementById('engine_toggle');
            const st = document.getElementById('engine_status');
            const iconWrap = document.getElementById('engine_icon_wrap');
            
            if (data.running && !toggle.checked) toggle.checked = true;
            if (!data.running && toggle.checked) toggle.checked = false;

            if(data.running) {
                st.innerText = "ACTIVE"; st.className = "text-sm font-bold text-red-500 tracking-widest font-mono neon-text";
                iconWrap.className = "w-14 h-14 rounded-full bg-red-600/10 border border-red-500/50 flex items-center justify-center text-red-500 transition-all duration-300 shadow-[0_0_20px_rgba(239,68,68,0.4)]";
            } else {
                st.innerText = "STANDBY"; st.className = "text-sm font-bold text-gray-500 tracking-widest font-mono";
                iconWrap.className = "w-14 h-14 rounded-full bg-gray-900 border border-gray-700 flex items-center justify-center text-gray-500 transition-all duration-300";
            }
            
            if(document.activeElement !== document.getElementById('cfg_proxy')) document.getElementById('cfg_proxy').value = data.proxy;
            if(document.activeElement !== document.getElementById('cfg_target')) document.getElementById('cfg_target').value = data.target;
            if(document.activeElement !== document.getElementById('cfg_gc')) document.getElementById('cfg_gc').value = data.gc_link;
            if(document.activeElement !== document.getElementById('cfg_delay')) document.getElementById('cfg_delay').value = data.delay;
            if(document.activeElement !== document.getElementById('cfg_payload')) document.getElementById('cfg_payload').value = data.payload;
            if(document.activeElement !== document.getElementById('cfg_nc_payload')) document.getElementById('cfg_nc_payload').value = data.nc_payload;
            
            const sList = document.getElementById('session_list');
            sList.innerHTML = '';
            for(const [uname, sData] of Object.entries(data.sessions)) {
                sList.innerHTML += `
                    <div class="flex items-center justify-between p-2 border border-gray-800 rounded bg-[#0a0a0a]">
                        <div>
                            <div class="font-bold text-red-400">@${uname}</div>
                            <div class="text-[10px] text-gray-500">${sData.sent} sent • ${sData.wdt_saves} saves</div>
                        </div>
                        <button onclick="removeSession('${uname}')" class="text-gray-600 hover:text-red-500 font-bold px-2">X</button>
                    </div>`;
            }
            
            allLogs = data.logs;
            renderLogs();
        }

        function renderLogs() {
            const container = document.getElementById('log_container');
            container.innerHTML = '';
            allLogs.forEach(log => {
                let color = "text-gray-400";
                if(log.type === 'OK') color = "text-emerald-400";
                if(log.type === 'WARN') color = "text-amber-400";
                if(log.type === 'ERR') color = "text-red-500";
                
                container.innerHTML += `
                    <div class="log-entry flex gap-3 py-0.5 border-b border-gray-900/50">
                        <span class="text-gray-600">[${log.time}]</span>
                        <span class="${color} font-bold w-10">${log.type}</span>
                        <span class="text-gray-300">${log.msg}</span>
                    </div>
                `;
            });
        }

        function saveConfig() {
            const payload = {
                proxy: document.getElementById('cfg_proxy').value,
                target: document.getElementById('cfg_target').value,
                gc_link: document.getElementById('cfg_gc').value,
                delay: document.getElementById('cfg_delay').value,
                payload: document.getElementById('cfg_payload').value,
                nc_payload: document.getElementById('cfg_nc_payload').value
            };
            
            fetch('/api/save_config', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify(payload)
            });
        }

        function addSession() {
            const val = document.getElementById('session_input').value.trim();
            if(!val) return;
            document.getElementById('session_input').value = 'Authenticating...';
            fetch('/api/add_session', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({session_id: val})
            }).then(r => r.json()).then(res => {
                document.getElementById('session_input').value = '';
                if(!res.success) alert(res.error);
            });
        }

        function removeSession(username) {
            fetch('/api/remove_session', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({username: username})
            });
        }

        function toggleEngine() {
            const isRunning = document.getElementById('engine_toggle').checked;
            if(isRunning) playSound('start'); else playSound('stop');
            
            fetch('/api/toggle', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({running: isRunning})
            }).then(r => r.json()).then(res => {
                if(!res.success) {
                    alert(res.error);
                    document.getElementById('engine_toggle').checked = !isRunning;
                }
            });
        }

        function clearLogs() {
            fetch('/api/clear_logs', {method: 'POST'}).then(() => { allLogs = []; renderLogs(); });
        }

        setInterval(() => {
            fetch('/api/state').then(r => r.json()).then(updateUI);
        }, 1000);
        fetch('/api/state').then(r => r.json()).then(updateUI);
    </script>
</body>
</html>
"""

if __name__ == "__main__":
    print("[+] REXI FORTRESS BOOTING...")
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)
