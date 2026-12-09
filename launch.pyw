"""Job Hunter Lite launcher (the desktop and Start-menu shortcut on Windows; `./start.sh` on Mac and Linux).
Reuses a running server, else starts one hidden on a free port and opens the app in the browser: the Settings page the
first time (no approved profile yet), the daily digest after that. Server output goes to .as/app.log.

2.0.7 (7 Dec 2026, after a Windows PC froze on 2.0.6):
- never silent: if the app is not answering yet, a "Starting Job Hunter Lite..." page opens in the browser at once and
  turns into the app when it is ready (it says why a first start can be slow: antivirus checks);
- one server only: a lock file means a second click while it is starting does nothing, and a server that is busy (its
  port is open but it is slow to answer) is waited for, never doubled;
- waits up to 3 minutes (antivirus scans can hold a first start), then says plainly what to do.
Copyright (c) 2026 Conor Corcoran (HI AI Design). Apache License 2.0: see LICENSE."""
import json, os, socket, subprocess, sys, threading, time, urllib.request, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AS = ROOT / ".as"
PORT_FILE = AS / "app_port"
LOCK_FILE = AS / "launch.lock"
WINDOWS = os.name == "nt"
WAIT_SECONDS = 180
ANTIVIRUS = ("The first start after installing can take a minute or two while your antivirus (for example AVG, Avast or "
             "Norton) checks Job Hunter Lite. If your antivirus asks about python.exe or pythonw.exe in the JobHunterLite "
             "folder, allow it: that is Job Hunter Lite.")


def alive(port, timeout=3):
    try: return urllib.request.urlopen(f"http://127.0.0.1:{port}/api/run", timeout=timeout).status == 200
    except Exception: return False


def listening(port):
    """The port is open (a server is there, perhaps still busy starting)."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1): return True
    except OSError: return False


def free_port(lo=8770, hi=9000):
    for p in range(lo, hi):
        with socket.socket() as s:
            try: s.bind(("127.0.0.1", p)); return p
            except OSError: pass
    raise SystemExit("no free port in 8770-9000")


def say(msg):
    if WINDOWS:
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, msg, "Job Hunter Lite", 0x10); return
        except Exception: pass
    print(msg, file=sys.stderr)


def first_page(port):
    try:
        s = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/settings", timeout=5))
        return "#/digest" if s.get("profile_approved") else "#/setup"
    except Exception:
        return "#/setup"


class Lock:
    """One launcher at a time. The operating system frees the lock if the launcher dies, so it can never get stuck."""
    def __init__(self, path): self.path, self.f = path, None

    def acquire(self):
        self.f = open(self.path, "a+")
        try:
            if WINDOWS:
                import msvcrt
                self.f.seek(0); msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            self.f.close(); self.f = None
            return False

    def release(self):
        if self.f:
            try: self.f.close()   # closing the file frees the lock
            except OSError: pass
            self.f = None


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Starting Job Hunter Lite</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#153B66;color:#fff;
font:16px/1.5 "Segoe UI",system-ui,-apple-system,sans-serif}main{max-width:34rem;padding:2rem;text-align:center}
h1{font-weight:600;font-size:1.6rem;margin:0 0 .5rem}.dot{display:inline-block;width:.6rem;height:.6rem;margin:0 .2rem;border-radius:50%;
background:#B6E6CB;animation:b 1.2s infinite}.dot:nth-child(2){animation-delay:.2s}.dot:nth-child(3){animation-delay:.4s}
@keyframes b{0%,80%,100%{opacity:.2}40%{opacity:1}}p{color:#d6e2ee}#slow,#err{display:none;background:#1E4A7A;border-radius:.6rem;
padding:1rem;margin-top:1.2rem;text-align:left}#err{background:#602C3A}small{color:#B0C0D0}</style></head>
<body><main><h1>Starting Job Hunter Lite</h1><div><span class="dot"></span><span class="dot"></span><span class="dot"></span></div>
<p>This page turns into the app when it is ready. Please keep it open and do not click the icon again.</p>
<div id="slow">__ANTIVIRUS__</div><div id="err"></div><p><small>Job Hunter Lite by Job Fair AI</small></p></main>
<script>
var t0=Date.now();
function poll(){fetch('/ready',{cache:'no-store'}).then(function(r){return r.json()}).then(function(d){
 if(d.url){location.replace(d.url);return}
 if(d.error){var e=document.getElementById('err');e.textContent=d.error;e.style.display='block';return}
 if(Date.now()-t0>15000)document.getElementById('slow').style.display='block';
 setTimeout(poll,1000)}).catch(function(){setTimeout(poll,2000)})}
poll();
</script></body></html>"""


class Waiting:
    """A tiny page on its own local port that says "Starting..." and sends the browser to the app once it answers."""
    def __init__(self):
        self.state = {}
        page = PAGE.replace("__ANTIVIRUS__", ANTIVIRUS).encode("utf-8")
        state = self.state

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def do_GET(self):
                body, kind = (json.dumps(state).encode(), "application/json") if self.path.startswith("/ready") else (page, "text/html; charset=utf-8")
                self.send_response(200); self.send_header("Content-Type", kind); self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def finish(self, **state):
        self.state.update(state)
        time.sleep(4)   # the page asks every second: let it read the answer before the launcher exits
        self.httpd.shutdown()


def start_server(port):
    exe = Path(sys.executable)
    if WINDOWS and exe.with_name("pythonw.exe").exists(): exe = exe.with_name("pythonw.exe")
    log = open(AS / "app.log", "a", encoding="utf-8")
    extra = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS} if WINDOWS else {"start_new_session": True}
    subprocess.Popen([str(exe), "-s", "-m", "workflows.daily_jobs", "serve", "--port", str(port)], cwd=ROOT, stdout=log, stderr=log,
                     env={**os.environ, "PYTHONIOENCODING": "utf-8", "ASX_ROOT": str(ROOT)}, **extra)


def main(open_browser=True, wait_seconds=WAIT_SECONDS):
    AS.mkdir(exist_ok=True)
    lock = Lock(LOCK_FILE)
    if not lock.acquire():
        return None   # another launcher is starting Job Hunter Lite and has already opened the "Starting" page
    try: return _main(open_browser, wait_seconds)
    finally: lock.release()


def _main(open_browser, wait_seconds):
    port = int(PORT_FILE.read_text()) if PORT_FILE.exists() and PORT_FILE.read_text().strip().isdigit() else None
    if port and alive(port):
        if open_browser: webbrowser.open(f"http://127.0.0.1:{port}/{first_page(port)}")
        return port
    waiting = None
    if open_browser:
        try:
            waiting = Waiting(); webbrowser.open(f"http://127.0.0.1:{waiting.port}/")
        except Exception: waiting = None
    if port and listening(port):   # a port that is open but slow to answer is our server, busy: give it a minute, never double it
        busy_until = time.time() + 60
        while time.time() < busy_until and not alive(port): time.sleep(0.5)
        if not alive(port): port = None   # not ours, or stuck: start a fresh one on another port
    else:
        port = None
    if not port:
        port = free_port(); PORT_FILE.write_text(str(port))
        start_server(port)
    deadline = time.time() + wait_seconds
    while time.time() < deadline and not alive(port):
        time.sleep(0.5)
    if not alive(port):
        try: lines = (AS / "app.log").read_text(encoding="utf-8", errors="replace").splitlines()[-12:]
        except OSError: lines = []
        msg = ("Job Hunter Lite did not start within " + str(wait_seconds // 60) + " minutes.\n\n" + ANTIVIRUS +
               "\n\nThen restart the computer and click the Job Hunter Lite icon once. If it still does not start, email "
               "the two files below to contact@job-fairai.com:\n" + str(AS / "app.log") + "\n" +
               os.path.join(os.environ.get("TEMP", "/tmp"), "JobHunterLite-setup-log.txt"))
        if waiting: threading.Thread(target=waiting.finish, kwargs={"error": msg}, daemon=True).start()
        say(msg + "\n\nLast lines of .as/app.log:\n\n" + "\n".join(lines)[-1200:])
        raise SystemExit(1)
    url = f"http://127.0.0.1:{port}/{first_page(port)}"
    if waiting: waiting.finish(url=url)
    elif open_browser: webbrowser.open(url)
    return port


if __name__ == "__main__":
    main()
