"""'What we couldn't check' (ported from the full version (1.2.1), pipeline/report.py): a plain account of what was skipped, why,
and where to look yourself. Groups: feeds we couldn't read (last collect_report + source_failed errors), jobs set aside (by
plain reason, from the `drop` text the pipeline writes), jobs we couldn't read or score (no usable text), and run problems.
Every item can be marked checked; a set-aside job can be brought back (status candidate, scored on the next run).
Reads and writes records/state through asx/db.py only. No model call."""
import re
from datetime import datetime, timezone
from asx import db

LIST_LIMIT = 40
DROP_STATUS = ["filtered_out", "capped", "jev_dropped", "expired", "previously_decided_duplicate", "applied_duplicate", "skipped_duplicate"]
# (code, matches the drop text or status, plain label, suggested action)
REASONS = [
    ("keyword", r"excluded keyword", "Title has a word you excluded", "Remove the word from exclude_keywords if it was too broad."),
    ("company", r"excluded company", "A company you asked not to see", "Remove it from the Focus wizard's list if you changed your mind."),
    ("title", r"title outside target", "Outside your target functions", "Add a word to title_keywords (Focus wizard, step 1)."),
    ("location", r"^location", "In a different place", "Add the place to pipeline.locations if you would work there."),
    ("contract", r"^contract", "A different kind of contract", "Tick that contract in the Focus wizard if you would take it."),
    ("experience", r"asks \d+y", "Asks for more experience than your profile", "Bring it back if the years are soft."),
    ("language", r"language required", "Needs a language your profile doesn't show", "Bring it back if you speak it."),
    ("site_cap", r"per-site cap|^capped$", "Older job from a busy site", "Raise per_site_cap, or bring back the ones you want."),
    ("duplicate", r"same company and title|duplicat", "Same as a job you already handled", "Nothing to do."),
    ("weak_fit", r"^jev_dropped$", "Quick screen (Jev): not a fit", "Bring it back if Jev got it wrong."),
    ("expired", r"^expired$", "Waited too long in the backlog", "Nothing to do; it was never shown."),
]
LABEL = {c: (l, a) for c, _, l, a in REASONS} | {"other": ("Set aside for another reason", "Open it if it looks relevant.")}


def _now(): return datetime.now(timezone.utc).isoformat(timespec="seconds")


def code_for(drop, status=""):
    for c, rx, _, _ in REASONS:
        if re.search(rx, drop or "", re.I) or re.search(rx, status or "", re.I): return c
    return "other"


def explain(text):
    """A raw source error -> (plain reason, suggestion). The raw text is kept as `details`."""
    t = (text or "").lower()
    if "403" in t or "forbidden" in t or "captcha" in t: return "The site refused automatic reading.", "Open the site and check it yourself."
    if "401" in t or "login" in t: return "The site needs you to sign in.", "Open the site, sign in and set up an alert."
    if "404" in t or "not found" in t: return "The page has moved or no longer exists.", "Check the address in .as/config.json, or remove it."
    if "timeout" in t or "timed out" in t: return "The site took too long to answer.", "Try again later."
    if "429" in t: return "The site asked us to slow down.", "Try again later."
    if "connection" in t or "3002" in t: return "We couldn't reach it (Firecrawl at :3002 down, or no internet).", "Start the local Firecrawl docker, then retry."
    return "The page layout may have changed, or the site had a hiccup.", "Retry, or open the site yourself."


def build():
    checked = db.get_state("report_checked") or {}
    out = {"sites": [], "dropped": [], "unreadable": [], "problems": []}
    # 1. feeds that failed in the last collection (collect_report value None), with the newest error text for each
    errs = [e for e in db.unresolved_errors("daily_jobs") if e["error_type"] == "source_failed"]
    for name, n in (db.get_state("collect_report") or {}).items():
        if n is None and f"src:{name}" not in checked:
            e = next((x for x in reversed(errs) if x["message"].startswith(name + ":")), {})     # collect logs "<feed>: <error>"
            why, tip = explain(e.get("message"))
            url = next(iter(re.findall(r"https?://\S+", name)), None)
            out["sites"].append({"key": f"src:{name}", "name": name, "reason": why, "action": tip, "url": url, "retry": True,
                                 "details": (e.get("message") or "")[:300]})
    # 2. jobs set aside, by plain reason
    by = {}
    for k, st, j in db.list_records("job", DROP_STATUS):
        code = code_for(j.get("drop"), st)
        label, action = LABEL[code]
        g = by.setdefault(code, {"code": code, "label": label, "action": action, "count": 0, "jobs": []})
        if f"job:{k}" in checked: continue
        g["count"] += 1
        if len(g["jobs"]) < LIST_LIMIT:
            g["jobs"].append({"id": k, "title": j.get("title"), "company": j.get("company"), "url": j.get("url"), "location": j.get("location"),
                              "detail": j.get("drop"), "status": st})
    out["dropped"] = sorted((g for g in by.values() if g["count"]), key=lambda g: -g["count"])
    # 3. jobs we couldn't read: no usable text, so they can't be judged
    for k, st, j in db.list_records("job", ["candidate", "screened", "structured", "ready", "new"]):
        if len(j.get("description") or "") < 80 and f"job:{k}" not in checked and len(out["unreadable"]) < LIST_LIMIT:
            out["unreadable"].append({"id": k, "title": j.get("title"), "company": j.get("company"), "url": j.get("url"),
                                      "reason": "The page could not be read, so the job could not be scored."})
    # 4. problems from the runs, in plain words (source failures are shown with their feed above)
    groups = {}
    for e in db.unresolved_errors():
        if e["error_type"] == "source_failed": continue
        text, tip = {"budget": ("A spending limit (Jev $ cap or the Claude plan's daily call cap) was reached, so the run paused.", "It continues tomorrow."),
                     "invalid_schema": ("An AI answer could not be used. It was retried.", "Nothing to do."),
                     "rate_limit": ("The AI service asked us to slow down (OpenRouter, or the Claude plan's usage limit).", "Nothing to do; it retries."),
                     "server_error": ("The AI service had a problem. It was retried.", "Nothing to do; it retries."),
                     "invalid_request": ("A request was refused: the Jev key, or Claude Code not signed in / not found.", "Open Setup and check the AI connection."),
                     "timeout": ("The AI was slow to answer.", "Nothing to do; it retries.")}.get(
            e["error_type"], ("A step hit a hiccup.", "Run again; if it repeats, look at the details."))
        g = groups.setdefault(e["error_type"], {"type": e["error_type"], "reason": text, "action": tip, "count": 0, "ids": [], "details": e["message"][:200]})
        g["count"] += 1; g["ids"].append(e["id"])
    out["problems"] = list(groups.values())
    out["counts"] = {"sites": len(out["sites"]), "dropped": sum(g["count"] for g in out["dropped"]), "unreadable": len(out["unreadable"]),
                     "problems": sum(g["count"] for g in out["problems"])}
    out["hints"] = feedback_hints()
    return out


def bring_back(d):
    """'This looks relevant': the job goes back to the fit screen (status candidate) and the choice is kept as feedback."""
    k = d.get("id"); st, j = db.get_record("job", k)
    if not j: raise ValueError("That job is no longer in the list.")
    code = code_for(j.get("drop"), st)
    j.pop("drop", None); j["brought_back"] = True
    db.put_record("job", k, j, "candidate")
    fb = db.get_state("feedback") or []
    fb.append({"id": k, "code": code, "title": j.get("title"), "action": "brought_back", "at": _now()})
    db.set_state("feedback", fb[-300:]); db.log_decision("daily_jobs", "job brought back by the user", {"id": k, "code": code})
    return {"ok": True, "message": "It will be screened and scored on the next run."}


def feedback_hints():
    """Repeated 'bring it back' choices -> one plain suggestion. Never changes a setting by itself."""
    n = {}
    for f in db.get_state("feedback") or []:
        if f["action"] == "brought_back": n[f["code"]] = n.get(f["code"], 0) + 1
    tips = {"location": "You keep bringing back jobs from other places. Consider adding them to pipeline.locations.",
            "title": "You keep bringing back jobs outside your target functions. Consider adding a title keyword (Focus wizard).",
            "contract": "You keep bringing back other kinds of contract. Consider ticking them in the Focus wizard.",
            "weak_fit": "You keep bringing back jobs Jev dropped. Consider lowering pipeline.jev_floor a little."}
    return [tips[c] for c, v in n.items() if v >= 3 and c in tips]


def mark_checked(d):
    key = str(d.get("key") or "")
    if not key: raise ValueError("Nothing to mark.")
    ch = db.get_state("report_checked") or {}; ch[key] = _now(); db.set_state("report_checked", ch)
    for i in d.get("error_ids") or []: db.mark_error_resolved(int(i))
    return {"ok": True}
