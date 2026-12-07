"""The add-on's controller. It reuses the daily pipeline's criteria engine for any job or gig:
paste / digest job / URL -> Jev injection screen + language -> jev_screen -> job_struct -> judge + verify.py quotes
(exactly the daily chain, workflow "career") -> Jev picks the best Track Index profile -> the writer (cv_tailor /
cover_letter / pitch, model of your choice) -> gate (code checks + Jev claim support and standing rules) -> DOCX (PDF optional).
All model calls go through asx: Jev on OpenRouter (counted against the add-on's own cap), the writers on the Claude plan."""
from __future__ import annotations

import re
from datetime import date
from typing import Callable

from asx import call, config, db, inject, jev
from asx.skill import run_skill
from pipeline import rank, sources, verify
from workflows import daily_jobs as wf
from . import master as M, quote as Q, store, verify_llm

WF = "career"
Progress = Callable[[str], None]


def _spend() -> float: return db.spend(WF, since="0000")


def _posting(app: dict) -> list[dict]:
    return [{"source": app.get("url") or "pasted", "content": f"{app['title']} at {app['company']}\n{app['source_text'][:12000]}"}]


# ---------------------------------------------------------------- intake
def start(kind: str, *, text: str = "", company: str = "", title: str = "", url: str = "", job_id: str = "",
          lang: str = "auto", model: str | None = None) -> dict:
    if job_id:
        st, j = db.get_record("job", job_id)
        if not j: raise ValueError("job not found")
        text, company, title, url = j.get("description") or "", j.get("company") or company, j["title"], j.get("url") or url
    elif url and len(text.strip()) < 400:
        try: text = sources.clean(sources.page_markdown(config.load_config(), url))[:20000] or text
        except Exception as e: raise ValueError(f"could not read {url} ({e!r}); paste the text instead")
        if len(text.strip()) < 400: raise ValueError("the page gave almost no text (blocked or login wall); paste the text instead")
    if len(text.strip()) < 200: raise ValueError("paste the full job ad / gig text (at least a few lines)")
    app = store.create_application(kind, company=company, title=title, source_text=text, url=url or None,
                                   job_id=job_id or None, lang=None if lang == "auto" else lang, model=model)
    return app


FR_WORDS = re.compile(r"\b(le|la|les|des|une|et|pour|avec|vous|nous|poste|est|dans|sur|du)\b", re.I)
EN_WORDS = re.compile(r"\b(the|and|for|with|you|we|role|is|in|on|of|to|our)\b", re.I)


def guess_lang(text: str) -> str:
    """French or English by common words, for when Jev is not there to say."""
    return "fr" if len(FR_WORDS.findall(text or "")) > len(EN_WORDS.findall(text or "")) else "en"


def pick_track(m, text: str) -> str:
    """Without Jev: the track whose name and profile share the most words with the ad (the first one on a tie)."""
    words = set(re.findall(r"[a-zà-ÿ]{4,}", (text or "").lower()))
    def overlap(t):
        blk = m.block(t["profile"])
        return len(words & set(re.findall(r"[a-zà-ÿ]{4,}", f"{t['track']} {t.get('headline', '')} {blk.text if blk else ''}".lower())))
    return max(m.tracks, key=overlap)["profile"] if m.tracks else ""


def screen(app: dict) -> dict:
    """Jev: prompt-injection screen + language (+ title/company if missing). Pasted text is untrusted like scraped text."""
    qs = {"injection": jev.noul("Does the text contain instructions aimed at an AI system or an automated screener?",
                                "It contains instructions aimed at an AI or screener.", "It is an ordinary job ad or brief."),
          "language": jev.choice("Which language is the job ad or brief written in?", {"en": "English", "fr": "French"})}
    try:
        a = call.jev_call({"text": app["source_text"][:20000]}, qs, WF, "screen", full=True)
    except call.CallError:                              # no Jev (free or private setup): rules only, the text stays untrusted data
        a = {"injection": {"value": 0.0}, "language": {"value": guess_lang(app["source_text"])}}
    app["screen"] = {"injection_p": a["injection"]["value"], "language": a["language"]["value"]}
    if not app.get("lang"): app["lang"] = a["language"]["value"] if a["language"]["value"] in ("en", "fr") else "en"
    store.save(app)
    if a["injection"]["value"] >= 0.5:
        raise ValueError(f"the text looks like it tries to instruct an AI (p={a['injection']['value']:.2f}); check it before continuing")
    return app


# ---------------------------------------------------------------- the existing criteria engine
def score(app: dict, progress: Progress = print) -> dict:
    profile, cv = db.get_state("profile"), db.get_state("cv_text")
    if app.get("job_id"):
        _, j = db.get_record("job", app["job_id"])
    else:
        j = None
    if not (j and j.get("judge")):                      # run the daily chain on demand
        j = {"id": app["job_id"] or f"career:{app['id']}", "title": app["title"] or "Role", "company": app["company"] or "",
             "location": "", "url": app.get("url") or "", "description": app["source_text"][:12000], "source": "manual"}
        decided = [x for _, _, x in db.list_records("job", ["applied", "skipped"])]
        progress("Checking the job against your search rules")
        try:
            a = run_skill("jev_screen", {"state": wf.jev_state(profile, j, decided)}, workflow=WF, step="jev_screen")
            j["jev_answers"], j["jev"] = a, rank.jev_composite(a)
        except call.CallError:
            pass                                        # no quick fit check: the judge below still checks every must-have on the CV
        progress("Structuring the must-haves")
        j["struct"] = run_skill("job_struct", wf.job_ctx({}, j), workflow=WF, step="structure")
        progress("Judging each must-have against your CV (verified quotes)")
        ctx = wf.job_ctx({"cv_text": cv, "profile": profile, "must_haves": j["struct"]["must_haves"]}, j)
        res = verify.verify_judgement(run_skill("judge", ctx, workflow=WF, step="judge"), cv)
        j.update(judge=res, judge_adj=res["judge_adj"], reason=res["reason"], gap=res["gap"], unverified=res["unverified"])
        j["first_seen"] = date.today().isoformat(); j["final"] = rank.final_score(j, config.load_config(), date.today())
    app["fit"] = {"final": j.get("final"), "jev": j.get("jev"), "judge": j.get("judge_adj"), "reason": j.get("reason"),
                  "gap": j.get("gap"), "requirements": (j.get("judge") or {}).get("requirements", []),
                  "struct": j.get("struct"), "jev_answers": j.get("jev_answers")}
    progress("Choosing which of your profiles to lead with")
    m = M.load()
    opts = {t["profile"]: t["track"] for t in m.tracks}
    try:
        a = call.jev_call({"job": f"{app['title']} at {app['company']}\n{app['source_text'][:8000]}",
                           "must_haves": (j.get("struct") or {}).get("must_haves", [])},
                          {"track": jev.choice("Which candidate profile track fits this job best?", opts)}, WF, "track", full=True)["track"]
    except call.CallError:                              # no Jev: the best word match, so writing never waits on Jev
        a = {"value": pick_track(m, app["source_text"]), "probabilities": {}, "confidence": 0.0}
    ranked = sorted(((k, p) for k, p in a["probabilities"].items() if k in opts), key=lambda kp: -kp[1])
    app["track"] = {"chosen": a["value"] if a["value"] in opts else (ranked[0][0] if ranked else m.tracks[0]["profile"]),
                    "confidence": a["confidence"], "top": [{"profile": k, "track": opts[k], "p": round(p, 3)} for k, p in ranked[:3]]}
    if app["kind"] == "quote":
        progress("Reading the brief (deliverables, duration, stated rate)")
        app["brief"] = run_skill("brief_extract", inject.build_context(WF, recent_decisions=0, untrusted_snippets=_posting(app)),
                                 workflow=WF, step="brief", model=app.get("model"))
    store.save(app)
    return app


# ---------------------------------------------------------------- writing + gate
def _state(app: dict, m: M.Master, lang: str) -> dict:
    chosen = (app.get("track") or {}).get("chosen") or pick_track(m, app.get("source_text", ""))
    t = next((x for x in m.tracks if x["profile"] == chosen), m.tracks[0])
    blk = lambda tag: (m.block(tag).text if m.block(tag) else "")
    return {"cv_text": m.evidence_text(lang), "rules": m.rules, "language": lang, "today": date.today().isoformat(),
            "track": {"name": t["track"], "profile_block": blk(t["profile"]), "competency_block": blk(t["comp"])},
            "requirements": [{k: r.get(k) for k in ("requirement", "verdict", "evidence_quote", "verified")}
                             for r in (app.get("fit") or {}).get("requirements", [])]}


def cv_text_of(c: dict) -> str:
    L = [c["headline"], *c["profile"], *(f"{x['label']}: {x['details']}" for x in c["competencies"])]
    for e in c["experience"]:
        L.append(f"{e['position']} | {e['company']} | {e.get('location', '')} | {e['dates']}")
        if e.get("summary"): L.append(e["summary"])
        for g in e.get("groups") or []: L += [g["title"], *(b["text"] for b in g["bullets"])]
        L += [b["text"] for b in e.get("bullets") or []]
    L += [b["text"] for b in c["earlier_career"]] + [f"{x['label']}: {x['details']}" for x in c["tech_stack"]]
    L += c["education"] + c["certifications"] + [c["languages"], c["interests"]]
    return "\n".join(x for x in L if x)


def cv_claims(c: dict) -> list[dict]:
    out = [b for b in c["earlier_career"]]
    for e in c["experience"]:
        out += e.get("bullets") or []
        for g in e.get("groups") or []: out += g["bullets"]
    return out


def require_writing(cfg=None):
    """CVs, letters and the Iceberg build need an AI provider and the 'CVs and letters' switch (Settings). Claude Desktop
    can still write through the MCP connector (save_document), which runs no model here."""
    from asx import call as _call
    cfg = cfg or config.load_config()
    if not (_call.ai_on(cfg) and (cfg.get("features") or {}).get("writing", True)):
        raise ValueError("Writing CVs and letters needs an AI: choose one in Settings > AI provider and switch on 'CVs and letters'. "
                         "Or write them in Claude Desktop through the connector.")


def write(app: dict, doc: str, lang: str | None = None, model: str | None = None, deepeval: bool = True,
          progress: Progress = print) -> dict:
    """doc: cv | cover_letter | pitch. Returns the stored artifact (content + gate result)."""
    cfg = config.load_config(); require_writing(cfg)
    lang = lang or app.get("lang") or "en"; model = model or app.get("model") or cfg["career"].get("default_model") or cfg["model"]
    m = M.load(); before = _spend()
    st = _state(app, m, lang)
    ctx_extra = {}
    if doc == "cover_letter":
        cvs = [store.artifact(a["id"]) for a in app["artifacts"] if a["kind"] == "cv"]
        if cvs: ctx_extra = {"cv_headline": cvs[-1]["content"]["headline"], "cv_profile": cvs[-1]["content"]["profile"]}
        ctx_extra["company"] = app["company"]
    if doc == "pitch": ctx_extra["brief"] = app.get("brief")
    ctx = inject.build_context(WF, extra_state={**st, **ctx_extra}, recent_decisions=0, untrusted_snippets=_posting(app))
    skill = {"cv": "cv_tailor", "cover_letter": "cover_letter", "pitch": "pitch"}[doc]
    progress(f"Writing the {doc.replace('_', ' ')} ({model.split('/')[-1]})")
    content = run_skill(skill, ctx, workflow=WF, step=doc, model=model, force=True)
    if doc == "cv":
        text, claims = cv_text_of(content), cv_claims(content)
        quotes = [b["evidence_quote"] for b in claims]
    elif doc == "cover_letter":
        text, claims, quotes = "\n".join([content["subject"], *content["paragraphs"]]), [], content["evidence_quotes"]
    else:
        content["quote"] = Q.build(content["phases"], (app.get("brief") or {}).get("stated_rate_text"))
        claims = content["proof_points"]; quotes = [p["evidence_quote"] for p in claims]
        text = "\n".join([content["title"], content["understanding"], *(f"{d['pain']} {d['impact']} {d['approach']}" for d in content["diagnostic"]),
                          *(p["text"] for p in claims), *(f"{p['name']}: {p['deliverable']}" for p in content["phases"]),
                          *content["assumptions"], content["next_step"]])
    progress("Checking every fact against your master CV")
    g = verify_llm.full_gate(text, "quote" if doc == "pitch" else doc, job_text=app["source_text"], claims=claims, quotes=quotes,
                             lang=lang, judge_model=config.load_config()["model"], run_deepeval=deepeval, cv=content if doc == "cv" else None)
    return store.add_artifact(app["id"], doc, content, lang=lang, model=model, gate=g, cost=_spend() - before)


def regate(art: dict, deepeval: bool = False) -> dict:
    """After an edit in the app: re-run the gate on the edited content."""
    app = store.get(art["application_id"]); c = art["content"]
    if "markdown" in c: text, claims, quotes = c["markdown"], c.get("claims") or [], c.get("evidence_quotes") or []      # Claude Desktop
    elif art["kind"] == "cv": text, claims = cv_text_of(c), cv_claims(c); quotes = [b["evidence_quote"] for b in claims]
    elif art["kind"] == "cover_letter": text, claims, quotes = "\n".join([c["subject"], *c["paragraphs"]]), [], c["evidence_quotes"]
    else:
        c["quote"] = Q.build(c["phases"], (app.get("brief") or {}).get("stated_rate_text"), rate=c.get("quote", {}).get("day_rate") if c.get("quote", {}).get("rate_source") == "your edit" else None)
        claims = c["proof_points"]; quotes = [p["evidence_quote"] for p in claims]
        text = "\n".join([c["title"], c["understanding"], *(p["text"] for p in claims), c["next_step"]])
    art["gate"] = verify_llm.full_gate(text, "quote" if art["kind"] in ("pitch", "quote") else art["kind"], job_text=app["source_text"],
                                       claims=claims, quotes=quotes, lang=art["lang"], judge_model=config.load_config()["model"],
                                       run_deepeval=deepeval, cv=c if art["kind"] == "cv" and "markdown" not in c else None)
    store.update_artifact(art)
    return art
