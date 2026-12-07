"""Job Hunter Lite 2.0 Help me: the in-app help articles (owner 30 Nov 2026, from Job Hunter 1.4's helpdocs.py). One Markdown file per
article in web/help/, with a small front matter (docs/HELP_WRITING_GUIDE.md). /api/help returns them all in one bundle for
web/help.js. Reads files only: no model call, no database."""
import json
from asx import config

from pathlib import Path
CODE = Path(__file__).resolve().parent.parent
HELP_DIR = CODE / "web" / "help"

# Shelf order and the words the panel shows. "owner" articles are offered only where that feature is switched on.
SHELVES = [
    ("start", "Start here", "Install, set up and run your first search"),
    ("daily", "Your daily job search", "The search, the score and where Lite looks"),
    ("apply", "Apply and track", "Job Detail and the tracker"),
    ("docs", "My CVs and letters", "Your master CV, CVs, letters and quotes"),
    ("ai", "AI and your AI apps", "Choose an AI, or use Claude Desktop and other AI apps"),
    ("data", "Your data", "Privacy, storage and safety"),
    ("stuck", "Help, I'm stuck", "A message on screen, and the fix"),
    ("ref", "Reference", "Quick answers, glossary, shortcuts"),
]
SHELF_IDS = [s[0] for s in SHELVES]
FIELDS = ("id", "title", "shelf", "order", "screens", "summary", "keywords", "audience", "needs", "beta")
LIST_FIELDS = ("screens", "keywords")

_cache = {"key": None, "articles": []}


def parse(text: str, name: str = "") -> dict:
    """Front matter (key: value lines between two '---' lines) + Markdown body. Raises ValueError on a bad file."""
    text = text.replace("\r\n", "\n").lstrip("﻿")
    if not text.startswith("---\n"): raise ValueError(f"{name}: no front matter")
    head, sep, body = text[4:].partition("\n---\n")
    if not sep: raise ValueError(f"{name}: front matter is not closed")
    a = {}
    for line in head.split("\n"):
        if not line.strip(): continue
        k, colon, v = line.partition(":")
        k = k.strip()
        if not colon or k not in FIELDS: raise ValueError(f"{name}: unknown front matter line {line!r}")
        a[k] = v.strip()
    for k in LIST_FIELDS:
        a[k] = [w.strip() for w in a.get(k, "").split(",") if w.strip()]
    try: a["order"] = int(a.get("order") or 999)
    except ValueError: raise ValueError(f"{name}: order must be a number")
    a["beta"] = a.get("beta", "").lower() in ("yes", "true", "1")
    a["audience"] = a.get("audience") or "all"
    a["needs"] = a.get("needs") or ""
    a["body"] = body.strip() + "\n"
    return a


def articles() -> list:
    """Every article, sorted by shelf then order. Re-read only when a file changed."""
    files = sorted(HELP_DIR.glob("*.md")) if HELP_DIR.is_dir() else []
    key = tuple((f.name, f.stat().st_mtime_ns, f.stat().st_size) for f in files)
    if key != _cache["key"]:
        out = []
        for f in files:
            try: out.append(parse(f.read_text(encoding="utf-8"), f.name))
            except Exception: continue          # a broken file is skipped here; tests/test_help.py fails on it
        out.sort(key=lambda a: (SHELF_IDS.index(a["shelf"]) if a["shelf"] in SHELF_IDS else 99, a["order"], a["title"]))
        _cache.update(key=key, articles=out)
    return _cache["articles"]


def bundle() -> dict:
    """/api/help: shelves, articles and what the "Ask for help" card needs (name, version, support link)."""
    try: p = json.loads((CODE / "product.json").read_text(encoding="utf-8"))      # next to the code, wherever the data lives
    except Exception: p = {}
    return {"shelves": [{"id": i, "title": t, "blurb": b} for i, t, b in SHELVES], "articles": articles(),
            "product": p.get("name", "Job Hunter Lite"), "version": p.get("version", ""), "support": p.get("support") or p.get("platform"), "support_email": p.get("support_email"),
            "publisher": p.get("copyright"), "hosted": False}
