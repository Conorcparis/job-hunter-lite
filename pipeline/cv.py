"""Master CV -> matching text: the text every judge quote is verified against.
Two master formats are understood, anything else is used as it is:
- the Master CV Builder template (web/master_cv_builder_prompt.md, its "SHOW MASTER" output and the `build-master`
  command): only Part B is used, with placeholders ([ASK]) and the blocks that are not evidence removed. Part A
  (instructions to the AI) and Part C (rules) are never CV text, so a judge can never "quote" a rule as proof of experience;
- a multi-section master (EN + FR + addenda, see examples/master_cv_jane_doe_v1_0.md): cut to the English section plus
  the track index, without the tailoring-rule notes."""
import re
from pathlib import Path

ASK = re.compile(r"\[ASK[^\]]*\]")
B_HEAD = re.compile(r"^#{2,3}\s*B(\d+)\.", re.M)
NOT_EVIDENCE = {13, 15, 16}      # B13 non-claimable terms, B15 outstanding questions, B16 changelog: about the CV, not in it
TEMPLATE = Path(__file__).resolve().parent.parent / "web" / "master_cv_builder_prompt.md"


def is_template(cv):
    """True for a master in the Master CV Builder format (at least three '### B<n>.' headings)."""
    return len(B_HEAD.findall(cv or "")) >= 3


def unfilled(text):
    """How many [ASK] fields of the builder template are still open (0 for any other CV)."""
    return len(ASK.findall(text or ""))


def _no_ask(line):
    """A line without its [ASK] segments: "- Email: [ASK] | Phone: +33 6..." -> "- Phone: +33 6..." (the part that is real)."""
    return " | ".join(p for p in re.split(r"\s\|\s", line) if not ASK.search(p))


def _pristine():
    """Guidance lines of the blank template ("Bullets (outcome first...", "- [Result with number...]"): never CV text."""
    if not TEMPLATE.exists(): return set()
    lines = [l for l in TEMPLATE.read_text(encoding="utf-8").splitlines() if l.strip() and not l.lstrip().startswith(("|", "#"))]
    return {_no_ask(l).strip() for l in lines} - {""}


PRISTINE = _pristine()


def _drop_empty_tables(text):
    """A table that is only its header and separator row (nothing filled in) is removed."""
    lines, out, i = text.split("\n"), [], 0
    while i < len(lines):
        if lines[i].lstrip().startswith("|") and i + 1 < len(lines) and re.fullmatch(r"[\s|:\-]+", lines[i + 1]) \
                and not (i + 2 < len(lines) and lines[i + 2].lstrip().startswith("|")):
            i += 2; continue
        out.append(lines[i]); i += 1
    return "\n".join(out)


def _drop_placeholders(block):
    out = []
    for line in block.splitlines():
        if _no_ask(line).strip() in PRISTINE: continue
        if not ASK.search(line): out.append(line); continue
        if line.lstrip().startswith("|"):                                   # table row: blank the cell, keep the row
            row = ASK.sub("", line)
            if re.sub(r"[\s|\-:]", "", row): out.append(row)
            continue
        kept = _no_ask(line)                                                  # "- Email: [ASK] | Phone: +33 6..."
        if kept.strip(): out.append(kept)
    return "\n".join(out)


def template_part_b(cv):
    """Part B of a builder-format master, cleaned for matching; None for any other format."""
    heads = list(B_HEAD.finditer(cv))
    if len(heads) < 3: return None
    parts = []
    for i, m in enumerate(heads):
        if int(m.group(1)) in NOT_EVIDENCE: continue
        end = heads[i + 1].start() if i + 1 < len(heads) else len(cv)
        block = re.split(r"^#{1,2}\s*PART C\b|^---\s*$", cv[m.start():end], flags=re.M)[0]   # stop at Part C / the end rule
        block = re.sub(r"^(#{2,3} B\d+\.[^(\n]*?)\s*\(.*\)\s*$", r"\1", block, count=1, flags=re.M)   # template hint in the heading
        parts.append(_drop_empty_tables(_drop_placeholders(block)).strip())
    body = "\n\n".join(p for p in parts if p)
    body = re.sub(r"^#{2,3} B\d+\.[^\n]*(?:\n+|\Z)(?=#{2,3} B\d+\.|\Z)", "", body, flags=re.M)   # headings left with no content
    return re.sub(r"\n{3,}", "\n\n", body).strip()


def matching_text(cv):
    tpl = template_part_b(cv)
    if tpl is not None: return tpl
    m = re.search(r"^# SECTION 2\b", cv, re.M)
    if not m: return cv                                       # plain single CV: use as-is
    head = cv[:m.start()]
    head = "\n".join(l for l in head.splitlines() if not l.startswith(">"))   # drop usage/tailoring notes
    return re.sub(r"\n{3,}", "\n\n", head).strip()
