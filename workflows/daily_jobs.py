"""Deterministic state machine. Code owns state, order and control flow; models only score and extract.
python -m workflows.daily_jobs {init|build-profile|approve-profile|discover|run|serve|mark|targets} ..."""
import argparse, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

from asx import config, db, inject
from asx import init as asx_init
from asx.call import CAREER, BudgetExceeded, CallError
from asx.skill import run_skill, refresh_staleness
from asx.validate import validate_output
from pipeline import checks, cleanup, digest, filters, rank, sources, tracks, verify
from pipeline import cv as cvmod

WF = "daily_jobs"
STEPS = ["preflight", "collect", "hard_filter", "enrich", "jev_screen",
         "structure", "struct_filter", "judge", "rank_digest", "tracks", "cleanup"]
PROFILE_DRAFT = Path("profile_draft.json")

# ---------- helpers
def _jobs(status): return db.list_records("job", status)
def _save(key, status, job): db.put_record("job", key, job, status)

def _same_company_title(left, right):
    return (
        rank._k(left["title"]) == rank._k(right["title"])
        and rank._k(left.get("company")) == rank._k(right.get("company"))
    )

def suppress_decided_duplicates():
    """Keep the active list free of exact duplicates of applied or skipped roles."""
    decided = [(status, job) for _, status, job in _jobs(["applied", "skipped"])]
    suppressed = 0
    for key, status, job in _jobs(["new", "candidate", "screened", "structured", "ready", "scored", "shown"]):
        for decision, decided_job in decided:
            if _same_company_title(job, decided_job):
                job["drop"] = f"same company and title as a {decision} job"
                _save(key, f"{decision}_duplicate", job)
                suppressed += 1
                break
    if suppressed:
        print(f"  suppressed {suppressed} cross-source duplicate(s) of applied or skipped jobs")

def profile_text(p):
    sk = ", ".join(f"{s['name']} ({s['years']}y)" if s.get("years") else s["name"] for s in p["skills"])
    lg = ", ".join(f"{l['language']} {l['level']}" for l in p["languages"])
    return (f"Target roles: {', '.join(p['target_roles'])}. {p['years_experience']} years of experience. "
            f"Skills: {sk}. Languages: {lg}. Summary: {p['summary']}")

def jev_state(profile, job, applied_history=()):
    applied = "\n".join(
        f"- {item['title']} at {item.get('company') or 'unknown company'}"
        for item in applied_history
    ) or "- None"
    return (f"CANDIDATE:\n{profile_text(profile)}\n\nJOB POSTING:\n{job['title']} at {job['company']}, "
            f"{job['location']}\n{job['description'][:6000]}\n\nAPPLIED OR SKIPPED JOB HISTORY:\n{applied}")

def job_ctx(extra, job, n=8000):
    return inject.build_context(WF, extra_state=extra, recent_decisions=0, untrusted_snippets=[
        {"source": job["url"], "content": f"{job['title']} at {job['company']}\n{job['description'][:n]}"}])

def _guard(fn, key, step):
    """Per-job failures are logged and the job is retried next run; budget halts always propagate."""
    try: return fn()
    except BudgetExceeded: raise
    except CallError as e: print(f"    ! {key}: {e}")  # already logged by asx.call

def _pmap(cfg, fn, items):
    """Per-job model calls in parallel (independent jobs). Exceptions, incl. BudgetExceeded, re-raise here."""
    with ThreadPoolExecutor(max(1, cfg["pipeline"].get("model_workers", 8))) as ex: return list(ex.map(fn, items))

# ---------- steps
def preflight(cfg, ack, today):
    if not db.get_state("profile_approved"):
        sys.exit("Profile not approved. Run: build-profile --cv <file>, edit profile_draft.json, then approve-profile.")
    errs = db.unresolved_errors(WF)
    if errs and not ack:
        for e in errs[-5:]: print(f"  unresolved [{e['error_type']}] {e['step']}: {e['message'][:120]}")
        sys.exit("Unresolved errors from a previous run. Review them, then re-run with --ack-errors.")
    if errs: db.mark_error_resolved(workflow=WF)
    suppress_decided_duplicates()
    b, day = cfg["budget"], db.spend(exclude=CAREER)          # add-on (career) spend has its own cap
    if day >= 0.9 * b["daily_usd"]: sys.exit(f"Daily spend ${day:.3f} is within 10% of the ${b['daily_usd']} cap. Not starting.")
    requeue_stale(today)

REQUEUE = [("jev_screen", ["screened", "structured", "ready", "scored"], "candidate"),
           ("job_struct", ["structured", "ready", "scored"], "screened"),
           ("judge", ["scored"], "ready")]

def requeue_stale(today):
    """A skill spec changed: jobs whose outputs came from the old spec go back to that stage (not-yet-final only)."""
    stale = {r["skill"] for r in db.stale_outputs()}
    for name, frm, to in REQUEUE:
        if name not in stale: continue
        n = 0
        for k, st, j in _jobs(frm + ["shown"]):
            if st == "shown" and j.get("shown_date") != today: continue
            _save(k, to, j); n += 1
        print(f"  spec of '{name}' changed: re-queued {n} jobs to '{to}'")

def collect(cfg, today):
    titles = db.get_state("titles") or (db.get_state("profile") or {}).get("target_roles", [])
    new = 0
    for j in sources.collect(cfg, titles):
        if db.get_record("job", j["id"])[0] is None:
            j["first_seen"] = today; _save(j["id"], "new", j); new += 1
    print(f"  {new} new jobs")

ATS = ("greenhouse", "lever", "ashby", "smartrecruiters", "recruitee", "workable")
def site_of(j):
    """Each company board is its own site; aggregators and scraped sites are one site each (cadremploi, wttj...)."""
    s = j["source"]; return s if s.split(":")[0] in ATS else s.split(":")[0]

def hard_filter(cfg, only=None):
    passed = []
    for k, _, j in _jobs("new"):
        if only and not only(j): continue
        r = filters.hard_filter(j, cfg)
        if r: j["drop"] = r; _save(k, "filtered_out", j)
        else: passed.append((k, j))
    # CDD / mission / interim / freelance / transition jobs get their own allowance per site, so CDI posts cannot crowd
    # them out of the "N latest per site" cap
    cap, mcap, by_site = cfg["pipeline"].get("per_site_cap"), cfg["pipeline"].get("per_site_cap_missions", 5), {}
    kept = 0
    for k, j in sorted(passed, key=lambda r: r[1].get("posted_at") or r[1]["first_seen"], reverse=True):   # latest first
        lane = "mission" if is_mission(j) else "main"
        n = by_site[(site_of(j), lane)] = by_site.get((site_of(j), lane), 0) + 1
        limit = mcap if lane == "mission" else cap
        if limit and n > limit: j["drop"] = f"over per-site cap ({limit} latest {'CDD/mission ' if lane == 'mission' else ''}per site)"; _save(k, "capped", j)
        else: _save(k, "candidate", j); kept += 1
    print(f"  {len(passed)} passed hard rules; {kept} candidates kept ({cap or 'no'} latest per site + {mcap} CDD/mission, "
          f"{len({s for s, _ in by_site})} sites)")

MISSION = re.compile(r"\bcdd\b|fixed|temporar|int[ée]rim|\bmission|freelance|contract|portage|transition|ind[ée]pendant|independ", re.I)
def is_mission(j):
    """CDD, fixed-term, interim, freelance, portage or interim management, from the contract field or the title."""
    return bool(MISSION.search(j.get("contract") or "") or re.search(r"\bcdd\b|management de transition|int[ée]rim|freelance|portage|mission", j["title"], re.I))

def enrich(cfg, only=None):
    """Enrich (fetching the full ad text for thin postings) is a paid Job Fair AI feature. Lite scores what the source gave."""
    print("  enrich: off in Job Hunter Lite (full ad text for thin postings is a Job Fair AI feature: https://job-fairai.com/)")

def judge_on(cfg):
    """The AI judge runs only with an AI provider AND its switch on (Settings)."""
    from asx import call as _call
    return _call.ai_on(cfg) and bool((cfg.get("features") or {}).get("judge", True))


def free_screen(cfg, profile, only=None):
    """Jev off (or no OpenRouter key): the free rules screen (pipeline/localscreen.py), blended with what it has learned from
    your Applied / Skipped clicks once that clearly helps (pipeline/learner.py). Keeps the best share of this run."""
    from pipeline import learner, localscreen
    model = learner.train()
    if model.get("active"): print(f"  free screen learns from your clicks: {model['why']}")
    decided = [job for _, _, job in _jobs(["applied", "skipped"])]
    cv, rows = db.get_state("cv_text") or "", []
    for k, _, j in (r for r in _jobs("candidate") if not only or only(r[2])):
        if any(_same_company_title(j, d) for d in decided):
            j["drop"] = "same company and title as an applied or skipped job"; _save(k, "previously_decided_duplicate", j); continue
        a = localscreen.answers(profile, j, cv)
        j["jev_answers"] = j["free_answers"] = a
        j["jev"], j["screened_by"] = learner.score(a, model), "free" + ("+learned" if model.get("active") else "")
        rows.append((k, j))
    bar = localscreen.keep_bar([j["jev"] for _, j in rows], float(cfg["pipeline"].get("free_screen_keep", 0.7)))
    for k, j in rows:
        if j["jev"] < bar: j["drop"] = f"free screen: fit {j['jev']:.2f}, below this run's bar {bar:.2f}"
        _save(k, "screened" if j["jev"] >= bar else "jev_dropped", j)
    kept = sum(1 for _, j in rows if j["jev"] >= bar)
    print(f"  free screen (Jev off): kept {kept}, dropped {len(rows) - kept} below {bar:.2f}")


def jev_screen(cfg, profile, only=None):
    from asx import call as _call
    if not _call.jev_on(cfg): return free_screen(cfg, profile, only)
    floor = cfg["pipeline"]["jev_floor"]
    decided_history = [(status, job) for _, status, job in _jobs(["applied", "skipped"])]

    def one(r):
        k, _, j = r
        def go():
            if any(_same_company_title(j, decided) for _, decided in decided_history):
                j["drop"] = "same company and title as an applied or skipped job"
                _save(k, "previously_decided_duplicate", j)
                return False
            a = run_skill(
                "jev_screen", {"state": jev_state(profile, j, [job for _, job in decided_history])}, workflow=WF, step="jev_screen"
            )
            j["jev_answers"], j["jev"] = a, rank.jev_composite(a)
            if a.get("already_applied", 0) >= floor:
                j["drop"] = "Jev identified this as materially duplicating an applied job"
                _save(k, "applied_duplicate", j)
                return False
            _save(k, "screened" if j["jev"] >= floor else "jev_dropped", j)
            return j["jev"] >= floor
        return _guard(go, k, "jev_screen")
    res = _pmap(cfg, one, [r for r in _jobs("candidate") if not only or only(r[2])])
    print(f"  Jev: kept {sum(r is True for r in res)}, dropped {sum(r is False for r in res)} below {floor}")

def structure(cfg, profile, only=None):
    """Best Jev scores first; the rest stay 'screened' and are picked up by the next run. `only`: job filter (cross-check).
    No AI judge (Settings): every screened job is scored by its screen alone and says so; nothing else runs."""
    if not judge_on(cfg):
        from pipeline import cvquote
        cv, n = db.get_state("cv_text") or "", 0
        for k, _, j in (r for r in _jobs("screened") if not only or only(r[2])):
            j["screen_only"] = True; j["gap"] = ""; j["final"] = rank.final_score(j, cfg, date.today())
            by = "free screen" if (j.get("screened_by") or "").startswith("free") else "Jev screen"
            j["cv_quotes"] = cvquote.quotes(j, cv); j["reason"] = cvquote.reason(j, cv, by)     # exact lines of your CV
            _save(k, "scored", j); n += 1
        print(f"  no AI judge: {n} jobs scored by their screen, each with the CV lines it shares with the ad"); return
    todo = sorted((r for r in _jobs("screened") if not only or only(r[2])), key=lambda r: -r[2]["jev"])[: cfg["pipeline"].get("structure_top_n", 150)]
    def one(r):
        k, _, j = r
        def go():
            j["struct"] = run_skill("job_struct", job_ctx({}, j), workflow=WF, step="structure"); _save(k, "structured", j)
        _guard(go, k, "structure")
    _pmap(cfg, one, todo); print(f"  structured {len(todo)}")

def struct_filter(cfg, profile):
    ok = 0
    for k, _, j in _jobs("structured"):
        r = filters.struct_filter(j["struct"], profile, cfg)
        if r: j["drop"] = r; _save(k, "filtered_out", j)
        else: _save(k, "ready", j); ok += 1
    print(f"  {ok} ready for judging")

def judge(cfg, profile, cv_text, today, only=None):
    if not judge_on(cfg): return
    ready = sorted((r for r in _jobs("ready") if not only or only(r[2])), key=lambda r: -r[2]["jev"])[: cfg["pipeline"]["judge_top_n"]]
    def one(r):
        k, _, j = r
        def go():
            ctx = job_ctx({"cv_text": cv_text, "profile": profile, "must_haves": j["struct"]["must_haves"]}, j)
            res = verify.verify_judgement(run_skill("judge", ctx, workflow=WF, step="judge"), cv_text)
            j.update(judge=res, judge_adj=res["judge_adj"], reason=res["reason"], gap=res["gap"], unverified=res["unverified"])
            j["final"] = rank.final_score(j, cfg, date.fromisoformat(today)); _save(k, "scored", j)
        _guard(go, k, "judge")
    if ready: one(ready[0])                       # first call alone writes the CV prompt cache; the rest read it
    _pmap(cfg, one, ready[1:]); print(f"  judged {len(ready)}")

def rank_digest(cfg, today):
    d, cutoff = date.fromisoformat(today), date.fromisoformat(today) - timedelta(days=cfg["pipeline"]["backlog_days"])
    pool = []
    for k, st, j in _jobs(["scored", "ready", "shown"]):
        if st != "shown" and date.fromisoformat(j["first_seen"]) < cutoff: _save(k, "expired", j); continue
        if st == "shown" and j.get("shown_date") != today: continue
        if "judge_adj" in j or j.get("screen_only"): j["final"] = rank.final_score(j, cfg, d); pool.append(j)
    top = rank.select(pool, cfg)
    for j in top: j["shown_date"] = today; _save(j["id"], "shown", j)
    path = digest.write(top, today, db.spend())
    print(f"  digest: {path}  ({len(top)} jobs; {len(pool) - len(top)} left in backlog)")
    return len(top)

def run_tracks(cfg, profile, cv):
    """Side-searches with their own tab (pipeline/tracks.py). After the digest, so they can never hold it up."""
    for name in cfg["pipeline"].get("tracks") or {}:
        try: tracks.run(cfg, name, profile, cv, jev_state, job_ctx)
        except BudgetExceeded as e: print(f"  track {name}: stopped, budget cap reached ({e})"); return
        except Exception as e: db.log_error(WF, "tracks", None, "track_failed", f"{name}: {e!r}"); print(f"  track {name}: FAILED ({e!r})")

# ---------- commands
def cmd_init(a):
    asx_init.init("jobs-pipeline", "Daily job matching against a master CV", retroactive=True); print("initialised .as/")

def _read_cv(path):
    """PDF, Word (.docx), .txt or .md -> text. Pure Python (pypdf, python-docx, markitdown): no external tools."""
    from pipeline import docs
    return docs.to_markdown(path)


def _part_c():
    """Part C (the universal starter rules and the personal-rules table) of the blank Master CV Builder."""
    t = cvmod.TEMPLATE.read_text(encoding="utf-8"); i = t.find("## PART C")
    return t[i:].split("*— END OF TEMPLATE —*")[0].rstrip() if i >= 0 else ""


def _slug(name):
    import unicodedata
    s = "".join(c for c in unicodedata.normalize("NFKD", name or "") if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:40] or "candidate"


def cmd_set_place(a):
    from pipeline import finder
    try: p = finder.set_place(a.country, a.city, a.radius_km, not a.no_remote)
    except ValueError as e: sys.exit(str(e))
    print(f"Searching in {p['city']}, {p['country_name']} (radius {p['radius_km']} km{', remote welcome' if p['remote'] else ''})."
          + ("" if p["lat_lng"] else " The city was not found on the map: the location rule still works; WTTJ needs it."))
    print("Next: find-sources (job sites and employers for your CV), then find-sources --apply")


def cmd_find_sources(a):
    """The source finder (pipeline/finder.py): job sites for your country and employers' careers pages for your CV."""
    from pipeline import finder
    try:
        p = db.get_state("source_proposal") if a.apply and not a.no_ai and db.get_state("source_proposal") else None
        p = p or finder.suggest(use_ai=not a.no_ai, max_companies=a.max)
    except ValueError as e: sys.exit(str(e))
    except BudgetExceeded as e: sys.exit(f"HALTED: budget cap hit ({e})")
    pl = p["place"]; print(f"Where to look for {pl['city']}, {pl['country_name']}:")
    for s in p["sources"]:
        st = {"ready": "ready", "needs_key": "needs a free key: " + (s.get("signup") or "")}.get(s["status"], s["status"])
        print(f"  [{s['kind']}] {s['label']}: {st}" + (f"  (note: {s['flag']})" if s.get("flag") else ""))
    if p["companies"]:
        print("Employers suggested for your CV (each page opened and checked):")
        for c in p["companies"]:
            print(f"  {'OK ' if c['ok'] else '-- '} {c['name']}: " + (f"{c['how']} <{c['url']}>" if c["ok"] else c["reason"]) + (f"  [{c['why']}]" if c.get("why") else ""))
    print("Check these by hand (Lite does not read them):")
    for s in p["links"]: print(f"  {s['label']}: {s['url']}")
    for n in p["notes"]: print(f"  note: {n}")
    if a.apply:
        done = finder.apply(p)
        print(f"Applied: {len(done['enabled'])} sources, {len(done['ats'])} job-platform boards, {len(done['targets'])} Target Companies.")
        for x in done["skipped"]: print(f"  not switched on: {x}")
    else: print("Nothing is switched on yet. Run: find-sources --apply")


def cmd_first_setup(a):
    """Lite 2.0.1 (owner 30 Nov 2026): after the profile is approved, fill the Pipeline at once. 1. country and city from the CV
    (if not set yet), 2. the job-site finder (employers only with an AI), 3. switch on the free sources that need no key,
    4. Check sources once. Each step carries on if the one before could not finish; nothing here sends anything anywhere."""
    from asx import call
    from pipeline import finder
    cfg, out = config.load_config(), {"at": datetime.now().isoformat(timespec="seconds")}
    print("[place]")
    if not cfg["pipeline"].get("place"):
        guess = finder.place_from_profile(db.get_state("profile") or {})
        if guess:
            try:
                p = finder.set_place(*guess); out["place"] = "from_cv"
                print(f"  Searching in {p['city']}, {p['country_name']} (read from your CV). Change it on the Job sites screen.")
            except ValueError as e: print(f"  {e}")
        else: print("  Your CV does not say which country and city: set them on the Job sites screen.")
    else: out["place"] = "kept"; print("  Kept the place you saved.")
    print("[find]")
    if config.load_config()["pipeline"].get("place"):
        try:
            try: p = finder.suggest(use_ai=call.ai_on())
            except BudgetExceeded: raise
            except Exception as e:                                       # noqa: BLE001  the free sources still go on
                print(f"  The employer search did not finish ({str(e)[:160]}): job sites only."); p = finder.suggest(use_ai=False)
            done = finder.apply(p, opt_in=())
            out["enabled"], out["ats"], out["targets"] = done["enabled"], done["ats"], done["targets"]
            print(f"  Switched on: {', '.join(done['enabled']) or 'nothing new'}; {len(done['ats'])} employer job boards; "
                  f"{len(done['targets'])} careers pages in Companies.")
            for x in done["skipped"]: print(f"  not switched on: {x}")
        except BudgetExceeded as e: print(f"  Stopped: the spending limit was reached ({e}).")
    else:
        try: finder.remote_on(True); out["enabled"] = ["remote boards (Remote tab)"]; print("  Switched on: remote job boards.")
        except ValueError as e: print(f"  {e}")
    print("[check]")
    try: cmd_check_sources(argparse.Namespace(only=None))
    except SystemExit: print("  Some checks did not pass: see Pipeline > Source checks for what to do.")
    db.set_state("first_setup", out); db.log_decision(WF, "first setup", out)
    print("Done. Next: Run your first search.")


def cmd_selftest(a):
    """Install check (the installers run it): the built-in browser reads a local test page. No outside website, no AI."""
    ok, msg = checks.check_browser(config.load_config())
    print(msg)
    if not ok: sys.exit(1)


def cmd_jobfair_send(a):
    """Your jobs -> your Postmaster on Job Fair AI (pipeline/jobfair.py). --preview shows exactly what would be sent."""
    from pipeline import jobfair
    p = jobfair.preview()
    print(f"{p['count']} jobs ({', '.join(f'{v} {k}' for k, v in p['by_status'].items()) or 'none'}). Sent per job: {', '.join(p['fields'])}.")
    print("Never sent: " + ", ".join(p["never"]) + ".")
    for x in p["examples"]: print("  " + x)
    if a.preview: return
    try: r = jobfair.send()
    except ValueError as e: sys.exit(str(e))
    print(f"Sent to your Postmaster: {r['added']} new, {r['updated']} updated.")


def cmd_connect_adzuna(a):
    """Save your free Adzuna key in .env, test it live for your country, and link Adzuna in if it passes."""
    from pipeline import finder
    try: r = finder.connect_adzuna(a.app_id, a.app_key)
    except ValueError as e: sys.exit(str(e))
    print(f"Saved in {r['saved']} (this computer only). Testing it now:")
    cmd_check_sources(argparse.Namespace(only=["adzuna"]))


def cmd_build_master(a):
    """Your documents (CV, LinkedIn PDF, certificates...) -> a master CV in the Master CV Builder format, saved in cv/ as a NEW
    version (nothing is overwritten). The documents are untrusted data; your --notes count as your own words. Every [ASK] left
    is a question for you: answer it in the file, or paste the file into any AI chat with web/master_cv_builder_prompt.md."""
    try: new = build_master_from_docs(a.docs, a.notes)
    except ValueError as e: sys.exit(str(e))
    left = cvmod.unfilled(new.read_text(encoding="utf-8"))
    print(f"Wrote {new}" + (f" ({left} [ASK] fields left to answer)" if left else "") +
          ". Check it, correct anything wrong, then run: build-profile --cv " + str(new))


def build_master_from_docs(doc_paths, notes="", say=None):
    """The AI drafts the master CV from your documents -> the new version's path in cv/. ValueError if the reply is not a
    master in the builder format (nothing is saved then). Used by build-master and by Upload your CV (pipeline/onboard.py)."""
    from career import master as M
    snippets = [{"source": Path(d).name, "content": _read_cv(d)[:40000]} for d in doc_paths]
    out_dir = M.master_dir(); out_dir.mkdir(parents=True, exist_ok=True)
    try: cur = M.latest_path(out_dir)
    except FileNotFoundError: cur = None
    current = cur.read_text(encoding="utf-8") if cur else ""
    ctx = inject.build_context(CAREER, extra_state={"client_notes": notes or "(none)", "current_master": current[:40000] or "(none)",
                                                   "removed_by_candidate": "(none)", "not_applicable": "(none)"},
                               untrusted_snippets=snippets, recent_decisions=0)
    text = run_skill("master_cv", ctx, workflow=CAREER, step="master_cv", force=True)
    text = re.sub(r"^```(?:markdown|md)?\s*|\s*```$", "", str(text).strip())
    if not cvmod.is_template(text): raise ValueError("The model did not return a master CV in the builder format. Nothing was saved.")
    if "PART C" not in text: text = text.rstrip() + "\n\n---\n\n" + _part_c()
    if cur:
        major, minor = M._version(cur)
        new = cur.with_name(re.sub(r"_v\d+_\d+\.md$", f"_v{major}_{minor + 1}.md", cur.name))
    else:
        name = (re.match(r"#\s+(.+)", text) or [None, ""])[1]
        new = out_dir / f"master_cv_{_slug(name)}_v1_0.md"
    new.write_text(text.rstrip() + "\n", encoding="utf-8")
    if say: say(f"  Your master CV is drafted: {new.name}" + (f" ({cvmod.unfilled(text)} [ASK] fields left to answer later)" if cvmod.unfilled(text) else ""))
    return new


def cmd_upload_cv(a):
    """Upload your CV (the app's button runs this): the master CV is saved or drafted, then the profile draft is read from it.
    The profile is approved in the app (or with approve-profile after checking profile_draft.json)."""
    from pipeline import onboard
    files = a.file if isinstance(a.file, list) else [a.file]          # Lite 2.0.2: --file can be given up to 5 times
    print("Reading " + ", ".join(Path(f).name for f in files))
    try:
        master, how = onboard.make_master_many(files, a.notes)
        onboard.draft_profile(master)
    except ValueError as e: sys.exit(str(e))
    except BudgetExceeded as e: sys.exit(f"HALTED: budget cap hit ({e})")
    db.set_state("cv_upload", {"file": ", ".join(Path(f).name for f in files), "files": len(files), "master": master.name, "how": how, "at": datetime.now().isoformat(timespec="seconds")})
    print("Done. Next: check your profile and approve it.")

def cmd_build_profile(a):
    full = _read_cv(a.cv); cv = cvmod.matching_text(full)
    db.set_state("cv_text", cv); db.set_state("cv_source", {"path": str(Path(a.cv).resolve()), "chars": len(full), "matching_chars": len(cv)})
    ctx = inject.build_context(WF, extra_state={"cv_text": cv}, recent_decisions=0)
    prof = run_skill("cv_profile", ctx, workflow=WF, step="build_profile", force=True)
    PROFILE_DRAFT.write_text(json.dumps(prof, indent=2, ensure_ascii=False), encoding="utf-8"); db.set_state("profile_approved", False)
    print(f"Wrote {PROFILE_DRAFT}. Check it against your CV, fix anything wrong, then run: approve-profile")

def cmd_approve_profile(a):
    prof = json.loads(PROFILE_DRAFT.read_text(encoding="utf-8"))
    ok, errs = validate_output(prof, json.loads((config.ROOT / "skills/cv_profile.schema.json").read_text()))
    if not ok: sys.exit(f"profile_draft.json invalid: {errs}")
    db.set_state("profile", prof); db.set_state("profile_approved", True)
    db.log_decision(WF, "profile approved by human"); print("Profile approved.")

def cmd_discover(a):
    prof = db.get_state("profile") or sys.exit("approve a profile first")
    t = run_skill("title_expand", inject.build_context(WF, extra_state={"profile": prof}, recent_decisions=0), workflow=WF, step="discover")
    titles = list(dict.fromkeys(t["titles_fr"] + t["titles_en"] + t["adjacent"]))
    db.set_state("titles", titles); print("Search titles saved:\n  " + "\n  ".join(titles))
    print("Edit with db or config; used by Adzuna search when enabled.")

def cmd_run(a):
    cfg, today = config.load_config(), date.today().isoformat()
    rs = db.get_state("daily_jobs_run") or {}
    stale = refresh_staleness()          # always hash specs first; a changed spec invalidates today's progress
    if a.force or rs.get("date") != today or stale: rs = {"date": today, "done": []}
    profile, cv = db.get_state("profile"), db.get_state("cv_text")
    fns = {"preflight": lambda: preflight(cfg, a.ack_errors, today), "collect": lambda: collect(cfg, today),
           "hard_filter": lambda: hard_filter(cfg), "enrich": lambda: enrich(cfg),
           "jev_screen": lambda: jev_screen(cfg, profile), "structure": lambda: structure(cfg, profile),
           "struct_filter": lambda: struct_filter(cfg, profile), "judge": lambda: judge(cfg, profile, cv, today),
           "rank_digest": lambda: rank_digest(cfg, today), "tracks": lambda: run_tracks(cfg, profile, cv),
           "cleanup": lambda: cleanup.run() if cleanup.due() else print("  weekly clean-up not due yet")}
    try:
        for s in STEPS:
            if s in rs["done"]: print(f"[{s}] done earlier today, skipping"); continue
            print(f"[{s}]"); fns[s](); rs["done"].append(s); db.set_state("daily_jobs_run", rs)
    except BudgetExceeded as e:
        print(f"\nHALTED: budget cap hit ({e}). Progress is saved; resume tomorrow or raise the cap deliberately in .as/config.json.")
        sys.exit(2)
    db.log_decision(WF, f"run {today} complete", {"shown": len(_jobs("shown"))})
    if not db.get_state("first_search_done"): db.set_state("first_search_done", today)      # the setup stepper hides after this
    print(f"\nDone. Spend today ${db.spend():.4f}. Open digests/latest.html (or: serve)")

def cmd_check_sources(a):
    """Test each source live. A passing France Travail / Apec check LINKS it into the pipeline (enabled=true);
    a failing one on a source that was enabled UNLINKS it. Skipped (no credentials) changes nothing."""
    cfg = config.load_config()
    title = (db.get_state("titles") or (db.get_state("profile") or {}).get("target_roles") or ["marketing"])[0]
    results, failed = {}, False
    for name in (a.only or list(checks.CHECKS)):
        ok, msg = checks.CHECKS[name](cfg, title)
        tag = {True: "PASS", False: "FAIL", None: "SKIP"}[ok]
        note = ""
        if name in checks.LINKABLE:
            was = cfg["pipeline"]["sources"][name]["enabled"]
            if ok is True and not was: config.update_config(["pipeline", "sources", name, "enabled"], True); note = "  -> LINKED IN (enabled)"
            elif ok is True: note = "  (already enabled)"
            elif ok is False and was: config.update_config(["pipeline", "sources", name, "enabled"], False); note = "  -> UNLINKED (disabled until it passes)"
            elif ok is False: note = "  -> not linked"
            elif ok is None: note = "  -> not linked"
        print(f"[{tag}] {name}: {msg}{note}"); results[name] = {"ok": ok, "msg": msg}; failed |= ok is False
    db.set_state("source_checks", {**(db.get_state("source_checks") or {}), **results} if a.only else results); db.log_decision(WF, "check-sources", {k: v["ok"] for k, v in results.items()})
    if failed: sys.exit(1)

def cmd_track(a):
    cfg = config.load_config()
    if a.name not in (cfg["pipeline"].get("tracks") or {}): sys.exit(f"no track '{a.name}' in .as/config.json pipeline.tracks")
    try: tracks.run(cfg, a.name, db.get_state("profile"), db.get_state("cv_text"), jev_state, job_ctx)
    except BudgetExceeded as e: sys.exit(f"HALTED: budget cap hit ({e})")

def cmd_crosscheck(a):
    """Pipeline tab button: re-read every listing page with the built-in browser (Crawl4AI), add any job the daily read
    missed (useful when the daily run used Firecrawl), and score ONLY those (this morning's leftovers are not re-processed)."""
    os.environ["JOBS_FETCH_ENGINE"] = "crawl4ai"
    cfg, today = config.load_config(), date.today().isoformat()
    morning = db.get_state("collect_report") or {}
    pages_only = json.loads(json.dumps(cfg)); ps = pages_only["pipeline"]["sources"]
    for k in ("greenhouse", "lever", "ashby", "smartrecruiters", "recruitee", "workable"): ps[k] = []
    for k in ("adzuna", "francetravail", "wttj"): ps.setdefault(k, {})["enabled"] = False
    ps["inbox_dir"] = str(config.AS_DIR / "no-inbox")
    print("[crosscheck] reading listing pages with Crawl4AI")
    found = sources.collect(pages_only, [])
    c4 = db.get_state("collect_report") or {}; db.set_state("collect_report", morning)     # keep the morning report
    new = []
    for j in found:
        if db.get_record("job", j["id"])[0] is None:
            j.update(first_seen=today, found_by="crawl4ai"); _save(j["id"], "new", j); new.append(j)
    pages = {k: {"firecrawl": morning.get(k), "crawl4ai": v} for k, v in c4.items() if k.startswith("page:")}
    for k, v in pages.items(): print(f"  {k[:90]:90}  firecrawl {v['firecrawl']!s:>6}  crawl4ai {v['crawl4ai']!s:>6}")
    print(f"  {len(new)} job(s) Firecrawl missed")
    mine = lambda j: j.get("found_by") == "crawl4ai" and j.get("first_seen") == today
    profile, cv = db.get_state("profile"), db.get_state("cv_text")
    report = {"date": today, "pages": pages, "new_jobs": len(new), "new": [{k: j.get(k) for k in ("id", "title", "company", "url")} for j in new[:40]]}
    try:
        if new:
            for name, fn in (("hard_filter", lambda: hard_filter(cfg, mine)), ("enrich", lambda: enrich(cfg, mine)),
                             ("jev_screen", lambda: jev_screen(cfg, profile, mine)), ("structure", lambda: structure(cfg, profile, mine)),
                             ("struct_filter", lambda: struct_filter(cfg, profile)), ("judge", lambda: judge(cfg, profile, cv, today, mine)),
                             ("rank_digest", lambda: rank_digest(cfg, today))):
                print(f"[{name}]"); fn()
    except BudgetExceeded as e: print(f"  stopped: budget cap reached ({e})"); report["halted"] = str(e)
    st = {s: 0 for s in ("shown", "scored", "filtered_out", "jev_dropped", "capped")}
    for _, s, j in _jobs(list(st)):
        if mine(j): st[s] += 1
    report["outcome"] = st; db.set_state("crosscheck_report", report); db.log_decision(WF, "crosscheck (crawl4ai)", {"new": len(new), **st})
    print(f"\nDone. Crawl4AI found {len(new)} extra job(s): {st['shown']} in today's digest, {st['scored']} scored for the backlog. Spend today ${db.spend():.4f}")

def cmd_calibrate(a):
    """Read-only report: stored scores vs your applied / skipped decisions. --rescore <jev model> re-asks Jev about the
    same labelled jobs (about $0.00003 a job) to compare versions before switching."""
    from pipeline import calibrate
    print(calibrate.report(a.rescore, jev_state))

def cmd_mark(a):
    db.set_record_status("job", a.id, a.status); print(f"{a.id} -> {a.status}")

def cmd_targets(a):
    """Target companies (pipeline/targets.py): read each watched careers page now; new roles are scored by the next run."""
    from pipeline import targets
    print("[targets]"); targets.check(config.load_config(), a.ids or None)

def cmd_serve(a):
    """Job Hunter Lite app (web/app.html + JSON API in pipeline/webapp.py). The static digest stays at /digest."""
    from pipeline import webapp
    print(f"Job Hunter Lite at http://{a.host}:{a.port}"); webapp.serve(a.host, a.port)

def load_env(path=".env"):
    """KEY=VALUE lines from .env into os.environ; real environment variables win."""
    p = config.ROOT / path
    if not p.exists(): return
    for line in p.read_text(encoding="utf-8-sig").splitlines():
        k, sep, v = line.partition("=")
        if sep and k.strip() and not k.strip().startswith("#"):
            os.environ.setdefault(k.strip(), v.split(" #")[0].strip().strip('"').strip("'"))

def main():
    load_env()
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("init").set_defaults(f=cmd_init)
    s = sp.add_parser("set-place"); s.add_argument("--country", required=True); s.add_argument("--city", required=True)
    s.add_argument("--radius-km", type=int, default=30); s.add_argument("--no-remote", action="store_true"); s.set_defaults(f=cmd_set_place)
    s = sp.add_parser("find-sources"); s.add_argument("--no-ai", action="store_true"); s.add_argument("--apply", action="store_true")
    s.add_argument("--max", type=int, default=25); s.set_defaults(f=cmd_find_sources)
    sp.add_parser("selftest").set_defaults(f=cmd_selftest)
    sp.add_parser("first-setup").set_defaults(f=cmd_first_setup)
    s = sp.add_parser("jobfair-send"); s.add_argument("--preview", action="store_true"); s.set_defaults(f=cmd_jobfair_send)
    s = sp.add_parser("connect-adzuna"); s.add_argument("--app-id", required=True); s.add_argument("--app-key", required=True)
    s.set_defaults(f=cmd_connect_adzuna)
    s = sp.add_parser("upload-cv"); s.add_argument("--file", required=True, action="append"); s.add_argument("--notes", default="")
    s.set_defaults(f=cmd_upload_cv)
    s = sp.add_parser("build-master"); s.add_argument("--docs", nargs="+", required=True); s.add_argument("--notes", default="")
    s.set_defaults(f=cmd_build_master)
    s = sp.add_parser("build-profile"); s.add_argument("--cv", required=True); s.set_defaults(f=cmd_build_profile)
    sp.add_parser("approve-profile").set_defaults(f=cmd_approve_profile)
    sp.add_parser("discover").set_defaults(f=cmd_discover)
    s = sp.add_parser("run"); s.add_argument("--force", action="store_true"); s.add_argument("--ack-errors", action="store_true"); s.set_defaults(f=cmd_run)
    s = sp.add_parser("serve"); s.add_argument("--host", default="127.0.0.1"); s.add_argument("--port", type=int, default=8765); s.set_defaults(f=cmd_serve)
    s = sp.add_parser("check-sources"); s.add_argument("--only", nargs="+", choices=list(checks.CHECKS)); s.set_defaults(f=cmd_check_sources)
    s = sp.add_parser("track"); s.add_argument("name"); s.set_defaults(f=cmd_track)
    sp.add_parser("crosscheck").set_defaults(f=cmd_crosscheck)
    s = sp.add_parser("targets"); s.add_argument("ids", nargs="*"); s.set_defaults(f=cmd_targets)
    s = sp.add_parser("calibrate"); s.add_argument("--rescore", metavar="JEV_MODEL"); s.set_defaults(f=cmd_calibrate)
    s = sp.add_parser("mark"); s.add_argument("status", choices=["applied", "skipped", "shown", "interviewing", "offer", "rejected", "accepted"]); s.add_argument("id"); s.set_defaults(f=cmd_mark)
    a = ap.parse_args(); a.f(a)

if __name__ == "__main__": main()
