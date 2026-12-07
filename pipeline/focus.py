"""Focus wizard backend (ported from the full version (1.2.1) pipeline/narrow.py, cut down to what Daily Jobs has):
- title_stats: what each search title found and how many of those scored at least min_score (free, from the records);
- suggest: skill title_suggest (Claude plan) proposes titles to add / drop; nothing changes until the user saves;
- save: titles (state "titles"), locations / remote, contracts, words and companies to avoid (.as/config.json pipeline.*),
  profile seniority; then refilter() runs the free hard rules again over what is already collected (no collection, no AI).
The profile-approval checkpoint is kept: only `seniority` can change here, and it is logged as a human decision."""
import re
from asx import config, db, inject
from asx.call import BudgetExceeded, CallError
from asx.skill import run_skill
from . import filters

WF = "daily_jobs"
CONTRACTS = {"permanent": ["cdi", "permanent", "full-time", "full", "indefinite"],
             "fixed_term": ["cdd", "fixed", "temporary", "temporaire"],
             "freelance": ["freelance", "independent", "independant", "indépendant", "consultant", "contract", "contractor"],
             "interim": ["interim", "intérim", "transition", "mission", "portage"]}
CONTRACT_LABELS = {"permanent": "Permanent (CDI)", "fixed_term": "Fixed-term (CDD)", "freelance": "Freelance / consultancy",
                   "interim": "Interim / transition / missions"}
REMOTE = ["remote", "télétravail", "teletravail", "hybrid", "hybride"]


def _words(t): return {w for w in re.findall(r"[a-zà-ÿ]{3,}", t.lower())} - {"and", "des", "the", "for", "head", "manager"} or set(re.findall(r"[a-zà-ÿ]+", t.lower()))


def title_stats(titles):
    bar, recs = config.load_config()["pipeline"]["min_score"], db.list_records("job")
    out = []
    for t in titles:
        words = _words(t); need = max(1, (len(words) + 1) // 2); found = good = 0
        for _, _, j in recs:
            title = (j.get("title") or "").lower()
            if sum(w in title for w in words) >= need: found += 1; good += (j.get("final") or 0) >= bar
        out.append({"title": t, "found": found, "good": good, "weak": found >= 20 and good == 0})
    return out


def view():
    cfg, prof = config.load_config(), db.get_state("profile") or {}
    p, titles = cfg["pipeline"], db.get_state("titles") or prof.get("target_roles") or []
    have = set(p["contracts"])
    return {"titles": titles, "stats": title_stats(titles), "profile": {"seniority": prof.get("seniority"), "summary": prof.get("summary")},
            "locations": [l for l in p["locations"] if l not in REMOTE], "remote_ok": any(r in p["locations"] for r in REMOTE),
            "contracts": [k for k, ws in CONTRACTS.items() if have & set(ws)], "contract_options": CONTRACT_LABELS,
            "exclude_keywords": [k.strip() for k in p["exclude_keywords"]], "exclude_companies": p.get("exclude_companies") or [],
            "title_keywords": p.get("title_keywords") or []}


def suggest(d=None):
    """Ask Claude (plan) for titles to add or drop. Returns suggestions only; nothing is changed."""
    prof, titles = db.get_state("profile"), db.get_state("titles") or []
    if not prof: raise ValueError("Approve your profile first (workflows.daily_jobs approve-profile).")
    stats = title_stats(titles)
    best = sorted(((j.get("final") or 0, j) for _, st, j in db.list_records("job", ["scored", "shown", "applied", "interviewing"])), key=lambda x: -x[0])[:12]
    snippets = [{"source": "job", "content": f"{j['title']} - {j.get('company') or ''}"} for _, j in best]
    ctx = inject.build_context(WF, extra_state={"profile": prof, "current_titles": titles, "title_results": stats}, untrusted_snippets=snippets, recent_decisions=0)
    try: out = run_skill("title_suggest", ctx, workflow=WF, step="focus")
    except BudgetExceeded: raise ValueError("Today's AI limit is reached. Try again tomorrow.")
    except CallError as e:
        db.log_error(WF, "focus", "title_suggest", e.error_type, str(e)); raise ValueError("No suggestions right now. You can still edit your titles yourself.")
    have = {t.lower() for t in titles}
    return {"add": [a for a in out["add"] if a["title"].strip().lower() not in have][:6], "drop": [x for x in out["drop"] if x["title"] in titles], "stats": stats}


def _list(v): return [x.strip() for x in (v if isinstance(v, list) else re.split(r"[\n,]", str(v or ""))) if x and x.strip()]


def save(d):
    u, cfg = config.update_config, config.load_config()
    p, changed = cfg["pipeline"], []
    if "titles" in d:
        titles = list(dict.fromkeys(_list(d["titles"])))
        if not titles: raise ValueError("Keep at least one title.")
        db.set_state("titles", titles); changed.append(f"{len(titles)} titles")
    if "locations" in d or "remote_ok" in d:
        locs = [l.lower() for l in _list(d.get("locations", [l for l in p["locations"] if l not in REMOTE]))]
        if not locs: raise ValueError("Keep at least one place.")
        if d.get("remote_ok", any(r in p["locations"] for r in REMOTE)): locs += [r for r in REMOTE if r not in locs]
        u(["pipeline", "locations"], locs); changed.append("places")
    if "contracts" in d:
        keys = [k for k in d["contracts"] if k in CONTRACTS]
        if not keys: raise ValueError("Tick at least one kind of contract.")
        extra = [c for c in p["contracts"] if not any(c in ws for ws in CONTRACTS.values())]       # words you added by hand stay
        u(["pipeline", "contracts"], sorted(set(extra + [w for k in keys for w in CONTRACTS[k]]))); changed.append("contracts")
    if "exclude_keywords" in d:
        u(["pipeline", "exclude_keywords"], [k.lower() + (" " if k.lower() == "intern" else "") for k in _list(d["exclude_keywords"])]); changed.append("words to avoid")
    if "exclude_companies" in d:
        u(["pipeline", "exclude_companies"], _list(d["exclude_companies"])); changed.append("companies to avoid")
    if d.get("seniority") is not None:
        prof = db.get_state("profile")
        if prof and prof.get("seniority") != d["seniority"]:
            db.set_state("profile", dict(prof, seniority=str(d["seniority"])[:80]))
            db.log_decision(WF, "profile seniority changed by human (Focus wizard)", {"from": prof.get("seniority"), "to": d["seniority"]})
            changed.append("level")
    moved = refilter() if d.get("refilter", True) else 0
    db.log_decision(WF, "focus saved by human", {"changed": changed, "refiltered": moved})
    return {"ok": True, "changed": changed, "refiltered": moved,
            "message": f"Saved ({', '.join(changed) or 'nothing changed'}). {moved} saved job{'s' if moved != 1 else ''} changed place after re-checking your rules (free). "
                       "New titles are searched from the next run."}


def refilter():
    """Run the free hard rules again over everything already collected. Returns how many jobs changed place."""
    cfg, prof, n = config.load_config(), db.get_state("profile"), 0
    for k, st, j in db.list_records("job", ["new", "filtered_out", "candidate", "screened", "structured", "ready", "scored"]):
        if j.get("brought_back"): continue
        r = filters.hard_filter(j, cfg)
        if r and st != "filtered_out":
            j["drop"] = r; db.put_record("job", k, j, "filtered_out"); n += 1
        elif not r and st == "filtered_out" and not (j.get("struct") and prof and filters.struct_filter(j["struct"], prof, cfg)):
            j.pop("drop", None); db.put_record("job", k, j, "candidate"); n += 1
    return n
