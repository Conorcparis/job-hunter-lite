"""First run with no command line: Upload your CV -> master CV -> profile draft -> approve, then matches that quote the CV
with no AI (pipeline/onboard.py, pipeline/cvquote.py, the no-AI branches of structure() and tracks).
All data is fictional; all network faked. Run: python tests/test_onboard.py"""
import base64, json, os, shutil, sys, tempfile, threading, time, urllib.request
from datetime import date
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp()); os.environ["ASX_ROOT"] = str(TMP)
os.environ.pop("OPENROUTER_API_KEY", None); os.environ["ASX_LLM_PROVIDER"] = "none"          # a first-time user with no AI
os.environ["PYTHONPATH"] = str(SRC) + os.pathsep + os.environ.get("PYTHONPATH", "")          # the upload runs as a subprocess
shutil.copytree(SRC / "skills", TMP / "skills"); os.chdir(TMP); sys.path.insert(0, str(SRC))

from asx import call, config, db
from pipeline import cvquote, finder, onboard, remote_boards, tracks, webapp
from workflows import daily_jobs as wf

config.write_default_config(); db.init_db()

CV = """Jane Doe

Lyon, France | jane.doe@example.com
Languages: English (Native) | French (Fluent)

PROFESSIONAL PROFILE

Customer Success Manager with 9 years in B2B SaaS. Led onboarding and renewals for mid-market accounts.

CORE SKILLS

Customer onboarding • Renewals & churn reduction • Salesforce • QBR facilitation
Account management: Upsell • Stakeholder
management

PROFESSIONAL EXPERIENCE

Senior Customer Success Manager — Brightdesk
Lyon | 2019 – Present
- Cut churn on 120 mid-market accounts from 11% to 6% with a renewal playbook in Salesforce.
- Ran quarterly business reviews with 40 customer executives.

Account Manager — Northwind
Lyon | 2016 – 2019
- Grew the upsell pipeline by 30% across the Rhône-Alpes territory.
"""
def ok(cond, msg):
    if not cond: raise AssertionError(msg)
    print("PASS", msg)
def b64(b): return base64.b64encode(b).decode()

# ---------------------------------------------------------------- upload checks
for name, data, why in (("cv.exe", b"MZ", "an .exe"), ("cv.txt", b"", "an empty file"), ("cv.doc", b"x", "an old .doc")):
    try: onboard.upload(name, b64(data)); ok(False, f"{why} is refused")
    except ValueError as e: ok(True, f"{why} is refused: {str(e)[:60]}")
try: onboard.upload("cv.txt", "not base64!!"); ok(False, "a broken upload is refused")
except ValueError: ok(True, "a broken upload is refused")
ok(not (TMP / "cv" / "uploads" / f"{date.today()}_cv.txt").exists(), "a refused file is not kept")

# ---------------------------------------------------------------- an ordinary CV, no AI: saved as written, profile by rules
p = onboard.upload("Jane Doe CV.txt", b64(CV.encode("utf-8")))
ok(p.parent == TMP / "cv" / "uploads" and p.exists(), f"the upload is kept in cv/uploads/ ({p.name})")
master, how = onboard.make_master(p, say=lambda m: None)
ok(how == "as_written" and master.name == "master_cv_jane_doe_v1_0.md", f"no AI: the CV is the master as written ({master.name})")
ok("Cut churn on 120 mid-market accounts" in master.read_text(encoding="utf-8"), "every line of the CV is in the master")
prof, by = onboard.draft_profile(master, say=lambda m: None)
ok(by == "rules" and not db.get_state("profile_approved"), "no AI: the profile is a draft read by rules, not approved yet")
ok("Customer Success Manager" in prof["target_roles"] and "Account Manager" in prof["target_roles"], f"roles read from the CV: {prof['target_roles']}")
ok(prof["years_experience"] == 9 and prof["locations"] == ["Lyon, France"], "years and place read from the CV")
ok({"language": "French", "level": "Fluent"} in prof["languages"], "languages read from the CV")
names = [s["name"] for s in prof["skills"]]
ok("Stakeholder management" in names and "Salesforce" in names, f"skills read, wrapped lines joined: {names}")
ok("Brightdesk" in (db.get_state("cv_text") or ""), "the CV text every score is checked against is set")

# second upload: next version, nothing overwritten
m2, _ = onboard.make_master(p, say=lambda m: None)
ok(m2.name == "master_cv_jane_doe_v1_1.md" and master.exists(), "a new upload is the next version; the old one is kept")

# a finished master CV is saved as it is
fin = onboard.upload("master.md", b64((SRC / "examples" / "master_cv_jane_doe_v1_0.md").read_bytes()))
m3, how3 = onboard.make_master(fin, say=lambda m: None)
ok(how3 == "master" and m3.read_text(encoding="utf-8").strip() == (SRC / "examples" / "master_cv_jane_doe_v1_0.md").read_text(encoding="utf-8").strip(),
   "a finished master CV is saved unchanged")

# with an AI on, a failing AI falls back to the CV as written (never a dead end)
os.environ["ASX_LLM_PROVIDER"] = "openrouter"
real = wf.build_master_from_docs
wf.build_master_from_docs = lambda *a, **k: (_ for _ in ()).throw(ValueError("not the builder format"))
m4, how4 = onboard.make_master(p, say=lambda m: None)
ok(how4 == "as_written", "an AI reply that is not a master falls back to the CV as written")
wf.build_master_from_docs = lambda *a, **k: (_ for _ in ()).throw(call.BudgetExceeded("cap"))
try: onboard.make_master(p, say=lambda m: None); ok(False, "a budget halt stops the upload")
except call.BudgetExceeded: ok(True, "a budget halt stops the upload (not swallowed)")
wf.build_master_from_docs = real; os.environ["ASX_LLM_PROVIDER"] = "none"
onboard.draft_profile(master, say=lambda m: None)

# ---------------------------------------------------------------- approve
for bad, why in (({**prof, "target_roles": []}, "no target role"), ({**prof, "years_experience": "lots"}, "years not a number")):
    try: onboard.approve(bad); ok(False, f"{why} is refused")
    except ValueError: ok(True, f"{why} is refused")
r = onboard.approve({**prof, "target_roles": ["Customer Success Manager", "Account Manager"]})
ok(r["approved"] and db.get_state("profile_approved") and db.get_state("profile")["target_roles"][0] == "Customer Success Manager",
   "the checked profile is approved and used")
ok(json.loads(onboard.draft_path().read_text(encoding="utf-8"))["target_roles"] == ["Customer Success Manager", "Account Manager"],
   "profile_draft.json follows the approved profile")

# ---------------------------------------------------------------- reasons that quote the CV, no AI
cv = db.get_state("cv_text")
job = {"title": "Customer Success Manager", "description": "Own renewals and churn for mid-market SaaS accounts in Salesforce. Run QBRs."}
qs = cvquote.quotes(job, cv)
ok(qs and all(q["quote"].rstrip(" …") in cv for q in qs), f"every quote is an exact line of the CV: {[q['quote'][:50] for q in qs]}")
ok("churn" in qs[0]["terms"] or "renewals" in qs[0]["terms"] or "customer" in qs[0]["terms"], f"the best quote shares the ad's words: {qs[0]['terms']}")
ok("Your CV: “" in cvquote.reason(job, cv), "the reason line quotes the CV")
ok("no line of your CV" in cvquote.reason({"title": "Plumber", "description": "pipes boilers"}, cv), "no shared words: said plainly, no fake quote")

cfg = config.load_config()
db.put_record("job", "j1", {"id": "j1", "title": job["title"], "company": "Acme", "description": job["description"], "source": "wttj",
                            "first_seen": date.today().isoformat(), "jev": 0.7, "screened_by": "free", "direct": False, "url": "https://example.com/j1"}, "screened")
wf.structure(cfg, db.get_state("profile"))
st, j1 = db.get_record("job", "j1")
ok(st == "scored" and j1["screen_only"] and j1["cv_quotes"] and "Your CV: “" in j1["reason"], "no AI judge: a scored job's reason quotes the CV")
ok(j1["final"] is not None, f"and it has a score ({j1['final']})")

# ---------------------------------------------------------------- Remote tab with no AI: free screen, quotes, no crash
remote_boards.BOARDS["fake"] = lambda titles: [
    {"id": "r1", "title": "Customer Success Manager (Remote, Europe)", "company": "Remco", "location": "Remote - Europe", "url": "https://example.com/r1",
     "source": "remote:fake", "direct": False, "remote_board": True, "posted_at": date.today().isoformat(), "restrictions": ["Europe"],
     "description": "Renewals, churn reduction and onboarding for SaaS accounts. Salesforce. " * 12, "contract": "full-time"}]
config.update_config(["pipeline", "tracks"], {"remote": {"label": "Remote", "titles": ["Customer Success Manager"], "sources": ["fake"], "top": 5}})
out = tracks.run(config.load_config(), "remote", db.get_state("profile"), cv, wf.jev_state, wf.job_ctx)
ok(out["jobs"] and out["jobs"][0]["screen_only"] and "Your CV: “" in out["jobs"][0]["reason"], "Remote tab with no AI: scored, reason quotes the CV")

# ---------------------------------------------------------------- WTTJ only when the person ticks it
config.update_config(["pipeline", "sources", "wttj"], {"enabled": False, "index": "x", "lat_lng": "45.7,4.8", "radius_km": 30, "max_days_old": 14, "hits": 10, "max_queries": 2})
prop = {"sources": [{"id": "wttj", "label": "Welcome to the Jungle", "kind": "built_in", "flag": "not an official API", "status": "ready"}], "companies": []}
d = finder.apply(prop)
ok(not config.load_config()["pipeline"]["sources"]["wttj"]["enabled"] and d["skipped"], "a flagged source stays off unless ticked")
d = finder.apply(prop, opt_in=["wttj"])
ok(config.load_config()["pipeline"]["sources"]["wttj"]["enabled"], "ticked: Welcome to the Jungle is switched on")

# ---------------------------------------------------------------- the button path end to end: the app's own HTTP API
from http.server import ThreadingHTTPServer
srv = ThreadingHTTPServer(("127.0.0.1", 0), webapp.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"
def post(path, body):
    req = urllib.request.Request(base + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    try: r = urllib.request.urlopen(req, timeout=30); return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
code, body = post("/api/cv/upload", {"name": "cv.pdf.exe", "data": b64(b"x")})
ok(code == 400 and "not accepted" in body["error"], "the app refuses a wrong file type with a plain message")
code, body = post("/api/cv/upload", {"name": "Jane CV.txt", "data": b64(CV.encode())})
ok(code == 202 and body["cmd"].startswith("upload-cv"), "Upload your CV starts the background step")
n_before = len(list((TMP / "cv" / "uploads").iterdir()))
code2, body2 = post("/api/cv/upload", {"name": "Second CV.txt", "data": b64(CV.encode())})
ok(code2 == 409 and "still running" in body2["error"] and len(list((TMP / "cv" / "uploads").iterdir())) == n_before,
   "a second upload while one runs is refused, and no file is saved")
for _ in range(120):
    r = json.loads(urllib.request.urlopen(base + "/api/run").read())
    if not r["running"]: break
    time.sleep(0.5)
ok(r["exit"] == 0 and any("Profile draft ready" in l for l in r["log"]), f"the upload step finished: {r['log'][-2:]}")
f = json.loads(urllib.request.urlopen(base + "/api/profile/draft").read())
ok(f["profile"] and not f["approved"] and f["upload"]["how"] == "as_written" and f["master"].startswith("master_cv_jane"), "the app shows the new draft to check")
code, body = post("/api/profile/approve", {"profile": {**f["profile"], "target_roles": []}})
ok(code == 400 and "target role" in body["error"], "approving with no role is refused with a plain message")
code, body = post("/api/profile/approve", {"profile": f["profile"]})
ok(code == 200 and body["approved"], "Approve my profile works from the app")
srv.shutdown()

print("\nONBOARD TESTS PASSED")
