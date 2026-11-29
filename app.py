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
            "delay": 5.0, 
            "payload": DEFAULT_PAYLOAD,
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
    # Injects invisible zero-width characters to bypass text matching AI
    chars = list(text)
    for _ in range(random.randint(5, 12)):
        chars.insert(random.randint(0, len(chars)-1), random.choice(['\u200b', '\u200c', '\u200d', '\u2060']))
    return "".join(chars)

# ─────────────────────── DEVICE SPOOFING ──────────────────────
DEVICES = [
    ("Xiaomi", "M2101K6G", "sweet", 31, "12", 440, "1080x2260"),
    ("samsung", "SM-A528B", "a52sxq", 33, "13", 420, "1080x2400"),
    ("OnePlus", "LE2101", "oneplusrt", 31, "12", 480, "1080x2260"),
    ("Google", "Pixel 6", "oriole", 33, "13", 420, "1080x2400"),
    ("realme", "RMX3360", "ree6942", 31, "12", 440, "1080x2400"),
]

def build_client(sessionid, proxy=None):
    cl = Client()
    if proxy and proxy.strip():
        if not proxy.startswith("http"):
            proxy = "http://" + proxy
        cl.set_proxy(proxy)
    rng = random.Random(hashlib.sha256(sessionid.encode() + str(time.time()).encode()).hexdigest())
    m, model, dev, av, ar, dpi, res = rng.choice(DEVICES)
    cl.set_device({"manufacturer": m, "model": model, "device": dev, "android_version": av, "android_release": ar, "dpi": f"{dpi}dpi", "resolution": res})
    cl.set_locale("en_US")
    return cl

# ─────────────────────── TRUE 24/7 WATCHDOG ─────────────────────
def watchdog_loop(st):
    while st["running"]:
        time.sleep(5)
        if not st["running"]: break
        
        now = time.time()
        for uname, s in list(st["sessions"].items()):
            # If the account is currently in a cooldown, skip watchdog check
            if now < s.get("cooldown_until", 0):
                s["last_activity"] = now # Reset timer so watchdog doesn't trigger
                continue
                
            # If no activity for 40 seconds (thread likely frozen)
            if now - s.get("last_activity", now) > 40:
                s["wdt_saves"] += 1
                st["wdt_saves"] += 1
                add_log(st, f"🐕 Watchdog: @{uname} frozen. Restarting...", "WARN")
                
                # Bump generation to kill the old frozen thread
                s["generation"] = s.get("generation", 0) + 1
                
                try:
                    # Rebuild client and reconnect
                    new_cl = build_client(s["sid"], st["proxy"])
                    new_cl.login_by_sessionid(s["sid"])
                    s["client"] = new_cl
                    s["last_activity"] = time.time()
                    add_log(st, f"✅ Watchdog: @{uname} revived.", "OK")
                    
                    # Start new worker
                    threading.Thread(target=account_worker, args=(st, uname, s["generation"]), daemon=True).start()
                except Exception as e:
                    add_log(st, f"❌ Watchdog failed to revive @{uname}", "ERR")

# ─────────────────────── STEALTH WORKER ─────────────────────
def account_worker(st, uname, gen):
    fail_count = 0
    
    while st["running"] and st["sessions"].get(uname, {}).get("generation") == gen:
        s = st["sessions"][uname]
        now = time.time()
        
        # If in cooldown, sleep
        if now < s.get("cooldown_until", 0):
            time.sleep(1)
            continue
            
        # If not time to send yet, sleep
        if now < s.get("next_send", 0):
            time.sleep(0.5)
            continue
            
        try:
            emoji = random.choice(FLAG_EMOJIS)
            
            # 1. Generate Payload & Inject Invisible Hash Breakers
            raw_msg = st["payload"].replace("{hater}", st["target"]).replace("{e1}", emoji)
            msg = obfuscate_text(raw_msg)
            
            # 2. Simulate Human Behavior (Mark as seen, wait, then send)
            if random.random() < 0.6:
                try:
                    s["client"].direct_send(" ", thread_ids=[int(st["thread_id"])], action='seen')
                    time.sleep(random.uniform(1.0, 2.5)) # Simulate typing time
                except Exception:
                    pass
            
            # 3. Send Message
            s["client"].direct_send(msg, thread_ids=[int(st["thread_id"])])
            
            st["total_sent"] += 1
            s["sent"] += 1
            s["last_activity"] = time.time()
            
            # 4. Apply User Delay + Random Jitter
            actual_delay = st["delay"] + random.uniform(0.5, 2.5)
            s["next_send"] = time.time() + actual_delay
            
            add_log(st, f"@{uname} sent payload. Next in {actual_delay:.1f}s.", "OK")
            fail_count = 0
            
            # 5. Occasional NC (Name Change)
            if random.random() < 0.1: 
                nc_emoji = random.choice(FLAG_EMOJIS)
                nc_title = f"{st['target']} तेरी बहन की चूत || {nc_emoji} ||"
                add_log(st, f"@{uname} NC Lock Reconnecting...", "WARN")
                try:
                    s["client"].direct_thread_update_title(int(st["thread_id"]), nc_title)
                    add_log(st, f"@{uname} NC SUCCESS", "OK")
                except Exception:
                    add_log(st, f"@{uname} NC Failed.", "WARN")
            
        except RateLimitError:
            fail_count += 1
            cooldown = min(60 * fail_count, 600) 
            add_log(st, f"@{uname} Rate Limit. Cooling {cooldown}s.", "WARN")
            s["cooldown_until"] = time.time() + cooldown
            s["last_activity"] = time.time()
        except (PleaseWaitFewMinutes, FeedbackRequired):
            fail_count += 1
            # HARD REST: If Instagram restricts the account, sleep for 15 minutes
            cooldown = 900 
            add_log(st, f"@{uname} FLAGGED (item_ack). Forcing 15-min rest.", "ERR")
            s["cooldown_until"] = time.time() + cooldown
            s["last_activity"] = time.time()
        except Exception as e:
            err_msg = str(e)
            if "item_ack" in err_msg or "We're sorry" in err_msg:
                add_log(st, f"@{uname} Action Blocked. Forcing 15-min rest.", "ERR")
                s["cooldown_until"] = time.time() + 900
                s["last_activity"] = time.time()
            else:
                fail_count += 1
                if fail_count > 3:
                    add_log(st, f"@{uname} Network Error. Pausing 60s.", "ERR")
                    s["cooldown_until"] = time.time() + 60
                    s["last_activity"] = time.time()
                    fail_count = 0
                time.sleep(2)

    add_log(st, f"Worker for @{uname} stopped.", "WARN")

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
        "running": st["running"],
        "total_sent": st["total_sent"],
        "wdt_saves": st["wdt_saves"],
        "logs": st["logs"]
    })

@app.route('/api/test_proxy', methods=['POST'])
@login_required
def test_proxy():
    st = get_state()
    proxy = request.json.get("proxy", "").strip()
    if not proxy:
        return jsonify({"success": True, "msg": "No proxy to test."})
        
    if not proxy.startswith("http"):
        proxy = "http://" + proxy
        
    try:
        r = requests.get("http://api.ipify.org", proxies={"http": proxy, "https": proxy}, timeout=10)
        return jsonify({"success": True, "msg": f"Proxy works! Server IP is {r.text}"})
    except Exception as e:
        return jsonify({"success": False, "error": f"Proxy is DEAD from server: {str(e)[:50]}"})

@app.route('/api/add_session', methods=['POST'])
@login_required
def add_session():
    st = get_state()
    sid = request.json.get("session_id", "").strip()
    if not sid: return jsonify({"success": False, "error": "Empty session"})
    
    try:
        cl = build_client(sid, st["proxy"])
        cl.login_by_sessionid(sid)
        info = cl.account_info()
        uname = info.username
        
        if uname in st["sessions"]:
            return jsonify({"success": False, "error": "Session already added"})
            
        st["sessions"][uname] = {
            "client": cl, "sid": sid, "sent": 0, "wdt_saves": 0, 
            "next_send": 0, "last_activity": time.time(), "cooldown_until": 0, "generation": 0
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
    st["delay"] = float(data.get("delay", 5.0))
    st["payload"] = data.get("payload", DEFAULT_PAYLOAD)
    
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
        add_log(st, "Spam Engine Started (24/7 Mode)", "OK")
        
        # Start the master watchdog thread
        threading.Thread(target=watchdog_loop, args=(st,), daemon=True).start()
        
        # Start individual workers
        for uname, s in st["sessions"].items():
            s["generation"] = s.get("generation", 0) + 1
            s["last_activity"] = time.time()
            threading.Thread(target=account_worker, args=(st, uname, s["generation"]), daemon=True).start()
    else:
        st["running"] = False
        add_log(st, "Spam Engine Stopped", "ERR")
        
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
    <title>Rexi Login</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
    <style> 
        body { font-family: 'Inter', sans-serif; background-color: #f8fafc; } 
        .card { box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.05), 0 8px 10px -6px rgba(0, 0, 0, 0.01); }
    </style>
</head>
<body class="flex items-center justify-center h-screen">
    <div class="card bg-white p-8 rounded-2xl border border-slate-200 w-full max-w-sm">
        <div class="flex justify-center mb-6">
            <div class="w-12 h-12 bg-slate-900 rounded-xl flex items-center justify-center text-white text-2xl shadow-lg">
                <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"></path></svg>
            </div>
        </div>
        <h1 class="text-xl font-bold text-center text-slate-900 mb-2">Restricted Access</h1>
        <p class="text-xs text-center text-slate-500 mb-6">Enter the secret key to access the panel.</p>
        
        {% if error %}
        <div class="bg-red-50 text-red-600 text-xs p-3 rounded-lg mb-4 text-center border border-red-200 font-medium">{{ error }}</div>
        {% endif %}
        
        <form method="POST" id="loginForm">
            <input type="password" name="key" placeholder="Enter Access Key" class="w-full bg-slate-50 border border-slate-300 rounded-lg p-3 text-slate-900 mb-4 text-sm focus:outline-none focus:border-slate-900 transition" required>
            <button type="submit" class="w-full bg-slate-900 text-white font-semibold py-3 rounded-lg hover:bg-slate-800 transition shadow-md">Verify & Login</button>
        </form>
    </div>

    <script>
        const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        function playClick() {
            if (audioCtx.state === 'suspended') audioCtx.resume();
            const osc = audioCtx.createOscillator();
            const gain = audioCtx.createGain();
            osc.type = 'sine';
            osc.frequency.setValueAtTime(1000, audioCtx.currentTime);
            osc.frequency.exponentialRampToValueAtTime(400, audioCtx.currentTime + 0.05);
            gain.gain.setValueAtTime(0.1, audioCtx.currentTime);
            gain.gain.exponentialRampToValueAtTime(0.01, audioCtx.currentTime + 0.05);
            osc.connect(gain);
            gain.connect(audioCtx.destination);
            osc.start();
            osc.stop(audioCtx.currentTime + 0.05);
        }
        document.getElementById('loginForm').addEventListener('submit', playClick);
    </script>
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
    <title>Rexi Dashboard</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
    <style>
        body { font-family: 'Inter', sans-serif; background-color: #f8fafc; color: #0f172a; }
        .card { background: white; border-radius: 16px; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.02), 0 2px 4px -1px rgba(0, 0, 0, 0.02); border: 1px solid #e2e8f0; transition: transform 0.2s, box-shadow 0.2s; }
        .card:hover { box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.05); }
        .input-field { width: 100%; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 10px 14px; color: #0f172a; font-size: 13px; transition: all 0.2s; }
        .input-field:focus { outline: none; border-color: #0f172a; box-shadow: 0 0 0 3px rgba(15, 23, 42, 0.1); background: #fff;}
        .btn-primary { background: #0f172a; color: white; padding: 10px 18px; border-radius: 8px; font-weight: 600; font-size: 13px; transition: all 0.2s; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
        .btn-primary:hover { background: #1e293b; transform: translateY(-1px); }
        .btn-primary:active { transform: translateY(0); }
        .badge { padding: 3px 6px; border-radius: 4px; font-size: 10px; font-weight: 700; letter-spacing: 0.5px; text-transform: uppercase;}
        .badge-ok { background: #dcfce7; color: #166534; }
        .badge-err { background: #fee2e2; color: #991b1b; }
        .badge-warn { background: #fef3c7; color: #92400e; }
        .switch { position: relative; display: inline-block; width: 50px; height: 28px; }
        .switch input { opacity: 0; width: 0; height: 0; }
        .slider { position: absolute; cursor: pointer; top: 0; left: 0; right: 0; bottom: 0; background-color: #cbd5e1; transition: .3s; border-radius: 34px; }
        .slider:before { position: absolute; content: ""; height: 20px; width: 20px; left: 4px; bottom: 4px; background-color: white; transition: .3s; border-radius: 50%; box-shadow: 0 2px 4px rgba(0,0,0,0.2); }
        input:checked + .slider { background-color: #10b981; }
        input:checked + .slider:before { transform: translateX(22px); }
        
        @keyframes slideIn { from { opacity: 0; transform: translateY(-5px); } to { opacity: 1; transform: translateY(0); } }
        .log-entry { animation: slideIn 0.2s ease-out; }
    </style>
</head>
<body class="p-4 md:p-8 min-h-screen pb-20">
    <div class="max-w-4xl mx-auto space-y-6">

        <!-- Header -->
        <div class="flex justify-between items-end border-b border-slate-200 pb-4 mb-2">
            <div>
                <h1 class="text-2xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
                    Rexi Panel <span class="text-[10px] bg-slate-900 text-white px-2 py-0.5 rounded-md font-mono">v4.0</span>
                </h1>
                <p class="text-sm text-slate-500 mt-1">24/7 Watchdog & Anti-Ban Engine</p>
            </div>
            <a href="/logout" class="text-xs font-semibold text-slate-500 hover:text-red-600 transition flex items-center gap-1 bg-white border border-slate-200 px-3 py-1.5 rounded-lg shadow-sm">
                <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1"></path></svg>
                Logout
            </a>
        </div>

        <!-- Stats -->
        <div class="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div class="card p-5 border-l-4 border-l-blue-500">
                <div class="text-slate-500 text-[11px] font-bold uppercase tracking-wider mb-1">Total Dispatched</div>
                <div id="stat_total" class="text-2xl font-black text-slate-900">0</div>
            </div>
            <div class="card p-5 border-l-4 border-l-emerald-500">
                <div class="text-slate-500 text-[11px] font-bold uppercase tracking-wider mb-1">Live Accounts</div>
                <div id="stat_live" class="text-2xl font-black text-slate-900">0/0</div>
            </div>
            <div class="card p-5 border-l-4 border-l-amber-500">
                <div class="text-slate-500 text-[11px] font-bold uppercase tracking-wider mb-1">Watchdog Saves</div>
                <div id="stat_wdt" class="text-2xl font-black text-slate-900">0</div>
            </div>
            <div class="card p-5 border-l-4 border-l-purple-500">
                <div class="text-slate-500 text-[11px] font-bold uppercase tracking-wider mb-1">Delay</div>
                <div id="stat_delay" class="text-2xl font-black text-slate-900">5S</div>
            </div>
        </div>

        <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
            <!-- Sessions -->
            <div class="card p-6 flex flex-col">
                <div class="flex items-center gap-2 mb-4">
                    <svg class="w-5 h-5 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4.354a4 4 0 110 5.292M15 21H3v-1a6 6 0 0112 0v1zm0 0h6v-1a6 6 0 00-9-5.197M13 7a4 4 0 11-8 0 4 4 0 018 0z"></path></svg>
                    <h2 class="font-bold text-slate-900 text-sm uppercase tracking-wide">Active Sessions</h2>
                </div>
                <div class="flex gap-2 mb-4">
                    <input type="text" id="session_input" class="input-field" placeholder="Paste sessionid...">
                    <button onclick="addSession()" class="btn-primary flex-shrink-0">Add</button>
                </div>
                <div id="session_list" class="space-y-2 overflow-y-auto max-h-48 pr-1"></div>
            </div>

            <!-- Config -->
            <div class="card p-6">
                <div class="flex items-center gap-2 mb-4">
                    <svg class="w-5 h-5 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z"></path><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"></path></svg>
                    <h2 class="font-bold text-slate-900 text-sm uppercase tracking-wide">Configuration</h2>
                </div>
                <div class="space-y-3">
                    <div>
                        <div class="flex justify-between items-center mb-1">
                            <label class="block text-[11px] font-bold text-slate-500 uppercase tracking-wider">Proxy URL</label>
                            <button onclick="testProxy()" class="text-[10px] font-bold text-blue-600 hover:text-blue-800 bg-blue-50 px-2 py-0.5 rounded transition">Test Proxy</button>
                        </div>
                        <input type="text" id="cfg_proxy" class="input-field" placeholder="Leave empty for no proxy" onchange="saveConfig()">
                    </div>
                    <div class="grid grid-cols-2 gap-3">
                        <div>
                            <label class="block text-[11px] font-bold text-slate-500 uppercase tracking-wider mb-1">Target Name</label>
                            <input type="text" id="cfg_target" class="input-field" placeholder="TEST" onchange="saveConfig()">
                        </div>
                        <div>
                            <label class="block text-[11px] font-bold text-slate-500 uppercase tracking-wider mb-1">Delay (Sec)</label>
                            <input type="number" id="cfg_delay" class="input-field" min="1" onchange="saveConfig()">
                        </div>
                    </div>
                    <div>
                        <label class="block text-[11px] font-bold text-slate-500 uppercase tracking-wider mb-1">GC Link</label>
                        <input type="text" id="cfg_gc" class="input-field" placeholder="https://www.instagram.com/direct/t/..." onchange="saveConfig()">
                    </div>
                </div>
            </div>
        </div>

        <!-- Payload Studio -->
        <div class="card p-6">
            <div class="flex justify-between items-center mb-4">
                <div class="flex items-center gap-2">
                    <svg class="w-5 h-5 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4"></path></svg>
                    <h2 class="font-bold text-slate-900 text-sm uppercase tracking-wide">Payload Studio</h2>
                </div>
                <div class="flex gap-2 items-center text-xs text-slate-500">
                    <span class="px-2 py-0.5 border rounded-md bg-slate-50 font-mono text-[10px]">{hater}</span>
                    <span class="px-2 py-0.5 border rounded-md bg-slate-50 font-mono text-[10px]">{e1}</span>
                    <span id="char_count" class="ml-2 font-mono text-[10px] text-slate-400">0 chars</span>
                </div>
            </div>
            
            <textarea id="cfg_payload" class="input-field font-mono text-xs h-48 resize-y mb-3 bg-slate-900 text-slate-300 border-slate-700" oninput="updateCharCount()" onchange="saveConfig()"></textarea>

            <div class="flex justify-between items-center">
                <button onclick="previewPayload()" class="text-xs font-semibold text-slate-500 hover:text-slate-800 transition">Preview Payload</button>
                <div class="flex gap-2">
                    <button onclick="resetPayload()" class="px-4 py-2 border rounded-lg text-xs font-semibold hover:bg-slate-50 transition text-slate-600">Reset Default</button>
                    <button onclick="saveConfig()" class="btn-primary">Save Payload</button>
                </div>
            </div>
        </div>

        <!-- Dispatch Engine -->
        <div class="card p-6 flex items-center justify-between bg-gradient-to-r from-white to-slate-50 border-slate-300">
            <div class="flex items-center gap-4">
                <div id="engine_icon_wrap" class="w-12 h-12 rounded-full bg-slate-100 flex items-center justify-center text-slate-400 transition-colors duration-300">
                    <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"></path></svg>
                </div>
                <div>
                    <h2 class="font-bold text-slate-900 text-lg">Dispatch Engine</h2>
                    <p class="text-xs text-slate-500 mt-0.5">24/7 Watchdog & Anti-Ban active.</p>
                </div>
            </div>
            <div class="flex items-center gap-4">
                <span id="engine_status" class="text-[11px] font-black text-slate-400 tracking-widest uppercase">Standby</span>
                <label class="switch">
                    <input type="checkbox" id="engine_toggle" onchange="toggleEngine()">
                    <span class="slider"></span>
                </label>
            </div>
        </div>

        <!-- Live Logs -->
        <div class="card overflow-hidden border-slate-300">
            <div class="p-3 bg-slate-50 flex flex-wrap gap-2 justify-between items-center border-b border-slate-200">
                <div class="flex items-center gap-2 font-bold text-slate-900 text-xs uppercase tracking-wide pl-2">
                    <div class="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></div> Live Logs
                </div>
                <div class="flex gap-1 text-[11px] font-bold">
                    <button onclick="setFilter('All')" class="px-3 py-1.5 bg-white border border-slate-200 shadow-sm rounded-md transition" id="f_all">All</button>
                    <button onclick="setFilter('OK')" class="px-3 py-1.5 text-slate-500 hover:bg-white hover:border-slate-200 border border-transparent rounded-md transition" id="f_OK">OK</button>
                    <button onclick="setFilter('WARN')" class="px-3 py-1.5 text-slate-500 hover:bg-white hover:border-slate-200 border border-transparent rounded-md transition" id="f_WARN">Warn</button>
                    <button onclick="setFilter('ERR')" class="px-3 py-1.5 text-slate-500 hover:bg-white hover:border-slate-200 border border-transparent rounded-md transition" id="f_ERR">Err</button>
                    <div class="w-px bg-slate-300 mx-1"></div>
                    <button onclick="clearLogs()" class="px-3 py-1.5 border border-slate-200 bg-white rounded-md hover:bg-slate-100 shadow-sm text-slate-600 transition">Clear</button>
                </div>
            </div>
            <div id="log_container" class="p-4 space-y-2 h-64 overflow-y-auto bg-[#0b1120] text-[11px] font-mono"></div>
        </div>

        <div class="text-center text-[10px] font-semibold text-slate-400 uppercase tracking-widest mt-8 pb-4">
            © 2026 Rexi. Anti-Ban Terms
        </div>
    </div>

    <script>
        const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        function playClick() {
            if (audioCtx.state === 'suspended') audioCtx.resume();
            const osc = audioCtx.createOscillator();
            const gain = audioCtx.createGain();
            osc.type = 'sine';
            osc.frequency.setValueAtTime(800, audioCtx.currentTime);
            osc.frequency.exponentialRampToValueAtTime(300, audioCtx.currentTime + 0.05);
            gain.gain.setValueAtTime(0.1, audioCtx.currentTime);
            gain.gain.exponentialRampToValueAtTime(0.01, audioCtx.currentTime + 0.05);
            osc.connect(gain);
            gain.connect(audioCtx.destination);
            osc.start();
            osc.stop(audioCtx.currentTime + 0.05);
        }

        document.addEventListener('click', (e) => {
            if (e.target.tagName === 'BUTTON' || e.target.closest('button')) {
                playClick();
            }
        });

        let allLogs = [];
        let currentFilter = 'All';
        const DEFAULT_PAYLOAD = `""" + DEFAULT_PAYLOAD.replace('`', '\\`') + """`;

        function updateUI(data) {
            document.getElementById('stat_total').innerText = data.total_sent;
            document.getElementById('stat_wdt').innerText = data.wdt_saves;
            document.getElementById('stat_delay').innerText = data.delay + 's';
            
            const live = Object.keys(data.sessions).length;
            document.getElementById('stat_live').innerText = `${live}/${live}`;
            
            document.getElementById('engine_toggle').checked = data.running;
            const st = document.getElementById('engine_status');
            const iconWrap = document.getElementById('engine_icon_wrap');
            
            if(data.running) {
                st.innerText = "Active"; st.className = "text-[11px] font-black text-emerald-500 tracking-widest uppercase";
                iconWrap.className = "w-12 h-12 rounded-full bg-emerald-100 text-emerald-600 flex items-center justify-center transition-colors duration-300 shadow-[0_0_15px_rgba(16,185,129,0.3)]";
            } else {
                st.innerText = "Standby"; st.className = "text-[11px] font-black text-slate-400 tracking-widest uppercase";
                iconWrap.className = "w-12 h-12 rounded-full bg-slate-100 text-slate-400 flex items-center justify-center transition-colors duration-300";
            }
            
            if(document.activeElement !== document.getElementById('cfg_proxy')) document.getElementById('cfg_proxy').value = data.proxy;
            if(document.activeElement !== document.getElementById('cfg_target')) document.getElementById('cfg_target').value = data.target;
            if(document.activeElement !== document.getElementById('cfg_gc')) document.getElementById('cfg_gc').value = data.gc_link;
            if(document.activeElement !== document.getElementById('cfg_delay')) document.getElementById('cfg_delay').value = data.delay;
            if(document.activeElement !== document.getElementById('cfg_payload')) {
                document.getElementById('cfg_payload').value = data.payload;
                updateCharCount();
            }
            
            const sList = document.getElementById('session_list');
            sList.innerHTML = '';
            for(const [uname, sData] of Object.entries(data.sessions)) {
                sList.innerHTML += `
                    <div class="flex items-center justify-between p-2.5 border border-slate-200 rounded-lg bg-slate-50 hover:bg-white transition-colors">
                        <div class="flex items-center gap-3">
                            <div class="w-7 h-7 bg-emerald-100 text-emerald-700 font-black rounded flex items-center justify-center text-[10px] shadow-sm">RE</div>
                            <div>
                                <div class="font-bold text-xs text-slate-800">@${uname}</div>
                                <div class="text-[10px] text-slate-500 font-mono">${sData.sent} sent • ${sData.wdt_saves} saves</div>
                            </div>
                        </div>
                        <button onclick="removeSession('${uname}')" class="px-2 py-1 bg-white border border-slate-200 text-slate-400 hover:text-red-500 hover:border-red-200 text-[10px] font-bold rounded shadow-sm transition-colors">Remove</button>
                    </div>`;
            }
            
            allLogs = data.logs;
            renderLogs();
        }

        function renderLogs() {
            const container = document.getElementById('log_container');
            container.innerHTML = '';
            allLogs.forEach(log => {
                if(currentFilter !== 'All' && log.type !== currentFilter) return;
                
                let color = "text-slate-400";
                let prefix = "";
                if(log.type === 'OK') { color = "text-emerald-400"; prefix = "✔"; }
                if(log.type === 'WARN') { color = "text-amber-400"; prefix = "⚠"; }
                if(log.type === 'ERR') { color = "text-red-400"; prefix = "✖"; }
                
                container.innerHTML += `
                    <div class="log-entry flex gap-2 items-start py-0.5">
                        <span class="text-slate-600 flex-shrink-0">[${log.time}]</span>
                        <span class="${color} flex-shrink-0 font-bold">${prefix} ${log.type}</span>
                        <span class="text-slate-300">${log.msg}</span>
                    </div>
                `;
            });
        }

        function setFilter(f) {
            currentFilter = f;
            ['All', 'OK', 'WARN', 'ERR'].forEach(x => {
                const btn = document.getElementById('f_' + x);
                if(x === f) btn.className = "px-3 py-1.5 bg-white border border-slate-200 shadow-sm rounded-md transition";
                else btn.className = "px-3 py-1.5 text-slate-500 hover:bg-white hover:border-slate-200 border border-transparent rounded-md transition";
            });
            renderLogs();
        }

        function updateCharCount() {
            const len = document.getElementById('cfg_payload').value.length;
            document.getElementById('char_count').innerText = len + " chars";
        }

        function saveConfig() {
            const proxy = document.getElementById('cfg_proxy').value;
            const target = document.getElementById('cfg_target').value;
            const gc = document.getElementById('cfg_gc').value;
            const delay = document.getElementById('cfg_delay').value;
            const payload = document.getElementById('cfg_payload').value;
            
            fetch('/api/save_config', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({proxy, target, gc_link: gc, delay, payload})
            });
        }

        function testProxy() {
            const proxy = document.getElementById('cfg_proxy').value;
            if(!proxy) return alert('No proxy entered.');
            alert('Testing proxy, please wait...');
            fetch('/api/test_proxy', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({proxy: proxy})
            }).then(r => r.json()).then(res => {
                if(res.success) alert(res.msg);
                else alert(res.error);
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

        function resetPayload() {
            if(!confirm('Reset payload to default?')) return;
            document.getElementById('cfg_payload').value = DEFAULT_PAYLOAD;
            updateCharCount();
            saveConfig();
        }

        function previewPayload() {
            const text = document.getElementById('cfg_payload').value;
            const target = document.getElementById('cfg_target').value || '{hater}';
            const preview = text.replace(/{hater}/g, target).replace(/{e1}/g, '🎗️');
            alert(preview);
        }

        function clearLogs() {
            fetch('/api/clear_logs', {method: 'POST'}).then(() => { allLogs = []; renderLogs(); });
        }

        fetch('/api/state').then(r => r.json()).then(updateUI);
        setInterval(() => {
            fetch('/api/state').then(r => r.json()).then(updateUI);
        }, 1500);
    </script>
</body>
</html>
"""

if __name__ == "__main__":
    print("[+] REXI PANEL BOOTING...")
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False) import os, re, time, random, threading, hashlib, uuid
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
            "delay": 5.0, 
            "payload": DEFAULT_PAYLOAD,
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
    # Injects invisible zero-width characters to bypass text matching AI
    chars = list(text)
    for _ in range(random.randint(5, 12)):
        chars.insert(random.randint(0, len(chars)-1), random.choice(['\u200b', '\u200c', '\u200d', '\u2060']))
    return "".join(chars)

# ─────────────────────── DEVICE SPOOFING ──────────────────────
DEVICES = [
    ("Xiaomi", "M2101K6G", "sweet", 31, "12", 440, "1080x2260"),
    ("samsung", "SM-A528B", "a52sxq", 33, "13", 420, "1080x2400"),
    ("OnePlus", "LE2101", "oneplusrt", 31, "12", 480, "1080x2260"),
    ("Google", "Pixel 6", "oriole", 33, "13", 420, "1080x2400"),
    ("realme", "RMX3360", "ree6942", 31, "12", 440, "1080x2400"),
]

def build_client(sessionid, proxy=None):
    cl = Client()
    if proxy and proxy.strip():
        if not proxy.startswith("http"):
            proxy = "http://" + proxy
        cl.set_proxy(proxy)
    rng = random.Random(hashlib.sha256(sessionid.encode() + str(time.time()).encode()).hexdigest())
    m, model, dev, av, ar, dpi, res = rng.choice(DEVICES)
    cl.set_device({"manufacturer": m, "model": model, "device": dev, "android_version": av, "android_release": ar, "dpi": f"{dpi}dpi", "resolution": res})
    cl.set_locale("en_US")
    return cl

# ─────────────────────── TRUE 24/7 WATCHDOG ─────────────────────
def watchdog_loop(st):
    while st["running"]:
        time.sleep(5)
        if not st["running"]: break
        
        now = time.time()
        for uname, s in list(st["sessions"].items()):
            # If the account is currently in a cooldown, skip watchdog check
            if now < s.get("cooldown_until", 0):
                s["last_activity"] = now # Reset timer so watchdog doesn't trigger
                continue
                
            # If no activity for 40 seconds (thread likely frozen)
            if now - s.get("last_activity", now) > 40:
                s["wdt_saves"] += 1
                st["wdt_saves"] += 1
                add_log(st, f"🐕 Watchdog: @{uname} frozen. Restarting...", "WARN")
                
                # Bump generation to kill the old frozen thread
                s["generation"] = s.get("generation", 0) + 1
                
                try:
                    # Rebuild client and reconnect
                    new_cl = build_client(s["sid"], st["proxy"])
                    new_cl.login_by_sessionid(s["sid"])
                    s["client"] = new_cl
                    s["last_activity"] = time.time()
                    add_log(st, f"✅ Watchdog: @{uname} revived.", "OK")
                    
                    # Start new worker
                    threading.Thread(target=account_worker, args=(st, uname, s["generation"]), daemon=True).start()
                except Exception as e:
                    add_log(st, f"❌ Watchdog failed to revive @{uname}", "ERR")

# ─────────────────────── STEALTH WORKER ─────────────────────
def account_worker(st, uname, gen):
    fail_count = 0
    
    while st["running"] and st["sessions"].get(uname, {}).get("generation") == gen:
        s = st["sessions"][uname]
        now = time.time()
        
        # If in cooldown, sleep
        if now < s.get("cooldown_until", 0):
            time.sleep(1)
            continue
            
        # If not time to send yet, sleep
        if now < s.get("next_send", 0):
            time.sleep(0.5)
            continue
            
        try:
            emoji = random.choice(FLAG_EMOJIS)
            
            # 1. Generate Payload & Inject Invisible Hash Breakers
            raw_msg = st["payload"].replace("{hater}", st["target"]).replace("{e1}", emoji)
            msg = obfuscate_text(raw_msg)
            
            # 2. Simulate Human Behavior (Mark as seen, wait, then send)
            if random.random() < 0.6:
                try:
                    s["client"].direct_send(" ", thread_ids=[int(st["thread_id"])], action='seen')
                    time.sleep(random.uniform(1.0, 2.5)) # Simulate typing time
                except Exception:
                    pass
            
            # 3. Send Message
            s["client"].direct_send(msg, thread_ids=[int(st["thread_id"])])
            
            st["total_sent"] += 1
            s["sent"] += 1
            s["last_activity"] = time.time()
            
            # 4. Apply User Delay + Random Jitter
            actual_delay = st["delay"] + random.uniform(0.5, 2.5)
            s["next_send"] = time.time() + actual_delay
            
            add_log(st, f"@{uname} sent payload. Next in {actual_delay:.1f}s.", "OK")
            fail_count = 0
            
            # 5. Occasional NC (Name Change)
            if random.random() < 0.1: 
                nc_emoji = random.choice(FLAG_EMOJIS)
                nc_title = f"{st['target']} तेरी बहन की चूत || {nc_emoji} ||"
                add_log(st, f"@{uname} NC Lock Reconnecting...", "WARN")
                try:
                    s["client"].direct_thread_update_title(int(st["thread_id"]), nc_title)
                    add_log(st, f"@{uname} NC SUCCESS", "OK")
                except Exception:
                    add_log(st, f"@{uname} NC Failed.", "WARN")
            
        except RateLimitError:
            fail_count += 1
            cooldown = min(60 * fail_count, 600) 
            add_log(st, f"@{uname} Rate Limit. Cooling {cooldown}s.", "WARN")
            s["cooldown_until"] = time.time() + cooldown
            s["last_activity"] = time.time()
        except (PleaseWaitFewMinutes, FeedbackRequired):
            fail_count += 1
            # HARD REST: If Instagram restricts the account, sleep for 15 minutes
            cooldown = 900 
            add_log(st, f"@{uname} FLAGGED (item_ack). Forcing 15-min rest.", "ERR")
            s["cooldown_until"] = time.time() + cooldown
            s["last_activity"] = time.time()
        except Exception as e:
            err_msg = str(e)
            if "item_ack" in err_msg or "We're sorry" in err_msg:
                add_log(st, f"@{uname} Action Blocked. Forcing 15-min rest.", "ERR")
                s["cooldown_until"] = time.time() + 900
                s["last_activity"] = time.time()
            else:
                fail_count += 1
                if fail_count > 3:
                    add_log(st, f"@{uname} Network Error. Pausing 60s.", "ERR")
                    s["cooldown_until"] = time.time() + 60
                    s["last_activity"] = time.time()
                    fail_count = 0
                time.sleep(2)

    add_log(st, f"Worker for @{uname} stopped.", "WARN")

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
        "running": st["running"],
        "total_sent": st["total_sent"],
        "wdt_saves": st["wdt_saves"],
        "logs": st["logs"]
    })

@app.route('/api/test_proxy', methods=['POST'])
@login_required
def test_proxy():
    st = get_state()
    proxy = request.json.get("proxy", "").strip()
    if not proxy:
        return jsonify({"success": True, "msg": "No proxy to test."})
        
    if not proxy.startswith("http"):
        proxy = "http://" + proxy
        
    try:
        r = requests.get("http://api.ipify.org", proxies={"http": proxy, "https": proxy}, timeout=10)
        return jsonify({"success": True, "msg": f"Proxy works! Server IP is {r.text}"})
    except Exception as e:
        return jsonify({"success": False, "error": f"Proxy is DEAD from server: {str(e)[:50]}"})

@app.route('/api/add_session', methods=['POST'])
@login_required
def add_session():
    st = get_state()
    sid = request.json.get("session_id", "").strip()
    if not sid: return jsonify({"success": False, "error": "Empty session"})
    
    try:
        cl = build_client(sid, st["proxy"])
        cl.login_by_sessionid(sid)
        info = cl.account_info()
        uname = info.username
        
        if uname in st["sessions"]:
            return jsonify({"success": False, "error": "Session already added"})
            
        st["sessions"][uname] = {
            "client": cl, "sid": sid, "sent": 0, "wdt_saves": 0, 
            "next_send": 0, "last_activity": time.time(), "cooldown_until": 0, "generation": 0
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
    st["delay"] = float(data.get("delay", 5.0))
    st["payload"] = data.get("payload", DEFAULT_PAYLOAD)
    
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
        add_log(st, "Spam Engine Started (24/7 Mode)", "OK")
        
        # Start the master watchdog thread
        threading.Thread(target=watchdog_loop, args=(st,), daemon=True).start()
        
        # Start individual workers
        for uname, s in st["sessions"].items():
            s["generation"] = s.get("generation", 0) + 1
            s["last_activity"] = time.time()
            threading.Thread(target=account_worker, args=(st, uname, s["generation"]), daemon=True).start()
    else:
        st["running"] = False
        add_log(st, "Spam Engine Stopped", "ERR")
        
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
    <title>Rexi Login</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
    <style> 
        body { font-family: 'Inter', sans-serif; background-color: #f8fafc; } 
        .card { box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.05), 0 8px 10px -6px rgba(0, 0, 0, 0.01); }
    </style>
</head>
<body class="flex items-center justify-center h-screen">
    <div class="card bg-white p-8 rounded-2xl border border-slate-200 w-full max-w-sm">
        <div class="flex justify-center mb-6">
            <div class="w-12 h-12 bg-slate-900 rounded-xl flex items-center justify-center text-white text-2xl shadow-lg">
                <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"></path></svg>
            </div>
        </div>
        <h1 class="text-xl font-bold text-center text-slate-900 mb-2">Restricted Access</h1>
        <p class="text-xs text-center text-slate-500 mb-6">Enter the secret key to access the panel.</p>
        
        {% if error %}
        <div class="bg-red-50 text-red-600 text-xs p-3 rounded-lg mb-4 text-center border border-red-200 font-medium">{{ error }}</div>
        {% endif %}
        
        <form method="POST" id="loginForm">
            <input type="password" name="key" placeholder="Enter Access Key" class="w-full bg-slate-50 border border-slate-300 rounded-lg p-3 text-slate-900 mb-4 text-sm focus:outline-none focus:border-slate-900 transition" required>
            <button type="submit" class="w-full bg-slate-900 text-white font-semibold py-3 rounded-lg hover:bg-slate-800 transition shadow-md">Verify & Login</button>
        </form>
    </div>

    <script>
        const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        function playClick() {
            if (audioCtx.state === 'suspended') audioCtx.resume();
            const osc = audioCtx.createOscillator();
            const gain = audioCtx.createGain();
            osc.type = 'sine';
            osc.frequency.setValueAtTime(1000, audioCtx.currentTime);
            osc.frequency.exponentialRampToValueAtTime(400, audioCtx.currentTime + 0.05);
            gain.gain.setValueAtTime(0.1, audioCtx.currentTime);
            gain.gain.exponentialRampToValueAtTime(0.01, audioCtx.currentTime + 0.05);
            osc.connect(gain);
            gain.connect(audioCtx.destination);
            osc.start();
            osc.stop(audioCtx.currentTime + 0.05);
        }
        document.getElementById('loginForm').addEventListener('submit', playClick);
    </script>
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
    <title>Rexi Dashboard</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
    <style>
        body { font-family: 'Inter', sans-serif; background-color: #f8fafc; color: #0f172a; }
        .card { background: white; border-radius: 16px; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.02), 0 2px 4px -1px rgba(0, 0, 0, 0.02); border: 1px solid #e2e8f0; transition: transform 0.2s, box-shadow 0.2s; }
        .card:hover { box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.05); }
        .input-field { width: 100%; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 10px 14px; color: #0f172a; font-size: 13px; transition: all 0.2s; }
        .input-field:focus { outline: none; border-color: #0f172a; box-shadow: 0 0 0 3px rgba(15, 23, 42, 0.1); background: #fff;}
        .btn-primary { background: #0f172a; color: white; padding: 10px 18px; border-radius: 8px; font-weight: 600; font-size: 13px; transition: all 0.2s; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
        .btn-primary:hover { background: #1e293b; transform: translateY(-1px); }
        .btn-primary:active { transform: translateY(0); }
        .badge { padding: 3px 6px; border-radius: 4px; font-size: 10px; font-weight: 700; letter-spacing: 0.5px; text-transform: uppercase;}
        .badge-ok { background: #dcfce7; color: #166534; }
        .badge-err { background: #fee2e2; color: #991b1b; }
        .badge-warn { background: #fef3c7; color: #92400e; }
        .switch { position: relative; display: inline-block; width: 50px; height: 28px; }
        .switch input { opacity: 0; width: 0; height: 0; }
        .slider { position: absolute; cursor: pointer; top: 0; left: 0; right: 0; bottom: 0; background-color: #cbd5e1; transition: .3s; border-radius: 34px; }
        .slider:before { position: absolute; content: ""; height: 20px; width: 20px; left: 4px; bottom: 4px; background-color: white; transition: .3s; border-radius: 50%; box-shadow: 0 2px 4px rgba(0,0,0,0.2); }
        input:checked + .slider { background-color: #10b981; }
        input:checked + .slider:before { transform: translateX(22px); }
        
        @keyframes slideIn { from { opacity: 0; transform: translateY(-5px); } to { opacity: 1; transform: translateY(0); } }
        .log-entry { animation: slideIn 0.2s ease-out; }
    </style>
</head>
<body class="p-4 md:p-8 min-h-screen pb-20">
    <div class="max-w-4xl mx-auto space-y-6">

        <!-- Header -->
        <div class="flex justify-between items-end border-b border-slate-200 pb-4 mb-2">
            <div>
                <h1 class="text-2xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
                    Rexi Panel <span class="text-[10px] bg-slate-900 text-white px-2 py-0.5 rounded-md font-mono">v4.0</span>
                </h1>
                <p class="text-sm text-slate-500 mt-1">24/7 Watchdog & Anti-Ban Engine</p>
            </div>
            <a href="/logout" class="text-xs font-semibold text-slate-500 hover:text-red-600 transition flex items-center gap-1 bg-white border border-slate-200 px-3 py-1.5 rounded-lg shadow-sm">
                <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1"></path></svg>
                Logout
            </a>
        </div>

        <!-- Stats -->
        <div class="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div class="card p-5 border-l-4 border-l-blue-500">
                <div class="text-slate-500 text-[11px] font-bold uppercase tracking-wider mb-1">Total Dispatched</div>
                <div id="stat_total" class="text-2xl font-black text-slate-900">0</div>
            </div>
            <div class="card p-5 border-l-4 border-l-emerald-500">
                <div class="text-slate-500 text-[11px] font-bold uppercase tracking-wider mb-1">Live Accounts</div>
                <div id="stat_live" class="text-2xl font-black text-slate-900">0/0</div>
            </div>
            <div class="card p-5 border-l-4 border-l-amber-500">
                <div class="text-slate-500 text-[11px] font-bold uppercase tracking-wider mb-1">Watchdog Saves</div>
                <div id="stat_wdt" class="text-2xl font-black text-slate-900">0</div>
            </div>
            <div class="card p-5 border-l-4 border-l-purple-500">
                <div class="text-slate-500 text-[11px] font-bold uppercase tracking-wider mb-1">Delay</div>
                <div id="stat_delay" class="text-2xl font-black text-slate-900">5S</div>
            </div>
        </div>

        <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
            <!-- Sessions -->
            <div class="card p-6 flex flex-col">
                <div class="flex items-center gap-2 mb-4">
                    <svg class="w-5 h-5 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4.354a4 4 0 110 5.292M15 21H3v-1a6 6 0 0112 0v1zm0 0h6v-1a6 6 0 00-9-5.197M13 7a4 4 0 11-8 0 4 4 0 018 0z"></path></svg>
                    <h2 class="font-bold text-slate-900 text-sm uppercase tracking-wide">Active Sessions</h2>
                </div>
                <div class="flex gap-2 mb-4">
                    <input type="text" id="session_input" class="input-field" placeholder="Paste sessionid...">
                    <button onclick="addSession()" class="btn-primary flex-shrink-0">Add</button>
                </div>
                <div id="session_list" class="space-y-2 overflow-y-auto max-h-48 pr-1"></div>
            </div>

            <!-- Config -->
            <div class="card p-6">
                <div class="flex items-center gap-2 mb-4">
                    <svg class="w-5 h-5 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z"></path><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"></path></svg>
                    <h2 class="font-bold text-slate-900 text-sm uppercase tracking-wide">Configuration</h2>
                </div>
                <div class="space-y-3">
                    <div>
                        <div class="flex justify-between items-center mb-1">
                            <label class="block text-[11px] font-bold text-slate-500 uppercase tracking-wider">Proxy URL</label>
                            <button onclick="testProxy()" class="text-[10px] font-bold text-blue-600 hover:text-blue-800 bg-blue-50 px-2 py-0.5 rounded transition">Test Proxy</button>
                        </div>
                        <input type="text" id="cfg_proxy" class="input-field" placeholder="Leave empty for no proxy" onchange="saveConfig()">
                    </div>
                    <div class="grid grid-cols-2 gap-3">
                        <div>
                            <label class="block text-[11px] font-bold text-slate-500 uppercase tracking-wider mb-1">Target Name</label>
                            <input type="text" id="cfg_target" class="input-field" placeholder="TEST" onchange="saveConfig()">
                        </div>
                        <div>
                            <label class="block text-[11px] font-bold text-slate-500 uppercase tracking-wider mb-1">Delay (Sec)</label>
                            <input type="number" id="cfg_delay" class="input-field" min="1" onchange="saveConfig()">
                        </div>
                    </div>
                    <div>
                        <label class="block text-[11px] font-bold text-slate-500 uppercase tracking-wider mb-1">GC Link</label>
                        <input type="text" id="cfg_gc" class="input-field" placeholder="https://www.instagram.com/direct/t/..." onchange="saveConfig()">
                    </div>
                </div>
            </div>
        </div>

        <!-- Payload Studio -->
        <div class="card p-6">
            <div class="flex justify-between items-center mb-4">
                <div class="flex items-center gap-2">
                    <svg class="w-5 h-5 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4"></path></svg>
                    <h2 class="font-bold text-slate-900 text-sm uppercase tracking-wide">Payload Studio</h2>
                </div>
                <div class="flex gap-2 items-center text-xs text-slate-500">
                    <span class="px-2 py-0.5 border rounded-md bg-slate-50 font-mono text-[10px]">{hater}</span>
                    <span class="px-2 py-0.5 border rounded-md bg-slate-50 font-mono text-[10px]">{e1}</span>
                    <span id="char_count" class="ml-2 font-mono text-[10px] text-slate-400">0 chars</span>
                </div>
            </div>
            
            <textarea id="cfg_payload" class="input-field font-mono text-xs h-48 resize-y mb-3 bg-slate-900 text-slate-300 border-slate-700" oninput="updateCharCount()" onchange="saveConfig()"></textarea>

            <div class="flex justify-between items-center">
                <button onclick="previewPayload()" class="text-xs font-semibold text-slate-500 hover:text-slate-800 transition">Preview Payload</button>
                <div class="flex gap-2">
                    <button onclick="resetPayload()" class="px-4 py-2 border rounded-lg text-xs font-semibold hover:bg-slate-50 transition text-slate-600">Reset Default</button>
                    <button onclick="saveConfig()" class="btn-primary">Save Payload</button>
                </div>
            </div>
        </div>

        <!-- Dispatch Engine -->
        <div class="card p-6 flex items-center justify-between bg-gradient-to-r from-white to-slate-50 border-slate-300">
            <div class="flex items-center gap-4">
                <div id="engine_icon_wrap" class="w-12 h-12 rounded-full bg-slate-100 flex items-center justify-center text-slate-400 transition-colors duration-300">
                    <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"></path></svg>
                </div>
                <div>
                    <h2 class="font-bold text-slate-900 text-lg">Dispatch Engine</h2>
                    <p class="text-xs text-slate-500 mt-0.5">24/7 Watchdog & Anti-Ban active.</p>
                </div>
            </div>
            <div class="flex items-center gap-4">
                <span id="engine_status" class="text-[11px] font-black text-slate-400 tracking-widest uppercase">Standby</span>
                <label class="switch">
                    <input type="checkbox" id="engine_toggle" onchange="toggleEngine()">
                    <span class="slider"></span>
                </label>
            </div>
        </div>

        <!-- Live Logs -->
        <div class="card overflow-hidden border-slate-300">
            <div class="p-3 bg-slate-50 flex flex-wrap gap-2 justify-between items-center border-b border-slate-200">
                <div class="flex items-center gap-2 font-bold text-slate-900 text-xs uppercase tracking-wide pl-2">
                    <div class="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></div> Live Logs
                </div>
                <div class="flex gap-1 text-[11px] font-bold">
                    <button onclick="setFilter('All')" class="px-3 py-1.5 bg-white border border-slate-200 shadow-sm rounded-md transition" id="f_all">All</button>
                    <button onclick="setFilter('OK')" class="px-3 py-1.5 text-slate-500 hover:bg-white hover:border-slate-200 border border-transparent rounded-md transition" id="f_OK">OK</button>
                    <button onclick="setFilter('WARN')" class="px-3 py-1.5 text-slate-500 hover:bg-white hover:border-slate-200 border border-transparent rounded-md transition" id="f_WARN">Warn</button>
                    <button onclick="setFilter('ERR')" class="px-3 py-1.5 text-slate-500 hover:bg-white hover:border-slate-200 border border-transparent rounded-md transition" id="f_ERR">Err</button>
                    <div class="w-px bg-slate-300 mx-1"></div>
                    <button onclick="clearLogs()" class="px-3 py-1.5 border border-slate-200 bg-white rounded-md hover:bg-slate-100 shadow-sm text-slate-600 transition">Clear</button>
                </div>
            </div>
            <div id="log_container" class="p-4 space-y-2 h-64 overflow-y-auto bg-[#0b1120] text-[11px] font-mono"></div>
        </div>

        <div class="text-center text-[10px] font-semibold text-slate-400 uppercase tracking-widest mt-8 pb-4">
            © 2026 Rexi. Anti-Ban Terms
        </div>
    </div>

    <script>
        const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        function playClick() {
            if (audioCtx.state === 'suspended') audioCtx.resume();
            const osc = audioCtx.createOscillator();
            const gain = audioCtx.createGain();
            osc.type = 'sine';
            osc.frequency.setValueAtTime(800, audioCtx.currentTime);
            osc.frequency.exponentialRampToValueAtTime(300, audioCtx.currentTime + 0.05);
            gain.gain.setValueAtTime(0.1, audioCtx.currentTime);
            gain.gain.exponentialRampToValueAtTime(0.01, audioCtx.currentTime + 0.05);
            osc.connect(gain);
            gain.connect(audioCtx.destination);
            osc.start();
            osc.stop(audioCtx.currentTime + 0.05);
        }

        document.addEventListener('click', (e) => {
            if (e.target.tagName === 'BUTTON' || e.target.closest('button')) {
                playClick();
            }
        });

        let allLogs = [];
        let currentFilter = 'All';
        const DEFAULT_PAYLOAD = `""" + DEFAULT_PAYLOAD.replace('`', '\\`') + """`;

        function updateUI(data) {
            document.getElementById('stat_total').innerText = data.total_sent;
            document.getElementById('stat_wdt').innerText = data.wdt_saves;
            document.getElementById('stat_delay').innerText = data.delay + 's';
            
            const live = Object.keys(data.sessions).length;
            document.getElementById('stat_live').innerText = `${live}/${live}`;
            
            document.getElementById('engine_toggle').checked = data.running;
            const st = document.getElementById('engine_status');
            const iconWrap = document.getElementById('engine_icon_wrap');
            
            if(data.running) {
                st.innerText = "Active"; st.className = "text-[11px] font-black text-emerald-500 tracking-widest uppercase";
                iconWrap.className = "w-12 h-12 rounded-full bg-emerald-100 text-emerald-600 flex items-center justify-center transition-colors duration-300 shadow-[0_0_15px_rgba(16,185,129,0.3)]";
            } else {
                st.innerText = "Standby"; st.className = "text-[11px] font-black text-slate-400 tracking-widest uppercase";
                iconWrap.className = "w-12 h-12 rounded-full bg-slate-100 text-slate-400 flex items-center justify-center transition-colors duration-300";
            }
            
            if(document.activeElement !== document.getElementById('cfg_proxy')) document.getElementById('cfg_proxy').value = data.proxy;
            if(document.activeElement !== document.getElementById('cfg_target')) document.getElementById('cfg_target').value = data.target;
            if(document.activeElement !== document.getElementById('cfg_gc')) document.getElementById('cfg_gc').value = data.gc_link;
            if(document.activeElement !== document.getElementById('cfg_delay')) document.getElementById('cfg_delay').value = data.delay;
            if(document.activeElement !== document.getElementById('cfg_payload')) {
                document.getElementById('cfg_payload').value = data.payload;
                updateCharCount();
            }
            
            const sList = document.getElementById('session_list');
            sList.innerHTML = '';
            for(const [uname, sData] of Object.entries(data.sessions)) {
                sList.innerHTML += `
                    <div class="flex items-center justify-between p-2.5 border border-slate-200 rounded-lg bg-slate-50 hover:bg-white transition-colors">
                        <div class="flex items-center gap-3">
                            <div class="w-7 h-7 bg-emerald-100 text-emerald-700 font-black rounded flex items-center justify-center text-[10px] shadow-sm">RE</div>
                            <div>
                                <div class="font-bold text-xs text-slate-800">@${uname}</div>
                                <div class="text-[10px] text-slate-500 font-mono">${sData.sent} sent • ${sData.wdt_saves} saves</div>
                            </div>
                        </div>
                        <button onclick="removeSession('${uname}')" class="px-2 py-1 bg-white border border-slate-200 text-slate-400 hover:text-red-500 hover:border-red-200 text-[10px] font-bold rounded shadow-sm transition-colors">Remove</button>
                    </div>`;
            }
            
            allLogs = data.logs;
            renderLogs();
        }

        function renderLogs() {
            const container = document.getElementById('log_container');
            container.innerHTML = '';
            allLogs.forEach(log => {
                if(currentFilter !== 'All' && log.type !== currentFilter) return;
                
                let color = "text-slate-400";
                let prefix = "";
                if(log.type === 'OK') { color = "text-emerald-400"; prefix = "✔"; }
                if(log.type === 'WARN') { color = "text-amber-400"; prefix = "⚠"; }
                if(log.type === 'ERR') { color = "text-red-400"; prefix = "✖"; }
                
                container.innerHTML += `
                    <div class="log-entry flex gap-2 items-start py-0.5">
                        <span class="text-slate-600 flex-shrink-0">[${log.time}]</span>
                        <span class="${color} flex-shrink-0 font-bold">${prefix} ${log.type}</span>
                        <span class="text-slate-300">${log.msg}</span>
                    </div>
                `;
            });
        }

        function setFilter(f) {
            currentFilter = f;
            ['All', 'OK', 'WARN', 'ERR'].forEach(x => {
                const btn = document.getElementById('f_' + x);
                if(x === f) btn.className = "px-3 py-1.5 bg-white border border-slate-200 shadow-sm rounded-md transition";
                else btn.className = "px-3 py-1.5 text-slate-500 hover:bg-white hover:border-slate-200 border border-transparent rounded-md transition";
            });
            renderLogs();
        }

        function updateCharCount() {
            const len = document.getElementById('cfg_payload').value.length;
            document.getElementById('char_count').innerText = len + " chars";
        }

        function saveConfig() {
            const proxy = document.getElementById('cfg_proxy').value;
            const target = document.getElementById('cfg_target').value;
            const gc = document.getElementById('cfg_gc').value;
            const delay = document.getElementById('cfg_delay').value;
            const payload = document.getElementById('cfg_payload').value;
            
            fetch('/api/save_config', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({proxy, target, gc_link: gc, delay, payload})
            });
        }

        function testProxy() {
            const proxy = document.getElementById('cfg_proxy').value;
            if(!proxy) return alert('No proxy entered.');
            alert('Testing proxy, please wait...');
            fetch('/api/test_proxy', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({proxy: proxy})
            }).then(r => r.json()).then(res => {
                if(res.success) alert(res.msg);
                else alert(res.error);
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

        function resetPayload() {
            if(!confirm('Reset payload to default?')) return;
            document.getElementById('cfg_payload').value = DEFAULT_PAYLOAD;
            updateCharCount();
            saveConfig();
        }

        function previewPayload() {
            const text = document.getElementById('cfg_payload').value;
            const target = document.getElementById('cfg_target').value || '{hater}';
            const preview = text.replace(/{hater}/g, target).replace(/{e1}/g, '🎗️');
            alert(preview);
        }

        function clearLogs() {
            fetch('/api/clear_logs', {method: 'POST'}).then(() => { allLogs = []; renderLogs(); });
        }

        fetch('/api/state').then(r => r.json()).then(updateUI);
        setInterval(() => {
            fetch('/api/state').then(r => r.json()).then(updateUI);
        }, 1500);
    </script>
</body>
</html>
"""

if __name__ == "__main__":
    print("[+] REXI PANEL BOOTING...")
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)
