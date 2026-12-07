"""On-demand extras for ONE job, only when the user checks it (nothing here runs in the daily pipeline):
- check(): details read from the posting (skill job_details, Haiku: salary, office, stack, hiring steps, culture)
  plus the commute from home (pipeline/commute.py, free). Runs when the job is opened in the app.
- prepare(): intro hook + one tip per weak requirement (skill job_prep, Sonnet), on its own button.
  Like judge quotes, the hook is checked by code: any number in it that does not appear in the CV is flagged.
Both are cached on the job record and by the skill cache, so opening a job twice costs nothing."""
import re
from datetime import date
from asx import config, db, inject
from asx.skill import run_skill
from . import commute

WF = "daily_jobs"

def _posting(j): return [{"source": j["url"], "content": f"{j['title']} at {j.get('company')}\n{(j.get('description') or '')[:8000]}"}]

def check(jid):
    st, j = db.get_record("job", jid)
    if not j: raise ValueError("job not found")
    changed = False
    from asx import call as _call
    if j.get("details") is None and (j.get("description") or "").strip() and _call.ai_on():     # details need an AI (Settings)
        j["details"] = run_skill("job_details", inject.build_context(WF, untrusted_snippets=_posting(j), recent_decisions=0),
                                 workflow=WF, step="check"); changed = True
    home = config.load_config()["pipeline"].get("home")
    if home: changed = commute.annotate(j, home) or changed
    if changed: db.put_record("job", jid, j, st)
    return {"details": j.get("details"), "commute": j.get("commute"), "ai_off": not _call.ai_on()}

def _numbers(s): return {n.replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)?", s or "")}

def prepare(jid):
    st, j = db.get_record("job", jid)
    if not j: raise ValueError("job not found")
    if not (j.get("judge") or {}).get("requirements"): raise ValueError("This job has not been judged against your CV yet.")
    cv = db.get_state("cv_text")
    reqs = [{"requirement": r["requirement"], "verdict": r["verdict"], "evidence_quote": r.get("evidence_quote", ""),
             "verified": r.get("verified")} for r in j["judge"]["requirements"]]
    ctx = inject.build_context(WF, extra_state={"cv_text": cv, "profile": db.get_state("profile"), "requirements": reqs},
                               recent_decisions=0, untrusted_snippets=_posting(j))
    out = run_skill("job_prep", ctx, workflow=WF, step="prep")
    cv_nums = _numbers(cv)
    prep = {**out, "unverified_numbers": sorted(n for n in _numbers(out["intro_hook"]) if n not in cv_nums),
            "date": date.today().isoformat()}
    j["prep"] = prep; db.put_record("job", jid, j, st)
    return prep
