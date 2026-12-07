"""Target companies (ported in spirit from the full version's (1.2.1) Target Companies tab): up to MAX employers whose careers page
you want watched. A check reads each page with the existing page reader (sources.page: Firecrawl + skill job_extract, which
runs on the Claude plan), records new and closed roles, and saves new roles as job records (status "new", target=<id>) so
the next daily run screens and scores them like any other job. Records in namespace "company" via asx/db.py.
Checks run ONLY when you click (python -m workflows.daily_jobs targets [ids]); "weekly" just flags the check as due."""
import re, uuid
from datetime import date, timedelta
from asx import config, db
from . import sitereader, sources

MAX = 25
NS = "company"


def _id(): return uuid.uuid4().hex[:8]


def list_companies():
    return sorted((c for _, _, c in db.list_records(NS)), key=lambda c: c["added_at"])


def view():
    cos, today = list_companies(), date.today()
    last = db.get_state("targets_last_check")
    due = bool(cos) and (not last or date.fromisoformat(last) <= today - timedelta(days=7))
    by_id = {k: (st, j) for k, st, j in db.list_records("job") if j.get("target")}
    for c in cos:                                          # roles carry their score once the daily run has judged them
        for r in c.get("roles") or []:
            st, j = by_id.get(r["id"], (None, {}))
            r["final"], r["status"] = j.get("final"), st
        c["open"] = sum(1 for r in c.get("roles") or [] if not r.get("closed_at"))
        c["new"] = sum(1 for r in c.get("roles") or [] if r.get("new_role") and not r.get("closed_at"))
        c["closed"] = sum(1 for r in c.get("roles") or [] if r.get("closed_at"))
    return {"companies": cos, "max": MAX, "last_check": last, "due": due, "weekly": bool(db.get_state("targets_weekly")),
            "summary": summary()}


def summary():
    """For the digest banner: new roles at target companies since the last check."""
    counts = [(c["name"], sum(1 for r in c.get("roles") or [] if r.get("new_role") and not r.get("closed_at"))) for c in list_companies()]
    return {"new_total": sum(n for _, n in counts), "last_check": db.get_state("targets_last_check"),
            "lines": [{"company": name, "text": f"{n} new role{'s' if n > 1 else ''}"} for name, n in counts if n]}


def add(d):
    name, url = str(d.get("name") or "").strip(), str(d.get("url") or "").strip()
    if not re.match(r"^https?://", url): raise ValueError("Paste the address of the company's careers page (https://...).")
    cos = list_companies()
    if len(cos) >= MAX: raise ValueError(f"You can watch up to {MAX} companies. Remove one first.")
    if any(c["url"].rstrip("/") == url.rstrip("/") for c in cos): raise ValueError("That page is already on your list.")
    c = {"id": _id(), "name": name or re.sub(r"^www\.", "", url.split("/")[2]), "url": url, "paused": False, "alert": "relevant",
         "status": "new", "reason": None, "last_checked": None, "roles": [], "baseline": False, "added_at": date.today().isoformat()}
    db.put_record(NS, c["id"], c, "new")
    return c


def update(d):
    st, c = db.get_record(NS, str(d.get("id")))
    if not c: raise ValueError("That company is no longer on your list.")
    a = d.get("action")
    if a == "remove":
        db.delete_record(NS, c["id"])
        return {"ok": True}
    if a in ("pause", "resume"): c["paused"] = a == "pause"
    elif a == "alert" and d.get("value") in ("relevant", "any"): c["alert"] = d["value"]
    elif a == "seen":                                       # "mark new roles as seen"
        for r in c.get("roles") or []: r["new_role"] = False
    else: raise ValueError("Unknown action.")
    db.put_record(NS, c["id"], c, c["status"])
    return c


def set_weekly(d):
    db.set_state("targets_weekly", bool(d.get("weekly"))); return {"weekly": bool(d.get("weekly"))}


def check(cfg, ids=None):
    """Read each careers page once. New roles -> job records (status new, target=id) for the next run. Prints a log line each."""
    today, n_new = date.today().isoformat(), 0
    for c in list_companies():
        if c["paused"] or (ids and c["id"] not in ids): continue
        res = sitereader.read(cfg, c["url"], c["name"])        # ATS platform / feed (free) -> built-in browser + job_extract
        got = res["jobs"]
        if res["status"] not in ("working", "no_jobs"):
            c.update(status=res["status"], reason=res["reason"], method=res["method"], last_checked=today)
            db.put_record(NS, c["id"], c, res["status"])
            db.log_error("daily_jobs", "targets", None, "source_failed", f"target-{c['id']}: {res['status']} {res.get('technical') or ''}")
            print(f"  {c['name']}: {res['reason']}"); continue
        c["method"] = res["method"]
        seen, roles = {r["id"] for r in c.get("roles") or []}, {r["id"]: r for r in c.get("roles") or []}
        now = set()
        for j in got:
            now.add(j["id"])
            if j["id"] not in roles:
                roles[j["id"]] = {"id": j["id"], "title": j["title"], "url": j["url"], "first_seen": today, "new_role": c["baseline"], "closed_at": None}
            else: roles[j["id"]]["closed_at"] = None
            if db.get_record("job", j["id"])[0] is None:
                j.update(first_seen=today, target=c["id"]); db.put_record("job", j["id"], j, "new"); n_new += 1
        for rid in seen - now:
            if not roles[rid].get("closed_at"): roles[rid]["closed_at"] = today
        c.update(roles=sorted(roles.values(), key=lambda r: r["first_seen"], reverse=True)[:80], baseline=True, last_checked=today,
                 status="working" if got else "no_jobs", reason=None if got else "No roles found on the page (it may need a login or load late).")
        db.put_record(NS, c["id"], c, c["status"])
        print(f"  {c['name']}: {len(got)} roles, {sum(1 for r in c['roles'] if r['first_seen'] == today and r['new_role'])} new")
    db.set_state("targets_last_check", today)
    print(f"  {n_new} new job records for the next run")
    return n_new
