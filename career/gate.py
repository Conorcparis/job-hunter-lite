"""Verification gate for generated documents. Layer 1 (this file, code, free, must pass):
  - every number in the text appears in the master's evidence (EN + FR facts; not role intel, salaries or hypotheses);
  - every evidence_quote is verbatim in the master (pipeline/verify.py normalisation);
  - the standing rules in career/rules.json (banned wording, conditional rules, max counts).
Rules OVERRIDE evidence: older master blocks still contain wording later rules ban (named retailers, "3 warehouses"...).
  - CVs: the layout rules of master v1.39 (check_cv_layout: one title line, PROFILE | ROLE FIT first, facts stated once).
Rules with a "lang" list apply to documents in that language only. Layer 2 (Jev claim support + rule lint) is added by
career/verify_llm.py; deepeval is off."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from pipeline.verify import norm
from . import master as M

RULES_PATH = Path(__file__).with_name("rules.json")
NUM = re.compile(r"(?<![\w.])\d{1,3}(?:[   ,.]\d{3})+(?![\d])|\d+(?:[.,]\d+)?")


@dataclass
class Finding:
    level: str            # fail | warn
    check: str            # number | rule:<id> | quote
    text: str             # the offending snippet
    why: str


@dataclass
class GateResult:
    findings: list[Finding] = field(default_factory=list)

    @property
    def status(self) -> str:
        return "fail" if any(f.level == "fail" for f in self.findings) else ("warn" if self.findings else "pass")

    def as_dict(self) -> dict:
        return {"status": self.status, "findings": [f.__dict__ for f in self.findings]}


def numbers(text: str) -> set[str]:
    """Numeric tokens, normalised: '30 000' / '30,000' -> '30000'; '2,5' -> '2.5'; '14 M€' -> '14'."""
    out = set()
    for raw in NUM.findall(text or ""):
        if re.fullmatch(r"\d{1,3}(?:[   ,.]\d{3})+", raw): out.add(re.sub(r"\D", "", raw))
        else: out.add(raw.replace(",", "."))
    return out


def _snippet(text: str, start: int, end: int, pad: int = 50) -> str:
    return re.sub(r"\s+", " ", text[max(0, start - pad): end + pad]).strip()


def load_rules() -> list[dict]:
    return json.loads(RULES_PATH.read_text(encoding="utf-8"))["rules"]


FR_WORDS = re.compile(r"\b(le|la|les|des|et|pour|vous|nous|une|dans|avec|sur|est|du|au)\b", re.I)
EN_WORDS = re.compile(r"\b(the|and|for|you|we|with|our|is|are|this|in|to|of)\b", re.I)


def language_of(text: str) -> str:
    """'fr' or 'en' from common words (for callers that don't pass the document's language, e.g. GTM)."""
    t = (text or "")[:6000]
    return "fr" if len(FR_WORDS.findall(t)) > len(EN_WORDS.findall(t)) else "en"


def check_rules(text: str, kind: str, job_text: str = "", lang: str | None = None) -> list[Finding]:
    """`lang` (en / fr): rules with a "lang" list only apply to documents in those languages (detected when not given)."""
    out, doc_lang = [], None
    for r in load_rules():
        if kind not in r.get("applies", [kind]): continue
        if r.get("lang"):
            doc_lang = doc_lang or lang or language_of(text)
            if doc_lang not in r["lang"]: continue
        if r.get("unless_job") and re.search(r["unless_job"], job_text or "", re.I): continue
        if r.get("unless_text") and re.search(r["unless_text"], text, re.I): continue
        hits = list(re.finditer(r["pattern"], text, re.I))
        limit = r.get("max_count", 0)
        if len(hits) > limit:
            for h in hits[limit:] if limit else hits:
                out.append(Finding(r["level"], f"rule:{r['id']}", _snippet(text, h.start(), h.end()), f"{r['why']} ({r['source']})"))
    return out


def check_numbers(text: str, evidence: str) -> list[Finding]:
    have, out, seen = numbers(evidence), [], set()
    for mt in NUM.finditer(text):
        if re.search(r"Bac\s*\+\s*$", text[max(0, mt.start() - 6): mt.start()], re.I): continue   # degree level, not a claim
        n = numbers(mt.group(0))
        if not n or n <= have: continue
        key = mt.group(0)
        if key in seen: continue
        seen.add(key)
        out.append(Finding("fail", "number", _snippet(text, mt.start(), mt.end()),
                           f"'{key}' does not appear anywhere in the master's facts"))
    return out


def check_quotes(quotes: list[str], evidence: str) -> list[Finding]:
    ev, out = norm(evidence), []
    for q in quotes:
        parts = [p.strip(" .,;") for p in re.split(r"\.\.\.|…", norm(q)) if p.strip(" .,;")]
        if not parts or not all(p in ev for p in parts):
            out.append(Finding("fail", "quote", q[:160], "evidence quote is not verbatim in the master"))
    return out


# ---------------------------------------------------------------- CV layout rules (STANDING RULE 23/10/2026, master v1.39)
ROLE_FIT = re.compile(r"^\s*(PROFILE\s*\|\s*ROLE\s+FIT|PROFIL\s*\|\s*(AD[ÉE]QUATION(\s+AU\s+POSTE)?|ROLE\s+FIT))\s*$", re.I)
CONTACT = re.compile(r"@|https?://|www\.|linkedin|github|\+\d|\b\d{2}[ .]\d{2}[ .]\d{2}[ .]\d{2}\b", re.I)
YEAR = re.compile(r"^(19|20)\d\d$")
NAMED = re.compile(r"\b[A-Za-z]+\d+[A-Za-z]+\b|\bBig\s?4\b", re.I)    # B2B, B2C, Big 4: digits in names, not metrics
STOP = {"the", "and", "for", "with", "from", "into", "les", "des", "pour", "avec", "dans", "une", "sur", "par", "aux", "est", "that", "this"}


def cv_parts(text: str, cv: dict | None = None) -> dict | None:
    """The parts the layout rules need. Structured content (Build): headline / profile / bullets; the renderer always writes
    the PROFILE | ROLE FIT heading first. Markdown (Claude Desktop): '# Name', header lines, the first '## ' section."""
    if cv:
        bullets = [b["text"] for e in cv.get("experience") or [] for b in (e.get("bullets") or []) + [x for g in e.get("groups") or [] for x in g["bullets"]]]
        return {"title_lines": [l for l in str(cv.get("headline", "")).splitlines() if l.strip()], "heading": "PROFILE | ROLE FIT",
                "opening": list(cv.get("profile") or []), "bullets": bullets}
    lines = (text or "").splitlines()
    if not any(l.startswith("# ") for l in lines) or not any(l.startswith("## ") for l in lines): return None     # not a CV layout
    name = next(i for i, l in enumerate(lines) if l.startswith("# "))
    secs = [i for i, l in enumerate(lines) if l.startswith("## ")]
    first = next((i for i in secs if i > name), len(lines))
    header = [l.strip() for l in lines[name + 1:first] if l.strip() and l.strip() not in ("---", "***")]
    nxt = next((i for i in secs if i > first), len(lines))
    exp = [l for l in lines[nxt:] if re.match(r"^\s*[-*•]\s+", l)]
    return {"title_lines": [l for l in header if not CONTACT.search(l)], "heading": lines[first][3:].strip().strip("*") if first < len(lines) else "",
            "opening": [l.strip() for l in lines[first + 1:nxt] if l.strip()], "bullets": [re.sub(r"^\s*[-*•]\s+", "", l) for l in exp]}


def _words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-zà-ÿ0-9€%+]{3,}", norm(s)) if w not in STOP}


def check_cv_layout(text: str, cv: dict | None = None) -> list[Finding]:
    p, out, src = cv_parts(text, cv), [], "STANDING RULE 23/10/2026"
    if not p: return out
    t = p["title_lines"]
    if len(t) != 1:
        out.append(Finding("fail", "layout:header", " / ".join(t)[:200],
                           f"Exactly ONE title line under the name (pipe-separated); found {len(t)} non-contact header lines ({src})"))
    for line in t[:1]:
        if "|" not in line: out.append(Finding("warn", "layout:header", line[:200], f"The title line should be pipe-separated, e.g. 'Head of Sales | B2B SaaS | Go-to-market' ({src})"))
        if re.search(r"\d", NAMED.sub("", line)): out.append(Finding("fail", "layout:header", line[:200], f"No metrics in the header: numbers belong in PROFILE | ROLE FIT or the bullets ({src})"))
    if not ROLE_FIT.match(p["heading"] or ""):
        out.append(Finding("fail", "layout:role_fit", (p["heading"] or "(none)")[:200],
                           f"The CV must open with 'PROFILE | ROLE FIT' ('PROFIL | ADÉQUATION AU POSTE' in French) ({src})"))
    if len(p["opening"]) > 3:
        out.append(Finding("warn", "layout:role_fit", p["opening"][3][:200], f"PROFILE | ROLE FIT: at most 3 opening paragraphs ({src})"))
    # facts said in the opening must not be repeated in the experience bullets: same number, or a near-duplicate sentence
    opening = " ".join(p["opening"]); nums = {n for n in numbers(NAMED.sub(" ", opening)) if not YEAR.match(n)}
    for b in p["bullets"]:
        same = sorted(nums & {n for n in numbers(NAMED.sub(" ", b)) if not YEAR.match(n)})
        if same: out.append(Finding("warn", "layout:repeat", b[:200], f"Repeats {', '.join(same)} already stated in PROFILE | ROLE FIT: state a fact once ({src})")); continue
        bw = _words(b)
        for sent in re.split(r"(?<=[.;!?])\s+", opening):
            sw = _words(sent)
            if len(bw) >= 5 and len(sw) >= 5 and len(bw & sw) / len(bw | sw) >= 0.5:
                out.append(Finding("warn", "layout:repeat", b[:200], f"Near-duplicate of the ROLE FIT sentence '{sent[:90]}…' ({src})")); break
    return out


def run(text: str, kind: str, job_text: str = "", quotes: list[str] | None = None, master: M.Master | None = None,
        lang: str | None = None, cv: dict | None = None) -> GateResult:
    """`lang` scopes language-specific rules (detected when None); `cv` = structured CV content for the layout rules
    (a Markdown CV is parsed from `text`; a plain-text CV without '# ' / '## ' lines gets no layout check)."""
    m = master or M.load()
    evidence = m.evidence_text("fr")                     # all facts (EN + FR wording)
    res = GateResult()
    res.findings += check_rules(text, kind, job_text, lang)
    if kind == "cv": res.findings += check_cv_layout(text, cv)
    # a letter or a quote may repeat numbers the ad / brief itself states (days per week, the client's TJM, team size);
    # a CV may not: every number on a CV is a claim about the candidate
    res.findings += check_numbers(text, evidence + ("\n" + job_text if kind in ("cover_letter", "quote") else ""))
    res.findings += check_quotes(quotes or [], evidence)
    return res
