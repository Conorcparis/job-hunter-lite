"""Lite -> Job Fair AI Postmaster (pipeline/jobfair.py): the clean batch in the platform's format, nothing personal, sent only
with a connect code and a click; every platform answer in plain words. Network faked. Run: python tests/test_jobfair.py"""
import json, os, shutil, sys, tempfile, threading, urllib.request
from datetime import date, timedelta
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp()); os.environ["ASX_ROOT"] = str(TMP)
for k in ("JOBFAIR_TOKEN", "OPENROUTER_API_KEY", "ASX_LLM_PROVIDER"): os.environ.pop(k, None)
shutil.copytree(SRC / "skills", TMP / "skills"); os.chdir(TMP); sys.path.insert(0, str(SRC))

from asx import config, db
from pipeline import jobfair, webapp

config.write_default_config(); db.init_db()
today = date.today(); old = (today - timedelta(days=120)).isoformat()
db.set_state("cv_text", "SECRET CV TEXT"); db.set_state("profile", {"summary": "SECRET PROFILE"})
def job(i, st, **k):
    j = {"id": f"j{i}", "title": f"Role {i}", "company": f"Co{i}", "location": "Lyon", "url": f"https://x.example/{i}",
         "description": "Ad text. " * 200, "source": "greenhouse:acme", "first_seen": today.isoformat(), "final": 7.43, "reason": "Fits.",
         "contract": "cdi", "notes_log": ["SECRET NOTE"], **k}
    db.put_record("job", j["id"], j, st)
job(1, "shown"); job(2, "scored", final=None, jev=0.62); job(3, "applied", applied_at=today.isoformat())
job(4, "skipped"); job(5, "skipped", first_seen=old); job(6, "filtered_out"); job(7, "interviewing", applied_at=today.isoformat())

# ---------------------------------------------------------------- the batch: the platform's own format, nothing personal
b = jobfair.batch()
ids = {j["id"] for j in b["jobs"]}
assert b["source"] == "lite" and ids == {"j1", "j2", "j3", "j4", "j7"}, ids
assert set(b["jobs"][0]) == {"id", "status", "lane", "title", "company", "location", "url", "source", "received", "score", "why",
                             "applied_at", "contract", "excerpt"}
by = {j["id"]: j for j in b["jobs"]}
assert by["j1"]["score"] == 7.4 and by["j2"]["score"] == 6.2 and by["j1"]["source"] == "greenhouse" and len(by["j1"]["excerpt"]) == 600
assert by["j7"]["status"] == "applied", "an interview counts as applied on the platform's board"
blob = json.dumps(b)
assert "SECRET" not in blob, "never the CV, the profile or notes"
p = jobfair.preview(); assert p["count"] == 5 and "your CV" in p["never"]
print("ok: the clean batch matches the platform's import format; open jobs + 90 days of decisions; no CV, profile or notes")

# ---------------------------------------------------------------- sending: only with a code, plain words for every answer
try: jobfair.send(); raise AssertionError("sent with no code")
except ValueError as e: assert "connect code" in str(e)
try: jobfair.connect("short"); raise AssertionError("bad code accepted")
except ValueError as e: assert "Postmaster > Settings" in str(e)
jobfair.connect("jf_" + "a" * 40)
assert jobfair.status()["connected"] and "JOBFAIR_TOKEN=jf_" in (TMP / ".env").read_text(encoding="utf-8")
SENT = []
def ok_post(u, token, payload): SENT.append((u, token, payload)); return 200, {"added": 4, "updated": 1}
jobfair._post = ok_post
r = jobfair.send()
assert r == {"added": 4, "updated": 1, "sent": 5, "sandbox": False} and SENT[-1][0] == "https://app.job-fairai.com/api/postmaster/lite" and SENT[-1][1].startswith("jf_")
assert jobfair.status()["last_result"]["added"] == 4
for code, words in ((401, "did not accept your connect code"), (403, "by invitation"), (404, "does not accept Job Hunter Lite yet"), (429, "too often")):
    jobfair._post = lambda u, t, p, c=code: (c, {"error": "x"})
    try: jobfair.send(); raise AssertionError(code)
    except ValueError as e: assert words in str(e), (code, e)
print("ok: sent only with a connect code, to /api/postmaster/lite; 401/403/404/429 explained in plain words")

# ---------------------------------------------------------------- a tester's own sandbox
jobfair._post = ok_post
st = jobfair.set_platform("https://Tester-One.sandbox.example.com")
assert st["sandbox"] and st["url"] == "https://tester-one.sandbox.example.com" and not st["connected"], "a new platform forgets the live code"
assert "JOBFAIR_TOKEN" not in os.environ
try: jobfair.send(); raise AssertionError("live code sent to a sandbox")
except ValueError as e: assert "connect code" in str(e)
jobfair.connect("sb_" + "b" * 40)
r = jobfair.send(); assert r["sandbox"] and SENT[-1][0] == "https://tester-one.sandbox.example.com/api/postmaster/lite" and SENT[-1][1].startswith("sb_")
assert jobfair.set_platform("https://tester-one.sandbox.example.com")["connected"], "the same address keeps its code"
assert jobfair.set_platform("http://localhost:3480")["sandbox"], "a local copy on this PC is a sandbox too"
for bad in ("http://evil.example.com", "ftp://x", "https://", "javascript:alert(1)"):
    try: jobfair.set_platform(bad); raise AssertionError(bad)
    except ValueError: pass
st = jobfair.set_platform("")
assert not st["sandbox"] and st["url"] == "https://app.job-fairai.com" and not st["connected"], "back to live forgets the sandbox code"
jobfair.connect("jf_" + "a" * 40)
print("ok: a tester's sandbox: own address, own code (switching forgets the other code), sends go there and say sandbox")

# ---------------------------------------------------------------- the page's routes
jobfair._post = ok_post
srv = webapp.ThreadingHTTPServer(("127.0.0.1", 0), webapp.Handler); port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
def call(path, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"}, method="POST" if body is not None else "GET")
    with urllib.request.urlopen(req) as res: return json.loads(res.read())
assert call("/api/jobfair/preview")["count"] == 5
assert call("/api/jobfair/send", {})["added"] == 4
assert call("/api/settings")["jobfair_link"]["connected"] is True
html = urllib.request.urlopen(f"http://127.0.0.1:{port}/").read().decode("utf-8")
assert "Send to my Postmaster" in html and "HI AI Design" in html
srv.shutdown()
print("ok: preview, send and status through the page's routes; the page shows the copyright line")
print("\nJOBFAIR LINK TESTS PASSED")
