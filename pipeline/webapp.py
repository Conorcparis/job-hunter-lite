"""Local web app: JSON API over the job records + the single-page UI in web/. Read-mostly; the only writes are
status marks/notes from the user and starting a pipeline run as a subprocess."""
import time
import json, os, shutil, subprocess, sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from asx import call, config, db
from . import attachments, cleanup, export, focus, helpdocs, jfprofile, jobfair, money, picker, prep, rank, report, settings, targets, wizard

try:                                     # CV / quote add-on (career/): guarded, so a broken add-on can never take Job Hunter Lite down
    from career import web as career_web
except Exception as _e:                  # noqa: BLE001
    career_web, CAREER_ERROR = None, repr(_e)
else:
    CAREER_ERROR = None

WEB = Path(__file__).resolve().parent.parent / "web"          # the page ships with the code; your data lives in config.ROOT
RUN_LOG = config.AS_DIR / "last_run.log"
MARKS = ("shown", "applied", "skipped", "interviewing", "offer", "rejected", "accepted")
_run = {"proc": None, "cmd": None, "started": None}
# Lite 2.0 progress bar (owner 30 Nov 2026): the daily run prints "[step]" as it starts each step (workflows/daily_jobs.py STEPS);
# the page shows "step i of n" with these plain words. Other commands have no fixed steps: the bar moves without a count.
RUN_STEPS = [("preflight", "Getting ready"), ("collect", "Searching the job sites"), ("hard_filter", "Applying your rules"),
             ("enrich", "Preparing the job ads"), ("jev_screen", "Quick screen"), ("structure", "Reading the requirements"),
             ("struct_filter", "Checking the must-haves"), ("judge", "Scoring each job against your CV"),
             ("rank_digest", "Ranking today's best jobs"), ("tracks", "Your saved searches"), ("cleanup", "Tidying up")]
RUN_LABELS = {"run": "Daily job search", "check-sources": "Checking your sources", "upload-cv": "Reading your CV",
              "track": "Searching", "targets": "Checking companies' careers pages", "crosscheck": "Re-reading the job sites",
              "first-setup": "Setting up your job sites"}

def run_progress(cmd, lines):
    """-> (label, step_index, step_total) from the run log. step_index is 1-based; 0 when the run has no fixed steps."""
    first = (cmd or "").split(" ")[0]
    if first != "run": return RUN_LABELS.get(first, "Working"), 0, 0
    names = [n for n, _ in RUN_STEPS]
    seen = [ln.strip()[1:].split("]")[0] for ln in lines if ln.strip().startswith("[") and "]" in ln]
    seen = [n for n in seen if n in names]
    if not seen: return "Daily job search: " + RUN_STEPS[0][1], 1, len(RUN_STEPS)
    i = names.index(seen[-1])
    return "Daily job search: " + RUN_STEPS[i][1], i + 1, len(RUN_STEPS)

def _slim(j, st):
    return {"id": j["id"], "status": st, "title": j["title"], "company": j.get("company"), "location": j.get("location"),
            "source": j.get("source") or "", "url": j.get("url") or "", "contract": j.get("contract"), "posted_at": j.get("posted_at"),
            "first_seen": j.get("first_seen"), "final": j.get("final"), "jev": j.get("jev"), "drop": j.get("drop"),
            "shown_date": j.get("shown_date"), "applied_at": j.get("applied_at"), "note": j.get("note"),
            "judge_adj": j.get("judge_adj"), "reason": j.get("reason"), "gap": j.get("gap"), "unverified": j.get("unverified"),
            "remote": (j.get("struct") or {}).get("remote"), "fresh": rank.freshness(j, date.today()) if j.get("first_seen") else None,
            "salary": (j.get("details") or {}).get("salary"), "company_tag": (j.get("details") or {}).get("company_tag"),
            "checked": j.get("details") is not None,
            "commute": j.get("commute"), "bookmarked": j.get("bookmarked", False), "next_action": j.get("next_action"),
            "next_date": j.get("next_date"), "round": j.get("round"), "checklist": j.get("checklist") or [],
            "responded_at": j.get("responded_at"), "history": j.get("history") or [], "documents": j.get("documents") or [],
            "target": j.get("target"), "gig": bool(j.get("gig")),
            "attachments": j.get("attachments") or [], "notes_log": j.get("notes_log") or [], "track_as": j.get("track_as") or "job"}

def _rank_info(recs):
    """For the 'Top x% of N evaluated' badge: every job ever scored against the CV, best first."""
    scored = sorted((j.get("final") for _, _, j in recs if j.get("final") is not None), reverse=True)
    def pct(f): return None if f is None or not scored else max(1, round(100 * (sum(1 for s in scored if s > f) + 1) / len(scored)))
    return scored, pct

def digest():
    recs = db.list_records("job")
    days = sorted({j.get("shown_date") for _, _, j in recs if j.get("shown_date")})
    day = days[-1] if days else None
    scored, pct = _rank_info(recs)
    shown = [dict(_slim(j, st), requirements=(j.get("judge") or {}).get("requirements", []), top_pct=pct(j.get("final")), prep=j.get("prep"))
             for _, st, j in recs if day and st == "shown" and j.get("shown_date") == day]
    handled = [_slim(j, st) for _, st, j in recs if day and st != "shown" and j.get("shown_date") == day and st in MARKS]
    key = lambda j: (rank._k(j["title"]), rank._k((j.get("location") or "").split(",")[0].split("(")[0]))
    seen, backlog = {key(j) for j in shown}, []
    for _, st, j in sorted(recs, key=lambda r: -(r[2].get("final") or 0)):          # same post via 2 sites: show once
        if st in ("scored", "ready") and j.get("final") is not None and key(j) not in seen:
            seen.add(key(j)); backlog.append(_slim(j, st))
    shown = sorted(shown, key=lambda j: -(j["final"] or 0))
    for i, j in enumerate(shown): j["queue_pos"], j["queue_len"] = i + 1, len(shown)
    areas = Counter((j.get("commute") or {}).get("area") for j in shown + handled if (j.get("commute") or {}).get("precision") == "district")
    return {"date": day, "today": date.today().isoformat(), "spend_today": round(db.spend(), 4), "evaluated": len(scored),
            "handled": sorted(handled, key=lambda j: -(j["final"] or 0)), "areas": areas.most_common(),
            "home": config.load_config()["pipeline"].get("home"),
            "jobs": shown,
            "backlog": sorted(backlog, key=lambda j: -(j["final"] or 0))[:25], "funnel": Counter(st for _, st, _ in recs),
            "min_score": config.load_config()["pipeline"]["min_score"], "export_summary": export.saved_summary(day),
            "targets": targets.summary(), "looking_for": export.looking_for()}

def job(jid):
    st, j = db.get_record("job", jid)
    if not j: return None
    recs = db.list_records("job"); scored, pct = _rank_info(recs)
    same_day = sorted((x for _, s, x in recs if s == "shown" and x.get("shown_date") == j.get("shown_date")), key=lambda x: -(x.get("final") or 0))
    pos = next((i + 1 for i, x in enumerate(same_day) if x["id"] == jid), None)
    return dict(j, status=st, fresh=rank.freshness(j, date.today()) if j.get("first_seen") else None, top_pct=pct(j.get("final")),
                evaluated=len(scored), queue_pos=pos, queue_len=len(same_day) if pos else None,
                home=config.load_config()["pipeline"].get("home"))

def history():
    return [_slim(j, st) for _, st, j in db.list_records("job")]

def stats():
    recs = db.list_records("job")
    by_src = {}
    for _, st, j in recs:
        s = by_src.setdefault(j["source"].split(":")[0], Counter()); s["total"] += 1; s[st] += 1
    budget = config.load_config()["budget"]
    return {"funnel": Counter(st for _, st, _ in recs), "by_source": by_src, "spend_today": round(db.spend(exclude="career"), 6),
            "daily_budget_usd": budget["daily_usd"], "workflow_budget_usd": budget["per_workflow_usd"],
            "career_spend_total": round(db.spend("career", since="0000"), 6), "career_budget_usd": budget.get("career_total_usd", 5.4),
            "profile": db.get_state("profile"), "titles": db.get_state("titles"), "source_checks": db.get_state("source_checks"),
            "collect_report": db.get_state("collect_report"), "run": db.get_state("daily_jobs_run"),
            "errors": db.unresolved_errors("daily_jobs")[-30:], "running": run_status()["running"],
            "storage": {"db_mb": db.size_mb(), "last_cleanup": db.get_state("last_cleanup")},
            "crosscheck": db.get_state("crosscheck_report"), "career_enabled": career_web is not None, "jev_on": call.jev_on(), "career_error": CAREER_ERROR,
            "tracks": [{"name": k, "label": v.get("label", k)} for k, v in (config.load_config()["pipeline"].get("tracks") or {}).items()],
            "provider": call.provider(), "report_counts": report.build()["counts"]}

# ---------- AI spend panel (every page): Jev $ on OpenRouter vs caps, Claude-plan calls at $0, cost per run
def spend_summary():
    cfg = config.load_config(); b, cc = cfg["budget"], cfg.get("claude_code") or {}
    now = datetime.now(timezone.utc); f = "%Y-%m-%dT00:00:00"
    since = {"today": now.strftime(f), "week": (now - timedelta(days=now.weekday())).strftime(f), "month": now.strftime("%Y-%m-01T00:00:00")}
    def period(k):
        rows = db.kind_stats(since[k])
        pick = lambda kind, key: sum(r[key] for r in rows if r["kind"] == kind)
        return {"usd": round(sum(r["cost"] for r in rows), 4), "jev_usd": round(pick("jev", "cost"), 4), "jev_calls": pick("jev", "calls"),
                "openrouter_llm_usd": round(pick("llm", "cost"), 4), "plan_calls": pick(call.PLAN, "calls"),
                "career_usd": round(sum(r["cost"] for r in rows if r["workflow"] == "career"), 4)}
    runs = {}
    for r in db.daily_kind_stats((now - timedelta(days=13)).strftime(f)):
        if r["workflow"] not in ("daily_jobs", "adhoc"): continue        # the pipeline only (career has its own line)
        x = runs.setdefault(r["day"], {"day": r["day"], "usd": 0.0, "jev_usd": 0.0, "plan_calls": 0})
        x["usd"] += r["cost"]; x["jev_usd"] += r["cost"] if r["kind"] == "jev" else 0; x["plan_calls"] += r["calls"] if r["kind"] == call.PLAN else 0
    runs = sorted(runs.values(), key=lambda x: x["day"], reverse=True)[:7]
    st = db.get_state("daily_jobs_run") or {}
    return {k: period(k) for k in since} | {
        "daily_cap": b["daily_usd"], "weekly_cap": b.get("weekly_usd") or 0, "monthly_cap": b.get("monthly_usd") or 0,
        "career_total": round(db.spend("career", since="0000"), 4), "career_cap": b.get("career_total_usd", 5.4),
        "plan_cap": cc.get("max_calls_per_day") or 0, "provider": call.provider(cfg),
        "runs": [dict(r, usd=round(r["usd"], 4), jev_usd=round(r["jev_usd"], 4), status=("done" if len(st.get("done") or []) >= 11 else "partial") if r["day"] == st.get("date") else "") for r in runs],
        "per_run": round(sum(r["usd"] for r in runs) / len(runs), 4) if runs else None}

# ---------- Setup (local): AI connection, settings that make sense on this computer
def setup_state():
    cfg = config.load_config(); key = os.environ.get("OPENROUTER_API_KEY") or ""
    binp = call.claude_bin(cfg)
    try: from career import master as M; m = M.load(); master = {"file": m.path.name, "version": m.version}
    except Exception as e: master = {"error": repr(e)[:200]}
    return {"provider": call.provider(cfg), "claude_bin": binp, "claude_found": binp != "claude" or bool(shutil.which("claude")),
            "openrouter_key": (key[:6] + "…" + key[-4:]) if len(key) > 12 else bool(key), "jev_model": cfg["jev_model"],
            "model": cfg["career"].get("default_model") or cfg["model"], "models": cfg["career"]["writer_models"], "skill_models": cfg["skill_models"],
            "claude_code": cfg.get("claude_code"), "budget": cfg["budget"], "mark_applied_on_save": cfg["career"].get("mark_applied_on_save", False),
            "min_score": cfg["pipeline"]["min_score"], "home": (cfg["pipeline"].get("home") or {}).get("address"),
            "profile": db.get_state("profile"), "profile_approved": db.get_state("profile_approved"), "titles": db.get_state("titles") or [],
            "master": master, "source_checks": db.get_state("source_checks") or {}, "career_enabled": career_web is not None, "career_error": CAREER_ERROR,
            "mcp": {"command": str(Path(sys.executable).with_name("python.exe")) if Path(sys.executable).name.lower() == "pythonw.exe" else sys.executable,
                    "script": str(config.ROOT / "daily_jobs_mcp.py")}}

# Lite 2.0.1 setup stepper (owner 30 Nov 2026): shown on every screen until the first search has run.
SETUP_STEPS = [("cv", "Upload your CV", "#/setup"), ("profile", "Approve your profile", "#/setup"),
               ("sites", "Pick your job sites", "#/sources"), ("ai", "Choose an AI (optional)", "#/ai"),
               ("first", "Run your first search", "#/digest")]

def setup_steps():
    """-> {show, next, steps: [{key, n, label, href, status: done | next | todo | optional}], sites_on, setting_up}."""
    try:
        from career import master as M
        M.latest_path(); has_master = True
    except Exception: has_master = bool(db.get_state("cv_upload"))
    sites = picker.count_on()
    ran = bool(db.get_state("first_search_done")) or any(j.get("shown_date") for _, _, j in db.list_records("job"))
    done = {"cv": has_master, "profile": bool(db.get_state("profile_approved")), "sites": sites > 0,
            "ai": call.ai_on() or bool(db.get_state("ai_setup")), "first": ran}
    nxt = next((k for k in ("cv", "profile", "sites", "first") if not done[k]), None)
    steps = [{"key": k, "n": i + 1, "label": lbl, "href": href,
              "status": "done" if done[k] else "next" if k == nxt else "optional" if k == "ai" else "todo"}
             for i, (k, lbl, href) in enumerate(SETUP_STEPS)]
    rs = run_status()
    return {"show": not ran, "next": nxt, "steps": steps, "sites_on": sites,
            "setting_up": rs["running"] and (rs["cmd"] or "").startswith("first-setup"), "first_setup": db.get_state("first_setup")}

def best_results():
    """For the best results (owner 30 Nov 2026: the optimal paid setup): Claude Desktop installed, an Adzuna account, Jev on."""
    cfg = config.load_config()
    cd = next((a for a in settings.mcp_status() if a["id"] == "claude-desktop"), {})
    az = bool(os.environ.get("ADZUNA_APP_ID") and os.environ.get("ADZUNA_APP_KEY") and cfg["pipeline"]["sources"]["adzuna"].get("enabled"))
    items = [{"key": "claude", "label": "Claude Desktop installed", "ok": bool(cd.get("installed")), "connected": bool(cd.get("connected")),
              "what": "Write your CVs and letters with Claude, straight from your jobs here."},
             {"key": "adzuna", "label": "An Adzuna account", "ok": az,
              "what": "A free key that adds thousands of job ads in 19 countries to your daily search."},
             {"key": "jev", "label": "Jev switched on", "ok": call.jev_on(cfg), "needs_key": not os.environ.get("OPENROUTER_API_KEY"),
              "what": f"The quick screen that checks every new job and every claim in your CVs. Paid: about {money.about(0.12)} a day on your access key."}]
    return {"items": items, "all": all(i["ok"] for i in items)}

def start_first_setup(d):
    """After 'Approve my profile': fill the place from the CV, find and switch on the free job sites, check them once.
    Runs once by itself (state first_setup); the Job sites screen can run it again with force."""
    if db.get_state("first_setup") and not d.get("force"): return dict(run_status(), skipped=True)
    return dict(run_status(), started=start_run(["first-setup"]))

def set_threshold(d):
    """'Show jobs that score at least ...': saved, and today's digest is rebuilt from what is already scored (no AI cost)."""
    try: v = round(float(d.get("min_score")), 1)
    except (TypeError, ValueError): raise ValueError("Choose a number between 3 and 9.")
    if not 3 <= v <= 9: raise ValueError("Choose a number between 3 and 9.")
    config.update_config(["pipeline", "min_score"], v)
    from workflows import daily_jobs
    today = date.today().isoformat()
    for k, _, j in db.list_records("job", "shown"):         # untriaged picks of today go back in the pool, then re-selected
        if j.get("shown_date") == today: db.put_record("job", k, j, "scored")
    n = daily_jobs.rank_digest(config.load_config(), today)
    return {"min_score": v, "shown": n}

def run_status():
    p = _run["proc"]; running = bool(p and p.poll() is None)
    lines = RUN_LOG.read_text(encoding="utf-8", errors="replace").splitlines() if RUN_LOG.exists() else []
    label, i, n = run_progress(_run["cmd"], lines) if running else ("", 0, 0)
    secs = int(time.time() - _run["started"]) if running and _run["started"] else None
    return {"running": running, "cmd": _run["cmd"], "exit": None if running or not p else p.returncode, "log": lines[-60:],
            "step_label": label, "step_index": i, "step_total": n, "seconds": secs}

def start_run(args, python=None):
    if run_status()["running"]: return False
    cmd = [python or sys.executable, "-u", "-m", "workflows.daily_jobs", *args]
    log = open(RUN_LOG, "w", encoding="utf-8")
    _run.update(cmd=" ".join(args), started=time.time(), proc=subprocess.Popen(cmd, cwd=config.ROOT, stdout=log, stderr=subprocess.STDOUT,
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)))
    return True

def _profile_draft():
    """First-run state for the app: the master, the upload, and the profile draft to check and approve."""
    from . import onboard
    try: from career import master as M; master = M.latest_path().name
    except Exception: master = None
    return dict(onboard.draft(), master=master, upload=db.get_state("cv_upload"), ai=call.ai_on(), running=run_status()["running"])

TRACKER_FIELDS = {"next_action": 300, "next_date": 10, "round": 40}
TRACK_AS = ("job", "mission")                  # owner, 27 Oct 2026: every tracked item is filed as a Job or a Mission
def mark(d):
    """Status + the tracker fields the user edits. Each status change is kept in history; the first move from
    applied to interviewing / offer / rejected sets responded_at (for the average response time).
    If the job doesn't exist in the database, create a minimal record so track jobs can be marked."""
    st, j = db.get_record("job", d["id"])
    if not j:
        # Create minimal job record for track jobs that aren't in the database yet
        j = {"id": d["id"], "title": "Unknown", "company": "Unknown", "source": "track", "url": ""}
        st = None
    if d.get("status") not in MARKS: raise ValueError("bad id/status")
    today = date.today().isoformat()
    if d["status"] == "applied" and not j.get("applied_at"): j["applied_at"] = today
    if d["status"] != st and st is not None: j.setdefault("history", []).append({"status": d["status"], "date": today})
    if st == "applied" and d["status"] in ("interviewing", "offer", "rejected") and not j.get("responded_at"): j["responded_at"] = today
    if "note" in d: j["note"] = str(d["note"])[:2000]
    for k, n in TRACKER_FIELDS.items():
        if k in d: j[k] = str(d[k] or "")[:n] or None
    if "bookmarked" in d: j["bookmarked"] = bool(d["bookmarked"])
    if d.get("track_as") in TRACK_AS: j["track_as"] = d["track_as"]
    if "checklist" in d: j["checklist"] = [{"text": str(c.get("text", ""))[:200], "done": bool(c.get("done"))} for c in d["checklist"][:20]]
    db.put_record("job", d["id"], j, d["status"])

# POST actions that take the JSON body and return JSON (ported from the full version (1.2.1) where they make sense locally)
ACTIONS = {"/api/export/summary": lambda d: export.make_summary(), "/api/report/checked": report.mark_checked,
           "/api/report/bring-back": report.bring_back, "/api/focus/suggest": focus.suggest, "/api/focus/save": focus.save,
           "/api/companies/add": targets.add, "/api/companies/update": targets.update, "/api/companies/weekly": targets.set_weekly,
           "/api/settings": lambda d: settings.save(d), "/api/setup/threshold": set_threshold,
           "/api/openrouter": lambda d: settings.save_openrouter_key(d.get("key")),
           "/api/local/models": lambda d: settings.local_models(d.get("url")),
           "/api/mcp/connect": lambda d: settings.connect_app(d.get("app") or "claude-desktop"),
           "/api/mcp/asked": lambda d: settings.mcp_ask_done(),
           "/api/jobfair/connect": lambda d: jobfair.connect(d.get("token"), d.get("url")),
           "/api/jobfair/send": lambda d: jobfair.send(), "/api/jobfair/profile/save": lambda d: jfprofile.save(d.get("items")),
           "/api/jobfair/platform": lambda d: jobfair.set_platform(d.get("url")),
           # Tracker documents and notes log (owner, 27 Oct 2026)
           "/api/attach": attachments.add, "/api/attach/remove": attachments.remove, "/api/note": attachments.note,
           # Job sites (Lite 2.0.1): tick a site on or off, add your own, remove it; the first setup after approval
           "/api/sources/toggle": picker.toggle, "/api/sources/add": picker.add, "/api/sources/remove": picker.remove,
           "/api/setup/first": start_first_setup,
           # Choose your AI (Lite 2.0.2): the four paths of the first-run wizard (pipeline/wizard.py)
           "/api/wizard/key": wizard.save_key, "/api/wizard/test": wizard.test, "/api/wizard/pull": wizard.pull_start,
           "/api/wizard/use-local": wizard.use_local, "/api/wizard/use-plan": wizard.use_plan, "/api/wizard/extension": wizard.save_extension, "/api/wizard/finish": wizard.finish}

STATIC = {"/": ("app.html", "text/html; charset=utf-8"), "/logo.svg": ("logo.svg", "image/svg+xml"),
          "/career.js": ("career.js", "text/javascript; charset=utf-8"), "/help.js": ("help.js", "text/javascript; charset=utf-8"),
          "/favicon.ico": ("logo.svg", "image/svg+xml"), "/batch.svg": ("batch.svg", "image/svg+xml"),
          "/jobfair-seal.webp": ("jobfair-seal.webp", "image/webp")}

class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body=b"", ctype="application/json", headers=None):
        if not isinstance(body, bytes): body = json.dumps(body, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items(): self.send_header(k, v)
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def _career(self, method, u, body=b""):
        if not career_web: return self._send(503, {"error": f"the CV / quote add-on did not load: {CAREER_ERROR}"})
        code, out, ctype, headers = career_web.handle(method, u.path, u.query, body)
        return self._send(code, out, ctype or "application/json", headers)

    def do_GET(self):
        if self._host_bad(): return self._send(403, {"error": "refused: open Job Hunter Lite at http://127.0.0.1"})   # DNS rebinding
        u = urlparse(self.path); p = u.path
        if p.startswith("/api/career/"):
            try: return self._career("GET", u)
            except Exception as e: return self._send(500, {"error": repr(e)})
        try:
            if p in STATIC:
                f, ct = STATIC[p]; return self._send(200, (WEB / f).read_bytes(), ct)
            if p == "/digest": return self._send(200, (config.ROOT / "digests/latest.html").read_bytes(), "text/html; charset=utf-8")
            if p == "/api/wizard/instructions.txt":                    # Path D: the instructions as a .txt download
                return self._send(200, wizard.skills_text().encode("utf-8"), "text/plain; charset=utf-8",
                                  {"Content-Disposition": 'attachment; filename="Job Hunter Lite - instructions for your AI.txt"'})
            if p == "/api/master-cv/prompt":                         # the blank Master CV Builder, to paste into any AI chat
                from pipeline import cv as cvmod
                return self._send(200, cvmod.TEMPLATE.read_bytes(), "text/markdown; charset=utf-8",
                                  {"Content-Disposition": 'attachment; filename="master_cv_builder_prompt.md"'})
            if p == "/api/export/docx":                              # the Word report (reads the saved AI summary; no model call)
                body, name = export.docx_bytes()
                return self._send(200, body, "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                  {"Content-Disposition": f'attachment; filename="{name}"'})
            api = {"/api/help": helpdocs.bundle, "/api/digest": digest, "/api/history": history, "/api/stats": stats, "/api/run": run_status, "/api/spend": spend_summary,
                   "/api/report": report.build, "/api/focus": focus.view, "/api/companies": targets.view, "/api/setup": setup_state,
                   "/api/sources/proposal": lambda: db.get_state("source_proposal") or {}, "/api/settings": lambda: settings.view(),
                   "/api/jobfair/preview": lambda: jobfair.preview(), "/api/jobfair/profile": jfprofile.preview, "/api/profile/draft": _profile_draft,
                   "/api/sources/list": picker.view, "/api/setup/steps": setup_steps,
                   "/api/wizard": wizard.state, "/api/wizard/ollama": wizard.ollama, "/api/wizard/pull": wizard.pull_state,
                   "/api/wizard/claude": wizard.claude_plan, "/api/best": best_results, "/api/money": money.view}
            if p in api: return self._send(200, api[p]())
            if p == "/api/track":
                return self._send(200, db.get_state("track_" + parse_qs(u.query).get("name", [""])[0]) or {"jobs": []})
            if p == "/api/attachment":                       # a tracked item's document, downloaded
                q = parse_qs(u.query); path, name = attachments.file_path(q.get("id", [""])[0], q.get("aid", [""])[0])
                return self._send(200, path.read_bytes(), "application/octet-stream", {"Content-Disposition": f'attachment; filename="{name}"'})
            if p == "/api/job":
                j = job(parse_qs(u.query).get("id", [""])[0]); return self._send(200 if j else 404, j or {"error": "not found"})
            self._send(404, {"error": "not found"})
        except FileNotFoundError: self._send(404, b"not found", "text/plain")
        except Exception as e: self._send(500, {"error": repr(e)})

    def _host_bad(self):
        """True when the request reached us under another host name (DNS rebinding): a web page elsewhere must not read
        the CV, the jobs or the attachments through GET either."""
        host = (self.headers.get("Host") or "").lower()
        return host.rsplit(":", 1)[0].strip("[]") not in ("127.0.0.1", "localhost", "::1")

    def _foreign(self):
        """True for a request a web page elsewhere made the browser send (its Origin is not this app), or one that reached us
        under another host name (DNS rebinding). Lite's own page, the tests and command-line clients pass."""
        if self._host_bad(): return True
        host = (self.headers.get("Host") or "").lower()
        origin = self.headers.get("Origin")
        return bool(origin) and urlparse(origin).netloc.lower() != host

    def do_POST(self):
        if self._foreign():                       # read the body first, so the refusal reaches the sender cleanly
            self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1 << 20))
            return self._send(403, {"error": "Only Job Hunter Lite's own page can do that."})
        if self.path.startswith("/api/career/"):
            try: return self._career("POST", urlparse(self.path), self.rfile.read(int(self.headers.get("Content-Length", 0))))
            except Exception as e: return self._send(400, {"error": repr(e)})
        try:
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if self.path in ("/mark", "/api/mark"): mark(d); return self._send(204)
            if self.path == "/api/prep": return self._send(200, prep.prepare(d["id"]))
            if self.path == "/api/cleanup": return self._send(200, cleanup.run())
            if self.path == "/api/cv/upload":                       # Upload your CV: save it, then master + profile draft in the background
                from . import onboard
                if run_status()["running"]:                      # never save a file nobody will read
                    return self._send(409, {"error": "A search or another upload is still running. Try again when it has finished."})
                files = d.get("files") or [{"name": d.get("name"), "data": d.get("data")}]     # Lite 2.0.2: several CVs
                if not isinstance(files, list) or len(files) > onboard.MAX_FILES:
                    return self._send(400, {"error": f"Upload up to {onboard.MAX_FILES} CVs at once."})
                if len(files) > 1 and not call.ai_on(): return self._send(400, {"error": onboard.SEVERAL_NEED_AI})
                if not all(isinstance(f, dict) for f in files): return self._send(400, {"error": "The upload did not arrive in one piece. Try again."})
                paths, seen = [], set()
                try:
                    for f in files:
                        name = str(f.get("name") or "cv")
                        stem, dot, ext = name.rpartition(".")
                        n = 1
                        while name.lower() in seen:
                            n += 1; name = f"{stem}_{n}.{ext}" if dot else f"{ext}_{n}"
                        seen.add(name.lower())                     # two files called CV.pdf stay two files
                        paths.append(onboard.upload(name, f.get("data")))
                except Exception as e:
                    for p in paths: p.unlink(missing_ok=True)
                    if isinstance(e, OSError): raise ValueError("Your CV could not be saved on this computer. Check the cv folder, then try again.")
                    raise
                if not start_run(["upload-cv", *[x for p in paths for x in ("--file", str(p))]]):
                    for p in paths: p.unlink(missing_ok=True)
                    return self._send(409, {"error": "Something else started first. Try again in a moment."})
                return self._send(202, run_status())
            if self.path == "/api/profile/approve":
                from . import onboard
                return self._send(200, onboard.approve(d.get("profile")))
            if self.path == "/api/check": return self._send(200, prep.check(d["id"]))       # opened job: details + commute
            if self.path in ACTIONS: return self._send(200, ACTIONS[self.path](d))
            if self.path.startswith("/api/sources/") or self.path in ("/api/place", "/api/adzuna", "/api/francetravail"):   # the source finder
                from pipeline import finder
                if self.path == "/api/place":
                    return self._send(200, finder.set_place(d.get("country"), d.get("city"), d.get("radius_km") or 30, d.get("remote", True)))
                if self.path == "/api/sources/find": return self._send(200, finder.suggest(use_ai=bool(d.get("ai", True))))
                if self.path == "/api/sources/apply": return self._send(200, finder.apply(sources=d.get("sources", True), companies=d.get("companies", True), opt_in=[str(x) for x in d.get("opt_in") or []]))
                if self.path == "/api/adzuna":                      # save the key, then the live check links it in
                    finder.connect_adzuna(d.get("app_id"), d.get("app_key"))
                    return self._send(202 if start_run(["check-sources", "--only", "adzuna"]) else 409, run_status())
                if self.path == "/api/francetravail":                      # save the key, then the live check links it in
                    finder.connect_francetravail(d.get("client_id"), d.get("client_secret"))
                    return self._send(202 if start_run(["check-sources", "--only", "francetravail"]) else 409, run_status())
            if self.path == "/api/report/retry":                    # re-read every feed: a normal forced run
                return self._send(202 if start_run(["run", "--ack-errors", "--force"]) else 409, run_status())
            if self.path == "/api/companies/check":
                return self._send(202 if start_run(["targets", *[str(i) for i in d.get("ids") or []]]) else 409, run_status())
            if self.path == "/api/run":
                args = ["run", "--ack-errors"] + (["--force"] if d.get("force") else [])
                if d.get("cmd") == "check-sources": args = ["check-sources"]
                if d.get("cmd") == "check-ai": args = ["check-sources", "--only", "jev", "llm"]       # Setup: one Jev + one Claude call
                if d.get("cmd") == "track": args = ["track", str(d.get("name", ""))]
                if d.get("cmd") == "crosscheck": args = ["crosscheck"]          # Crawl4AI is built in (requirements.txt)
                return self._send(202 if start_run(args) else 409, run_status())
            self._send(404, {"error": "not found"})
        except call.BudgetExceeded as e: self._send(402, {"error": f"Limit reached ({e})."})
        except (ValueError, KeyError) as e: self._send(400, {"error": str(e)})
        except Exception as e: self._send(400, {"error": repr(e)})

    def log_message(self, *a): pass

def serve(host, port):
    # On Windows SO_REUSEADDR lets a second server bind a port already in use (it then gets some of the requests):
    # refuse instead, so a busy port fails loudly. Linux/macOS keep the normal TIME_WAIT reuse.
    class Server(ThreadingHTTPServer): allow_reuse_address = os.name != "nt"
    Server((host, port), Handler).serve_forever()
