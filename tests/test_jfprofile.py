"""Create my Job Fair profile (owner 1 Dec 2026): Lite saves job-fair-profile.json on the person's click; nothing is sent.
Checks the defaults (8 ticked, CVs and tracked jobs not), that only ticked items go in, that keys and notes never do, the
versioned label the Job Fair sign-up page checks, and the screen. Run: python tests/test_jfprofile.py
Copyright (c) 2026 Conor Corcoran (HI AI Design). Apache License 2.0: see LICENSE."""
import json, os, shutil, sys, tempfile
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp(prefix="jhl-jfp-")); os.environ["ASX_ROOT"] = str(TMP); os.environ["ASX_LLM_PROVIDER"] = "none"
os.environ["OPENROUTER_API_KEY"] = "sk-or-v1-THIS-MUST-NEVER-LEAVE"
shutil.copytree(SRC / "skills", TMP / "skills"); (TMP / "cv").mkdir()
shutil.copy2(SRC / "examples" / "master_cv_jane_doe_v1_0.md", TMP / "cv" / "master_cv_jane_doe_v1_0.md")
os.chdir(TMP); sys.path.insert(0, str(SRC))

from asx import config, db
from asx import init as asx_init
asx_init.init("t", "t")
from pipeline import jfprofile

config.update_config(["pipeline", "place"], {"city": "Lyon", "country": "fr"})
db.set_state("profile", {"summary": "Operations lead.", "target_roles": ["Head of Operations", "Supply Chain Manager"],
                         "seniority": "senior", "years_experience": 12, "skills": ["Lean", "WMS"], "languages": ["English", "French"], "locations": []})
db.put_record("job", "t1", {"id": "t1", "title": "Ops lead", "company": "Acme", "url": "https://example.com/1", "applied_at": "2026-12-01",
                            "note": "PRIVATE NOTE never leaves"}, "applied")
OUT = Path(tempfile.mkdtemp(prefix="jhl-jfp-dl-")); jfprofile.downloads = lambda: OUT

# 1. the preview: 8 ticked by default, CVs and tracked jobs offered but not ticked
pv = jfprofile.preview(); items = {i["id"]: i for i in pv["items"]}
assert [i["id"] for i in pv["items"]] == jfprofile.IDS and pv["file"] == "job-fair-profile.json"
ticked = [k for k, i in items.items() if i["default"]]
assert ticked == ["person", "summary", "target_roles", "seniority", "skills", "languages", "search", "master_cv"], ticked
assert not items["cvs"]["default"] and not items["tracked_jobs"]["default"] and items["tracked_jobs"]["available"]
assert "jane.doe@example.com" in items["person"]["detail"] and "your AI keys" in pv["never"]
print("ok: preview: 8 things ticked by default, CVs and tracked jobs offered but not ticked; never your keys")

# 2. save: only what is ticked, the label and version the Job Fair page checks, no key, no note
r = jfprofile.save(ticked); f = Path(r["path"]); doc = json.loads(f.read_text(encoding="utf-8"))
assert f.name == "job-fair-profile.json" and f.parent == OUT
assert doc["format"] == "job-hunter-lite/profile" and doc["version"] == 1 and doc["made"] and doc["app"].startswith("Job Hunter Lite")
assert doc["items"] == ticked and "tracked_jobs" not in doc and "cvs" not in doc
assert doc["person"]["email"] == "jane.doe@example.com" and doc["person"]["city"] == "Lyon" and doc["person"]["country"] == "FR"
assert doc["target_roles"] == ["Head of Operations", "Supply Chain Manager"] and doc["seniority"] == {"level": "senior", "years_experience": 12}
assert doc["master_cv"]["en"] and doc["master_cv"]["version"]
raw = f.read_text(encoding="utf-8")
assert "THIS-MUST-NEVER-LEAVE" not in raw and "PRIVATE NOTE" not in raw and "sk-or-" not in raw
print("ok: the file holds only what is ticked, with format job-hunter-lite/profile v1; never a key or a note")

# 3. tracked jobs only when ticked; nothing ticked is refused; nothing is sent (no network code in the module)
doc2 = json.loads(Path(jfprofile.save(["tracked_jobs"])["path"]).read_text(encoding="utf-8"))
assert doc2["items"] == ["tracked_jobs"] and doc2["tracked_jobs"][0]["title"] == "Ops lead" and "note" not in doc2["tracked_jobs"][0]
for bad in ([], ["anything-else"]):
    try: jfprofile.save(bad); raise SystemExit(f"{bad} was accepted")
    except ValueError as e: assert "Tick at least one" in str(e)
code = (SRC / "pipeline" / "jfprofile.py").read_text(encoding="utf-8")
assert "requests" not in code and "urllib" not in code and "http.client" not in code, "the profile file is never sent from Lite"
print("ok: tracked jobs only when ticked; nothing ticked is refused; the module has no way to send anything")

# 4. the routes and the screen
W = (SRC / "pipeline" / "webapp.py").read_text(encoding="utf-8"); APP = (SRC / "web" / "app.html").read_text(encoding="utf-8")
assert '"/api/jobfair/profile": jfprofile.preview' in W and '"/api/jobfair/profile/save": lambda d: jfprofile.save(d.get("items"))' in W
assert 'id="jfProfBtn"' in APP and "Create my Job Fair profile" in APP and "Sign up with Job Hunter Lite" in APP and "Nothing is sent from here." in APP
print("ok: Settings > Job Fair AI: Create my Job Fair profile (tick, then save the file)")

print("\nJOB FAIR PROFILE TESTS PASSED")
