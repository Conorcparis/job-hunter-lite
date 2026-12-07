"""Settings page backend (pipeline/settings.py), AI providers (asx/call.py) and what each switch really changes in a run.
All network faked. Run: python tests/test_settings.py"""
import json, os, shutil, sys, tempfile, threading, urllib.request
from datetime import date
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp()); os.environ["ASX_ROOT"] = str(TMP)
for k in ("OPENROUTER_API_KEY", "ASX_LLM_PROVIDER", "ADZUNA_APP_ID", "ADZUNA_APP_KEY", "LOCAL_LLM_API_KEY"): os.environ.pop(k, None)
os.environ["JHL_CLAUDE_CONFIG"] = str(TMP / "claude" / "claude_desktop_config.json")
shutil.copytree(SRC / "skills", TMP / "skills"); os.chdir(TMP); sys.path.insert(0, str(SRC))

import requests
from asx import call, config, db
from pipeline import settings, webapp
from workflows import daily_jobs as wf

config.write_default_config(); db.init_db()
PROFILE = {"target_roles": ["Head of Customer Success"], "seniority": "senior", "years_experience": 12,
           "skills": [{"name": "customer success", "years": 8}, {"name": "renewals", "years": 6}], "languages": [], "locations": ["Lyon"], "summary": "CS lead"}
SENT = []
def fake_post(url, headers, payload, timeout):
    SENT.append((url, headers, payload))
    return 200, {"choices": [{"message": {"content": '{"ok": true}'}, "finish_reason": "stop"}], "usage": {}}
call._post, call._sleep = fake_post, lambda s: None

# ---------------------------------------------------------------- 1. a stranger's first start: no AI, no key
v = settings.view(); f = {x["id"]: x for x in v["features"]}
assert v["provider"] == "none" and not call.ai_on() and not call.jev_on()
assert not f["jev"]["available"] and "OpenRouter key" in f["jev"]["why_not"] and not f["jev"]["on"]
assert not f["judge"]["available"] and not f["writing"]["available"] and not f["careers_pages"]["available"]
assert f["jobfair_link"]["available"] and f["jobfair_link"]["on"] and not f["remote_tab"]["available"], "remote tab needs a profile"
assert {l["label"] for l in v["locked"]} >= {"Email connector and recruiter inbox", "Enrich: the full ad text for thin postings"}
try: settings.save({"features": {"judge": True}}); raise AssertionError("judge switched on with no AI")
except ValueError as e: assert "AI provider" in str(e)
try: call.llm_call("s", "u", "daily_jobs", "t"); raise AssertionError("LLM call with no AI")
except call.CallError as e: assert e.error_type == "ai_off"
try: call.jev_call("s", {"q": {"type": "noul", "instructions": "x"}}, "daily_jobs", "t"); raise AssertionError("Jev with no key")
except call.CallError as e: assert e.error_type == "ai_off"
assert not SENT, "nothing left this computer"
print("ok: first start = no AI, no key; AI switches greyed out with the reason; nothing is sent")

# ---------------------------------------------------------------- 2. a whole run with no AI: free screen, screen-only scores, a digest
db.set_state("profile", PROFILE); db.set_state("profile_approved", True)
db.set_state("cv_text", "Head of Customer Success. Raised gross revenue retention, renewals playbook, onboarding, SaaS accounts.")
today = date.today().isoformat()
def job(i, title, desc):
    return {"id": f"j{i}", "title": title, "company": f"Co{i}", "location": "Lyon", "url": f"https://x.example/{i}", "description": desc,
            "source": "greenhouse:x", "direct": True, "first_seen": today, "contract": "cdi"}
jobs = [job(1, "Head of Customer Success", "Lead customer success and renewals for our SaaS accounts. 10 years experience. " * 5),
        job(2, "Customer Success Director", "Own renewals, onboarding and customer success strategy. " * 5),
        job(3, "Night Nurse", "Patient care in a hospital ward at night. Débutants acceptés. " * 5),
        job(4, "Customer Success Intern", "Internship supporting the customer success team. " * 5)]
for j in jobs: db.put_record("job", j["id"], j, "candidate")
cfg = config.load_config()
wf.jev_screen(cfg, PROFILE)
st = {k: (s, j) for k, s, j in db.list_records("job")}
assert st["j1"][1]["screened_by"] == "free" and st["j1"][0] == "screened" and st["j3"][0] == "jev_dropped", {k: v[0] for k, v in st.items()}
assert st["j1"][1]["jev"] > st["j3"][1]["jev"] and st["j1"][1]["jev"] > st["j4"][1]["jev"], "the right job ranks above the nurse and the intern"
wf.structure(cfg, PROFILE); wf.judge(cfg, PROFILE, db.get_state("cv_text"), today)
st = {k: (s, j) for k, s, j in db.list_records("job")}
assert st["j1"][0] == "scored" and st["j1"][1]["screen_only"] and "free screen" in st["j1"][1]["reason"] and ("Your CV: “" in st["j1"][1]["reason"] or "no line of your CV" in st["j1"][1]["reason"])
assert "judge_adj" not in st["j1"][1] and 0 < st["j1"][1]["final"] <= 10
config.update_config(["pipeline", "min_score"], 3.0)
n = wf.rank_digest(config.load_config(), today)
assert n >= 1 and not SENT, "a digest with no AI call at all"
print(f"ok: a run with no AI: free screen kept the right jobs, scored them by the screen alone, {n} in the digest, nothing sent")

# ---------------------------------------------------------------- 3. a local model (Ollama / LM Studio)
class R:
    def __init__(self, code, data): self.status_code, self._d = code, data
    def json(self): return self._d
settings._get = lambda url: R(200, {"data": [{"id": "llama3.1:8b"}, {"id": "qwen3:4b"}]}) if url == "http://localhost:11434/v1/models" else R(404, {})
r = settings.local_models("http://localhost:11434/v1/chat/completions")
assert r["ok"] and r["models"] == ["llama3.1:8b", "qwen3:4b"]
def down(url): raise requests.ConnectionError("refused")
settings._get = down; assert "Start Ollama" in settings.local_models("http://localhost:11434/v1/chat/completions")["message"]
try: settings.save({"local_llm": {"url": "localhost:11434", "model": "x"}}); raise AssertionError("bad address accepted")
except ValueError as e: assert "chat/completions" in str(e)
settings.save({"local_llm": {"url": "http://localhost:11434/v1/chat/completions", "model": "llama3.1:8b"}, "provider": "local"})
out = call.llm_call("Be brief.", "ping", "daily_jobs", "t", skill="judge", expected_schema={"type": "object"}, cached="THE CV")
url, headers, payload = SENT[-1]
assert out == {"ok": True} and url == "http://localhost:11434/v1/chat/completions" and "Authorization" not in headers
assert payload["model"] == "llama3.1:8b" and "response_format" not in payload, "local servers get the model name, no json mode"
assert isinstance(payload["messages"][0]["content"], str) and "THE CV" in payload["messages"][0]["content"]
f = {x["id"]: x for x in settings.view()["features"]}
assert f["judge"]["available"] and f["writing"]["on"] and not f["jev"]["available"], "AI on: judge and writing open; Jev still needs a key"
print("ok: local model: models listed from the server, calls go to it with no key and plain-text system prompt")

# ---------------------------------------------------------------- 4. OpenRouter key, models, limits
try: settings.save_openrouter_key("not-a-key"); raise AssertionError("bad key accepted")
except ValueError as e: assert "sk-or-" in str(e)
k = "sk-or-v1-" + "a" * 40
r = settings.save_openrouter_key(k)
assert os.environ["OPENROUTER_API_KEY"] == k and "OPENROUTER_API_KEY=" + k in (TMP / ".env").read_text(encoding="utf-8") and r["key"].startswith("sk-or-")
v = settings.view(); assert v["openrouter"]["has_key"] and k not in json.dumps(v), "the key is never sent back to the page"
assert call.jev_on() and {x["id"]: x for x in v["features"]}["jev"]["on"]
settings.save({"features": {"jev": False}}); assert not call.jev_on(), "Jev switch off = no Jev even with a key"
settings.save({"features": {"jev": True}, "judge_model": "openai/gpt-5-mini", "jev_model": "typesafe/jev-1.14", "daily_usd": 0.5})
cfg = config.load_config(); assert cfg["skill_models"]["judge"] == "openai/gpt-5-mini" and cfg["budget"]["daily_usd"] == 0.5
for bad in ({"judge_model": "gpt5"}, {"jev_model": "jev-latest"}, {"daily_usd": 500}, {"provider": "gemini"}):
    try: settings.save(bad); raise AssertionError(f"accepted {bad}")
    except ValueError: pass
settings.save_openrouter_key(""); assert "OPENROUTER_API_KEY" not in os.environ and not call.jev_on()
print("ok: OpenRouter key saved in .env (never shown back), Jev follows its switch, models and limits validated")

# ---------------------------------------------------------------- 5. switches change the run
settings.save({"features": {"careers_pages": False}})
from pipeline import sitereader, sources
assert sitereader.read(config.load_config(), "https://acme.example/careers", "Acme")["status"] == "needs_ai"
try: sources.page(config.load_config(), {"url": "https://acme.example/careers"}); raise AssertionError("page read with switch off")
except RuntimeError as e: assert "Careers pages" in str(e)
settings.save({"features": {"writing": False}})
from career import engine
try: engine.require_writing(); raise AssertionError("writing with switch off")
except ValueError as e: assert "Claude Desktop" in str(e)
settings.save({"features": {"remote_tab": True}}); assert config.load_config()["pipeline"]["tracks"]["remote"]["titles"] == ["Head of Customer Success"]
settings.save({"features": {"remote_tab": False}}); assert "remote" not in config.load_config()["pipeline"]["tracks"]
print("ok: switches really change the run: careers pages, writing, the Remote tab")

# ---------------------------------------------------------------- 6. Claude Desktop: one click, other servers kept, old file backed up
cp = Path(os.environ["JHL_CLAUDE_CONFIG"]); cp.parent.mkdir(parents=True)
cp.write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}, "theme": "dark"}), encoding="utf-8")
r = settings.connect_claude_desktop()
d = json.loads(cp.read_text(encoding="utf-8"))
assert d["theme"] == "dark" and "other" in d["mcpServers"] and d["mcpServers"]["job-hunter-lite"]["args"][0].endswith("daily_jobs_mcp.py")
assert d["mcpServers"]["job-hunter-lite"]["env"]["ASX_ROOT"] == str(config.ROOT) and r["backup"] and Path(r["backup"]).exists()
assert settings.view()["mcp"]["connected"]
cp.write_text("{broken", encoding="utf-8")
try: settings.connect_claude_desktop(); raise AssertionError("broken file overwritten")
except ValueError as e: assert "damaged" in str(e) and cp.read_text(encoding="utf-8") == "{broken"
print("ok: Connect to Claude Desktop adds Job Hunter Lite, keeps other servers and settings, backs up, never overwrites a broken file")

# ---------------------------------------------------------------- 7. the page's own routes
srv = webapp.ThreadingHTTPServer(("127.0.0.1", 0), webapp.Handler); port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
def http_(path, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"}, method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req) as res: return res.status, json.loads(res.read() or b"{}")
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
code, v = http_("/api/settings"); assert code == 200 and v["provider"] == "local" and v["features"]
code, r = http_("/api/settings", {"provider": "none"}); assert code == 200 and r == {"provider": "none"}
code, r = http_("/api/settings", {"features": {"judge": True}}); assert code == 400 and "AI provider" in r["error"], (code, r)
code, r = http_("/api/local/models", {"url": "http://localhost:11434/v1/chat/completions"}); assert code == 200 and not r["ok"]
code, html = 200, urllib.request.urlopen(f"http://127.0.0.1:{port}/").read().decode("utf-8")
assert "function viewSetup" in html and ">Settings</a>" in html and "Connect your AI app" in html
srv.shutdown()
print("ok: GET/POST /api/settings, errors in plain words, the page ships the Settings tab")
print("\nSETTINGS TESTS PASSED")
