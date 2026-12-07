"""Tracks: a saved side-search with its own app tab (FDE, Remote...). It never touches the daily digest. Same scoring
as the main run: hard rules -> Jev -> job_struct -> judge with verified CV quotes -> rank.final_score.
Config pipeline.tracks.<name>: label, titles, top, judge_n, and
  sources:            ["wttj"] (default) and/or remote boards (pipeline/remote_boards.py BOARDS)
  pattern:            regex the title must match (FDE); else use_title_keywords applies your function keywords
  max_age_days:       drop postings published (or first scraped) longer ago than this
  new_each_day:       pick `top` NEW jobs each day: earlier picks and applied/skipped roles are not shown again
Remote-board jobs pass a region rule (open to someone in France) instead of the location rule.
Result in state "track_<name>"; repeat jobs hit the skill cache, so a daily refresh costs little."""
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from asx import call, db
from asx.skill import run_skill
from . import cvquote, filters, localscreen, rank, remote_boards, sources, verify

WF = "daily_jobs"
ONSITE = {"wttj": sources.wttj}

def _k(j): return (rank._k(j.get("company")), rank._k(j.get("title")))

def run(cfg, name, profile, cv, jev_state, job_ctx, today=None):
    t = cfg["pipeline"]["tracks"][name]; today = today or date.today()
    pat = re.compile(t["pattern"], re.I) if t.get("pattern") else None
    kws = (cfg["pipeline"].get("title_keywords") or []) if t.get("use_title_keywords") else []
    cutoff = (today - timedelta(days=t["max_age_days"])).isoformat() if t.get("max_age_days") else None
    found, notes, per = {}, [], {}
    for src in t.get("sources", ["wttj"]):
        try:
            fn = ONSITE.get(src)
            got = fn(cfg, t["titles"]) if fn else remote_boards.BOARDS[src](t["titles"])
            per[src] = len(got)
            for j in got: found.setdefault(j["id"], j)
        except Exception as e: notes.append(f"{src} failed: {e!r}"[:160]); per[src] = None
    if pat:                                                     # company boards already collected today (title rule dropped them)
        for _, _, j in db.list_records("job"):
            if pat.search(j["title"]) and j.get("first_seen") == today.isoformat(): found.setdefault(j["id"], dict(j))
    loose = {**cfg, "pipeline": {**cfg["pipeline"], "title_keywords": []}}     # the track's own title rule replaces it
    decided = {_k(j) for _, _, j in db.list_records("job", ["applied", "skipped", "interviewing", "offer", "rejected"])}
    seen = db.get_state(f"track_{name}_seen") or {}
    jobs, drops = [], {"title": 0, "age": 0, "region": 0, "rules": 0, "decided": 0, "shown_before": 0}
    for j in found.values():
        title = j["title"].lower()
        if (pat and not pat.search(j["title"])) or (kws and not any(k in title for k in kws)): drops["title"] += 1; continue
        d = j.get("posted_at") or j.get("first_seen")
        if cutoff and (not d or d < cutoff): drops["age"] += 1; continue
        if j.get("remote_board"):
            if not remote_boards.region_ok(j): drops["region"] += 1; continue
            j["loc_ok"] = True                                  # region rule replaces the location rule
        if filters.hard_filter(j, loose): drops["rules"] += 1; continue
        if _k(j) in decided: drops["decided"] += 1; continue
        if t.get("new_each_day") and seen.get(j["id"], today.isoformat()) < today.isoformat(): drops["shown_before"] += 1; continue
        jobs.append(j)

    def enrich(j):
        if len(j.get("description") or "") < 400:
            try: j["description"] = (sources.describe(cfg, j) or j.get("description") or "")[:12000]
            except Exception: pass
        j["description"] = sources.clean(j.get("description") or "")[:12000]
        j.setdefault("first_seen", today.isoformat()); return j
    with ThreadPoolExecutor(3) as ex: jobs = list(ex.map(enrich, jobs))

    jev_on, judge_on = call.jev_on(cfg), call.ai_on(cfg) and bool((cfg.get("features") or {}).get("judge", True))
    def screen(j):                                              # no Jev (no key or switched off): the free rules screen
        a = run_skill("jev_screen", {"state": jev_state(profile, j)}, workflow=WF, step=f"track_{name}") if jev_on \
            else localscreen.answers(profile, j, cv)
        j["jev_answers"], j["jev"] = a, rank.jev_composite(a); return j
    with ThreadPoolExecutor(8) as ex: jobs = sorted(ex.map(screen, jobs), key=lambda j: -j["jev"])
    jobs = [j for j in jobs if j["jev"] >= cfg["pipeline"]["jev_floor"]] or jobs[:3]

    def judge(j):
        if not judge_on:                                        # no AI judge: scored by the screen, with the CV lines it shares
            j["screen_only"] = True; j["cv_quotes"] = cvquote.quotes(j, cv)
            j["reason"] = cvquote.reason(j, cv, "Jev screen" if jev_on else "free screen"); j["gap"] = ""
            j["final"] = rank.final_score(j, cfg, today); return j
        j["struct"] = run_skill("job_struct", job_ctx({}, j), workflow=WF, step=f"track_{name}")
        ctx = job_ctx({"cv_text": cv, "profile": profile, "must_haves": j["struct"]["must_haves"]}, j)
        res = verify.verify_judgement(run_skill("judge", ctx, workflow=WF, step=f"track_{name}"), cv)
        j.update(judge=res, judge_adj=res["judge_adj"], reason=res["reason"], gap=res["gap"], unverified=res["unverified"])
        j["final"] = rank.final_score(j, cfg, today); return j
    top = jobs[: t.get("judge_n", 8)]
    if top: judge(top[0])                                       # first call alone writes the CV prompt cache
    with ThreadPoolExecutor(7) as ex: top = top[:1] + list(ex.map(judge, top[1:]))
    top.sort(key=lambda j: -j["final"])
    picks = top[: t.get("top", 5)]
    if t.get("new_each_day"):
        for j in picks: seen.setdefault(j["id"], today.isoformat())
        db.set_state(f"track_{name}_seen", {k: v for k, v in seen.items() if v >= (today - timedelta(days=60)).isoformat()})
    keep = ("id", "title", "company", "location", "url", "source", "posted_at", "first_seen", "final", "jev", "judge_adj",
            "reason", "gap", "unverified", "contract", "salary_text", "cv_quotes", "screen_only")
    out = {"name": name, "label": t.get("label", name), "date": today.isoformat(), "titles": t["titles"], "sources": per,
           "found": len(found), "passed_rules": len(jobs), "judged": len(top), "notes": notes, "dropped": drops,
           "max_age_days": t.get("max_age_days"), "new_each_day": bool(t.get("new_each_day")),
           "jobs": [dict({k: j.get(k) for k in keep}, requirements=(j.get("judge") or {}).get("requirements", [])) for j in picks]}
    prev = db.get_state(f"track_{name}") or {}
    if t.get("new_each_day") and prev.get("date") and prev["date"] != out["date"]:      # earlier picks stay visible
        out["earlier"] = ([dict(j, picked=prev["date"]) for j in prev.get("jobs", [])] + prev.get("earlier", []))[:30]
    elif prev.get("date") == out["date"]: out["earlier"] = prev.get("earlier", [])
    db.set_state(f"track_{name}", out)
    print(f"  track {name}: {len(found)} found, {len(jobs)} pass rules ({drops}), {len(top)} judged, top {len(picks)} kept")
    return out
