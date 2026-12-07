"""Ingestion: every client document becomes one markdown file the AI (and the client) can read.
PDF, Word (.docx), .txt and .md files, website pages and checklist notes all end up in context/md/*.md;
the master CV is then built from those markdown files only. Pure Python, no external tools."""
import re
from datetime import date
from pathlib import Path

SUPPORTED = (".pdf", ".docx", ".txt", ".md")

def to_markdown(path):
    p = Path(path); ext = p.suffix.lower()
    if ext == ".pdf": return _pdf(p)
    if ext == ".docx": return _docx(p)
    if ext in (".txt", ".md"): return p.read_text(encoding="utf-8-sig", errors="replace").strip()
    raise ValueError(f"{p.name}: unsupported file type. Use PDF, Word (.docx), .txt or .md "
                     f"(an old .doc file can be saved as .docx from Word).")

def _markitdown(p):
    """MarkItDown gives cleaner, cheaper-to-read markdown (real headings/tables) than a raw text dump.
    It does not OCR scanned images on its own, so a scanned PDF still falls through to the old path below."""
    try:
        from markitdown import MarkItDown
        return (MarkItDown().convert(str(p)).text_content or "").strip()
    except Exception:
        return ""

def _pdf(p):
    # pypdf first, unguarded: it raises on a damaged/fake PDF the way this always has. MarkItDown has no such
    # guard (on anything it can't parse as a real PDF it silently falls back to reading the raw bytes as text),
    # so it only gets to replace pypdf's text, never to decide on its own whether this was a real PDF.
    from pypdf import PdfReader
    pages = [(pg.extract_text() or "").strip() for pg in PdfReader(str(p)).pages]
    text = _markitdown(p) or "\n\n".join(t for t in pages if t)
    if not text: raise ValueError(f"{p.name}: no text found. It may be a scanned image: export it again as a text PDF or Word file.")
    return re.sub(r"[ \t]+\n", "\n", text)

def _docx(p):
    # Not MarkItDown here: it renders Word's Title style as plain text (no #) and List Bullet as "* " not "- ",
    # which breaks exact-format checks elsewhere (test_setup.py) and loses structure MarkItDown can't see back.
    # This hand-rolled extractor already reads styles directly, so it has nothing to gain from MarkItDown.
    import docx
    d, out = docx.Document(str(p)), []
    for para in d.paragraphs:
        t, style = para.text.strip(), (para.style.name or "").lower()
        if not t: continue
        m = re.match(r"(heading|titre)\s*(\d)", style)
        if style == "title": out.append(f"# {t}")
        elif m: out.append("#" * min(int(m.group(2)) + 1, 4) + " " + t)
        elif "list" in style or "liste" in style: out.append(f"- {t}")
        else: out.append(t)
    for table in d.tables:                              # CV layouts often sit in tables
        for row in table.rows:
            cells = list(dict.fromkeys(c.text.strip() for c in row.cells if c.text.strip()))
            if cells: out.append(" | ".join(cells))
    text = "\n\n".join(out).strip()
    if not text: raise ValueError(f"{p.name}: no text found in this Word file.")
    return text

def md_file(title, source, body):
    """One ingested document: a small header saying what it is and where it came from, then the content."""
    return f"# {title}\n\n> Source: {source}  \n> Ingested: {date.today().isoformat()}\n\n{body.strip()}\n"

def read_text(path):
    """A CV given on the command line (build-profile --cv): any supported file as markdown text."""
    return to_markdown(path)
