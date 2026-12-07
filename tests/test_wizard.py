"""Job Hunter Lite 2.0.2 (owner 30 Nov 2026): Choose your AI (six paths), several CVs into one master, the best-results card,
costs in the person's currency, the plain-words sweep and the locked "Add a job from another site". All local: every network
call is faked. Run: python tests/test_wizard.py"""
import http.client, json, os, re, shutil, sys, tempfile, threading, time, zipfile
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp()); os.environ["ASX_ROOT"] = str(TMP)
os.environ["JHL_HOME"] = str(TMP / "home"); (TMP / "home" / "Desktop").mkdir(parents=True)
os.environ["JHL_CLAUDE_CONFIG"] = str(TMP / "home" / "Claude" / "claude_desktop_config.json")
for k in ("OPENROUTER_API_KEY", "ASX_LLM_PROVIDER", "ADZUNA_APP_ID", "ADZUNA_APP_KEY", "OLLAMA_HOST"): os.environ.pop(k, None)
shutil.copytree(SRC / "skills", TMP / "skills"); os.chdir(TMP); sys.path.insert(0, str(SRC))

import requests
from asx import call, config, db
from pipeline import checks, finder, money, onboard, settings, webapp, wizard

config.write_default_config(); db.init_db()
APP = (SRC / "web" / "app.html").read_text(encoding="utf-8")
KEY = "sk-or-v1-" + "a" * 40


class R:
    def __init__(self, code, body=None): self.status_code, self._b = code, body or {}
    def json(self): return self._b


# ---------------------------------------------------------------- 1. Quickest free setup: key, free router, Jev off
try: wizard.save_key({"key": "not-a-key"}); raise AssertionError("bad key accepted")
except ValueError as e: assert str(e) == wizard.BAD_KEY
wizard.save_key({"key": KEY})
c = config.load_config()
assert c["provider"] == "openrouter" and c["openrouter_free"] is True and c["model"] == "openrouter/free" and c["features"]["jev"] is False
assert os.environ["OPENROUTER_API_KEY"] == KEY and KEY in (TMP / ".env").read_text(encoding="utf-8")
SEEN = []
real_run = call._run
call._run = lambda kind, url, payload, model, *a, **k: SEEN.append(model) or "ok"
call.llm_call("s", "u", "wf", "step", skill="judge")
assert SEEN[-1] == "openrouter/free", SEEN                          # every writing call on the free router
call._run = real_run
for code, want in ((401, wizard.BAD_KEY), (429, wizard.LIMIT)):
    wizard._post = lambda url, payload, headers=None, timeout=60, stream=False, code=code: R(code)
    assert wizard.test_brain() == {"ok": False, "message": want}
wizard._post = lambda url, payload, headers=None, timeout=60, stream=False: R(200, {"choices": [{"message": {"content": "OK"}}]})
assert wizard.test_brain()["ok"] and "OK" in wizard.test_brain()["message"]
wizard._connector_tools = lambda: ["list_jobs", "get_job", "get_master_cv", "get_writing_rules", "save_document"]
r = wizard.test({}); assert r["ok"] and set(r) == {"brain", "engine", "ok"}
wizard._connector_tools = lambda: ["list_jobs"]
assert not wizard.test({"parts": ["engine"]})["ok"]
wizard._connector_tools = lambda: ["list_jobs", "get_job", "get_master_cv", "get_writing_rules", "save_document"]
print("ok: free setup: key checked, free router for every writing call, Jev off; plain errors for a bad key and the 50-a-day limit")

# ---------------------------------------------------------------- 2. the two paid paths
wizard.save_key({"key": KEY, "mode": "router"})
c = config.load_config()
assert c["provider"] == "openrouter" and not c["openrouter_free"] and c["model"] == config.DEFAULT["model"] and c["features"]["jev"] is True
call.claude_bin = lambda cfg=None: str(TMP / "claude.exe"); (TMP / "claude.exe").write_text("x")
assert wizard.claude_plan()["found"]
wizard.use_plan(); wizard.save_key({"keep": True, "mode": "jev"})
c = config.load_config(); assert c["provider"] == "claude-code" and c["features"]["jev"] is True and not c["openrouter_free"]
checks.check_jev = lambda cfg, title=None: (False, "HTTP 402: insufficient credits")
assert "credit" in wizard.test_jev()["message"]
checks.check_jev = lambda cfg, title=None: (True, "answered")
checks.check_llm = lambda cfg, title=None: (True, "answered correctly")
r = wizard.test({"parts": ["plan", "jev", "engine"]}); assert r["ok"] and r["plan"]["message"].startswith("AI Brain responding (your Claude plan)")
call.claude_bin = lambda cfg=None: "claude"; wizard.shutil.which = lambda name: None
try: wizard.use_plan(); raise AssertionError("no Claude Code, still saved")
except ValueError as e: assert "not found" in str(e)
print("ok: paid paths: everything through OpenRouter (Jev on, a paid AI Brain); Claude plan + Jev; Jev's credit error in plain words")

# ---------------------------------------------------------------- 3. 100% private: Ollama found, brain picked, download progress
def down(url, headers=None, timeout=8): raise requests.ConnectionError("down")
wizard._get = down
assert wizard.ollama()["found"] is False
TAGS = {"models": [{"name": "mistral:7b"}, {"name": "gemma3:latest"}]}
wizard._get = lambda url, headers=None, timeout=8: R(200, TAGS)
o = wizard.ollama(); assert o["found"] and o["best"] == "gemma3:latest"
try: wizard.use_local({"model": "nope"}); raise AssertionError("unknown brain accepted")
except ValueError: pass
wizard.use_local({"model": "gemma3:latest"})
c = config.load_config(); assert c["provider"] == "local" and c["local_llm"]["model"] == "gemma3:latest" and c["local_llm"]["url"].endswith("/v1/chat/completions")
class Stream:
    status_code = 200
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def iter_lines(self, chunk_size=64):
        for i in range(5): yield json.dumps({"status": "pulling", "total": 100, "completed": i * 25}).encode()
        yield b'{"status":"success"}'
wizard._post = lambda url, payload, headers=None, timeout=60, stream=False: Stream()
wizard.pull_start({})
for _ in range(100):
    if wizard.pull_state()["done"]: break
    time.sleep(0.05)
p = wizard.pull_state(); assert p["done"] and not p["error"] and p["completed"] == 100 and p["model"] == "gemma3", p
class Cut(Stream):
    def iter_lines(self, chunk_size=64): yield json.dumps({"status": "pulling", "total": 100, "completed": 40}).encode()
wizard._post = lambda url, payload, headers=None, timeout=60, stream=False: Cut()
wizard.pull_start({})
for _ in range(100):
    if wizard.pull_state()["done"]: break
    time.sleep(0.05)
assert wizard.pull_state()["error"], "a cut download is not shown as finished"
print("ok: private: Ollama found or not, the best brain chosen, the download runs with progress, the brain saved")

# ---------------------------------------------------------------- 4. Claude Desktop extension and copy-and-paste
r = wizard.save_extension()
z = zipfile.ZipFile(r["path"]); assert Path(r["path"]).parent == TMP / "home" / "Desktop" and set(z.namelist()) == {"manifest.json", "server/launch.py"}
m = json.loads(z.read("manifest.json"))
assert m["manifest_version"] == "0.3" and m["name"] == "job-hunter-lite" and m["server"]["mcp_config"]["env"]["ASX_ROOT"] == str(config.ROOT)
assert m["version"] == json.loads((SRC / "product.json").read_text(encoding="utf-8"))["version"] and "${__dirname}" in m["server"]["mcp_config"]["args"][0]
t = wizard.skills_text()
assert "FACTS COME ONLY FROM MY CV" in t and "NEEDS DATA" in t and "get_master_cv" not in t and "JSON" not in t and "state." not in t
print("ok: the extension file (manifest, launcher, this computer's paths, the version) on the desktop; the chat instructions are plain")

# ---------------------------------------------------------------- 5. finish, setup steps
try: wizard.finish({"path": "nope"}); raise AssertionError("unknown path accepted")
except ValueError: pass
wizard.finish({"path": "copy"}); assert db.get_state("ai_setup")["path"] == "copy"
step = next(s for s in webapp.setup_steps()["steps"] if s["key"] == "ai")
assert step["status"] == "done" and step["href"] == "#/ai"
# review fixes: private / claude / copy switch Jev off; jev mode never keeps the free router; model checked before the key
config.update_config(["features", "jev"], True); wizard.finish({"path": "claude"}); assert config.load_config()["features"]["jev"] is False
config.update_config(["model"], "openrouter/free"); wizard.save_key({"keep": True, "mode": "jev"}); assert config.load_config()["model"] == config.DEFAULT["model"]
before = (TMP / ".env").read_text(encoding="utf-8")
try: wizard.save_key({"key": "sk-or-v1-" + "b" * 40, "model": "bad model!", "mode": "router"}); raise AssertionError("bad model accepted")
except ValueError: assert (TMP / ".env").read_text(encoding="utf-8") == before        # the key was not saved either
assert wizard.test({"parts": [["x"], 3]})["ok"] is False and wizard._plain("generate accurate text") == ""
print("ok: the choice is kept (wizard offered once); step 4 opens the wizard and shows done; the private, Claude Desktop and copy paths switch Jev off")

# ---------------------------------------------------------------- 6. money in the person's currency
XML = "<Cube time='2026-11-27'><Cube currency='USD' rate='1.05'/><Cube currency='GBP' rate='0.83'/></Cube>"
money._fetch = lambda: XML
finder._geocode = lambda city, cc: None
finder.set_place("fr", "Lyon"); v = money.view()
assert v["code"] == "EUR" and abs(v["rate"] - 1 / 1.05) < 1e-4 and v["source"] == "ecb" and v["date"] == "2026-11-27", v
assert money.about(0.12) == "€0.11"
finder.set_place("gb", "London"); v = money.view(); assert v["code"] == "GBP" and abs(v["rate"] - 0.83 / 1.05) < 1e-4 and money.about(0.12).startswith("£")
finder.set_place("us", "Austin"); assert money.view()["rate"] == 1.0 and money.about(0.12) == "$0.12"
def offline(): raise requests.ConnectionError("offline")
db.set_state("fx", None); money._fetch = offline
finder.set_place("fr", "Lyon"); assert money.view()["source"] == "approximate"
CALLS = []
def offline_count(): CALLS.append(1); offline()
money._fetch = offline_count
money.view(); money.view(); assert len(CALLS) == 0                                 # one try a day: no new wait on every page
b = webapp.best_results(); assert [i["key"] for i in b["items"]] == ["claude", "adzuna", "jev"] and "€" in b["items"][2]["what"]
assert "€" in next(f for f in settings.view()["features"] if f["id"] == "jev")["what"]
print("ok: costs in euros, pounds or dollars from the country searched (ECB rate, dated; approximate when offline); best-results card")

# ---------------------------------------------------------------- 7. several CVs: merged by an AI, refused plainly without one
config.update_config(["provider"], "none")
try: onboard.make_master_many(["a.docx", "b.docx"]); raise AssertionError("merged with no AI")
except ValueError as e: assert "Master CV Builder" in str(e)
srv = webapp.ThreadingHTTPServer(("127.0.0.1", 0), webapp.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
PORT = srv.server_address[1]
def post(path, body):
    cn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10); cn.request("POST", path, body=json.dumps(body))
    r = cn.getresponse(); return r.status, json.loads(r.read() or b"{}")
st, body = post("/api/cv/upload", {"files": [{"name": "a.txt", "data": "YQ=="}, {"name": "b.txt", "data": "Yg=="}]})
assert st == 400 and "Master CV Builder" in body["error"], (st, body)
assert not list((TMP / "cv").glob("uploads/*")), "nothing saved"
st, body = post("/api/cv/upload", {"files": [{"name": f"{i}.txt", "data": "YQ=="} for i in range(6)]}); assert st == 400 and "up to 5" in body["error"]
for path in ("/api/wizard", "/api/money", "/api/best", "/api/wizard/ollama", "/api/wizard/claude"):
    cn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10); cn.request("GET", path); assert cn.getresponse().status == 200, path
cn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10); cn.request("GET", "/api/wizard/instructions.txt")
rr = cn.getresponse(); assert rr.status == 200 and "attachment" in rr.getheader("Content-Disposition"); rr.read()
st, body = post("/api/cv/upload", {"files": ["not a file"]}); assert st == 400 and "one piece" in body["error"]
srv.shutdown()
print("ok: several CVs need an AI (plain message, nothing saved), up to 5 at once; the wizard routes answer")

# ---------------------------------------------------------------- 8. the screens: wizard, plain words, locked tracker option
for s in ("async function viewAi()", "ai: viewAi", 'data-wz="${k}"', "For the best results (paid)", "Quickest Free Setup", "100% Private & Offline",
          "Use Inside Claude Desktop", "Zero-Setup Copy & Paste", "Your Claude Plan + Jev", "Everything Through OpenRouter",
          "Paste from Clipboard", "Download Recommended AI Brain", "Save Extension File", "Copy All Instructions", "Download as .txt File",
          'id="trkMoreBtn"', "hidden multiple accept", "download the Master CV Builder", "async function bestCard()",
          "Change setup", "function moneyNote()"):
    assert s in APP, s
visible = re.sub(r"/api/[\w/.-]+|JSON\.\w+|\.json\b|mcpServers|application/json|X-Turnstile-Token|openrouter\.ai/[\w/]+", "", APP)
for word in (r"\bMCP\b", r"\bLLMs?\b", r"\bendpoint\b", r"API key", r"\bAPIs\b", r"valid JSON"):
    assert not re.search(word, visible), word
assert any("Add a job from another site" in l[0] for l in settings.LOCKED)          # still listed in Settings (locked features)
assert 'id="addJobLocked"' not in APP, "owner 1 Dec 2026: the locked button is off the tracker; it is listed in Settings only"
print("ok: the screens: six ways in two groups, plain words only, the locked full-version options listed in Settings")

print("\nALL LITE 2.0.2 TESTS PASSED")
