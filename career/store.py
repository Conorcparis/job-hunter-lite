"""Add-on records in .as/memory.db, through asx/db.py only (namespaces application / artifact / note).
An application made from a digest job links its job_id: the job record stays the single source of truth for that job's
status in the Applied Tracker. Every artifact is also listed on its job (job.documents[], 2026-10-23), so CVs, letters
and quotes show on the tracker, the job page and the kanban; a pasted job gets a manual:<app id> job record for that.
Setting career.mark_applied_on_save (default OFF since 1 Dec 2026): when on, a CV that did not fail the gate marks its job Applied.
Otherwise generating never changes a status; "Mark as sent" does."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from pathlib import Path

from asx import config, db

CV_STATUSES = ["draft", "applied", "interviewing", "offer", "accepted", "declined", "rejected", "withdrawn"]
QUOTE_STATUSES = ["draft", "sent", "negotiating", "won", "lost", "withdrawn"]          # won = accepted
# A gig / quote is tracked like a job (owner decision 2026-10-23): its status moves the job's tracker stage.
QUOTE_STAGE = {"draft": "shown", "sent": "applied", "negotiating": "interviewing", "won": "accepted", "lost": "rejected",
               "withdrawn": "skipped"}


def _now() -> str: return datetime.now(timezone.utc).isoformat(timespec="seconds")
def _id() -> str: return uuid.uuid4().hex[:12]


def create_application(kind: str, *, company: str, title: str, source_text: str, url: str | None = None,
                       job_id: str | None = None, lang: str | None = None, model: str | None = None) -> dict:
    if kind not in ("cv", "quote"): raise ValueError("kind must be cv or quote")
    app = {"id": _id(), "kind": kind, "company": company or "", "title": title or "", "url": url, "job_id": job_id,
           "source_text": source_text, "lang": lang, "model": model, "status": "draft",
           "history": [{"status": "draft", "date": date.today().isoformat()}], "created_at": _now(), "artifacts": []}
    db.put_record("application", app["id"], app, "draft")
    return app


def get(app_id: str) -> dict | None:
    return db.get_record("application", app_id)[1]


def save(app: dict) -> None:
    db.put_record("application", app["id"], app, app["status"])


def list_applications(kind: str | None = None) -> list[dict]:
    apps = [a for _, _, a in db.list_records("application") if not kind or a["kind"] == kind]
    for a in apps: a.pop("source_text", None)
    return sorted(apps, key=lambda a: a["created_at"], reverse=True)


def set_status(app_id: str, status: str) -> dict:
    """For a CV linked to a job, the job record (Applied Tracker) is updated too; a pasted job gets a job record of its own
    when first marked applied, so it shows up in the tracker. A quote (gig) gets one too: QUOTE_STAGE maps its status."""
    app = get(app_id)
    if not app: raise ValueError("application not found")
    allowed = CV_STATUSES if app["kind"] == "cv" else QUOTE_STATUSES
    if status not in allowed: raise ValueError(f"status must be one of {allowed}")
    if status != app["status"]: app["history"].append({"status": status, "date": date.today().isoformat()})
    app["status"] = status
    if status in ("applied", "sent") and not app.get("sent_at"): app["sent_at"] = date.today().isoformat()
    if app["kind"] == "cv" and status != "draft":
        from pipeline import webapp
        ensure_job(app)
        if status in webapp.MARKS: webapp.mark({"id": app["job_id"], "status": status})
    if app["kind"] == "quote":
        from pipeline import webapp
        ensure_job(app)
        webapp.mark({"id": app["job_id"], "status": QUOTE_STAGE[status], **({"bookmarked": True} if status == "draft" else {})})
    save(app)
    try:
        from . import v2
        v2.on_status(app)                                   # V2 outcome log follows the status
    except Exception: pass                                  # the log must never block a status change
    return app


def ensure_job(app: dict) -> str:
    """The job this application belongs to; a pasted job gets a manual:<app id> record (saved on the app, caller saves)."""
    gig = app["kind"] == "quote"                              # freelance gig / mission: badge "Gig / Quote" in the tracker
    if app.get("job_id") and (j := db.get_record("job", app["job_id"]))[1]:
        if gig and not j[1].get("gig"): db.put_record("job", app["job_id"], dict(j[1], gig=True), j[0])
        return app["job_id"]
    jid = app.get("job_id") or f"manual:{app['id']}"
    db.put_record("job", jid, {"id": jid, "title": app["title"] or ("Untitled gig" if gig else "Untitled role"), "company": app["company"],
                               "location": "", "url": app.get("url") or "", "source": "manual:career", "bookmarked": True, "gig": gig,
                               "description": (app.get("source_text") or "")[:12000], "first_seen": date.today().isoformat()},
                  "shown")
    app["job_id"] = jid
    return jid


LIVE_MARKS = ("applied", "interviewing", "offer", "accepted", "rejected")      # never moved back to Applied by a save


def attach_to_job(art: dict, mark: bool = False) -> dict | None:
    """List the artifact on its job (job.documents[], upsert by art_id; files are refreshed on every update).
    mark=True (a new artifact): a CV or a cover letter (owner decision 2026-10-23) that did not fail the gate marks the job
    Applied when career.mark_applied_on_save is on. Quotes / pitches never do: a quote's status moves its stage (QUOTE_STAGE)."""
    app = get(art["application_id"])
    if not app: return None
    had = app.get("job_id")
    jid = ensure_job(app)
    if app.get("job_id") != had: save(app)
    st, j = db.get_record("job", jid)
    files = {k: Path(v).name for k, v in (art.get("files") or {}).items() if v}
    doc = {"art_id": art["id"], "doc_type": art["kind"], "lang": art["lang"], "version": art["version"], "files": files,
           "gate": (art.get("gate") or {}).get("status"), "source": (art.get("content") or {}).get("source") or "app",
           "created_at": art["created_at"]}
    docs = [d for d in j.get("documents") or [] if d.get("art_id") != art["id"]] + [doc]
    j["documents"] = sorted(docs, key=lambda d: d["created_at"])
    db.put_record("job", jid, j, st)
    if (mark and art["kind"] in ("cv", "cover_letter") and doc["gate"] != "fail" and st not in LIVE_MARKS
            and config.load_config()["career"].get("mark_applied_on_save", False)):
        from pipeline import webapp
        webapp.mark({"id": jid, "status": "applied"})
        app = get(app["id"])
        if app["status"] == "draft":
            app["status"] = "applied"; app["history"].append({"status": "applied", "date": date.today().isoformat(), "by": f"{art['kind']} saved"})
            app.setdefault("sent_at", date.today().isoformat()); save(app)
        st = "applied"
    return {"job_id": jid, "status": st, "documents": j["documents"]}


def add_artifact(app_id: str, kind: str, content: dict, *, lang: str, model: str, gate: dict, cost: float,
                 files: dict | None = None) -> dict:
    app = get(app_id)
    if not app: raise ValueError("application not found")
    version = 1 + max((a["version"] for a in app["artifacts"] if a["kind"] == kind), default=0)   # never reuses a number after a delete
    art = {"id": _id(), "application_id": app_id, "kind": kind, "version": version, "lang": lang, "content": content,
           "model": model, "gate": gate, "cost": round(cost, 6), "files": files or {}, "created_at": _now()}
    db.put_record("artifact", art["id"], art, kind)
    app["artifacts"].append({k: art[k] for k in ("id", "kind", "version", "lang", "model", "created_at")} | {"status": gate.get("status")})
    save(app)
    art["job"] = attach_to_job(art, mark=True)          # not stored on the artifact record; returned to the caller
    return art


def artifact(art_id: str) -> dict | None:
    return db.get_record("artifact", art_id)[1]


def update_artifact(art: dict) -> None:
    art.pop("job", None)
    db.put_record("artifact", art["id"], art, art["kind"])
    app = get(art["application_id"])
    for a in app["artifacts"]:
        if a["id"] == art["id"]: a["status"] = art["gate"].get("status")
    save(app)
    attach_to_job(art)                                   # new DOCX / PDF file names on the job's document chip


def _remove_file(p: str) -> None:
    """Delete a document file, but only inside Job Hunter Lite's own folder (never anything else on the computer)."""
    try:
        f = Path(p).resolve()
        if f.is_file() and config.ROOT.resolve() in f.parents: f.unlink()
    except OSError:
        pass


def set_finished(app_id: str, finished: bool) -> dict:
    """Finished (owner 1 Dec 2026): a job's CV work stays In progress in My CVs and letters until you press Finished.
    Finished moves it to the Finished list; nothing is deleted and Reopen brings it back."""
    app = get(app_id)
    if not app: raise ValueError("application not found")
    app["finished"] = bool(finished); app["finished_at"] = _now() if finished else None; save(app)
    return app


def delete_artifact(art_id: str) -> dict:
    """Delete one CV, letter or quote version: its record, its Word and PDF files, and its chip on the job (owner 1 Dec 2026).
    The job itself and its status stay as they are."""
    art = artifact(art_id)
    if not art: raise ValueError("That document is already deleted.")
    for p in (art.get("files") or {}).values():
        if p: _remove_file(p)
    db.delete_record("artifact", art_id)
    app = get(art["application_id"])
    if app:
        app["artifacts"] = [a for a in app["artifacts"] if a["id"] != art_id]; save(app)
        if app.get("job_id"):
            st, j = db.get_record("job", app["job_id"])
            if j:
                j["documents"] = [d for d in j.get("documents") or [] if d.get("art_id") != art_id]; db.put_record("job", j["id"], j, st)
    return {"deleted": art_id, "app_id": art["application_id"]}


def delete_application(app_id: str) -> dict:
    """Delete a job from My CVs and letters with every document written for it. The job stays in your search and tracker."""
    app = get(app_id)
    if not app: raise ValueError("That entry is already deleted.")
    for a in list(app["artifacts"]): delete_artifact(a["id"])
    db.delete_record("application", app_id)
    return {"deleted": app_id}


def add_note(target_id: str, text: str, kind: str = "note") -> dict:
    """Append-only: notes are never overwritten; a correction is a new note."""
    n = {"id": _id(), "target_id": target_id, "ts": _now(), "kind": kind, "text": str(text)[:4000]}
    db.put_record("note", n["id"], n, kind)
    return n


def notes(target_id: str) -> list[dict]:
    return sorted((n for _, _, n in db.list_records("note") if n["target_id"] == target_id), key=lambda n: n["ts"], reverse=True)
