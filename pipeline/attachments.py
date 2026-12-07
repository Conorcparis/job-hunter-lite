"""Tracker documents, notes log and Job / Mission filing (owner, 27 Oct 2026).

- attachments: any document the owner adds to a tracked item (CV, cover letter, quote, brief, contract, email, notes),
  stored in attachments/<item>/ next to the database; the record keeps name, kind, size and date.
- notes log: dated notes that accumulate (the single `note` field stays as the quick note).
- track_as: "job" (a role you take) or "mission" (a company need you pitch for); set with /api/mark.
"""
import base64, hashlib, re
from datetime import date, datetime
from pathlib import Path
from asx import config, db

ATT_DIR = config.ROOT / "attachments"
MAX_BYTES = 20 * 1024 * 1024
EXT = {".pdf", ".docx", ".doc", ".odt", ".rtf", ".txt", ".md", ".xlsx", ".xls", ".csv", ".pptx", ".png", ".jpg", ".jpeg", ".eml", ".msg", ".zip"}
KINDS = ("cv", "cover_letter", "quote", "proposal", "brief", "contract", "email", "notes", "other")


def _safe_name(name: str) -> str:
    name = Path(str(name or "document")).name
    stem, ext = Path(name).stem, Path(name).suffix.lower()
    stem = re.sub(r"[^A-Za-z0-9 ._()-]+", "_", stem).strip(" ._")[:80] or "document"
    return stem + ext


def _dir(item_id: str) -> Path:
    return ATT_DIR / re.sub(r"[^A-Za-z0-9_-]+", "_", item_id)[:120]


def _record(item_id: str):
    st, j = db.get_record("job", item_id)
    if not j:
        raise ValueError(f"no tracked item {item_id!r}")
    return st, j


def _log(j: dict, text: str) -> None:
    j.setdefault("notes_log", []).append({"date": date.today().isoformat(), "text": text})


def add(d: dict) -> dict:
    """{id, name, data (base64), kind} -> the stored attachment. The file is checked for type and size."""
    st, j = _record(d["id"])
    name = _safe_name(d.get("name"))
    if Path(name).suffix.lower() not in EXT:
        raise ValueError(f"{Path(name).suffix or 'no extension'} files are not accepted; use PDF, Word, text, spreadsheet, image or email")
    raw = base64.b64decode(str(d.get("data") or ""), validate=True)
    if not raw:
        raise ValueError("the file is empty")
    if len(raw) > MAX_BYTES:
        raise ValueError(f"the file is {len(raw) // 1048576} MB; the limit is {MAX_BYTES // 1048576} MB")
    kind = d.get("kind") if d.get("kind") in KINDS else ("cv" if re.search(r"\b(cv|resume|curriculum)\b", name, re.I) else "other")
    aid = "a" + hashlib.sha1(raw + name.encode() + datetime.now().isoformat().encode()).hexdigest()[:12]
    folder = _dir(j["id"]); folder.mkdir(parents=True, exist_ok=True)
    stored = folder / f"{aid}_{name}"
    stored.write_bytes(raw)
    entry = {"aid": aid, "name": name, "kind": kind, "size": len(raw), "added": datetime.now().isoformat(timespec="seconds"), "file": stored.name}
    j.setdefault("attachments", []).append(entry)
    _log(j, f"Added {kind.replace('_', ' ')}: {name}")
    db.put_record("job", j["id"], j, st)
    return entry


def remove(d: dict) -> dict:
    st, j = _record(d["id"])
    gone = next((a for a in j.get("attachments") or [] if a["aid"] == d.get("aid")), None)
    if not gone:
        raise ValueError("no such document on this item")
    j["attachments"] = [a for a in j.get("attachments") or [] if a["aid"] != gone["aid"]]
    (_dir(j["id"]) / gone["file"]).unlink(missing_ok=True)
    _log(j, f"Removed {gone['name']}")
    db.put_record("job", j["id"], j, st)
    return {"removed": gone["aid"]}


def file_path(item_id: str, aid: str) -> tuple[Path, str]:
    _, j = _record(item_id)
    a = next((x for x in j.get("attachments") or [] if x["aid"] == aid), None)
    if not a:
        raise FileNotFoundError(aid)
    p = _dir(j["id"]) / a["file"]
    if not p.resolve().is_relative_to(ATT_DIR.resolve()) or not p.exists():
        raise FileNotFoundError(aid)
    return p, a["name"]


def note(d: dict) -> dict:
    """{id, text} -> appended to the item's notes log (dated, never overwritten)."""
    st, j = _record(d["id"])
    text = str(d.get("text") or "").strip()[:2000]
    if not text:
        raise ValueError("the note is empty")
    _log(j, text)
    db.put_record("job", j["id"], j, st)
    return j["notes_log"][-1]
