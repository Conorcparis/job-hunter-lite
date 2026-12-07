"""Add-on (career) + Jev layer tests, all network faked. Run: python tests/test_career.py"""
import json, os, shutil, sys, tempfile
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp()); os.environ["ASX_ROOT"] = str(TMP); os.environ["OPENROUTER_API_KEY"] = "test"
os.environ["ASX_LLM_PROVIDER"] = "openrouter"          # these tests fake OpenRouter (call._post); the Claude-plan path has its own seam (call._cc_exec)
shutil.copytree(SRC / "skills", TMP / "skills"); os.chdir(TMP); sys.path.insert(0, str(SRC))

from asx import call, config, db, jev, skill
from asx import init as asx_init

SENT = []
def fake_post(url, headers, payload, timeout):
    SENT.append(payload)
    if "questions" in payload:
        ans = {}
        for qid, q in payload["questions"].items():
            if q["type"] == "noul": ans[qid] = {"type": "noul", "noul": 0.8}
            elif q["type"] == "choice":
                opts = list(q["criteria"]); ans[qid] = {"type": "choice", "choice": opts[0], "confidence": 0.9,
                                                        "probabilities": {o: (0.9 if i == 0 else 0.1 / (len(opts) - 1)) for i, o in enumerate(opts)}}
            else: ans[qid] = {"type": "score", "score": 2.4, "confidence": 0.55, "probabilities": {"2": 0.6, "3": 0.4}}
        return 200, {"answers": ans, "usage": {"input_tokens": 300, "output_tokens": 0, "cost": 0.5}}
    return 200, {"choices": [{"message": {"content": json.dumps({"titles_fr": [], "titles_en": ["x"], "adjacent": []})}}],
                 "usage": {"prompt_tokens": 10, "completion_tokens": 10, "cost": 0.5}}
call._post, call._sleep = fake_post, lambda s: None
asx_init.init("t", "t")

# ---------------------------------------------------------------- Jev question builders + full answers
c = jev.choice("Which track fits?", {"sales": "Sales leadership", "ops": "Operations"})
assert "unclear" in c["criteria"], "choice must carry an exit option"
assert "unclear" not in jev.choice("x", {"a": "A", "other": "Other"})["criteria"], "an existing exit option is kept as is"
try: jev.score("x", ["only one"]); raise SystemExit("score with 1 level accepted")
except ValueError: pass
qs = {"fit": jev.noul("Does it fit?"), "track": c, "level": jev.score("How well?", ["No", "Weak", "Partial", "Good", "Strong"])}
plain = call.jev_call({"job": "x"}, qs, "career", "t")
assert plain == {"fit": 0.8, "track": "sales", "level": 2.4}, plain
full = call.jev_call({"job": "x"}, qs, "career", "t", full=True)
assert full["fit"]["confidence"] == 0.6 and full["track"]["confidence"] == 0.9 and full["level"]["probabilities"]["2"] == 0.6
assert jev.confident(full["track"]) and jev.confident(full["level"]) and not jev.confident({"confidence": 0.2})
assert SENT[-1]["questions"]["track"]["criteria"]["unclear"] and isinstance(SENT[-1]["state"], dict), "criteria + JSON state sent"
bad = {"track": {"type": "choice", "instructions": "x", "criteria": {"zzz": "not what the fake returns first"}}}
call._post = lambda u, h, p, t: (200, {"answers": {"track": {"type": "choice", "choice": "nope", "confidence": 1}}, "usage": {}})
try: call.jev_call("s", bad, "career", "t"); raise SystemExit("unknown choice accepted")
except call.CallError as e: assert e.error_type == "invalid_schema"
call._post = fake_post
print("ok: Jev builders (exit option, 2-10 levels), full answers with confidence, unknown option rejected")

# ---------------------------------------------------------------- the model is part of the skill cache key
cfg_path = config.CONFIG_PATH; cfgj = json.loads(cfg_path.read_text(encoding="utf-8"))
h1 = skill.spec_hash("jev_screen"); h1_llm = skill.spec_hash("judge")
cfgj["jev_model"] = "typesafe/jev-9.99"; cfg_path.write_text(json.dumps(cfgj), encoding="utf-8")
assert skill.spec_hash("jev_screen") != h1 and skill.spec_hash("judge") == h1_llm, "Jev model change must only re-key Jev skills"
cfgj.setdefault("skill_models", {})["judge"] = "anthropic/some-other-model"; cfg_path.write_text(json.dumps(cfgj), encoding="utf-8")
assert skill.spec_hash("judge") != h1_llm, "LLM model change must re-key that skill"
db.save_output("judge", "in1", h1_llm, {"x": 1}); skill.refresh_staleness()
assert any(r["skill"] == "judge" for r in db.stale_outputs()), "outputs from the old model must go stale"
print("ok: switching a model makes that skill's cached outputs stale (Jev and LLM separately)")

# ---------------------------------------------------------------- budgets: career has its own cumulative cap
with db.connect() as cn: cn.execute("DELETE FROM calls")
cfgj["budget"] = {"per_workflow_usd": 0.8, "daily_usd": 0.8, "on_exceed": "halt", "career_total_usd": 1.2}
cfg_path.write_text(json.dumps(cfgj), encoding="utf-8")
for _ in range(3): call.jev_call("s", {"q": jev.noul("x")}, "career", "t")          # 3 x $0.5 = $1.5 of add-on spend
assert round(db.spend("career", since="0000"), 2) == 1.5 and db.spend(exclude="career") == 0
try: call.jev_call("s", {"q": jev.noul("x")}, "career", "t"); raise SystemExit("career cap not enforced")
except call.BudgetExceeded as e: assert "career_total_usd" in str(e)
for _ in range(2): call.jev_call("s", {"q": jev.noul("x")}, "daily_jobs", "t")   # NOT blocked by $1.5 of add-on spend (> $0.8 cap)
try: call.jev_call("s", {"q": jev.noul("x")}, "daily_jobs", "t"); raise SystemExit("daily cap not enforced")     # its own $1.0 is
except call.BudgetExceeded as e: assert "daily_jobs" in str(e) or "daily" in str(e)
print("ok: add-on spend has its own cumulative cap and never counts against the daily run's cap")

# ---------------------------------------------------------------- per-model request extras + truncated output reported as such
cfgj["budget"]["career_total_usd"] = 100; cfgj["model"] = "anthropic/claude-haiku-5.5"; cfgj.pop("model_params", None)
cfg_path.write_text(json.dumps(cfgj), encoding="utf-8")
call.llm_call("sys", "u", "career", "t", max_tokens=100)
assert SENT[-1]["reasoning"] == {"effort": "low"} and SENT[-1]["max_tokens"] == 8000 and "min_max_tokens" not in SENT[-1]
call._post = lambda u, h, p, t: (200, {"choices": [{"message": {"content": '{"a": '}, "finish_reason": "length"}], "usage": {}})
try: call.llm_call("sys", "u", "career", "t", expected_schema={"type": "object"}); raise SystemExit("truncation not detected")
except call.CallError as e: assert "cut off" in str(e), e
call._post = fake_post
print("ok: Haiku 5.5 gets low reasoning effort + room for reasoning; a cut-off answer is reported as cut off")

# ---------------------------------------------------------------- master parser + code gate on the sample master CV (examples/)
from career import gate, master as M
SAMPLE_DIR = SRC / "examples"
cfgj["career"] = {"master_dir": str(SAMPLE_DIR)}; cfg_path.write_text(json.dumps(cfgj), encoding="utf-8")
m = M.load()
assert m.path == M.latest_path(SAMPLE_DIR) and m.version == "1.0" and len(m.rules) == 2 and len(m.tracks) == 2, (m.path, len(m.rules), len(m.tracks))
tags = {b.tag for b in m.blocks if b.tag}
assert {"OPS-PROFILE", "OPS-COMP", "SC-PROFILE", "SC-COMP"} <= tags, tags
ev_en, ev_fr = m.evidence_text("en"), m.evidence_text("fr")
assert "jane.doe@example.com" in m.contact["en"] and "SECTION 2" not in ev_en and len(ev_fr) > len(ev_en)
assert "Interested in roles near Lyon" not in ev_en, "a NOTES section is never evidence"
assert not M.issues(m), M.issues(m)
assert all(len(c.encode("utf-8")) <= 24000 for c in m.chunks("en")), "every evidence chunk fits one Jev request"
print(f"ok: sample master v{m.version}: {len(m.rules)} rules, {len(m.tracks)} tracks, {len(tags)} tagged blocks; notes excluded")

# numbers / rules / quotes against the sample facts
assert gate.run("Cut order lead time from 5 days to 2 days across 3 sites.", "cv", master=m).status == "pass"
r = gate.run("Cut order lead time from 9 days to 1 day.", "cv", master=m)
assert "number" in {f.check for f in r.findings}, r.as_dict()
assert gate.run("Married, two children.", "cv", master=m).status == "fail", "generic rule: no inferred personal attributes"
assert gate.run("Available immediately.", "cv", master=m).status == "warn", "availability is a warning, not a block"
r = gate.run("x", "cv", quotes=["Led 35 staff across 3 warehouses in Lyon, Grenoble and Saint-Étienne.", "Managed 400 people"], master=m)
assert [f.text for f in r.findings if f.check == "quote"] == ["Managed 400 people"]
print("ok: code gate on the sample master: numbers, generic rules, availability warning, verbatim quotes")

# ---------------------------------------------------------------- quote maths (code only) + rate parsing
from career import quote as Q
assert Q.parse_rate("TJM : 650 € HT") == 650 and Q.parse_rate("€700/day") == 700 and Q.parse_rate("600 euros par jour") == 600
assert Q.parse_rate("budget 30 000 €") is None and Q.parse_rate(None) is None
ph = [{"name": "Diagnostic", "deliverable": "x", "days": 5}, {"name": "Build", "deliverable": "y", "days": 2.5}]
q = Q.build(ph, "TJM 650 € HT")
assert q["day_rate"] == 650 and q["rate_source"] == "stated in the gig" and q["days"] == 7.5 and q["total_ht"] == 4875.0
q = Q.build(ph, None); assert q["day_rate"] == 600 and q["rate_source"] == "default" and q["total_ht"] == 4500.0
q = Q.build(ph, "TJM 650", rate=700, discount_pct=10, vat_rate=20)
assert q["rate_source"] == "your edit" and q["subtotal"] == 5250 and q["total_ht"] == 4725 and q["vat_amount"] == 945 and q["total_ttc"] == 5670
print("ok: quote: stated TJM beats the €600 default, your edit beats both; totals, discount and VAT computed in code")

# ---------------------------------------------------------------- store: statuses, tracker link, append-only notes
from career import store
from pipeline import webapp
cfgj["budget"]["career_total_usd"] = 100; cfg_path.write_text(json.dumps(cfgj), encoding="utf-8")
app = store.create_application("cv", company="Acme", title="Head of Sales", source_text="Head of Sales at Acme. " * 20)
assert app["status"] == "draft" and not db.get_record("job", f"manual:{app['id']}")[1], "drafts never touch the tracker"
try: store.set_status(app["id"], "won"); raise SystemExit("quote status accepted for a CV")
except ValueError: pass
store.set_status(app["id"], "applied")
st, job = db.get_record("job", f"manual:{app['id']}")
assert st == "applied" and job["applied_at"] and store.get(app["id"])["sent_at"], "applied CV appears in the Applied Tracker"
qa = store.create_application("quote", company="Client", title="Mission", source_text="brief " * 50)
assert store.set_status(qa["id"], "won")["status"] == "won" and db.get_record("job", f"manual:{qa['id']}")[0] == "accepted"   # gigs are tracked (2026-10-23)
store.add_note(app["id"], "first"); store.add_note(app["id"], "second", "call")
assert [n["text"] for n in store.notes(app["id"])] == ["second", "first"], "notes are kept, newest first"
print("ok: store: draft never touches the tracker, applied CV lands in it, quotes have their own statuses, notes append-only")

# ---------------------------------------------------------------- DOCX: standard layout, no tables, Arial, black
from docx import Document
from career import docx_render as R
cvc = {"headline": "Head of Sales | B2B", "profile": ["P1", "P2"], "competencies": [{"label": "Sales", "details": "x"}],
       "experience": [{"position": "Director", "company": "Co", "location": "Paris", "dates": "Mar 2026 – Sep 2026", "summary": "mission",
                       "bullets": [{"text": "Grew X", "evidence_quote": "q"}],
                       "groups": [{"title": "Phase 1", "bullets": [{"text": "Did Y", "evidence_quote": "q"}]}]}],
       "earlier_career": [{"text": "PwC", "evidence_quote": "q"}], "tech_stack": [{"label": "CRM", "details": "HubSpot"}],
       "education": ["BSc"], "certifications": ["ISO/IEC 42001 Foundation (PECB)"], "languages": "EN, FR", "interests": "Rugby",
       "keywords_used": [], "not_claimable": []}
fake_master = M.Master(path=Path("x_v1_1.md"), version="1.1", raw="", contact={"en": "**JANE DOE**\nParis | jane@example.com", "fr": "**JANE DOE**\nParis"})
out = R.cv(cvc, fake_master, "fr", TMP / "cv.docx"); d = Document(out)
texts = [p.text for p in d.paragraphs]
assert not d.tables and "JANE DOE" in texts and "PROFIL | ADÉQUATION AU POSTE" in texts and "EXPÉRIENCE PROFESSIONNELLE" in texts and "Director | Co\tMar 2026 – Sep 2026" in texts
runs = [r for p in d.paragraphs for r in p.runs if r.text.strip()]
assert all(r.font.name == "Arial" for r in runs) and all(r.font.color.rgb == R.BLACK for r in runs)
assert round(d.sections[0].page_width.cm, 1) == 21.0 and not any(p.text for p in d.sections[0].header.paragraphs)
texts_en = [p.text for p in Document(R.cv(cvc, fake_master, "en", TMP / "cv_en.docx")).paragraphs]      # 2026-10-23: EN titles were lost
assert "PROFILE | ROLE FIT" in texts_en and "CORE COMPETENCIES" in texts_en and "PROFESSIONAL EXPERIENCE" in texts_en
from career import gate as G
lay = G.check_cv_layout("", dict(cvc, headline="Sales Director | B2B SaaS", profile=["Sold to Big 4 firms, 3 teams."],
                         experience=[{"bullets": [{"text": "Signed 2 pilots and 4 deals a week."}]}]))
assert not [f for f in lay if f.check in ("layout:header", "layout:repeat")], lay      # B2B / Big 4 are names, not metrics
assert any(f.level == "fail" for f in G.check_cv_layout("", dict(cvc, headline="Sales Director | 30M ARR")))
print("ok: DOCX CV: A4, Arial, black only, no tables, no header text, EN + French section titles, dates right-aligned by tab")

# ---------------------------------------------------------------- web API (guarded mount) answers without a model call
from career import web as cweb
code, body, _, _ = cweb.handle("GET", "/api/career/apps", "", b"")
assert code == 200 and any(a["id"] == app["id"] for a in body)
code, body, _, _ = cweb.handle("POST", "/api/career/status", "", json.dumps({"app_id": qa["id"], "status": "nope"}).encode())
assert code == 400 and "status must be" in body["error"]
assert webapp.career_web is not None and webapp.stats()["career_enabled"] is True
print("ok: add-on API mounted in the Daily Jobs server; bad input gives a clear 400")

# ---------------------------------------------------------------- without Jev (owner 30 Nov 2026: KeyError('track') on Generate CV)
from career import engine as E
_key = os.environ.pop("OPENROUTER_API_KEY")                     # no key = no Jev, as in the free or private setup
half = store.get(app["id"]); half.pop("track", None)             # an analysis that never finished
st = E._state(half, M.load(), "en")                              # was KeyError('track')
assert st["track"]["name"], st["track"]
fr = E.screen(store.create_application("cv", company="Acme", title="Chef de projet", source_text="Nous recherchons un chef de projet pour le poste. " * 10))
assert fr["lang"] == "fr" and fr["screen"]["injection_p"] == 0.0
assert E.guess_lang("We are looking for a project manager for the role") == "en"
os.environ["OPENROUTER_API_KEY"] = _key
print("ok: without Jev the CV flow screens by rules, picks a track by words and never stops on a missing track")

# ---------------------------------------------------------------- a low fit (owner 30 Nov 2026: "add answers and raise fit")
from career import v2 as V
low = {"scan": {"sub_scores": {k: 10 for k in V.SUBS}, "domain_gap": {"rating": "LOW", "reason": ""}}}
assert V.gate(low)["status"] == "low_fit" and "your bar is" in V.gate(low)["why"]
assert V.gate(dict(low, choice="build_anyway"))["status"] == "ok"          # Write it anyway goes past a low fit
assert "candidate_answers" in Path(SRC / "career" / "v2.py").read_text(encoding="utf-8") and "state.candidate_answers" in Path(SRC / "skills" / "v2_scan.md").read_text(encoding="utf-8")
print("ok: a low fit offers Write it anyway; saved answers are read as facts when the fit is checked again")

print("\nCAREER TESTS PASSED")
