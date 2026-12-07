"""Word report of the latest digest (ported from the full version (1.2.1), pipeline/export.py): 1 Input / 2 Process / 3 Output,
an AI summary (skill results_summary, on the Claude plan, labelled AI-generated), what Jev did and what it cost (counted by
this script, never written by a model), then every job shown with why it fits, what is missing and the documents saved for it.
The summary is made by an explicit POST (one model call, cached for the same results); the Word file only reads it."""
import io
from datetime import date
from asx import config, db, inject
from asx.call import BudgetExceeded, CallError
from asx.skill import run_skill
from . import report

WF = "daily_jobs"


def looking_for():
    cfg, prof = config.load_config(), db.get_state("profile") or {}
    roles = ", ".join((prof.get("target_roles") or [])[:4]) or "roles from your master CV"
    return f"Looking for {roles} around {(cfg['pipeline'].get('home') or {}).get('address') or 'your area'}, score {cfg['pipeline']['min_score']:g}+ out of 10."


def facts():
    """Everything the report says, from the job records and the calls table. Pure counting: no model call."""
    recs = db.list_records("job")
    days = sorted({j.get("shown_date") for _, _, j in recs if j.get("shown_date")})
    day = days[-1] if days else None
    shown = sorted(([st, j] for _, st, j in recs if day and j.get("shown_date") == day), key=lambda x: -(x[1].get("final") or 0))
    count = lambda *s: sum(1 for _, x, _ in recs if x in s)
    codes = {}
    for _, st, j in recs:
        if st in ("filtered_out", "capped") and j.get("drop"):
            lab = report.LABEL[report.code_for(j["drop"], st)][0]; codes[lab] = codes.get(lab, 0) + 1
    floor = config.load_config()["pipeline"]["jev_floor"]
    jev_seen = [j for _, _, j in recs if j.get("jev") is not None]
    jobs = []
    for st, j in shown:
        a, judge = j.get("jev_answers") or {}, j.get("judge") or {}
        jobs.append({"title": j["title"], "company": j.get("company") or "Unknown company", "location": j.get("location") or "",
                     "score": j.get("final"), "status": st, "url": j.get("url", ""), "reason": j.get("reason") or "", "gap": j.get("gap") or "",
                     "requirements": judge.get("requirements", []), "documents": j.get("documents") or [],
                     "jev": {k: a[k] for k in ("skills_fit", "seniority_fit", "domain_fit") if k in a}})
    that_day = [r for r in db.daily_kind_stats(day) if r["day"] == day] if day else []
    jev_usd = sum(r["cost"] for r in that_day if r["kind"] == "jev")
    plan = sum(r["calls"] for r in that_day if r["kind"] == "claude-plan")
    return {"date": day, "looking_for": looking_for(), "jobs": jobs,
            "numbers": {"checked": len(recs), "set_aside_by_rules": sum(codes.values()), "rule_reasons": dict(sorted(codes.items(), key=lambda x: -x[1])),
                        "jev_screened": len(jev_seen), "jev_kept": sum(1 for j in jev_seen if j["jev"] >= floor),
                        "jev_set_aside": count("jev_dropped"), "jev_duplicates": count("applied_duplicate", "previously_decided_duplicate"),
                        "read_closely": count("scored", "shown", "applied", "skipped", "interviewing", "offer", "rejected", "accepted"),
                        "shown": len(jobs), "applied": count("applied", "interviewing", "offer", "accepted"),
                        "jev_usd_that_day": round(float(jev_usd), 4), "claude_plan_calls_that_day": plan}}


def jev_lines(n):
    """What Jev did, in plain words. Written from the counts, so it is always exact."""
    if not n["jev_screened"]: return ["Jev has not screened any job yet: run the pipeline first."]
    out = [f"Jev is the fast decision model (the only paid AI, on OpenRouter). It gave each of {n['jev_screened']:,} jobs that passed "
           "the free rules a quick check: do your skills cover the job, is the seniority right, is it a field you know, is it the kind of role you want.",
           f"It kept {n['jev_kept']:,} for the closer read and set aside {n['jev_set_aside']:,} that did not look like a fit."]
    if n["jev_duplicates"]: out.append(f"It also recognised {n['jev_duplicates']:,} as the same job as one you already applied to or skipped.")
    out.append(f"On the digest day Jev cost ${n['jev_usd_that_day']:.4f}; the closer reads ran on your Claude plan "
               f"({n['claude_plan_calls_that_day']} calls, no per-call charge).")
    out.append("Jev only gives advice: bring back any job it set aside from Pipeline > What we couldn't check.")
    return out


def make_summary():
    """POST /api/export/summary: one model call (cached for the same results), saved for the Word file."""
    f = facts()
    snippets = [{"source": f"job {i + 1}", "content": f"{j['title']} | {j['company']} | {j['location']} | score {round(j['score'] or 0)}/10 | "
                 f"fits: {j['reason'][:300]} | missing: {j['gap'][:300]}"} for i, j in enumerate(f["jobs"][:15])]
    nums = {k: v for k, v in f["numbers"].items() if k not in ("jev_usd_that_day", "claude_plan_calls_that_day")}
    ctx = inject.build_context(WF, extra_state={"looking_for": f["looking_for"], "numbers": nums}, untrusted_snippets=snippets, recent_decisions=0)
    try: out = run_skill("results_summary", ctx, workflow=WF, step="export_summary")
    except BudgetExceeded: raise ValueError("Today's AI limit is reached, so the summary can't be written now. The Word report works without it.")
    except CallError as e:
        db.log_error(WF, "export_summary", "results_summary", e.error_type, str(e))
        raise ValueError(f"The AI could not write the summary just now ({e.error_type}). The Word report works without it.")
    s = {"date": f["date"], "summary": str(out.get("summary", "")).strip(), "next_steps": [str(x).strip() for x in out.get("next_steps", []) if str(x).strip()][:3]}
    db.set_state("export_summary", s)
    return s


def saved_summary(day):
    s = db.get_state("export_summary") or {}
    return s if s.get("date") == day and s.get("summary") else None


def docx_bytes():
    """GET /api/export/docx: the Word report. Reads the saved summary only; never calls a model."""
    import docx
    from docx.shared import Pt, RGBColor
    f = facts(); n, s = f["numbers"], saved_summary(f["date"])
    d = docx.Document()
    d.styles["Normal"].font.name = "Calibri"; d.styles["Normal"].font.size = Pt(11)
    def small(p):
        for r in p.runs: r.font.size = Pt(9); r.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)
    d.add_heading(f"Job Hunter Lite results{' - ' + f['date'] if f['date'] else ''}", 0)
    small(d.add_paragraph(f"Job Hunter Lite · made {date.today().isoformat()} · {f['looking_for']}"))

    d.add_heading("How Job Hunter Lite works: 1-2-3", 1)
    t = d.add_table(rows=2, cols=3); t.style = "Light Grid Accent 1"
    for i, (h, body) in enumerate([("1 · Input", "Your master CV, your approved profile, your titles and your hard rules (place, contract, words to avoid)."),
                                   ("2 · Process", "Free rules set aside what clearly does not fit. Jev quick-screens the rest. "
                                                   "Claude reads the best ones closely and scores them; every claim is checked against your CV, word for word."),
                                   ("3 · Output", "This report and your daily list: at most 15 jobs, why each fits, what is missing.")]):
        t.cell(0, i).text, t.cell(1, i).text = h, body

    d.add_heading("Summary", 1)
    if s:
        d.add_paragraph(s["summary"])
        for x in s["next_steps"]: d.add_paragraph(x, style="List Bullet")
        small(d.add_paragraph("AI-generated from the results below. Check it before you act on it."))
    else:
        small(d.add_paragraph("No AI summary yet: press \"Download the Word report\" in Settings to add one."))

    d.add_heading("What Jev did", 1)
    for line in jev_lines(n): d.add_paragraph(line)

    d.add_heading("The numbers", 1)
    rows = [("Jobs checked", n["checked"]), ("Set aside by your rules (free, no AI)", n["set_aside_by_rules"]),
            ("Quick-screened by Jev", n["jev_screened"]), ("Read closely by Claude", n["read_closely"]),
            ("Shown in this report", n["shown"]), ("You applied (all time)", n["applied"])]
    t = d.add_table(rows=0, cols=2); t.style = "Light List Accent 1"
    for k, v in rows: c = t.add_row().cells; c[0].text, c[1].text = k, f"{v:,}"
    if n["rule_reasons"]:
        d.add_paragraph("Why the rules set jobs aside:")
        for k, v in list(n["rule_reasons"].items())[:6]: d.add_paragraph(f"{k}: {v:,}", style="List Bullet")

    d.add_heading("Your jobs", 1)
    if not f["jobs"]: d.add_paragraph("No job cleared your bar in this run. That is the filter working: nothing is padded.")
    for i, j in enumerate(f["jobs"], 1):
        d.add_heading(f"{i}. {j['title']}", 2)
        d.add_paragraph(f"{j['company']}{' · ' + j['location'] if j['location'] else ''} · score {j['score']:.1f} / 10" if j["score"] is not None else j["company"])
        if j["reason"]: d.add_paragraph(f"Why it fits: {j['reason']}")
        if j["gap"]: d.add_paragraph(f"What is missing: {j['gap']}")
        met = [r for r in j["requirements"] if r.get("verdict") == "met" and r.get("evidence_quote")]
        for r in met[:4]: d.add_paragraph(f"{r.get('requirement', '')}: \"{r['evidence_quote']}\" (from your CV)", style="List Bullet")
        if j["jev"]: small(d.add_paragraph("Jev's quick check: " + ", ".join(f"{_JEV[k]} {round(v * 100)}%" for k, v in j["jev"].items())))
        if j["documents"]: small(d.add_paragraph("Documents saved: " + ", ".join(f"{x['doc_type'].replace('_', ' ')} v{x['version']} {x['lang'].upper()}" for x in j["documents"])))
        if j["url"].startswith(("http://", "https://")): small(d.add_paragraph(j["url"]))

    small(d.add_paragraph("Job Hunter Lite never applies for you."))
    buf = io.BytesIO(); d.save(buf)
    return buf.getvalue(), f"Job-Hunter-Lite-results-{f['date'] or date.today().isoformat()}.docx"

_JEV = {"skills_fit": "skills", "seniority_fit": "seniority", "domain_fit": "field"}
