"""Add-on API under /api/career/*, mounted by a guarded hook in pipeline/webapp.py (if this module fails to import, Job Hunter Lite
runs exactly as before). Long steps run as ONE background task at a time (thread + log the page polls), like "Run now"."""
from __future__ import annotations

import json
import threading
import traceback
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs

from asx import call, config, db
from . import engine, export, master as M, master_edit, quote as Q, store, v2, jdcreate

_task: dict = {"id": None, "running": False, "log": [], "result": None, "error": None, "kind": None}
_lock = threading.Lock()


def _run_task(kind: str, fn) -> dict:
    with _lock:
        if _task["running"]: return {"busy": True, **_status()}
        _task.update(id=uuid.uuid4().hex[:8], running=True, log=[], result=None, error=None, kind=kind,
                     started=datetime.now().isoformat(timespec="seconds"))
    tid = _task["id"]
    def progress(msg: str) -> None: _task["log"].append(f"{datetime.now():%H:%M:%S}  {msg}")
    def go():
        try: _task["result"] = fn(progress); progress("Done.")
        except call.BudgetExceeded as e: _task["error"] = f"Add-on budget cap reached ({e}). Raise budget.career_total_usd in .as/config.json to continue."
        except (call.CallError, ValueError, FileExistsError) as e: _task["error"] = str(e)
        except Exception as e: _task["error"] = f"{e!r}"; db.log_error("career", _task["kind"], None, "unknown", traceback.format_exc()[-900:])
        finally: _task["running"] = False
    threading.Thread(target=go, daemon=True, name=f"career-{tid}").start()
    return _status()


def _status() -> dict:
    return {k: _task.get(k) for k in ("id", "running", "log", "result", "error", "kind", "started")}


def info() -> dict:
    cfg = config.load_config(); m = M.load()
    return {"models": cfg["career"]["writer_models"], "default_model": cfg["career"].get("default_model") or cfg["model"], "day_rate": cfg["career"]["day_rate_eur"],
            "provider": call.provider(cfg), "mark_applied_on_save": cfg["career"].get("mark_applied_on_save", False),
            "spend_total": round(db.spend("career", since="0000"), 4), "cap": cfg["budget"].get("career_total_usd", 5.4),
            "master": {"file": m.path.name, "version": m.version, "rules": len(m.rules), "issues": M.issues(m)},
            "tracks": m.tracks, "task": _status(), "v2": v2.settings(), "jev": call.jev_on(cfg)}


def _app_full(app_id: str) -> dict:
    app = store.get(app_id)
    if not app: raise ValueError("application not found")
    arts = [store.artifact(a["id"]) for a in app["artifacts"]]
    return {**app, "artifacts_full": arts, "notes": store.notes(app_id)}


def _digest_jobs() -> list[dict]:
    keep = ("shown", "scored", "ready", "applied", "interviewing")
    rows = [(st, j) for _, st, j in db.list_records("job", list(keep)) if j.get("description")]
    rows.sort(key=lambda r: (r[0] != "shown", -(r[1].get("final") or 0)))
    return [{"id": j["id"], "title": j["title"], "company": j.get("company"), "status": st, "final": j.get("final")} for st, j in rows[:80]]


def _file(art_id: str, fmt: str):
    art = store.artifact(art_id)
    if not art or not art["files"].get(fmt): raise FileNotFoundError("file not generated yet")
    p = Path(art["files"][fmt])
    ctype = {"docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "pdf": "application/pdf"}[fmt]
    return 200, p.read_bytes(), ctype, {"Content-Disposition": f'attachment; filename="{export.download_name(art, fmt)}"'}


# ---------------------------------------------------------------- tasks
def _start(d: dict):
    def fn(progress):
        app = engine.start(d["kind"], text=d.get("text", ""), company=d.get("company", ""), title=d.get("title", ""),
                           url=d.get("url", ""), job_id=d.get("job_id", ""), lang=d.get("lang", "auto"), model=d.get("model"))
        progress(f"Started: {'your CV' if app['kind'] == 'cv' else 'your pitch and quote'}")
        progress("Reading the job and its language"); app = engine.screen(app)
        app = engine.score(app, progress)
        if app["kind"] == "cv" and v2.settings()["enabled"]:
            try: app = v2.scan(app, progress)
            except (call.CallError, ValueError) as e: progress(f"The detailed fit check could not run ({e}); you can still write your CV.")
        return {"app_id": app["id"]}
    return _run_task("start", fn)


def _v2_scan(d: dict):
    def fn(progress):
        app = v2.scan(store.get(d["app_id"]), progress); return {"app_id": app["id"]}
    return _run_task("v2scan", fn)


def _v2_build(d: dict):
    def fn(progress): return v2.build(d["app_id"], lang=d.get("lang"), model=d.get("model"), progress=progress)
    return _run_task("v2build", fn)


def _v2_hm(d: dict):
    def fn(progress): v2.hm_note(d["app_id"], progress); return {"app_id": d["app_id"]}
    return _run_task("v2hm", fn)


def _write(d: dict):
    def fn(progress):
        app = store.get(d["app_id"])
        if d.get("model"): app["model"] = d["model"]; store.save(app)
        langs = ["en", "fr"] if d.get("lang") == "both" else [d.get("lang") or app.get("lang") or "en"]
        out = []
        for lang in langs:
            art = engine.write(app, d["doc"], lang=lang, model=d.get("model"), deepeval=d.get("deepeval", True), progress=progress)
            progress("Writing the DOCX"); art = export.docx(art); out.append(art["id"])
            app = store.get(app["id"])
        return {"app_id": app["id"], "artifacts": out}
    return _run_task("write", fn)


def _edit(d: dict):
    def fn(progress):
        art = store.artifact(d["art_id"]); art["content"] = d["content"]; art["edited"] = True
        progress("Checking your edit again"); art = engine.regate(art, deepeval=False)
        progress("Writing the DOCX"); art = export.docx(art)
        return {"app_id": art["application_id"]}
    return _run_task("edit", fn)


def _quick(d: dict):                                    # Create my CV (Lite 2.0.4): written at once, no fit check first
    return _run_task("quick", lambda progress: v2.quick(d, progress))


def _review(d: dict):                                   # AI recruiter review of one CV
    return _run_task("review", lambda progress: v2.review(d["art_id"], progress))


def _fix(d: dict):                                      # Fix these gaps, then a fresh review
    return _run_task("fix", lambda progress: v2.fix(d["art_id"], progress))


def _pdf(d: dict):
    def fn(progress):
        progress("Exporting the PDF from the DOCX (Word)"); art = export.pdf(store.artifact(d["art_id"]))
        return {"app_id": art["application_id"]}
    return _run_task("pdf", fn)


def _requote(d: dict) -> dict:
    art = store.artifact(d["art_id"]); app = store.get(art["application_id"]); c = art["content"]
    if d.get("phases"): c["phases"] = [{"name": p["name"], "deliverable": p.get("deliverable", ""), "days": float(p["days"])} for p in d["phases"]]
    rate = d.get("rate"); rate = float(rate) if rate not in (None, "") else None
    c["quote"] = Q.build(c["phases"], (app.get("brief") or {}).get("stated_rate_text"), rate=rate, discount_pct=float(d.get("discount_pct") or 0))
    store.update_artifact(art); export.docx(art)
    return _app_full(app["id"])


# ---------------------------------------------------------------- dispatch
def handle(method: str, path: str, query: str, body: bytes):
    """Returns (code, body, content_type, extra_headers) or None when the path is not ours."""
    q = {k: v[0] for k, v in parse_qs(query).items()}
    d = json.loads(body or b"{}") if method == "POST" else {}
    p = path[len("/api/career/"):]
    try:
        if method == "GET":
            if p == "info": return 200, info(), None, {}
            if p == "apps": return 200, store.list_applications(), None, {}
            if p == "app": return 200, _app_full(q["id"]), None, {}
            if p == "task": return 200, _status(), None, {}
            if p == "jobs": return 200, _digest_jobs(), None, {}
            if p == "file": return _file(q["art"], q.get("fmt", "docx"))
            if p == "master/blocks": return 200, master_edit.blocks(), None, {}
            if p == "v2/settings": return 200, v2.settings(), None, {}
            if p == "v2/outcomes": return 200, v2.outcomes(), None, {}
            return 404, {"error": "not found"}, None, {}
        if p == "jd/clean": return 200, jdcreate.clean(d.get("text", "")), None, {}
        if p == "v2/scan": return 202, _v2_scan(d), None, {}
        if p == "v2/build": return 202, _v2_build(d), None, {}
        if p == "v2/hm": return 202, _v2_hm(d), None, {}
        if p == "v2/settings":
            out = v2.save_settings(d)
            for a in store.list_applications():            # new weights / threshold apply to every scanned job at once, no model call
                full = store.get(a["id"])
                if full.get("v2"): v2.refresh(full); store.save(full); v2.log_outcome(full)
            return 200, out, None, {}
        if p == "v2/choice": v2.choose(d["app_id"], d["choice"]); return 200, _app_full(d["app_id"]), None, {}
        if p == "v2/answers": v2.set_answers(d["app_id"], d.get("answers") or {}, bool(d.get("add_to_master"))); return 200, _app_full(d["app_id"]), None, {}
        if p == "v2/reason": return 200, v2.set_rejection_reason(d["app_id"], d.get("reason", "")), None, {}
        if p == "finish": return 200, store.set_finished(d["app_id"], bool(d.get("finished", True))), None, {}
        if p == "delete": return 200, store.delete_artifact(d["art_id"]), None, {}             # one CV / letter version and its files
        if p == "delete_app": return 200, store.delete_application(d["app_id"]), None, {}      # a job's entry in My CVs and letters
        if p == "quick": return 202, _quick(d), None, {}
        if p == "v2/review": return 202, _review(d), None, {}
        if p == "v2/fix": return 202, _fix(d), None, {}
        if p == "start": return 202, _start(d), None, {}
        if p == "write": return 202, _write(d), None, {}
        if p == "edit": return 202, _edit(d), None, {}
        if p == "pdf": return 202, _pdf(d), None, {}
        if p == "track":
            app = store.get(d["app_id"]); app["track"]["chosen"] = d["profile"]; app["track"]["overridden"] = True; store.save(app)
            return 200, _app_full(app["id"]), None, {}
        if p == "quote": return 200, _requote(d), None, {}
        if p == "status": return 200, store.set_status(d["app_id"], d["status"]), None, {}
        if p == "note": return 200, store.add_note(d["target_id"], d["text"], d.get("kind", "note")), None, {}
        if p == "master/add": return 200, master_edit.add(d["title"], d["text"]), None, {}
        if p == "master/update": return 200, master_edit.update(d["key"], d["text"]), None, {}
        if p == "master/rule": return 200, master_edit.add_rule(d["text"]), None, {}
        if p == "master/use_daily": return 200, master_edit.use_for_daily_matching(), None, {}
        return 404, {"error": "not found"}, None, {}
    except (ValueError, KeyError, FileExistsError, FileNotFoundError) as e:
        return 400, {"error": str(e)}, None, {}
