"""Create my Job Fair profile (owner 1 Dec 2026). On the person's click, Lite writes ONE file, job-fair-profile.json, to
their Downloads folder. Nothing is sent: on job-fairai.com the person presses "Sign up with Job Hunter Lite" and picks the file;
the page pre-fills the sign-up form and shows a preview, and only "Sign up free" stores anything.

The person ticks what goes in. Ticked by default: name/email/city/LinkedIn, summary, target roles, seniority and years,
skills, languages, where they search, the master CV. Offered but not ticked: the latest CV for each job, tracked jobs.
Never: AI keys, passwords, notes, attachments, cover letters, AI costs, skipped jobs, search history.
Format (versioned, for the Job Fair side): {"format": "job-hunter-lite/profile", "version": 1, "made", "app", "items", ...}.
Copyright (c) 2026 Conor Corcoran (HI AI Design). Apache License 2.0: see LICENSE."""
from __future__ import annotations

import json, re
from datetime import datetime, timezone
from pathlib import Path

from asx import config, db

FORMAT, VERSION, FILE = "job-hunter-lite/profile", 1, "job-fair-profile.json"
ITEMS = [  # (id, label shown to the person, ticked by default)
    ("person", "Your name, email, city and LinkedIn (name and email are needed for the account)", True),
    ("summary", "Short summary", True),
    ("target_roles", "Target roles", True),
    ("seniority", "Seniority and years of experience", True),
    ("skills", "Skills", True),
    ("languages", "Languages", True),
    ("search", "Where you search (city, country, remote)", True),
    ("master_cv", "Master CV: experience and education (English, plus French if you have it)", True),
    ("cvs", "Your latest CV for each job", False),
    ("tracked_jobs", "Your tracked jobs (title, company, status, dates)", False),
]
IDS = [i for i, _, _ in ITEMS]
NEVER = ["your AI keys", "passwords", "notes", "attachments", "cover letters", "AI costs", "skipped jobs", "your search history"]
TRACKED = ("applied", "interviewing", "offer", "rejected", "accepted")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
LINKEDIN = re.compile(r"(?:https?://)?(?:[a-z]{2,3}\.)?linkedin\.com/in/[\w%.-]+/?", re.I)
CODE = Path(__file__).resolve().parent.parent


def _app_name() -> str:
    try: return "Job Hunter Lite " + json.loads((CODE / "product.json").read_text(encoding="utf-8"))["version"]
    except Exception: return "Job Hunter Lite"


def _master():
    try:
        from career import master as M
        return M.load()
    except Exception:
        return None                                       # no master CV yet: the CV items are simply not available


def _person(m, place: dict) -> dict:
    raw = (m.contact.get("en") or m.contact.get("fr") or "") if m else ""
    lines = [re.sub(r"\*\*", "", l).strip() for l in raw.splitlines() if l.strip() and l.strip() != "---"]
    name = lines[0].title() if lines and lines[0].isupper() else (lines[0] if lines else "")
    text = " ".join(lines); em, li = EMAIL.search(text), LINKEDIN.search(text)
    return {"name": name or None, "email": em.group(0) if em else None, "city": place.get("city"),
            "country": (place.get("country") or "").upper() or None,
            "linkedin": "https://" + li.group(0).split("://")[-1] if li else None}


def _master_cv(m) -> dict | None:
    if not m: return None
    has_fr = any(b.section.upper().startswith("SECTION 2") for b in m.blocks)
    return {"version": m.version, "en": m.evidence_text("en"), "fr": m.evidence_text("fr") if has_fr and not m.template else None}


def _cvs() -> list[dict]:
    out = []
    try:
        from career import engine, store
        for a in store.list_applications("cv"):
            cvs = [x for x in a.get("artifacts") or [] if x["kind"] == "cv"]
            if not cvs: continue
            art = store.artifact(max(cvs, key=lambda x: x["version"])["id"])
            out.append({"company": a.get("company") or None, "title": a.get("title") or None, "lang": art["lang"],
                        "version": art["version"], "text": engine.cv_text_of(art["content"])})
    except Exception:
        pass                                              # the CV add-on is optional: no CVs listed
    return out


def _tracked() -> list[dict]:
    rows = [(st, j) for _, st, j in db.list_records("job", list(TRACKED) + ["shown", "scored", "ready"])
            if st in TRACKED or j.get("bookmarked")]
    return [{"title": j.get("title"), "company": j.get("company"), "status": st if st in TRACKED else "shortlisted",
             "applied_at": str(j.get("applied_at") or "")[:10] or None, "url": j.get("url")} for st, j in rows]


def _data() -> dict:
    cfg = config.load_config(); place = (cfg.get("pipeline") or {}).get("place") or {}
    p = db.get_state("profile") or {}; m = _master()
    return {"person": _person(m, place), "summary": p.get("summary"), "target_roles": p.get("target_roles") or [],
            "seniority": {"level": p.get("seniority"), "years_experience": p.get("years_experience")},
            "skills": p.get("skills") or [], "languages": p.get("languages") or [],
            "search": {"city": place.get("city"), "country": (place.get("country") or "").upper() or None, "remote": place.get("remote")},
            "master_cv": _master_cv(m), "cvs": _cvs(), "tracked_jobs": _tracked()}


def _available(k: str, v) -> bool:
    if k == "person": return bool(v.get("name") or v.get("email"))
    if k == "seniority": return bool(v.get("level") or v.get("years_experience"))
    if k == "search": return bool(v.get("city") or v.get("country"))
    return bool(v)


def _detail(k: str, v) -> str:
    if k == "person": return " · ".join(x for x in (v.get("name"), v.get("email")) if x) or "not found in your master CV"
    if isinstance(v, list): return f"{len(v)} item{'' if len(v) == 1 else 's'}"
    if k == "master_cv": return (f"version {v['version']}" + (", English and French" if v.get("fr") else ", English")) if v else "no master CV yet"
    return ""


def downloads() -> Path:
    d = Path.home() / "Downloads"
    return d if d.is_dir() else config.ROOT / "outputs"


def preview() -> dict:
    """GET /api/jobfair/profile: what can go in the file, with the defaults. Read on this computer only."""
    data = _data()
    return {"items": [{"id": k, "label": lab, "default": dflt and _available(k, data[k]), "available": _available(k, data[k]),
                       "detail": _detail(k, data[k])} for k, lab, dflt in ITEMS],
            "never": NEVER, "file": FILE, "folder": str(downloads())}


def build(items) -> dict:
    items = [i for i in IDS if i in (items or [])]
    if not items: raise ValueError("Tick at least one thing to put in the file.")
    data = _data()
    out = {"format": FORMAT, "version": VERSION, "made": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "app": _app_name(), "items": items}
    for k in items: out[k] = data[k]
    return out


def save(items) -> dict:
    """POST /api/jobfair/profile/save: write job-fair-profile.json to Downloads (replaces the previous one). Sends nothing."""
    doc = build(items)
    path = downloads() / FILE; path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    db.log_decision("jobfair", "Job Fair profile file saved (clicked by you; nothing sent)", {"items": doc["items"], "file": path.name})
    return {"path": str(path), "items": doc["items"], "bytes": path.stat().st_size}
