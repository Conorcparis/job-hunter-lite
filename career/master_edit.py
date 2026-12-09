"""Master CV box: add / update / rule. Every save writes a NEW version file next to the old one (v1_37 -> v1_38); the
old file is never touched. The app always reads the newest version, so hand edits outside the app work too.
A save runs the free code checks on the new text and returns warnings; it never blocks: the owner decides.
The daily matching text (state cv_text, English section) is only rebuilt on request (use_for_daily_matching)."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from asx import db
from . import gate, master as M


def _next_path(cur: Path) -> tuple[Path, str, str]:
    m = re.search(r"^(.*_v)(\d+)_(\d+)\.md$", cur.name)
    major, minor = int(m.group(2)), int(m.group(3))
    new = cur.with_name(f"{m.group(1)}{major}_{minor + 1}.md")
    return new, f"{major}.{minor}", f"{major}.{minor + 1}"


def _bump_header(raw: str, old_v: str, new_v: str) -> str:
    today = date.today().strftime("%d/%m/%Y")
    return re.sub(r"(Version )" + re.escape(old_v) + r"( \| )\d{2}/\d{2}/\d{4}", rf"\g<1>{new_v}\g<2>{today}", raw, count=1)


def _write(raw: str, cur: Path, new: Path, summary: str) -> dict:
    if new.exists(): raise FileExistsError(f"{new.name} already exists; reload and try again")
    new.write_text(raw, encoding="utf-8")
    db.log_decision("career", f"master CV saved as {new.name}: {summary}")
    return {"path": str(new), "file": new.name, "previous": cur.name}


def _warnings(text: str) -> list[dict]:
    return [f.__dict__ for f in gate.check_rules(text, "cv")]


def add(title: str, text: str) -> dict:
    """New facts as a dated addendum, in the master's own style."""
    cur = M.latest_path(); new, old_v, new_v = _next_path(cur)
    raw = _bump_header(cur.read_text(encoding="utf-8"), old_v, new_v)
    today = date.today().strftime("%d/%m/%Y")
    tag = re.sub(r"[^A-Z0-9]+", "-", title.upper()).strip("-")[:40] or "NEW-FACTS"
    raw = raw.rstrip() + (f"\n\n---\n\n# ADDENDUM — SESSION {today} | Version {old_v} → {new_v}\n"
                          f"### Source: user-confirmed in the app (Master CV box)\n\n## [{tag}] {title.strip()} (user-confirmed {today})\n\n"
                          f"{text.strip()}\n")
    return _write(raw, cur, new, f"added [{tag}]") | {"warnings": _warnings(text)}


def blocks() -> list[dict]:
    """Searchable list of the master's blocks for the Update mode."""
    m = M.load()
    return [{"key": f"{i}", "tag": b.tag, "title": b.title, "level": b.level, "section": b.section, "text": b.text,
             "evidence": b.evidence} for i, b in enumerate(m.blocks) if b.text.strip(" -\n")]


def update(key: str, new_text: str) -> dict:
    """Replace the own text of one block (the lines between its heading and its first sub-heading)."""
    cur = M.latest_path(); m = M.load(cur); b = m.blocks[int(key)]
    lines = cur.read_text(encoding="utf-8").splitlines()
    heads = [i for i, l in enumerate(lines) if M.HEADING.match(l)]
    start = heads[int(key)]                             # blocks are parsed one per heading, in order (titles can repeat)
    if lines[start].lstrip("#").strip() != b.title: raise ValueError("the master changed on disk; reload and try again")
    end = next((i for i in heads if i > start), len(lines))
    keep_quotes = [l for l in lines[start + 1:end] if l.lstrip().startswith(">")]        # rule notes inside a block stay
    new, old_v, new_v = _next_path(cur)
    out = lines[:start + 1] + [""] + keep_quotes + new_text.strip().splitlines() + [""] + lines[end:]
    raw = _bump_header("\n".join(out) + "\n", old_v, new_v)
    raw = raw.rstrip() + f"\n\n---\n\n## CHANGELOG — v{old_v} → v{new_v} ({date.today().strftime('%d/%m/%Y')})\n- Updated block: {b.title} (in the app)\n"
    return _write(raw, cur, new, f"updated '{b.title}'") | {"warnings": _warnings(new_text)}


def add_rule(text: str) -> dict:
    """A standing rule in the master's preamble. It is enforced at once by the Jev rule check (career/verify_llm.py),
    which reads every standing rule; a rule that needs a word ban can also get a line in career/rules.json."""
    cur = M.latest_path(); new, old_v, new_v = _next_path(cur)
    lines = _bump_header(cur.read_text(encoding="utf-8"), old_v, new_v).splitlines()
    last = max((i for i, l in enumerate(lines) if l.lstrip().startswith(">") and "STANDING RULE" in l), default=None)
    rule = f"> - **STANDING RULE (user instruction, {date.today().strftime('%d/%m/%Y')}) — {text.strip()}**"
    lines.insert((last + 1) if last is not None else 2, rule)
    return _write("\n".join(lines) + "\n", cur, new, "added a standing rule")


def use_for_daily_matching() -> dict:
    """Rebuild the daily pipeline's matching text from the newest master (explicit, so daily scores never move by surprise).
    Changing cv_text changes judge inputs: affected jobs are re-judged on the next run."""
    from pipeline import cv as cvmod
    p = M.latest_path(); full = p.read_text(encoding="utf-8"); cv = cvmod.matching_text(full)
    db.set_state("cv_text", cv)
    db.set_state("cv_source", {"path": str(p.resolve()), "chars": len(full), "matching_chars": len(cv), "rule": cvmod.MATCHING_RULE})
    db.log_decision("daily_jobs", f"cv_text rebuilt from {p.name} (Master CV box)")
    return {"file": p.name, "matching_chars": len(cv)}
