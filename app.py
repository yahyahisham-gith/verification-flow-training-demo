from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from datetime import datetime, timezone
import argparse
import html
import ipaddress
import json
import socket
import threading
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "config.json"
STATE_PATH = ROOT / "status.json"
DEFAULT_CONFIG = {
    "headline": "Advanced Identity Verification",
    "message": "Complete the secure browser attestation to unlock requested resources.",
}
DEFAULT_STATE = {"verified_count": 0, "last_verified_utc": None}
LAN_MODE = False
IPIFY_INFO = {"ipv4": None, "ipv6": None, "checked": None}
NETWORK_INFO = {"private_ipv4": [], "unique_local_ipv6": [], "checked": None}


def load_json(path, fallback):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else fallback.copy()
    except (OSError, json.JSONDecodeError, TypeError):
        return fallback.copy()


def load_config():
    data = load_json(CONFIG_PATH, DEFAULT_CONFIG)
    return {
        "headline": str(data.get("headline", DEFAULT_CONFIG["headline"]))[:100],
        "message": str(data.get("message", DEFAULT_CONFIG["message"]))[:300],
    }


def load_state():
    data = load_json(STATE_PATH, DEFAULT_STATE)
    try:
        count = max(0, int(data.get("verified_count", 0)))
    except (TypeError, ValueError):
        count = 0
    last = data.get("last_verified_utc")
    return {"verified_count": count, "last_verified_utc": str(last) if last else None}


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def ipify_lookup(endpoint):
    request = Request(endpoint, headers={"User-Agent": "VerificationFlowTrainingDemo/2.0"})
    with urlopen(request, timeout=4) as response:
        payload = json.loads(response.read(2048).decode("utf-8"))
    address = ipaddress.ip_address(payload["ip"])
    return str(address)


def refresh_ipify_info():
    result = {"ipv4": None, "ipv6": None, "checked": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    lookups = (
        ("ipv4", "https://api.ipify.org?format=json"),
        ("ipv6", "https://api6.ipify.org?format=json"),
    )
    for family, endpoint in lookups:
        try:
            address = ipify_lookup(endpoint)
            parsed = ipaddress.ip_address(address)
            if (family == "ipv4" and isinstance(parsed, ipaddress.IPv4Address)) or (family == "ipv6" and isinstance(parsed, ipaddress.IPv6Address)):
                result[family] = address
        except (OSError, ValueError, KeyError, json.JSONDecodeError, URLError, HTTPError):
            pass
    return result


PUBLIC_HTML = """<!doctype html>
<html lang="en" class="h-full">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Security Attestation Portal</title>
<script src="https://cdn.tailwindcss.com"></script>
<script>
  tailwind.config = {
    theme: {
      extend: {
        colors: {
          brand: { 50: '#eef2ff', 100: '#e0e7ff', 500: '#6366f1', 600: '#4f46e5', 700: '#4338ca', 900: '#312e81' }
        }
      }
    }
  }
</script>
</head>
<body class="h-full bg-slate-950 text-slate-100 flex flex-col items-center justify-center p-4 selection:bg-indigo-500 selection:text-white">

<div class="w-full max-w-lg bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-8 backdrop-blur-xl relative overflow-hidden" id="lureView">
  <div class="absolute top-0 left-0 right-0 h-1 bg-gradient-to-r from-indigo-500 via-purple-500 to-pink-500"></div>

  <div class="flex items-center space-x-3 mb-6">
    <div class="w-10 h-10 rounded-xl bg-indigo-500/10 border border-indigo-500/20 text-indigo-400 flex items-center justify-center font-bold text-xl shadow-inner">
      🛡️
    </div>
    <div>
      <h1 class="text-xl font-bold tracking-tight text-white" id="headlineEl">{{HEADLINE}}</h1>
      <p class="text-xs text-slate-400">Secure Protocol v2.4 · Attestation Gateway</p>
    </div>
  </div>

  <p class="text-sm text-slate-300 leading-relaxed mb-6" id="messageEl">{{MESSAGE}}</p>

  <!-- Interactive Checkbox Lure Box -->
  <div class="group bg-slate-950/60 border border-slate-800 hover:border-slate-700 rounded-xl p-4 cursor-pointer transition-all duration-200 shadow-sm flex items-center justify-between" id="captchaTrigger">
    <div class="flex items-center space-x-3.5">
      <div class="w-6 h-6 rounded border-2 border-slate-600 bg-slate-900 flex items-center justify-center transition-all duration-200 group-hover:border-indigo-400" id="checkboxBox">
        <svg class="w-4 h-4 text-indigo-400 opacity-0 transition-opacity duration-200" id="checkIcon" fill="none" stroke="currentColor" stroke-width="3" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"></path></svg>
      </div>
      <span class="text-sm font-medium text-slate-200" id="captchaLabel">Verify you are authorized</span>
    </div>
    <div class="text-right">
      <span class="text-[10px] uppercase tracking-wider font-semibold text-slate-500 block">Session ID</span>
      <span class="text-xs font-mono text-indigo-400 font-bold" id="verId">784920</span>
    </div>
  </div>

  <!-- Hidden Steps Panel revealed on click -->
  <div class="mt-5 pt-5 border-t border-slate-800/80 hidden transition-all duration-300" id="stepsPanel">
    <h3 class="text-xs font-bold uppercase tracking-wider text-slate-400 mb-3">Finalize Attestation Steps:</h3>
    <ol class="space-y-2 mb-4 text-sm">
      <li class="bg-slate-950/40 border border-slate-800/60 rounded-lg p-2.5 flex items-center space-x-3">
        <span class="w-5 h-5 rounded-full bg-indigo-500 text-white text-[11px] font-bold flex items-center justify-center shrink-0">1</span>
        <span class="text-slate-300">Press and hold <kbd class="px-1.5 py-0.5 bg-slate-800 border border-slate-700 rounded text-xs text-indigo-300 font-mono">Win</kbd> + <kbd class="px-1.5 py-0.5 bg-slate-800 border border-slate-700 rounded text-xs text-indigo-300 font-mono">R</kbd></span>
      </li>
      <li class="bg-slate-950/40 border border-slate-800/60 rounded-lg p-2.5 flex items-center space-x-3">
        <span class="w-5 h-5 rounded-full bg-indigo-500 text-white text-[11px] font-bold flex items-center justify-center shrink-0">2</span>
        <span class="text-slate-300">Press <kbd class="px-1.5 py-0.5 bg-slate-800 border border-slate-700 rounded text-xs text-indigo-300 font-mono">Ctrl</kbd> + <kbd class="px-1.5 py-0.5 bg-slate-800 border border-slate-700 rounded text-xs text-indigo-300 font-mono">V</kbd> to paste token</span>
      </li>
      <li class="bg-slate-950/40 border border-slate-800/60 rounded-lg p-2.5 flex items-center space-x-3">
        <span class="w-5 h-5 rounded-full bg-indigo-500 text-white text-[11px] font-bold flex items-center justify-center shrink-0">3</span>
        <span class="text-slate-300">Press <kbd class="px-1.5 py-0.5 bg-slate-800 border border-slate-700 rounded text-xs text-indigo-300 font-mono">Enter</kbd> to execute attestation</span>
      </li>
    </ol>

    <div class="bg-slate-950 border border-dashed border-slate-800 rounded-lg p-3 mb-4 font-mono text-xs text-slate-400 overflow-x-auto">
      <span class="text-slate-500 block text-[10px] uppercase mb-1">Clipboard Payload Preview:</span>
      <code id="clipboardPreview" class="text-indigo-300">attestation_token_pending</code>
    </div>

    <div class="flex items-center justify-between pt-1">
      <span class="text-xs text-slate-500 animate-pulse" id="pollStatus">Waiting for terminal handshake...</span>
      <button type="button" class="px-4 py-2 bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold rounded-lg shadow transition-colors cursor-pointer" id="manualVerifyBtn">Skip to Debrief</button>
    </div>
  </div>

  <div class="mt-6 text-center text-[11px] text-slate-500 border-t border-slate-800/60 pt-4">
    Security Awareness Training Demonstration · Token: <span class="font-mono text-slate-400" id="sessionToken">e492b1</span>
  </div>
</div>

<!-- Debrief View -->
<div class="w-full max-w-2xl bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-8 backdrop-blur-xl hidden space-y-6" id="debriefView">
  <div class="inline-flex items-center space-x-2 bg-rose-500/10 border border-rose-500/20 text-rose-400 px-3 py-1 rounded-full text-xs font-bold tracking-wide">
    <span>⚠️ EDUCATIONAL SECURITY DEBRIEF</span>
  </div>

  <div>
    <h1 class="text-2xl font-bold text-white tracking-tight mb-2">This Was a <span class="text-rose-500">Simulated ClickFix Attack</span></h1>
    <p class="text-sm text-slate-300 leading-relaxed">Don't worry — no malicious script executed on your device. You successfully completed an interactive training scenario demonstrating modern social engineering vectors.</p>
  </div>

  <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
    <div class="bg-slate-950/60 border border-slate-800 rounded-xl p-4">
      <span class="text-[10px] font-bold text-indigo-400 uppercase tracking-wider block mb-1">Phase 1</span>
      <h3 class="text-sm font-bold text-white mb-1">The Fake Lure</h3>
      <p class="text-xs text-slate-400 leading-normal">Familiar verification widgets manufacture urgency and trick users into compliance.</p>
    </div>
    <div class="bg-slate-950/60 border border-slate-800 rounded-xl p-4">
      <span class="text-[10px] font-bold text-indigo-400 uppercase tracking-wider block mb-1">Phase 2</span>
      <h3 class="text-sm font-bold text-white mb-1">Clipboard Hijack</h3>
      <p class="text-xs text-slate-400 leading-normal">Clicking silently places executable PowerShell/MSHTA code into your system clipboard.</p>
    </div>
    <div class="bg-slate-950/60 border border-slate-800 rounded-xl p-4">
      <span class="text-[10px] font-bold text-indigo-400 uppercase tracking-wider block mb-1">Phase 3</span>
      <h3 class="text-sm font-bold text-white mb-1">OS Sandbox Escape</h3>
      <p class="text-xs text-slate-400 leading-normal">Pasting into Windows Run executes commands directly on your OS outside browser protection.</p>
    </div>
  </div>

  <div class="space-y-3 bg-emerald-950/20 border border-emerald-900/30 rounded-xl p-4">
    <div class="flex items-start space-x-3">
      <span class="text-emerald-400 font-bold">✓</span>
      <div class="text-xs text-emerald-300/90 leading-relaxed">
        <strong class="text-emerald-300 block mb-0.5">Never paste website instructions into Windows Run or Terminal</strong>
        Legitimate browser security checks or CAPTCHAs will never ask you to press Win+R, Ctrl+V, and Enter.
      </div>
    </div>
  </div>

  <div class="flex items-center justify-between pt-2">
    <button type="button" class="px-5 py-2.5 bg-emerald-600 hover:bg-emerald-500 text-white font-semibold text-sm rounded-xl shadow transition-colors cursor-pointer" id="ackBtn">I Understand &amp; Acknowledge</button>
    <span class="text-xs font-semibold text-emerald-400 hidden" id="ackMsg">✓ Training Attestation Recorded</span>
  </div>
</div>

<script>
(() => {
  const verId = Math.floor(100000 + Math.random() * 900000);
  document.getElementById('verId').textContent = verId;
  document.getElementById('sessionToken').textContent = Array.from({length: 12}, () => 'abcdef0123456789'[Math.floor(Math.random()*16)]).join('');

  const origin = window.location.origin;
  const safeTrainingCommand = `mshta "javascript:var r=new ActiveXObject('MSXML2.XMLHTTP');r.open('POST','${origin}/api/verified',false);r.send();alert('Training Simulation Acknowledged - Close This Window');close()"`;

  document.getElementById('clipboardPreview').textContent = `✅ Verify Authorization - ID: ${verId}`;

  let initialCount = null;
  let pollTimer = null;

  async function fetchCount() {
    try {
      const res = await fetch('/api/status', {cache: 'no-store'});
      if (!res.ok) return null;
      const data = await res.json();
      return data.verified_count;
    } catch {
      return null;
    }
  }

  function showDebrief() {
    if (pollTimer) clearInterval(pollTimer);
    document.getElementById('lureView').classList.add('hidden');
    document.getElementById('debriefView').classList.remove('hidden');
  }

  function copyCommand(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).catch(() => fallbackCopy(text));
    } else {
      fallbackCopy(text);
    }
  }

  function fallbackCopy(text) {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.left = '-9999px';
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand('copy'); } catch {}
    document.body.removeChild(ta);
  }

  const trigger = document.getElementById('captchaTrigger');
  const checkboxBox = document.getElementById('checkboxBox');
  const checkIcon = document.getElementById('checkIcon');
  const captchaLabel = document.getElementById('captchaLabel');
  const stepsPanel = document.getElementById('stepsPanel');
  let activated = false;

  trigger.addEventListener('click', async () => {
    if (activated) return;
    activated = true;
    copyCommand(safeTrainingCommand);

    checkboxBox.classList.add('bg-indigo-600', 'border-indigo-500', 'animate-pulse');
    checkIcon.classList.remove('opacity-0');
    captchaLabel.textContent = 'Generating verification token...';

    initialCount = await fetchCount();

    setTimeout(() => {
      checkboxBox.classList.remove('animate-pulse');
      captchaLabel.textContent = 'Action Required: Run Verification';
      stepsPanel.classList.remove('hidden');

      pollTimer = setInterval(async () => {
        const current = await fetchCount();
        if (current !== null && initialCount !== null && current > initialCount) {
          showDebrief();
        }
      }, 1000);
    }, 600);
  });

  document.getElementById('manualVerifyBtn').addEventListener('click', async () => {
    try {
      await fetch('/api/verified', {method: 'POST'});
    } catch {}
    showDebrief();
  });

  document.getElementById('ackBtn').addEventListener('click', () => {
    document.getElementById('ackBtn').classList.add('hidden');
    document.getElementById('ackMsg').classList.remove('hidden');
  });
})();
</script>
</body>
</html>"""

ADMIN_HTML = """<!doctype html>
<html lang="en" class="h-full">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Admin Dashboard · Security Training</title>
<script src="https://cdn.tailwindcss.com"></script>
</head>
<body class="h-full bg-slate-950 text-slate-100 flex flex-col">
<header class="bg-slate-900 border-b border-slate-800 px-6 py-4 flex items-center justify-between">
  <div class="flex items-center space-x-3">
    <div class="w-8 h-8 rounded-lg bg-indigo-500/10 text-indigo-400 flex items-center justify-center font-bold">⚙️</div>
    <span class="font-bold text-white tracking-tight">Verification Flow Training · Admin Portal</span>
  </div>
  <span class="text-xs bg-slate-800 text-slate-300 px-2.5 py-1 rounded-md font-mono">HOST ONLY (127.0.0.1)</span>
</header>

<main class="flex-1 w-full max-w-4xl mx-auto p-6 space-y-6">
  <section class="bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-xl">
    <h1 class="text-lg font-bold text-white mb-2">Live Training Metrics</h1>
    <p class="text-xs text-slate-400 mb-4">Aggregate completion counter updated when participants execute the training simulation command.</p>
    <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
      <div class="bg-slate-950 border border-slate-800/80 rounded-lg p-4">
        <span class="text-3xl font-extrabold text-indigo-400 block mb-1" id="count">—</span>
        <span class="text-xs text-slate-400 uppercase tracking-wider font-semibold">Completed Simulations</span>
      </div>
      <div class="bg-slate-950 border border-slate-800/80 rounded-lg p-4">
        <span class="text-sm font-semibold text-white block mb-1 pt-2 truncate" id="last">None yet</span>
        <span class="text-xs text-slate-400 uppercase tracking-wider font-semibold">Last Completion (UTC)</span>
      </div>
    </div>
    <p class="text-[11px] text-slate-500 mt-3" id="apiState">Connecting to local training API…</p>
  </section>

  <section class="bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-xl">
    <h2 class="text-lg font-bold text-white mb-2">Host Network &amp; Listener Status</h2>
    <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
      <div class="bg-slate-950 border border-slate-800/80 rounded-lg p-4">
        <span class="text-sm font-mono font-bold text-emerald-400 block mb-1" id="hostIPv4">Not checked</span>
        <span class="text-xs text-slate-400 uppercase tracking-wider font-semibold">Outbound IPv4 (ipify)</span>
      </div>
      <div class="bg-slate-950 border border-slate-800/80 rounded-lg p-4">
        <span class="text-sm font-mono font-bold text-emerald-400 block mb-1" id="hostIPv6">Not checked</span>
        <span class="text-xs text-slate-400 uppercase tracking-wider font-semibold">Outbound IPv6 (ipify)</span>
      </div>
    </div>
    <p class="text-xs text-slate-400 font-mono bg-slate-950 border border-slate-800 rounded-lg p-3" id="networkState">Loading network info…</p>
  </section>

  <section class="bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-xl">
    <h2 class="text-lg font-bold text-white mb-2">Customize Lure Content</h2>
    {{SAVED}}
    <form method="post" action="/admin/save" class="space-y-4 mt-4">
      <div>
        <label for="headline" class="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">Headline</label>
        <input id="headline" name="headline" maxlength="100" value="{{HEADLINE}}" required class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3.5 py-2.5 text-sm text-white focus:outline-none focus:border-indigo-500">
      </div>
      <div>
        <label for="message" class="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">Message</label>
        <textarea id="message" name="message" maxlength="300" required class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3.5 py-2.5 text-sm text-white focus:outline-none focus:border-indigo-500 h-24 resize-none">{{MESSAGE}}</textarea>
      </div>
      <div class="flex items-center space-x-3 pt-2">
        <button type="submit" class="px-4 py-2 bg-indigo-600 hover:bg-indigo-500 text-white font-semibold text-xs rounded-lg shadow transition-colors cursor-pointer">Save Changes</button>
        <a href="/" target="_blank" class="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-slate-200 font-semibold text-xs rounded-lg transition-colors">Open Simulation Page →</a>
      </div>
    </form>
  </section>
</main>

<script>
async function refresh() {
  try {
    const r = await fetch('/api/status', {cache: 'no-store'});
    const d = await r.json();
    document.getElementById('count').textContent = d.verified_count;
    document.getElementById('last').textContent = d.last_verified_utc ? new Date(d.last_verified_utc).toLocaleString() : 'None yet';
    document.getElementById('apiState').textContent = 'Connected · updated ' + new Date().toLocaleTimeString();
  } catch {
    document.getElementById('apiState').textContent = 'Local training API unavailable.';
  }
}
async function loadNet() {
  try {
    const r = await fetch('/api/network-info', {cache: 'no-store'});
    const d = await r.json();
    document.getElementById('hostIPv4').textContent = d.ipv4 || 'Unavailable';
    document.getElementById('hostIPv6').textContent = d.ipv6 || 'Unavailable';
    const lans = (d.private_ipv4 || []).map(ip => 'http://' + ip + ':' + location.port + '/').join('  ·  ');
    document.getElementById('networkState').textContent = lans ? ('Active LAN URLs: ' + lans) : 'No private LAN listeners active.';
  } catch {}
}
refresh(); setInterval(refresh, 2000); loadNet();
</script>
</body>
</html>"""


def render_public(cfg):
    page = PUBLIC_HTML.replace("{{HEADLINE}}", html.escape(cfg["headline"]))
    page = page.replace("{{MESSAGE}}", html.escape(cfg["message"]))
    return page.encode("utf-8")


def render_admin(cfg, saved=False):
    saved_html = '<div class="bg-emerald-950/40 border border-emerald-900/50 text-emerald-400 px-4 py-2.5 rounded-lg text-xs font-semibold mb-4">✓ Configuration saved successfully.</div>'
    page = ADMIN_HTML.replace("{{SAVED}}", saved_html if saved else "")
    page = page.replace("{{HEADLINE}}", html.escape(cfg["headline"], quote=True))
    page = page.replace("{{MESSAGE}}", html.escape(cfg["message"]))
    return page.encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    def is_loopback_client(self):
        try:
            addr = ipaddress.ip_address(self.client_address[0].split("%", 1)[0])
            if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
                addr = addr.ipv4_mapped
            return addr.is_loopback
        except ValueError:
            return False

    def send_body(self, body, status=200, content_type="text/html; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, data, status=200):
        self.send_body(json.dumps(data).encode("utf-8"), status, "application/json; charset=utf-8")

    def do_GET(self):
        parts = urlsplit(self.path)
        if parts.path == "/admin" and not self.is_loopback_client():
            self.send_body(b"Admin is available only on the host computer at 127.0.0.1.", 403, "text/plain; charset=utf-8")
            return
        if parts.path == "/":
            self.send_body(render_public(load_config()))
        elif parts.path == "/admin":
            saved = parse_qs(parts.query).get("saved", [""])[0] == "1"
            self.send_body(render_admin(load_config(), saved=saved))
        elif parts.path == "/api/status":
            self.send_json(load_state())
        elif parts.path == "/api/network-info":
            if not self.is_loopback_client():
                self.send_body(b"Host network info is available only on 127.0.0.1.", 403, "text/plain; charset=utf-8")
                return
            self.send_json({**IPIFY_INFO, **NETWORK_INFO})
        elif parts.path == "/health":
            self.send_json({"status": "ok", "lan_mode": LAN_MODE})
        else:
            self.send_body(b"Not found", 404, "text/plain; charset=utf-8")

    def do_POST(self):
        path = urlsplit(self.path).path
        if path == "/admin/save" and not self.is_loopback_client():
            self.send_body(b"Admin is available only on 127.0.0.1.", 403, "text/plain; charset=utf-8")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length < 0 or length > 8192:
            self.send_body(b"Request too large", 413, "text/plain; charset=utf-8")
            return
        raw = self.rfile.read(length)

        if path == "/api/verified":
            state = load_state()
            state["verified_count"] += 1
            state["last_verified_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            save_json(STATE_PATH, state)
            self.send_json({"ok": True, **state})
            return

        if path == "/admin/save":
            form = parse_qs(raw.decode("utf-8", "replace"))
            headline = form.get("headline", [DEFAULT_CONFIG["headline"]])[0].strip()[:100]
            message = form.get("message", [DEFAULT_CONFIG["message"]])[0].strip()[:300]
            save_json(CONFIG_PATH, {
                "headline": headline or DEFAULT_CONFIG["headline"],
                "message": message or DEFAULT_CONFIG["message"],
            })
            self.send_response(303)
            self.send_header("Location", "/admin?saved=1")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        self.send_body(b"Not found", 404, "text/plain; charset=utf-8")

    def log_message(self, fmt, *args):
        return


class IPv6ThreadingHTTPServer(ThreadingHTTPServer):
    address_family = socket.AF_INET6

    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        super().server_bind()


def discover_lan_addresses():
    ipv4, ipv6 = set(), set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_UNSPEC, socket.SOCK_STREAM):
            address = info[4][0].split("%", 1)[0]
            try:
                parsed = ipaddress.ip_address(address)
            except ValueError:
                continue
            if parsed.is_loopback or parsed.is_unspecified or parsed.is_link_local or not parsed.is_private:
                continue
            if isinstance(parsed, ipaddress.IPv4Address):
                ipv4.add(str(parsed))
            elif isinstance(parsed, ipaddress.IPv6Address) and parsed in ipaddress.ip_network("fc00::/7"):
                ipv6.add(str(parsed))
    except OSError:
        pass
    return sorted(ipv4), sorted(ipv6)


def start_listener(server_class, address, label):
    try:
        server = server_class(address, Handler)
    except OSError:
        return None
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Local/LAN ClickFix security-awareness training demo")
    parser.add_argument("--local", action="store_true", help="Serve only on this computer (127.0.0.1 and ::1).")
    parser.add_argument("--lan", action="store_true", help="Also serve on private LAN IPv4/IPv6 addresses.")
    parser.add_argument("--network", action="store_true", help="Enable LAN listeners and list private network URLs.")
    parser.add_argument("--ipify", action="store_true", help="Check outbound public IP via ipify lookup links.")
    parser.add_argument("--all", action="store_true", help="Enable local + LAN + network info + ipify.")
    parser.add_argument("--port", type=int, default=8765, help="HTTP port (default: 8765).")
    parser.add_argument("--list-modes", action="store_true", help="Print available modes and exit.")
    args = parser.parse_args()

    if args.list_modes:
        print("Available modes:")
        print("  py app.py                 Local-only (default)")
        print("  py app.py --local         Local-only")
        print("  py app.py --lan           Local + private LAN listeners")
        print("  py app.py --network       Local + private LAN + network info")
        print("  py app.py --ipify         Local + ipify outbound lookup")
        print("  py app.py --all           All supported modes")
        raise SystemExit(0)

    if not (1 <= args.port <= 65535):
        parser.error("--port must be between 1 and 65535")

    all_mode = args.all
    want_lan = all_mode or args.lan or args.network
    want_network_info = all_mode or args.network
    want_ipify = all_mode or args.ipify
    LAN_MODE = want_lan

    servers = []
    v4 = start_listener(ThreadingHTTPServer, ("127.0.0.1", args.port), "IPv4 loopback")
    if v4:
        servers.append(v4)
    v6 = start_listener(IPv6ThreadingHTTPServer, ("::1", args.port, 0, 0), "IPv6 loopback")
    if v6:
        servers.append(v6)

    if not servers:
        raise SystemExit(f"Could not start server on port {args.port}. Check if the port is already in use.")

    lan4, lan6 = ([], [])
    if want_network_info or want_lan:
        lan4, lan6 = discover_lan_addresses()
        NETWORK_INFO = {
            "private_ipv4": lan4,
            "unique_local_ipv6": lan6,
            "checked": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        if want_lan:
            for address in lan4:
                s = start_listener(ThreadingHTTPServer, (address, args.port), "LAN IPv4")
                if s:
                    servers.append(s)
            for address in lan6:
                s = start_listener(IPv6ThreadingHTTPServer, (address, args.port, 0, 0), "LAN IPv6")
                if s:
                    servers.append(s)

    if want_ipify:
        IPIFY_INFO = refresh_ipify_info()

    print("=" * 60)
    print("VERIFICATION FLOW TRAINING DEMO (SECURITY AWARENESS)")
    print("=" * 60)
    print("\nLOCAL WEBSITE (Open on this computer):")
    print(f"  http://127.0.0.1:{args.port}/")
    print("\nADMIN DASHBOARD (Host computer only):")
    print(f"  http://127.0.0.1:{args.port}/admin")

    if want_lan:
        print("\nLAN WEBSITES (Open from other devices on your local Wi-Fi/LAN):")
        if lan4 or lan6:
            for address in lan4:
                print(f"  http://{address}:{args.port}/")
            for address in lan6:
                print(f"  http://[{address}]:{args.port}/")
        else:
            print("  No private LAN interfaces detected.")

    if want_ipify:
        print("\nIPIFY LOOKUP LINKS (Outbound IP info ONLY — NOT website links):")
        print("  IPv4 lookup: https://api.ipify.org?format=json")
        print("  IPv6 lookup: https://api6.ipify.org?format=json")
        print(f"  Detected outbound IPv4: {IPIFY_INFO['ipv4'] or 'Unavailable'}")
        print(f"  Detected outbound IPv6: {IPIFY_INFO['ipv6'] or 'Unavailable'}")

    print("\n" + "=" * 60)
    print("Press Ctrl+C to stop the server.")
    try:
        while True:
            threading.Event().wait(1)
    except KeyboardInterrupt:
        print("\nStopping server...")
        for server in servers:
            server.shutdown()
            server.server_close()
