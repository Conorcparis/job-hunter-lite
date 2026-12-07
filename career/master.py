"""Master CV parser (read-only on the .md). The master is the ground truth for every generated document.
It splits the newest master_cv_*_v<major>_<minor>.md into: contact header (EN/FR), standing rules, the Track Index,
[TAG] blocks, per-role experience, and EVIDENCE text. Sections that are not facts about the candidate (role intel on
other companies, salary estimates, hypotheses, changelogs, open questions, document logs) are kept OUT of the evidence,
so a generated CV can never reuse a fact about another company as if it were the candidate's.
Two formats: the Master CV Builder template (web/master_cv_builder_prompt.md; Part B = facts, Part C = rules, tracks in
B2 with P1/C1 blocks) and the multi-section format of examples/master_cv_jane_doe_v1_0.md. Both give the same fields.
Note: older blocks can break later standing rules; rules override evidence (see career/gate.py)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from asx import config
from pipeline import cv as cvmod

MASTER_GLOB = "master_cv_*_v*_*.md"
# headings whose content is NOT evidence about the candidate (matched case-insensitively on the heading line)
NOT_EVIDENCE = re.compile(
    r"ROLE-INTEL|Salary intelligence|hypothes|DOCUMENTS PRODUCED|OUTSTANDING QUESTIONS|CHANGELOG|DISCREPANCY|"
    r"Company snapshot|Partner programme|Market position|Customer-perception|Hiring-manager read|company intelligence|"
    r"QA CATCH|LAYOUT-OBSERVATIONS|PREFS-|Vocabulary note|ATS KEYWORD BANK|ATS-KEYWORDS|CV-FORMAT-STANDARD|"
    r"WORKING AGREEMENT|The posting|CORRECTIONS AND CONFLICTS|KEY CORRECTIONS|Interview defence notes|REMAINING HONEST GAPS|"
    r"Best-fit angle|RECRUITER-FEEDBACK|NARRATIVE ASSETS|NOTES|NOT EVIDENCE|"
    r"TRACK INDEX",                              # a table of CV tracks, not a fact
    re.I)
HEADING = re.compile(r"^(#{1,4})\s+(.*)$")
TAG = re.compile(r"\[([A-Z0-9][A-Z0-9+&\- ]*[A-Z0-9])\]")


@dataclass
class Block:
    tag: str | None
    title: str
    level: int
    section: str          # top-level "# ..." heading it sits under
    text: str
    evidence: bool


@dataclass
class Master:
    path: Path
    version: str
    raw: str
    rules: list[str] = field(default_factory=list)
    tracks: list[dict] = field(default_factory=list)          # {track, profile, comp}
    blocks: list[Block] = field(default_factory=list)
    contact: dict[str, str] = field(default_factory=dict)     # {"en": text, "fr": text}
    template: bool = False                                    # Master CV Builder format
    clean: str = ""                                           # builder format: Part B without [ASK], guidance and B13/B15/B16

    def block(self, tag: str) -> Block | None:
        return next((b for b in self.blocks if b.tag == tag), None)

    def evidence_text(self, lang: str = "en") -> str:
        """Facts usable in a document. EN: everything outside the French section; FR: everything (facts are the same,
        the French section supplies approved French wording)."""
        if self.template: return self.clean
        keep = [b for b in self.blocks if b.evidence and (lang == "fr" or not b.section.upper().startswith("SECTION 2"))]
        return "\n\n".join(f"{'#' * b.level} {b.title}\n{b.text}".strip() for b in keep)

    def experience(self, lang: str = "en") -> list[Block]:
        sec = "SECTION 2" if lang == "fr" else "SECTION 1"
        return [b for b in self.blocks if b.section.upper().startswith(sec) and b.level == 3 and not b.tag
                and b.parent_hint in ("PROFESSIONAL EXPERIENCE", "EXPÉRIENCE PROFESSIONNELLE (FR)")]

    def chunks(self, lang: str = "en", max_bytes: int = 24000) -> list[str]:
        """Evidence split on block boundaries into pieces small enough for one Jev request."""
        out, cur = [], ""
        pieces = ([p + "\n\n" for p in re.split(r"\n(?=#{2,4} )", self.clean) if p.strip()] if self.template else
                  [f"{'#' * b.level} {b.title}\n{b.text}".strip() + "\n\n"
                   for b in self.blocks if b.evidence and (lang == "fr" or not b.section.upper().startswith("SECTION 2"))])
        for piece in pieces:
            if cur and len((cur + piece).encode("utf-8")) > max_bytes:
                out.append(cur); cur = ""
            cur += piece[: max_bytes]
        return out + ([cur] if cur else [])


def _version(p: Path) -> tuple[int, int]:
    m = re.search(r"_v(\d+)_(\d+)\.md$", p.name)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def master_dir() -> Path:
    cfg = config.load_config()
    return Path(cfg.get("career", {}).get("master_dir") or config.ROOT / "cv")       # Lite: your master CV lives in <app>/cv/


def latest_path(directory: Path | None = None) -> Path:
    files = sorted((directory or master_dir()).glob(MASTER_GLOB), key=_version)
    if not files: raise FileNotFoundError(f"no {MASTER_GLOB} in {directory or master_dir()}")
    return files[-1]


_cache: dict[str, tuple[float, Master]] = {}


def load(path: Path | None = None) -> Master:
    """Parse the newest master (or `path`). Cached by file modification time, so hand edits are picked up."""
    p = Path(path) if path else latest_path()
    mt = p.stat().st_mtime
    if str(p) in _cache and _cache[str(p)][0] == mt: return _cache[str(p)][1]
    m = parse(p.read_text(encoding="utf-8"), p)
    _cache[str(p)] = (mt, m)
    return m


def parse(raw: str, path: Path) -> Master:
    v = _version(path)
    m = Master(path=path, version=f"{v[0]}.{v[1]}", raw=raw)
    lines = raw.splitlines()
    m.rules = [re.sub(r"^>\s*-?\s*", "", l).strip() for l in lines
               if l.lstrip().startswith(">") and re.search(r"STANDING RULE|KEYWORD RULE", l)]
    # Track Index table
    in_idx = False
    for l in lines:
        if l.startswith("## TRACK INDEX"): in_idx = True; continue
        if in_idx and l.startswith("#"): break
        if in_idx and l.startswith("|") and not re.match(r"\|\s*-", l) and "Profile Block" not in l:
            cells = [c.strip() for c in l.strip("|").split("|")]
            if len(cells) >= 3: m.tracks.append({"track": cells[0], "profile": cells[1], "comp": cells[2]})
    # blocks: every heading starts one; its text runs to the next heading of the same or a higher level
    heads = [(i, len(h.group(1)), h.group(2).strip()) for i, l in enumerate(lines) if (h := HEADING.match(l))]
    section, parents = "PREAMBLE", {}
    for n, (i, lvl, title) in enumerate(heads):
        if lvl == 1: section = re.sub(r"\s*[—-].*$", "", title).strip() if title.upper().startswith("SECTION") else title
        parents = {k: v for k, v in parents.items() if k < lvl}       # a new heading closes every deeper one
        parents[lvl] = title
        end = next((j for j, l2, _ in heads[n + 1:] if l2 <= lvl), len(lines))
        nxt = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        own = "\n".join(x for x in lines[i + 1:nxt] if not x.lstrip().startswith(">")).strip()      # text before the first child
        tag = (TAG.search(title) or [None, None])[1] if TAG.search(title) else None
        excluded = bool(NOT_EVIDENCE.search(title)) or any(NOT_EVIDENCE.search(parents.get(k, "")) for k in range(1, lvl))
        b = Block(tag=tag, title=title, level=lvl, section=section, text=own,
                  evidence=not excluded and section != "PREAMBLE" and bool(own.strip(" -\n")))
        b.parent_hint = parents.get(lvl - 1, "")
        b.span_end = end
        m.blocks.append(b)
        if title in ("HEADER", "EN-TÊTE"): m.contact["en" if title == "HEADER" else "fr"] = own.strip(" -\n")
    if cvmod.is_template(raw): _template(m, raw)
    return m


# ---------------------------------------------------------------- Master CV Builder format
B_TITLE = re.compile(r"^B(\d+)\.")
PART_C = re.compile(r"^#{1,2}\s*PART C\b", re.M)
TRACK_BLOCK = re.compile(r"^\*\*([PC]\d+)\s*[—–-]\s*([^*\n]+)\*\*\s*$", re.M)
MAX_RULES = 40


def _section(raw: str, label: str) -> str:
    """Own text of the template block '### B<n>. ...' (up to the next heading of level 1-3)."""
    m = re.search(rf"^#{{2,3}}\s*{re.escape(label)}\.[^\n]*\n(.*?)(?=^#{{1,3}}\s|\Z)", raw, re.M | re.S)
    return m.group(1) if m else ""


def _template_header(raw: str) -> str:
    """B1 Header -> the name first, then the contact lines (city, e-mail | phone | links). [ASK] parts are dropped."""
    name, lines = "", []
    for line in _section(raw, "B1").splitlines():
        line = cvmod._no_ask(line).strip().lstrip("-* ").strip()
        if not line: continue
        k, sep, v = line.partition(":")
        key = k.strip().lower()
        if sep and key == "name": name = v.strip(); continue
        if sep and key.startswith("languages"): continue
        lines.append(v.strip() if sep and key.startswith("city") else line)
    if not name:                       # the build-master output starts with "# <Full name>"
        name = next((h.group(1).strip() for h in re.finditer(r"^#\s+(.+)$", raw, re.M)
                     if not re.search(r"MASTER CV|PART [ABC]|SECTION", h.group(1), re.I)), "")
        if cvmod.ASK.search(name) or name.startswith("<"): name = ""
    return "\n".join([name.replace("*", "").strip()] + [l.replace("**", "") for l in lines]).strip()


def _template_tracks(raw: str) -> list[dict]:
    out = []
    for line in _section(raw, "B2").splitlines():
        if not line.lstrip().startswith("|") or re.fullmatch(r"[\s|:\-]+", line) or cvmod.ASK.search(line): continue
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if not c or c[0].lower() in ("track", ""): continue
        c += [""] * (4 - len(c))
        out.append({"track": c[0], "headline": c[1], "profile": c[2] or c[0], "comp": c[3]})
    return out[:12] or [{"track": "General", "headline": "", "profile": "GENERAL", "comp": ""}]


def _template_rules(raw: str) -> list[str]:
    """Part C rules (C1 starter rules, C2 personal rules table), plus any line marked STANDING RULE elsewhere."""
    rules = []
    m = PART_C.search(raw)
    if m:
        for line in raw[m.end():].splitlines():
            t = line.strip()
            if re.match(r"^(-|\*|\d+[.)])\s+", t) and not cvmod.ASK.search(t):
                rules.append(re.sub(r"^(-|\*|\d+[.)])\s+", "", t))
            elif t.startswith("|") and not re.fullmatch(r"[\s|:\-]+", t):          # C2: | Date | Rule | Source |
                c = [x.strip() for x in t.strip("|").split("|")]
                if len(c) >= 2 and c[1] and c[1].lower() != "rule": rules.append(c[1])
    rules += [re.sub(r"^>\s*-?\s*", "", l).strip() for l in raw.splitlines() if "STANDING RULE" in l.upper() and not PART_C.match(l)]
    seen, out = set(), []
    for r in rules:
        r = r.replace("**", "").strip()[:600]
        if r and r.lower() not in seen: seen.add(r.lower()); out.append(r)
    return out[:MAX_RULES]


def _template(m: Master, raw: str) -> None:
    m.template, m.clean = True, cvmod.matching_text(raw)
    cur = None                                                 # the B<n> section a block sits in
    for b in m.blocks:
        hit = B_TITLE.match(b.title)
        if hit: cur = int(hit.group(1))
        elif b.level <= 2: cur = None                          # "## PART C", "## PART A", ...
        text = cvmod._drop_placeholders(b.text).strip(" -\n")
        b.evidence = cur is not None and cur not in cvmod.NOT_EVIDENCE and bool(text)
    for label in ("B3", "B4"):                                 # the P1/C1 blocks named in the B2 track index
        sec = _section(raw, label)
        heads = list(TRACK_BLOCK.finditer(sec))
        for i, h in enumerate(heads):
            body = sec[h.end(): heads[i + 1].start() if i + 1 < len(heads) else len(sec)].strip()
            if body and not cvmod.ASK.fullmatch(body):
                blk = Block(tag=h.group(1), title=f"{h.group(1)} — {h.group(2).strip()}", level=4,
                            section="PART B", text=body, evidence=True)
                blk.parent_hint, blk.span_end = label, 0
                m.blocks.append(blk)
    m.rules, m.tracks = _template_rules(raw), _template_tracks(raw)
    m.contact = {"en": _template_header(raw)}


def issues(m: Master) -> list[str]:
    """Things worth flagging to the owner (never auto-fixed)."""
    out = []
    if m.template:
        ask = cvmod.unfilled(m.raw)
        if ask: out.append(f"{ask} field{'s' if ask != 1 else ''} of your master CV still say [ASK]: they are left out of every document")
        if len(m.clean) < 200: out.append("your master CV is almost empty: fill it with the Master CV Builder or `build-master`")
        if not (m.contact.get("en") or "").split("\n")[0].strip(): out.append("no name in B1 Header")
        return out
    first = m.raw.splitlines()[0] if m.raw else ""
    if first and not first.startswith("#"): out.append(f"first line looks corrupted: {first[:40]!r}")
    tags = {b.tag for b in m.blocks if b.tag}
    for t in m.tracks:
        for k in ("profile", "comp"):
            if t[k] not in tags: out.append(f"Track Index '{t['track']}' points to [{t[k]}], which has no block")
    return out
