"""Files for an artifact: DOCX always (the editable main file), PDF only on request (Word export of that DOCX, so both match).
Folder: outputs/applications/<date>_<company>_<title>/ ; names like CV_Jane_Doe_Acme_EN_v2.docx"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from asx import config
from . import docx_render as R, master as M, pdf_export, store

PREFIX = {"cv": "CV", "cover_letter": "Cover_Letter", "pitch": "Proposal", "quote": "Quote"}
WORDS_PER_PAGE = 450          # a two-column-free A4 CV page in the house layout holds about 400-500 words


def _words(x) -> int:
    """Words in a CV's content (every text field, the evidence quotes and keyword lists left out: they are not printed)."""
    if isinstance(x, str): return len(x.split())
    if isinstance(x, list): return sum(_words(v) for v in x)
    if isinstance(x, dict): return sum(_words(v) for k, v in x.items() if k not in ("evidence_quote", "keywords_used", "not_claimable", "change_log", "needs_data", "v2", "source"))
    return 0


def _slug(s: str, n: int = 40) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()       # Général -> General, not G_n_ral
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")[:n].strip("_") or "x"


_SUFFIX = re.compile(r"(?:inc|llc|ltd|limited|gmbh|sas|plc|corp|hq|io|ai)$")


def company_name(company: str) -> str:
    """A readable company for file names. Job boards give a board code ("aircallioinc", "contentsquare"): the legal and web
    endings are taken off ("aircallioinc" -> "Aircall"). A name that already has spaces or capitals is kept as written."""
    c = (company or "").strip()
    if not c or " " in c or c != c.lower(): return c
    base = c
    for _ in range(3):
        m = _SUFFIX.search(base)
        if not m or len(base) - len(m.group(0)) < 3: break
        base = base[: m.start()]
    return base.capitalize()


def folder(app: dict) -> Path:
    base = config.ROOT / config.load_config()["career"]["output_dir"]
    return base / f"{app['created_at'][:10]}_{_slug(app['company'], 30)}_{_slug(app['title'], 40)}"


def _name(app: dict, art: dict, m: M.Master) -> str:
    """CV_Jane_Doe_Senior_Account_Manager_Aircall_EN_v2: the job title is in the name, so two CVs for the same company
    never share a file name (owner 1 Dec 2026: two Aircall CVs both downloaded as ..._aircallioinc_EN_v1)."""
    who = _slug((m.contact.get("en") or "Candidate").splitlines()[0].replace("*", "").title(), 30)
    parts = (PREFIX[art["kind"]], who, _slug(app.get("title") or "", 50), _slug(company_name(app.get("company") or ""), 30),
             art["lang"].upper(), f"v{art['version']}")
    return "_".join(x for x in parts if x and x != "x")


def download_name(art: dict, fmt: str) -> str:
    """The name a download gets, worked out now (so files made before 2.0.4 also download under the clear name)."""
    return f"{_name(store.get(art['application_id']), art, M.load())}.{fmt}"


def docx(art: dict) -> dict:
    app, m = store.get(art["application_id"]), M.load()
    out = folder(app) / f"{_name(app, art, m)}.docx"
    if "markdown" in art["content"]: R.markdown(art["content"]["markdown"], out)      # written in Claude Desktop (MCP)
    elif art["kind"] == "cv": R.cv(art["content"], m, art["lang"], out)
    elif art["kind"] == "cover_letter": R.letter(art["content"], m, art["lang"], out)
    else: R.pitch(art["content"], m, art["lang"], app["company"] or (app.get("brief") or {}).get("client") or "", out)
    art["files"]["docx"] = str(out)
    if art["kind"] == "cv":                                   # about how many pages (the standard is 2). Lite 2.0.4: an estimate
        art["pages"] = max(1, -(-_words(art["content"]) // WORDS_PER_PAGE))     # from the words: no hidden Word launch (seconds per CV)
        art["pages_estimated"] = True; art.pop("pages_error", None)
    store.update_artifact(art)
    return art


def pdf(art: dict) -> dict:
    if not art["files"].get("docx") or not Path(art["files"]["docx"]).exists(): art = docx(art)
    dst, pages = pdf_export.docx_to_pdf(Path(art["files"]["docx"]))
    art["files"]["pdf"] = str(dst); art["pages"] = pages or art.get("pages")
    if pages: art["pages_estimated"] = False                  # Word counted them: exact
    store.update_artifact(art)
    return art
