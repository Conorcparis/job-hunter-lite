"""Lite 2.0.4 (owner 1 Dec 2026): "the CV should just get created and have an AI recruiter review button".
Create my CV = one writer call (no fit check, no questions, no loop); AI recruiter review = one call, kept on the CV;
Fix these gaps = one rewrite + a fresh review, a new version (the old one kept). Page count is an estimate (no hidden Word).
All AI is faked. Run: python tests/test_cv_quick.py
Copyright (c) 2026 Conor Corcoran (HI AI Design). Apache License 2.0: see LICENSE."""
import os, shutil, sys, tempfile
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp(prefix="jhl-cvq-")); os.environ["ASX_ROOT"] = str(TMP); os.environ["ASX_LLM_PROVIDER"] = "none"
shutil.copytree(SRC / "skills", TMP / "skills"); (TMP / "cv").mkdir()
shutil.copy2(SRC / "examples" / "master_cv_jane_doe_v1_0.md", TMP / "cv" / "master_cv_jane_doe_v1_0.md")
os.chdir(TMP); sys.path.insert(0, str(SRC))

from asx import db
from asx import init as asx_init
asx_init.init("t", "t")
from career import engine, export, store, v2, verify_llm

CV = {"headline": "Operations lead", "profile": ["Runs warehouses well."], "competencies": [{"label": "Lean", "details": "5S, kaizen"}],
      "experience": [{"position": "Ops", "company": "Acme", "location": "Lyon", "dates": "2020-2024",
                      "bullets": [{"text": "Cut costs 10%", "evidence_quote": "Cut costs 10%"}]}],
      "earlier_career": [], "tech_stack": [], "education": [], "certifications": [], "languages": "English", "interests": "",
      "keywords_used": ["lean"], "not_claimable": []}
REVIEW = {"glance": {"one_line": "An operations lead", "core_need_answered": "FAIL", "reason": "No WMS shown", "keep_reading": "YES"},
          "ats": {"terms": [{"term": "WMS", "status": "MISSING", "found_as": ""}, {"term": "Lean", "status": "FOUND", "found_as": "Lean"}],
                  "coverage_pct": 50, "format_risks": []},
          "score": {"total": 64, "hard_requirements": 20, "domain_depth": 12, "experience": 14, "metrics": 9, "language_match": 9, "reasons": {}},
          "replaceable": [], "gaps": [{"gap": "WMS not named", "where": "profile", "type": "FIXABLE IN CV"},
                                      {"gap": "No team size", "where": "experience", "type": "NEEDS CANDIDATE"}]}
CALLS = []

def fake_write(app, doc, lang=None, model=None, deepeval=True, progress=print):
    CALLS.append(("write", doc))
    return store.add_artifact(app["id"], doc, dict(CV), lang=lang or "en", model="fake", gate={"status": "pass", "findings": []}, cost=0)

def fake_skill(name, ctx, **k):
    CALLS.append(("skill", name))
    if name == "v2_review": return dict(REVIEW)
    if name == "v2_build":
        assert ctx["state"]["review"]["gaps_to_fix"] == [REVIEW["gaps"][0]] and ctx["state"]["previous_cv"]["headline"].startswith("Operations lead")
        return dict(CV, headline="Operations lead, WMS", change_log=["WMS named"], needs_data=[])
    raise AssertionError(name)

def fake_scan(app, progress=print):
    CALLS.append(("scan", app["id"])); app["v2"] = {"scan": {"core_needs": []}, "answers": [], "runs": []}; store.save(app); return app

def fake_docx(art):
    art["files"]["docx"] = str(TMP / f"{art['id']}.docx"); store.update_artifact(art); return art

engine.write, engine.screen, engine.require_writing = fake_write, (lambda app: app), (lambda cfg=None: None)
v2.run_skill, v2.scan = fake_skill, fake_scan
export.docx = fake_docx
verify_llm.full_gate = lambda *a, **k: {"status": "pass", "findings": []}
db.put_record("job", "j1", {"id": "j1", "title": "Ops lead", "company": "Acme", "url": "", "description": "We need an operations lead with WMS. " * 20}, "shown")

# 1. Create my CV: one writer call, nothing else
res = v2.quick({"job_id": "j1"}, progress=lambda m: None)
assert CALLS == [("write", "cv")], CALLS
app = store.get(res["app_id"]); art = store.artifact(res["art_id"])
assert app["job_id"] == "j1" and art["kind"] == "cv" and art["files"]["docx"] and "review" not in art and not app.get("v2")
print("ok: Create my CV writes the CV at once: one AI call, no fit check, no questions, no loop")

# 2. Fix before a review: refused in plain words
try: v2.fix(art["id"], progress=lambda m: None); raise SystemExit("fix without a review ran")
except ValueError as e: assert "recruiter review first" in str(e)

# 3. AI recruiter review: one call, kept on the CV
CALLS.clear(); v2.review(art["id"], progress=lambda m: None)
art = store.artifact(art["id"]); r = art["review"]
assert CALLS == [("skill", "v2_review")] and r["score"]["total"] == 64 and r["coverage"] == 50.0 and r["fixable"] is True and r["at"]
print("ok: AI recruiter review: one AI call, score out of 100, keyword match, gaps; kept on the CV")

# 4. Fix these gaps: reads the job once (it never ran), one rewrite of the fixable gaps only, a new version, reviewed again
CALLS.clear(); out = v2.fix(art["id"], progress=lambda m: None)
assert [c[0] if c[0] == "scan" else c[1] for c in CALLS] == ["scan", "v2_build", "v2_review"], CALLS
new = store.artifact(out["art_id"]); assert new["id"] != art["id"] and new["version"] == 2 and new["content"]["headline"].endswith("WMS")
assert new["review"]["score"]["total"] == 64 and store.artifact(art["id"])["version"] == 1          # the old version is kept
CALLS.clear(); v2.fix(new["id"], progress=lambda m: None); assert not any(c[0] == "scan" for c in CALLS)   # the job is read once only
print("ok: Fix these gaps: one rewrite of the fixable gaps only, a new version (the old one kept), reviewed again")

# 5. Nothing a rewrite can fix: refused in plain words
REVIEW["gaps"] = [REVIEW["gaps"][1]]; REVIEW["ats"]["terms"] = [REVIEW["ats"]["terms"][1]]; REVIEW["glance"]["core_need_answered"] = "PASS"
latest = store.artifact(store.get(app["id"])["artifacts"][-1]["id"])
v2.review(latest["id"], progress=lambda m: None)
try: v2.fix(latest["id"], progress=lambda m: None); raise SystemExit("fix ran with nothing to fix")
except ValueError as e: assert "only you can add" in str(e)
print("ok: when only you can close the gaps, Fix these gaps says so")

# 6. Pages: an estimate from the words, no Word launch
assert export._words({"headline": "a b c", "experience": [{"bullets": [{"text": "d e", "evidence_quote": "not printed at all"}]}]}) == 5
assert export.WORDS_PER_PAGE == 450 and "docx_to_pdf(out" not in (SRC / "career" / "export.py").read_text(encoding="utf-8")
print("ok: page count is an estimate from the words (no hidden Word launch on every CV)")

# 6b. File names (owner 1 Dec 2026: two Aircall CVs both downloaded as CV_..._aircallioinc_EN_v1): the job title and a readable
#     company are in the name, so two CVs never share it; accents stay readable
for code, nice in (("aircallioinc", "Aircall"), ("contentsquare", "Contentsquare"), ("datadoghq", "Datadog"), ("visa", "Visa"),
                   ("Hello Fresh", "Hello Fresh"), ("STEF", "STEF"), ("", "")):
    assert export.company_name(code) == nice, (code, export.company_name(code))
assert export._slug("Directeur Général / H-F", 50) == "Directeur_General_H_F"
m = export.M.load(); a1 = {"kind": "cv", "lang": "en", "version": 1}
n1 = export._name({"title": "Scaled Account Manager", "company": "aircallioinc"}, a1, m)
n2 = export._name({"title": "Senior Director, Demand Generation", "company": "aircallioinc"}, a1, m)
assert n1 != n2 and n1.endswith("_Scaled_Account_Manager_Aircall_EN_v1") and n2.endswith("_Senior_Director_Demand_Generation_Aircall_EN_v1"), (n1, n2)
assert export._name({"title": "", "company": ""}, a1, m).endswith("_EN_v1") and "__" not in export._name({"title": "", "company": ""}, a1, m)
assert export.download_name(new, "docx").endswith("_Ops_lead_Acme_EN_v2.docx"), export.download_name(new, "docx")
assert "export.download_name(art, fmt)" in (SRC / "career" / "web.py").read_text(encoding="utf-8")       # old files download under the new name too
print("ok: file names carry the job title and a readable company (aircallioinc -> Aircall); two CVs never share a name")

# 6c. Delete old CVs (owner 1 Dec 2026): a version and its files go; numbers are never reused; nothing outside Lite is touched
outside = Path(tempfile.mkdtemp(prefix="jhl-outside-")) / "keep.docx"; outside.write_text("x")
vs = [store.artifact(a["id"]) for a in store.get(app["id"])["artifacts"]]
old, last = vs[0], vs[-1]
Path(old["files"]["docx"]).write_text("old cv"); old["files"]["pdf"] = str(outside); store.update_artifact(old)
store.delete_artifact(old["id"])
assert store.artifact(old["id"]) is None and not Path(old["files"]["docx"]).exists() and outside.exists(), "outside Lite's folder: kept"
assert old["id"] not in [a["id"] for a in store.get(app["id"])["artifacts"]]
assert old["id"] not in [d.get("art_id") for d in db.get_record("job", "j1")[1].get("documents") or []]
nxt = fake_write(store.get(app["id"]), "cv"); assert nxt["version"] == last["version"] + 1, (nxt["version"], last["version"])
try: store.delete_artifact(old["id"]); raise SystemExit("deleted twice")
except ValueError as e: assert "already deleted" in str(e)
store.delete_application(app["id"]); assert store.get(app["id"]) is None and all(store.artifact(a["id"]) is None for a in vs[1:])
assert db.get_record("job", "j1")[1], "the job itself stays"
JSd = (SRC / "web" / "career.js").read_text(encoding="utf-8")
assert "data-delart=" in JSd and "data-delapp=" in JSd and JSd.count("This cannot be undone.") >= 2 and "/api/career/delete_app" in JSd
print("ok: delete an old CV (its Word and PDF go, never a file outside Lite), or a whole entry; version numbers never reused; the job stays")

# 7. The screen: Create my CV writes at once; the review and fix buttons; routes exist
JS = (SRC / "web" / "career.js").read_text(encoding="utf-8"); WEB = (SRC / "career" / "web.py").read_text(encoding="utf-8")
assert '"/api/career/quick"' in JS and "AI recruiter review" in JS and "Fix these gaps" in JS and "data-rev=" in JS and "data-fix=" in JS
assert 'p == "quick"' in WEB and 'p == "v2/review"' in WEB and 'p == "v2/fix"' in WEB
print("ok: the screen: Create my CV writes at once, then AI recruiter review and Fix these gaps")

# 8. The Job Detail tab reopens the job you last opened, not today's first job (owner 1 Dec 2026)
APP = (SRC / "web" / "app.html").read_text(encoding="utf-8")
vj = APP.split("async function viewJob(id) {")[1].split("\nasync function ")[0]
assert 'const LAST_JOB = "jhl.lastJob"' in APP and "localStorage.getItem(LAST_JOB)" in vj and "localStorage.setItem(LAST_JOB, id)" in vj
assert vj.index("localStorage.getItem(LAST_JOB)") < vj.index("d.jobs[0]"), "the last opened job comes before today's first one"
print("ok: the Job Detail tab reopens the last job you opened (kept after a restart); today's first job only when there is none")

# 9. In progress until Finished (owner 1 Dec 2026): no automatic Applied by default; Finished / Reopen; Open my CV on jobs
from asx import config as _cfg
assert _cfg.load_config()["career"]["mark_applied_on_save"] is False, "a saved CV no longer marks the job Applied by default"
fa = store.create_application("cv", company="Acme", title="Ops lead", source_text="Lead our warehouse. " * 30)
assert not fa.get("finished") and store.set_finished(fa["id"], True)["finished"] is True and store.get(fa["id"])["finished_at"]
assert store.set_finished(fa["id"], False)["finished"] is False and store.get(fa["id"])["finished_at"] is None
assert 'p == "finish"' in WEB and "function appTables" in JS and "In progress" in JS and "<b>Finished</b>" in JS and 'data-fin="1"' in JS and "Reopen" in JS
assert "3. ${isCv ? \"Apply and finish\"" in JS and 'const cvBtnLabel = j => (j.documents || []).some(d => d.doc_type === "cv") ? "Open my CV" : "Create my CV"' in APP
print("ok: CVs stay In progress until you press Finished (Reopen brings them back); no automatic Applied; Open my CV when one exists")

# 10. The fit weights on one line
assert "grid-template-columns:repeat(${Object.keys(W).length},minmax(0,1fr))" in JS
print("ok: the fit weights sit on one line")

# 11. The tabs in process order, in three coloured groups (owner 1 Dec 2026)
nav = APP.split('<nav class="tabs" id="tabs"')[1].split("</nav>")[0]
order = [nav.index(x) for x in ("<b>1</b>Find jobs", 'data-r="digest"', 'data-r="companies"', 'id="trackTabs"', "<b>2</b>Apply", 'data-r="job"', 'id="careerBuildTab"',
                                 'data-r="tracker"', "<b>3</b>Behind the scenes", 'data-r="pipeline"', 'data-r="history"', 'id="careerTabs"', 'data-r="setup">Settings</a>')]
assert order == sorted(order), "Find jobs, then Apply, then Behind the scenes, in that order"
assert ".g-find{--gc:var(--jf-navy)} .g-apply{--gc:var(--jf-teal)}" in APP and '$("#careerBuildTab").innerHTML = `<a href="#/build" data-r="build">My CVs and letters</a>`' in APP
print("ok: tabs in process order: 1 Find jobs (navy) · 2 Apply (teal) · 3 Behind the scenes (grey)")

# 12. The tabs get their own row under the header; pinned panels follow the header's real height (owner 1 Dec 2026)
assert "nav.tabs{order:3;flex-basis:100%;justify-content:center}" in APP and 'setProperty("--hdr", h.offsetHeight + "px")' in APP
assert "top:calc(var(--hdr,64px) + 24px)" in APP and "top:88px" not in APP
# 13. AI usage is a floating widget: collapsed pill to start, expand / collapse, drag by its title bar, remembered
assert 'localStorage.getItem("jhl.spendWidget")' in APP and 'class="sp-tog"' in APP and "aside.spend.min .sp-body{display:none}" in APP
assert 'document.body.classList.add("sp")' not in APP, "the page no longer keeps a column free for it"
print("ok: tabs on their own row; AI usage floats (collapse, expand, drag; remembered)")

# 14. Menu clean-up (owner 1 Dec 2026): the Word report lives in Settings; the only export is the tracker's More menu
assert 'id="secReport"' in APP and "Download the Word report" in APP and APP.count('id="docx"') == 1
assert 'id="xlsxD"' not in APP and "jobs_history.csv" not in APP and "digest_${" not in APP, "no exports on the Daily job search or History"
assert 'csv(all, "my_jobs.csv")' in APP and 'xlsx(all, "my_jobs.xlsx")' in APP and 'id="trkMore"' in APP
assert "<kbd>O</kbd> open <kbd>A</kbd> applied" not in APP, "the key hints are in Help, not on the job page"
assert "Daily Digest page" not in (SRC / "pipeline" / "export.py").read_text(encoding="utf-8")
print("ok: menus cleaned up: Word report in Settings, one Export in the tracker's More menu, no key hints on the job page")

# 15. Job Fair points on the Daily job search (a link, nothing sent); the tab row centred; no shortcuts row (owner 1 Dec 2026)
assert 'id="jfPts"' in APP and 'id="jfPop"' in APP and "10-minute trial interview with a human recruiter" in APP and "Nothing is sent from Job Hunter Lite." in APP
assert "header.top .bar>nav.tabs{width:100%;justify-content:center" in APP and '<div class="shortcuts">' not in APP
assert "get your friend code on Job Fair AI" in APP and "try jobs and Parles on the site (up to 6)" in APP and "<b>20 points</b> unlock your 10-minute trial interview." in APP
print("ok: Job Fair points drop-down on the Daily job search (how to earn: 3 friends, use, feedback = 20); tabs centred; the shortcuts row is in Help only")

# 16. "What is Jev?" beside Jev: the Pipeline check, the Settings switch, the OpenRouter card, For the best results (owner 1 Dec 2026)
assert APP.count("jevInfo()") == 4 and "Jev is a small, fast AI that answers yes-or-no questions." in APP and "Fact-checks your CVs:" in APP
assert '${k === "jev" ? jevInfo() : ""}' in APP and '${f.id === "jev" ? jevInfo() : ""}' in APP and '${x.key === "jev" ? jevInfo() : ""}' in APP
print("ok: 'What is Jev?' drop-down beside Jev in four places, in plain words")

# 17. Job detail: pill buttons; Remove from tracker when the job is on it (kept as skipped, Undo; stays on the job page)
assert '<button class="btn ${j.bookmarked ? "on" : ""}" id="saveJob"' in APP and '<button class="btn ${j.status === "skipped" ? "on" : ""}" data-a="skipped">' in APP
assert '${onTracker(j) ? `<button class="btn" id="rmJob"' in APP and 'removeFromTracker(j, () => viewJob(j.id))' in APP
assert "async function removeFromTracker(j, redraw = viewTracker)" in APP
print("ok: Job detail: Add to tracker, Skip and Remove from tracker as pills; Remove stays on the job page, with Undo")

print("\nCV QUICK TESTS PASSED")
