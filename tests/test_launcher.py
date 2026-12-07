"""The launcher (launch.pyw, 2.0.7): never silent, one server only. No real server is started: start_server is faked.
Run: python tests/test_launcher.py"""
import importlib.util, json, shutil, socket, sys, tempfile, threading, time, urllib.request
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp())
shutil.copy(SRC / "launch.pyw", TMP / "launch.py")
spec = importlib.util.spec_from_file_location("launch", TMP / "launch.py"); L = importlib.util.module_from_spec(spec); spec.loader.exec_module(L)
OPENED, STARTED = [], []
L.webbrowser.open = lambda url: OPENED.append(url)


def get(url): return urllib.request.urlopen(url, timeout=5).read().decode("utf-8")


# 1. The "Starting" page: says what is happening and why it can be slow, and hands over the app address when ready
w = L.Waiting()
page = get(f"http://127.0.0.1:{w.port}/")
assert "Starting Job Hunter Lite" in page and "antivirus" in page and "do not click the icon again" in page
assert json.loads(get(f"http://127.0.0.1:{w.port}/ready")) == {}
threading.Thread(target=w.finish, kwargs={"url": "http://127.0.0.1:1/#/digest"}, daemon=True).start(); time.sleep(0.3)
assert json.loads(get(f"http://127.0.0.1:{w.port}/ready"))["url"].endswith("#/digest")
print("ok: the Starting page says why a first start can be slow and turns into the app")

# 2. The lock: a second launcher while one is starting does nothing; the lock is free again afterwards
L.AS.mkdir(exist_ok=True)
first = L.Lock(L.LOCK_FILE); assert first.acquire()
assert L.main() is None and not OPENED, "a second launcher must not open anything or start a server"
first.release()
second = L.Lock(L.LOCK_FILE); assert second.acquire(); second.release()
print("ok: one launcher at a time (a second click while starting does nothing)")


# 3. A cold start opens the Starting page at once, starts ONE server, and the page gets the app address
class FakeApp:
    """Stands in for the Job Hunter Lite server: answers /api/run and /api/settings."""
    def __init__(self, port):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                b = json.dumps({"profile_approved": True} if self.path.startswith("/api/settings") else {"running": False}).encode()
                self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", port), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()


def fake_start(port):
    STARTED.append(port)
    threading.Timer(1.5, lambda: FakeApp(port)).start()   # a slow start: the Starting page is already open meanwhile


L.start_server = fake_start
pages = []
L.webbrowser.open = lambda url: (OPENED.append(url), pages.append(url))
port = L.main(wait_seconds=30)
assert STARTED == [port], STARTED
assert len(OPENED) == 1 and "/#/" not in OPENED[0], f"the Starting page opens first, alone: {OPENED}"
print("ok: a cold start opens the Starting page at once and starts one server")

# 4. Started again while it runs: no new server, the app opens directly
OPENED.clear()
for _ in range(5): assert L.main() == port
assert STARTED == [port] and OPENED == [f"http://127.0.0.1:{port}/#/digest"] * 5
print("ok: five more starts reuse the running server")

# 5. A busy server (port open, slow to answer) is waited for, not doubled
STARTED.clear(); OPENED.clear()
busy = socket.socket(); busy.bind(("127.0.0.1", 0)); busy.listen(); bport = busy.getsockname()[1]
L.PORT_FILE.write_text(str(bport))
def becomes_ready():
    time.sleep(2); busy.close(); FakeApp(bport)
threading.Thread(target=becomes_ready, daemon=True).start()
assert L.main(wait_seconds=30) == bport and STARTED == [], STARTED
print("ok: a busy server is waited for, never started twice")
shutil.rmtree(TMP, ignore_errors=True)
print("ALL LAUNCHER TESTS PASS")
