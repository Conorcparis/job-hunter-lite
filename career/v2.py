"""Job Hunter Lite V2 on top of the career add-on: Scanner (Prompt A) -> fit score + gate -> missing-data questions ->
Iceberg CV Builder (B) <-> Recruiter View (C) loop -> approved CV (DOCX, same renderer and gate as before) -> hiring-manager
note -> outcome log. The LLM does only A, B, C and the note (skills/v2_*.md, shared rules in skills/_v2_shared.md); everything
else is code here: weights, thresholds, the domain-gap gate, the loop and its pass rule, versioning and the log.
Every threshold and weight is a default the candidate can change (career.v2 in .as/config.json, Setup / V2 panel).
Prompt C receives only the job description and the CV text: no Core-Need Map, no builder reasoning.
Models: all three prompts run through asx.skill.run_skill, so on the Claude plan they cost nothing extra; Jev is only used by
the existing gate on the final CV."""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Callable

from asx import call, config, db, inject
from asx.skill import run_skill
from . import docx_render as R, engine, export, jevmatch, master as M, store, verify_llm

WF = "career"
Progress = Callable[[str], None]
SUBS = ("domain_depth", "hard_requirements", "seniority", "metrics", "language_match")
CHOICES = ("build_anyway", "hm_first", "skip")
OUTCOME_OF = {"draft": "not sent", "applied": "no reply", "sent": "no reply", "interviewing": "interview", "negotiating": "interview",
              "offer": "offer", "accepted": "offer", "won": "offer", "rejected": "rejected", "lost": "rejected",
              "declined": "withdrawn", "withdrawn": "withdrawn"}


# ---------------------------------------------------------------- settings
def settings() -> dict:
    return config.load_config()["career"]["v2"]


def save_settings(d: dict) -> dict:
    """Weights (non-negative, not all zero) and thresholds. The domain-gap warning is not a setting: it always shows."""
    cur, out = settings(), {}
    if "weights" in d:
        w = {k: float(d["weights"].get(k, cur["weights"][k])) for k in SUBS}
        if any(v < 0 for v in w.values()) or sum(w.values()) <= 0: raise ValueError("weights must be 0 or more and not all 0")
        out["weights"] = w
    for k, lo, hi in (("fit_threshold", 0, 100), ("min_ats_pct", 0, 100), ("min_score", 0, 100)):
        if k in d:
            v = float(d[k])
            if not lo <= v <= hi: raise ValueError(f"{k} must be between {lo} and {hi}")
            out[k] = v
    if "max_rebuilds" in d:
        n = int(d["max_rebuilds"])
        if not 0 <= n <= 5: raise ValueError("max_rebuilds must be between 0 and 5")
        out["max_rebuilds"] = n
    if "require_glance_pass" in d: out["require_glance_pass"] = bool(d["require_glance_pass"])
    if "enabled" in d: out["enabled"] = bool(d["enabled"])
    for k, v in out.items(): config.update_config(["career", "v2", k], v)
    return settings()


# ---------------------------------------------------------------- code: fit score and gate
def fit_score(sub: dict, weights: dict) -> float:
    """fit = sum(sub_score x weight) / sum(weights)."""
    tot = sum(float(weights[k]) for k in SUBS)
    return round(sum(float(sub[k]) * float(weights[k]) for k in SUBS) / tot, 1) if tot else 0.0


def gate(v: dict, s: dict | None = None) -> dict:
    """low_fit: no CV is built. domain_gap HIGH: stop until the candidate picks one of three options. Lowering the
    domain_depth weight changes the fit score only: `warning` follows the scanner's rating and is always shown."""
    s = s or settings(); scan = v["scan"]; fit = fit_score(v.get("sub_scores") or scan["sub_scores"], s["weights"])
    jd = (v.get("jev") or {}).get("domain_relation") or {}
    jev_none = (jd.get("probabilities") or {}).get("none", 0) >= 0.5 and jd.get("confidence", 0) >= jevmatch.MIN_CONF
    high = scan["domain_gap"]["rating"] == "HIGH" or jev_none; choice = v.get("choice")
    if fit < s["fit_threshold"] and choice != "build_anyway": status, why = "low_fit", f"The fit is {fit} out of 100; your bar is {s['fit_threshold']:g}."
    elif choice == "skip": status, why = "skipped", "You chose to skip this job."
    elif high and not choice: status, why = "needs_choice", "High domain gap: choose how to continue."
    else: status, why = "ok", ""
    return {"fit": fit, "threshold": s["fit_threshold"], "status": status, "why": why,
            "warning": (scan["domain_gap"] if scan["domain_gap"]["rating"] == "HIGH" else {"rating": "HIGH", "reason": "Jev: the posting's domain is unrelated to any domain in your experience"}) if high else None,
            "domain_gap": scan["domain_gap"], "options": list(CHOICES) if high else []}


def refresh(app: dict) -> dict:
    """Recompute fit and gate from the stored scan with the current settings (no model call)."""
    v = app["v2"]; v["weights_used"] = settings()["weights"]; v["gate"] = gate(v); return v


# ---------------------------------------------------------------- A: scanner
def scan(app: dict, progress: Progress = print) -> dict:
    engine.require_writing()
    m = M.load(); lang = app.get("lang") or "en"
    st = {"cv_text": m.evidence_text(lang), "rules": m.rules, "company": app.get("company") or "the hiring company",
          "language": lang, "today": date.today().isoformat(),
          "candidate_answers": (app.get("v2") or {}).get("answers") or []}      # answers given earlier count as facts
    ctx = inject.build_context(WF, extra_state=st, recent_decisions=0, untrusted_snippets=engine._posting(app))
    progress("Reading what the employer looks for first, and your evidence")
    mp = run_skill("v2_scan", ctx, workflow=WF, step="v2_scan", model=app.get("model"))
    old = app.get("v2") or {}
    app["v2"] = {"version": 2, "scan": mp, "choice": old.get("choice"), "answers": old.get("answers") or [],
                 "answered": bool(old.get("answered")) or not mp["needs_data"], "runs": [], "hm_note": None}
    if call.jev_on(): progress("Double-checking the fit")
    try:                                  # Jev scores the five sub-scores; unsure ones fall back to the Scanner; big gaps are flagged
        jr = jevmatch.score(f"{app.get('title') or ''} at {app.get('company') or ''}\n{app['source_text']}", evidence=m.evidence_text("en"))
        c = jevmatch.combine(jr, mp["sub_scores"])
        app["v2"]["jev"] = {"sub_scores": jr["sub_scores"], "unsure": jr["unsure"], "flags": jr["flags"], "disagree": c["disagree"],
                            "domain_relation": jr["answers"]["domain_relation"], "level": jr["answers"]["level"]["value"]}
        app["v2"]["sub_scores"] = c["sub_scores"]
    except (call.CallError, ValueError, KeyError) as e:
        if call.jev_on(): progress("The double-check could not run: the first reading is used")
    refresh(app); store.save(app)
    log_outcome(app)
    g = app["v2"]["gate"]
    progress(f"Fit {g['fit']} (the bar is {g['threshold']:g}) | {len(mp['needs_data'])} question(s) for you")
    return app


def _need(app: dict) -> dict:
    if not app.get("v2"): raise ValueError("run the V2 scan first")
    return app["v2"]


def choose(app_id: str, choice: str) -> dict:
    app = store.get(app_id); v = _need(app)
    if choice not in CHOICES: raise ValueError(f"choice must be one of {list(CHOICES)}")
    v["choice"] = choice; refresh(app); store.save(app); return app


def set_answers(app_id: str, answers: dict[str, str], add_to_master: bool = False) -> dict:
    """The questions are shown once; blank answers are kept as 'not answered' and the builder leaves that fact out."""
    app = store.get(app_id); v = _need(app)
    v["answers"] = [{"question": q, "answer": a.strip()} for q, a in answers.items() if str(a).strip()]
    v["answered"] = True
    if add_to_master and v["answers"]:
        from . import master_edit
        body = "\n".join(f"- {a['question']}: {a['answer']}" for a in v["answers"])
        v["added_to_master"] = master_edit.add(f"Answers for {app.get('company') or 'a job'} ({date.today().isoformat()})", body)
    store.save(app); return app


# ---------------------------------------------------------------- B <-> C: build and review
def review_text(content: dict, m: M.Master, lang: str) -> str:
    """What a recruiter would see: name, title line, contact, then the CV body in order."""
    name, contact = R._contact(m, lang)
    body = engine.cv_text_of(content).split("\n", 1)
    return "\n".join([name.upper(), content["headline"], *contact, "PROFILE | ROLE FIT", body[1] if len(body) > 1 else ""])


def coverage(rv: dict) -> float:
    t = rv["ats"]["terms"]
    return round(100 * sum(1 for x in t if x["status"] == "FOUND") / len(t), 1) if t else float(rv["ats"]["coverage_pct"])


def passed(rv: dict, s: dict) -> bool:
    return ((rv["glance"]["core_need_answered"] == "PASS" or not s["require_glance_pass"])
            and coverage(rv) >= s["min_ats_pct"] and rv["score"]["total"] >= s["min_score"])


def _for_builder(rv: dict) -> dict:
    """Only what the builder may fix: NEEDS CANDIDATE gaps go to the candidate, not into a rebuild."""
    return {"glance": rv["glance"], "missing_terms": [t["term"] for t in rv["ats"]["terms"] if t["status"] == "MISSING"],
            "format_risks": rv["ats"]["format_risks"], "score": rv["score"], "replaceable": rv["replaceable"],
            "gaps_to_fix": [g for g in rv["gaps"] if g["type"] == "FIXABLE IN CV"]}


def _fixable(rv: dict) -> bool:
    b = _for_builder(rv)
    return bool(b["gaps_to_fix"] or b["missing_terms"] or rv["glance"]["core_need_answered"] == "FAIL")


def build(app_id: str, lang: str | None = None, model: str | None = None, progress: Progress = print) -> dict:
    engine.require_writing()
    app = store.get(app_id); v = _need(app); s = settings(); refresh(app); g = v["gate"]
    if g["status"] == "low_fit": raise ValueError(g["why"] + " Press Write it anyway to write your CV for this job.")
    if g["status"] == "skipped": raise ValueError("You chose to skip this job.")
    if g["status"] == "needs_choice": raise ValueError("High domain gap: choose build anyway, hiring manager first, or skip.")
    if v["scan"]["needs_data"] and not v["answered"]: raise ValueError("Answer (or skip) the missing-data questions first.")
    lang = lang or app.get("lang") or "en"; model = model or app.get("model") or None
    m = M.load(); before = engine._spend()
    base = engine._state(app, m, lang) | {"core_need_map": v["scan"], "candidate_answers": v["answers"], "company": app.get("company") or ""}
    if v["scan"]["domain_gap"]["rating"] == "HIGH":
        base["note"] = ("Domain gap is HIGH (candidate chose to build anyway): put the strongest domain evidence first and label it "
                        "honestly. Never present ADJACENT or TRANSFERABLE experience as direct.")
    runs, prev, review = [], None, None
    for rnd in range(s["max_rebuilds"] + 1):
        progress(f"Round {rnd + 1}: writing your CV{' again, fixing only the gaps found' if rnd else ''}")
        st = dict(base)
        if prev: st |= {"review": review, "previous_cv": prev}
        cv = run_skill("v2_build", inject.build_context(WF, extra_state=st, recent_decisions=0, untrusted_snippets=engine._posting(app)),
                       workflow=WF, step="v2_build", model=model, force=True)
        progress(f"Round {rnd + 1}: reading it as a recruiter would")
        rv = run_skill("v2_review", inject.build_context(WF, extra_state={"cv": review_text(cv, m, lang), "company": app.get("company") or ""},
                                                         recent_decisions=0, untrusted_snippets=engine._posting(app)),
                       workflow=WF, step="v2_review", model=model, force=True)
        ok, cov = passed(rv, s), coverage(rv)
        db.put_record("v2run", f"{app_id}:{len(v['runs']) + len(runs) + 1}", {"cv": cv, "review": rv}, "run")
        runs.append({"round": rnd + 1, "glance": rv["glance"]["core_need_answered"], "coverage": cov, "score": rv["score"]["total"], "passed": ok,
                     "gaps": rv["gaps"], "cv": cv, "review": rv})
        progress(f"Round {rnd + 1}: keyword match {cov:g}% | recruiter score {rv['score']['total']:g} | {'ready' if ok else 'not yet'}")
        if ok: break
        if not _fixable(rv): progress("Remaining gaps need you, not a rebuild: stopping."); break
        prev, review = cv, _for_builder(rv)
    best = max(runs, key=lambda r: (r["passed"], r["glance"] == "PASS", r["score"]))
    progress("Checking every fact against your master CV")
    content = dict(best["cv"], v2={"round": best["round"], "passed": best["passed"], "coverage": best["coverage"], "review": best["review"],
                                    "rounds": len(runs)})
    claims = engine.cv_claims(content); quotes = [b["evidence_quote"] for b in claims]
    gr = verify_llm.full_gate(engine.cv_text_of(content), "cv", job_text=app["source_text"], claims=claims, quotes=quotes, lang=lang,
                              judge_model=config.load_config()["model"], run_deepeval=False, cv=content)
    progress("Writing the DOCX (new version, earlier ones are kept)")
    art = store.add_artifact(app_id, "cv", content, lang=lang, model=model or "claude-plan", gate=gr, cost=engine._spend() - before)
    art = export.docx(art)
    app = store.get(app_id); v = app["v2"]
    v["runs"] = (v.get("runs") or []) + [{k: r[k] for k in ("round", "glance", "coverage", "score", "passed", "gaps")} | {"art_id": art["id"] if r is best else None} for r in runs]
    v["last"] = {"art_id": art["id"], "passed": best["passed"], "round": best["round"], "coverage": best["coverage"], "score": best["score"],
                 "needs_candidate": [x for x in best["gaps"] if x["type"] == "NEEDS CANDIDATE"], "builder_needs_data": best["cv"].get("needs_data") or []}
    store.save(app); log_outcome(app, review_score=best["score"])
    return {"app_id": app_id, "art_id": art["id"], "passed": best["passed"]}


# ---------------------------------------------------------------- Lite 2.0.4 (owner 1 Dec 2026): the CV just gets created,
# then an optional AI recruiter review, then an optional "Fix these gaps". Same prompts as above, no new ones.
def quick(d: dict, progress: Progress = print) -> dict:
    """Create my CV: one writer call + the fact check (code, plus Jev when on) + the Word file. No fit check, no questions,
    no loop. d: {job_id} or {text, company, title, url}, or {app_id} to write again for a job already started."""
    engine.require_writing()
    if d.get("app_id"):
        app = store.get(d["app_id"])
        if not app: raise ValueError("application not found")
    else:
        app = engine.start("cv", text=d.get("text", ""), company=d.get("company", ""), title=d.get("title", ""), url=d.get("url", ""),
                           job_id=d.get("job_id", ""), lang=d.get("lang", "auto"), model=d.get("model"))
        progress("Reading the job and its language"); app = engine.screen(app)
    art = engine.write(app, "cv", lang=d.get("lang") if d.get("lang") in ("en", "fr") else None, model=d.get("model"),
                       deepeval=False, progress=progress)
    progress("Writing the Word file"); art = export.docx(art)
    return {"app_id": app["id"], "art_id": art["id"]}


def review(art_id: str, progress: Progress = print) -> dict:
    """AI recruiter review of one CV: the Recruiter View prompt sees only the job ad and the CV text. Kept on the CV."""
    engine.require_writing()
    art = store.artifact(art_id)
    if not art or art["kind"] != "cv": raise ValueError("Pick a CV to review.")
    app = store.get(art["application_id"]); m = M.load()
    progress("A recruiter reads your CV: the 6-second glance, the keywords, a score out of 100, the top gaps")
    rv = run_skill("v2_review", inject.build_context(WF, extra_state={"cv": review_text(art["content"], m, art["lang"]), "company": app.get("company") or ""},
                                                     recent_decisions=0, untrusted_snippets=engine._posting(app)),
                   workflow=WF, step="v2_review", model=app.get("model"), force=True)
    art["review"] = rv | {"coverage": coverage(rv), "fixable": _fixable(rv), "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    store.update_artifact(art)
    progress(f"Recruiter score {rv['score']['total']:g} out of 100 | keyword match {coverage(rv):g}%")
    if (app.get("v2") or {}).get("gate"): log_outcome(app, review_score=rv["score"]["total"])     # the results log needs a read job
    return {"app_id": app["id"], "art_id": art["id"]}


def fix(art_id: str, progress: Progress = print) -> dict:
    """Fix these gaps: one rewrite that fixes only what the review found fixable in the CV, then a fresh review.
    The detailed reading of the job runs once first if it never ran for this job."""
    engine.require_writing()
    art = store.artifact(art_id); rv = (art or {}).get("review")
    if not rv: raise ValueError("Run the AI recruiter review first.")
    if not rv.get("fixable"): raise ValueError("Nothing left that a rewrite can fix: the remaining gaps need facts only you can add.")
    app = store.get(art["application_id"]); lang = art["lang"]; model = app.get("model")
    if not app.get("v2"): app = scan(app, progress)
    m = M.load(); before = engine._spend(); v = app["v2"]
    st = engine._state(app, m, lang) | {"core_need_map": v["scan"], "candidate_answers": v["answers"], "company": app.get("company") or "",
                                        "review": _for_builder(rv), "previous_cv": art["content"]}
    progress("Rewriting your CV, fixing only the gaps the recruiter found")
    cv = run_skill("v2_build", inject.build_context(WF, extra_state=st, recent_decisions=0, untrusted_snippets=engine._posting(app)),
                   workflow=WF, step="v2_build", model=model, force=True)
    progress("Checking every fact against your master CV")
    claims = engine.cv_claims(cv)
    gr = verify_llm.full_gate(engine.cv_text_of(cv), "cv", job_text=app["source_text"], claims=claims, quotes=[b["evidence_quote"] for b in claims],
                              lang=lang, judge_model=config.load_config()["model"], run_deepeval=False, cv=cv)
    progress("Writing the Word file (new version, the earlier one is kept)")
    new = export.docx(store.add_artifact(app["id"], "cv", cv, lang=lang, model=model or "claude-plan", gate=gr, cost=engine._spend() - before))
    return review(new["id"], progress)


# ---------------------------------------------------------------- hiring-manager route
def hm_note(app_id: str, progress: Progress = print) -> dict:
    app = store.get(app_id); v = _need(app); m = M.load(); lang = app.get("lang") or "en"
    st = {"cv_text": m.evidence_text(lang), "rules": m.rules, "company": app.get("company") or "", "language": lang, "core_need_map": v["scan"],
          "candidate_answers": v["answers"]}
    cvs = [store.artifact(a["id"]) for a in app["artifacts"] if a["kind"] == "cv"]
    if cvs: st |= {"cv_headline": cvs[-1]["content"]["headline"], "cv_profile": cvs[-1]["content"]["profile"]}
    progress("Drafting the note to the likely hiring manager (a draft: you send it)")
    v["hm_note"] = run_skill("v2_hm_note", inject.build_context(WF, extra_state=st, recent_decisions=0, untrusted_snippets=engine._posting(app)),
                             workflow=WF, step="v2_hm_note", model=app.get("model"), force=True)
    store.save(app); return app


# ---------------------------------------------------------------- outcome log
def log_outcome(app: dict, **upd) -> dict | None:
    """One row per application: date, company, role, fit, domain_gap, Recruiter View score, outcome, rejection reason."""
    v = app.get("v2")
    if not v: return None
    _, rec = db.get_record("outcome", app["id"])
    rec = rec or {"app_id": app["id"], "date": date.today().isoformat(), "rejection_reason": "", "review_score": None}
    rec.update(company=app.get("company"), role=app.get("title"), fit=v["gate"]["fit"], domain_gap=v["scan"]["domain_gap"]["rating"],
               sub_scores=v.get("sub_scores") or v["scan"]["sub_scores"], outcome=OUTCOME_OF.get(app["status"], app["status"]), status=app["status"], **upd)
    db.put_record("outcome", app["id"], rec, rec["outcome"])
    return rec


def on_status(app: dict) -> None:
    if app.get("v2"): log_outcome(app)


def set_rejection_reason(app_id: str, reason: str) -> dict:
    app = store.get(app_id)
    if not app or not app.get("v2"): raise ValueError("no V2 record for this application")
    rec = log_outcome(app, rejection_reason=str(reason)[:1000]); return rec


def outcomes() -> dict:
    """The log plus a plain summary per outcome, to review the default weights over time."""
    rows = sorted((r for _, _, r in db.list_records("outcome")), key=lambda r: r["date"], reverse=True)
    by: dict[str, list] = {}
    for r in rows: by.setdefault(r["outcome"], []).append(r)
    avg = lambda xs: round(sum(xs) / len(xs), 1) if xs else None
    summary = {k: {"n": len(x), "avg_fit": avg([r["fit"] for r in x]), "avg_review_score": avg([r["review_score"] for r in x if r.get("review_score") is not None]),
                   **{f"avg_{s}": avg([r["sub_scores"][s] for r in x if r.get("sub_scores")]) for s in SUBS}} for k, x in by.items()}
    return {"rows": rows, "summary": summary, "settings": settings()}
