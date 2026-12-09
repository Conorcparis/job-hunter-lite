"""The 2.1 matching engine: the whole CV is evidence (no cut at SECTION 2), fact cards are read card by card, rules and open questions
are never evidence, quotes are checked against everything, requirement tiers and caps, the remote-region rule and the junior mark-down.
Fictional data only. No network, no AI call. Run: python tests/test_matching.py"""
import os, shutil, sys, tempfile
from datetime import date
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp()); os.environ["ASX_ROOT"] = str(TMP)
for k in ("OPENROUTER_API_KEY", "ASX_LLM_PROVIDER"): os.environ.pop(k, None)
shutil.copytree(SRC / "skills", TMP / "skills"); os.chdir(TMP); sys.path.insert(0, str(SRC))

from asx import config, db
from pipeline import cv as cvmod, filters, rank, verify, weighting, wiki

config.write_default_config(); db.init_db()
ok = lambda m: print("ok:", m)

# ---------------------------------------------------------------- 1. a multi-section master is read whole
jane = (SRC / "examples/master_cv_jane_doe_v1_0.md").read_text(encoding="utf-8")
text = cvmod.matching_text(jane)
fr_line = next(l.strip() for l in jane.split("# SECTION 2", 1)[1].splitlines() if len(l.strip()) > 60 and not l.startswith(("#", ">", "|")))
assert verify.norm(fr_line)[:50] in verify.norm(text), "the French section is evidence too (2.0.x cut it off)"
ok("a multi-section master is no longer cut at SECTION 2")

# ---------------------------------------------------------------- 2. a fact-card master: cards, not rules
cards = ["# MASTER CV — Sam Example", "## STANDING RULES", "- never claim a CFO title", "## TRACK INDEX",
         "| Track | Titles |", "|---|---|", "| Head of Sales | VP Sales |", "| Customer Success | CSM |",
         "## HEADER", "**SAM EXAMPLE**", "Lyon, France | +33 6 00 00 00 00 | sam@example.org", "Languages: English (Native) | French (Fluent)",
         "## FACTS — ACME (R-ACME)"]
for i in range(1, 13):
    cards += [f"### F-AC-{i:02d} | Fact number {i}", f"mission: M1 | status: claimable | tags: sales",
              f"en: Grew the northern territory {i * 10}% in year {i} by opening forty new resellers.",
              f"fr: Croissance du territoire nord de {i * 10}% en année {i}.", "note: do not use for banks", ""]
cards += ["### F-AC-99 | Unproven claim", "status: confirm-first", "en: Managed a team of 400 engineers in Tokyo.", "",
          "### F-AC-50 | Own view", "status: claimable-stated", "en: I am known for calm negotiation under pressure.", "",
          "## CONFIRM FIRST — NOT CLAIMABLE", "### F-X-01 | Board seat", "en: Sat on the board of a listed bank.", "",
          "## VOICE LINES", "- I sell like a farmer, not a hunter."]
raw = "\n".join(cards)
assert wiki.is_cards(raw)
ev = cvmod.matching_text(raw)
assert "Grew the northern territory 120% in year 12" in ev and "Croissance du territoire nord de 30%" in ev, "every card, en and fr"
assert "400 engineers" not in ev and "board of a listed bank" not in ev, "unconfirmed cards are never evidence"
assert "never claim a CFO title" not in ev and "farmer, not a hunter" not in ev and "do not use for banks" not in ev, "rules, voice lines, notes: never evidence"
assert "sam@example.org" not in ev and "+33 6" not in ev, "contact details are not needed to judge a fit"
assert "French (Fluent)" in ev, "languages are evidence"
assert "(the person's own statement)" in ev, "a stated card is labelled as the person's own word"
assert wiki.target_tracks(raw) == ["Head of Sales", "Customer Success"]
ok(f"fact cards: {wiki.stats(raw)['passages']} passages, confirm-first, rules, notes and contact details left out")

# ---------------------------------------------------------------- 3. small evidence goes whole; large evidence is searched per requirement
assert wiki.judge_text(ev, ["resellers"]) == ev, "under MAX_PACK the judge reads every fact"
big = "\n\n".join(f"[F-{i} | filler]\nen: Organised warehouse shelving number {i} by colour and size." for i in range(2500))
big += "\n\n[F-KEY | the one that matters]\nen: Negotiated a Salesforce enterprise licence renewal worth 2 million euros."
pack = wiki.judge_text(big, ["Salesforce enterprise negotiation"])
assert len(big) > wiki.MAX_PACK and len(pack) <= wiki.MAX_PACK and "Salesforce enterprise licence renewal" in pack
ok("a CV over MAX_PACK is searched per requirement and the right passage is found")

# ---------------------------------------------------------------- 4. tiers, verified quotes and caps
struct = {"requirements": [{"text": "5+ years selling SaaS", "tier": "gate", "cue": "minimum 5 years"},
                           {"text": "Great communication", "tier": "gate"},
                           {"text": "Build reseller networks", "tier": "core"}, {"text": "German a plus", "tier": "nice"}],
          "must_haves": ["5+ years selling SaaS", "Great communication", "Build reseller networks"], "nice_to_haves": ["German a plus"]}
p = weighting.plan(struct)
assert [r["tier"] for r in p] == ["gate", "core", "core", "nice"], "a style trait is never a gate"
j = {"overall_score": 8.5, "reason": "", "gap": "none", "requirements": [
    {"requirement": "5+ years selling SaaS", "verdict": "missing", "evidence_quote": ""},
    {"requirement": "Great communication", "verdict": "partial", "evidence_quote": "known for calm negotiation under pressure"},
    {"requirement": "Build reseller networks", "verdict": "met", "evidence_quote": "by opening forty new resellers"},
    {"requirement": "German a plus", "verdict": "met", "evidence_quote": "fluent German since childhood"}]}
r = weighting.finish(weighting.tag(verify.verify_judgement(j, ev), p))
assert r["unverified"] == 1 and r["judge_adj"] == 5.0 and "must-have is missing" in r["cap_reason"], r
assert r["gap"] == "5+ years selling SaaS", "the gap is the requirement that costs the most"
ok(f"a missing gate caps 8.5 at {r['judge_adj']}; an invented quote counts as missing")
j2 = {"overall_score": 9, "reason": "", "gap": "none", "requirements": [
    {"requirement": "Build reseller networks", "verdict": "partial", "evidence_quote": "by opening forty new resellers"},
    {"requirement": "Great communication", "verdict": "partial", "evidence_quote": "known for calm negotiation under pressure"}]}
r2 = weighting.finish(weighting.tag(verify.verify_judgement(j2, ev), weighting.plan({"must_haves": ["Build reseller networks", "Great communication"]})))
assert r2["coverage"] == 0.5 and r2["judge_adj"] == 6.5, r2
ok("half the weighted requirements shown: at most 3 + 7 x 0.5 = 6.5")

# ---------------------------------------------------------------- 5. remote jobs limited to another region
L = ["lyon", "france", "remote"]
cfg = config.load_config(); cfg["pipeline"].update(locations=L, exclude_keywords=[], title_keywords=[], contracts=["cdi", "freelance"])
job = lambda loc, title="Account Executive", d="Fully remote role.": {"title": title, "location": loc, "description": d, "company": "X"}
assert "only for United States" in filters.hard_filter(job("United States, Remote"), cfg)
assert "only for North America" in filters.hard_filter(job("Remote", "Account Executive, North America"), cfg)
assert "only for the US" in filters.hard_filter(job("Remote", d="Remote. You must be located in the US."), cfg)
assert filters.hard_filter(job("Remote, Europe"), cfg) is None and filters.hard_filter(job("Remote", "Join us as Head of Sales"), cfg) is None
assert filters.hard_filter(job("Lyon, France"), cfg) is None
cfg["pipeline"]["locations"] = L + ["hybrid"]
assert "location" in filters.hard_filter(job("Hybrid, New York", d="Three days in the office."), cfg), "hybrid is a way of working, not a place"
ok("a remote job for the US, North America or another region is dropped; Europe-wide and local jobs pass")

# ---------------------------------------------------------------- 6. junior roles for a senior person; the free screen weighs little
today = date.today()
base = {"title": "Head of Sales", "judge_adj": 7.0, "jev": 0.5, "first_seen": today.isoformat()}
senior = {"years_experience": 18}
s1 = rank.final_score(dict(base), cfg, today, senior)
s2 = rank.final_score(dict(base, title="Assistante commerciale"), cfg, today, senior)
s3 = rank.final_score(dict(base, title="Assistant Director of Sales"), cfg, today, senior)
assert round(s1 - s2, 2) == 2.0 and s3 == s1, (s1, s2, s3)
free_hi = rank.final_score(dict(base, jev=0.9, screened_by="free"), cfg, today, senior)
free_lo = rank.final_score(dict(base, jev=0.1, screened_by="free"), cfg, today, senior)
assert round(free_hi - free_lo, 2) == 0.8, "free screen weight 0.1: 0.8 points between best and worst, not 2.4"
ok("assistant/junior titles -2 for 6+ years; the free word-count screen moves a judged job by at most 1 point")

# ---------------------------------------------------------------- 7. stored texts made by the old rule are rebuilt once, from the same file
f = TMP / "master_cv_jane_doe_v1_0.md"; f.write_text(jane, encoding="utf-8")
old = jane.split("# SECTION 2")[0]
db.set_state("cv_text", old); db.set_state("cv_source", {"path": str(f), "chars": len(jane), "matching_chars": len(old)})
new = cvmod.refresh_rule(db, lambda p: Path(p).read_text(encoding="utf-8"))
assert new == db.get_state("cv_text") and "Responsable des opérations" in new and "Responsable des opérations" not in old and db.get_state("cv_source")["rule"] == cvmod.MATCHING_RULE
assert cvmod.refresh_rule(db, lambda p: 1 / 0) == new, "already on the current rule: the file is not read again"
ok("a 2.0.x cut-down CV text is rebuilt whole on the next run")


# ---------------------------------------------------------------- 8. another profession is capped, whatever words the CV shares
j3 = {"overall_score": 6.0, "function_fit": "different", "reason": "", "gap": "none", "requirements": [
    {"requirement": "Build reseller networks", "verdict": "met", "evidence_quote": "by opening forty new resellers"}]}
r3 = weighting.finish(weighting.tag(verify.verify_judgement(j3, ev), weighting.plan({"must_haves": ["Build reseller networks"]})))
assert r3["judge_adj"] == 4.0 and "another profession" in r3["cap_reason"], r3
j4 = dict(j3, function_fit="adjacent", overall_score=8.0); r4 = weighting.finish(weighting.tag(verify.verify_judgement(j4, ev), weighting.plan({"must_haves": ["Build reseller networks"]})))
assert r4["judge_adj"] == 7.0, r4
print("ok: function_fit different caps at 4, adjacent at 7")
print("\nMATCHING TESTS PASSED")
