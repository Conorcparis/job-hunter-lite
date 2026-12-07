"""The candidate facts sheet Jev reads (it cannot read the 38K-token master: its window is 32K).
Built by code from the master CV's experience section (titles, dates, descriptors) and career/jev_facts.json (criteria and facts the owner
confirmed, each with a source). All numbers (tenure, years per domain, career years) are COMPUTED here, never by Jev.
Nothing is invented: a fact is either parsed from the master, copied from jev_facts.json, or absent."""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from asx import db
from . import master as M

PATH = Path(__file__).with_name("jev_facts.json")
MON = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
ROLE = re.compile(r"^### (?P<head>[^\n]+)\n\*\*(?P<place>[^|\n]*)\|\s*(?P<dates>[^*\n]+?)\*\*\n(?:\*(?P<desc>[^\n]*)\*)?", re.M)
RANGE = re.compile(r"(?P<a>[A-Za-z]{3})[a-z]*\.?\s+(?P<ay>\d{4})\s*[–-]\s*(?:(?P<b>[A-Za-z]{3})[a-z]*\.?\s+(?P<by>\d{4})|(?P<now>Present|Current))", re.I)
YEARS = re.compile(r"(?P<ay>\d{4})\s*[–-]\s*(?:(?P<by>\d{4})|(?P<now>Present))", re.I)


def _ym(y: int, mo: int) -> int: return y * 12 + mo - 1


def _span(dates: str, today: date) -> tuple[int, int] | None:
    m = RANGE.search(dates)
    if m:
        a = _ym(int(m["ay"]), MON.get(m["a"].lower(), 1))
        b = _ym(today.year, today.month) if m["now"] else _ym(int(m["by"]), MON.get((m["b"] or "dec").lower(), 12))
        return a, b
    m = YEARS.search(dates)
    if m:
        return _ym(int(m["ay"]), 1), (_ym(today.year, today.month) if m["now"] else _ym(int(m["by"]), 12))
    return None


def _union_months(spans: list[tuple[int, int]]) -> int:
    tot, end = 0, None
    for a, b in sorted(spans):
        if end is None or a > end: tot += b - a; end = b
        elif b > end: tot += b - end; end = b
    return tot


# Master CV Builder format (B6): "**Title — Employer**" then "Location | 03/2021 – Present | Employment type: ..." then context
ROLE_TPL = re.compile(r"^\*\*(?P<head>[^*\n]+?)\s+[—–]\s+(?P<place>[^*\n]+)\*\*[ \t]*\n[^|\n]*\|\s*(?P<dates>[^|\n]+)(?:\|[^\n]*)?\n"
                      r"(?:One-line context[^:\n]*:\s*(?P<desc>[^\n]*))?", re.M)
MMYYYY = re.compile(r"(?P<am>\d{1,2})/(?P<ay>\d{4})\s*[–-]\s*(?:(?P<bm>\d{1,2})/(?P<by>\d{4})|(?P<now>Present|Current|aujourd'hui))", re.I)


def _span_tpl(dates: str, today: date) -> tuple[int, int] | None:
    m = MMYYYY.search(dates)
    if not m: return _span(dates, today)
    a = _ym(int(m["ay"]), int(m["am"]))
    return a, (_ym(today.year, today.month) if m["now"] else _ym(int(m["by"]), int(m["bm"])))


def roles(m: M.Master, today: date) -> list[dict]:
    en = m.raw.split("# SECTION 2")[0]
    cfg = json.loads(PATH.read_text(encoding="utf-8"))
    out = []
    if m.template:
        b6 = M._section(m.raw, "B6")
        for r in ROLE_TPL.finditer(b6):
            sp = _span_tpl(r["dates"], today)
            if not sp: continue
            txt = f"{r['head']} {r['desc'] or ''}".lower()
            out.append({"title": r["head"].strip(), "place": r["place"].strip(), "dates": r["dates"].strip(), "span": sp,
                        "months": sp[1] - sp[0], "descriptor": (r["desc"] or "").strip(),
                        "domains": [d for d, kws in cfg["domains"].items() if any(k in txt for k in kws)]})
        return out
    exp = en[en.find("## PROFESSIONAL EXPERIENCE"):]
    exp = exp.split("## KEY ACHIEVEMENTS")[0]
    for r in ROLE.finditer(exp):
        sp = _span(r["dates"], today)
        if not sp: continue
        txt = f"{r['head']} {r['desc'] or ''}".lower()
        out.append({"title": r["head"].strip(), "place": r["place"].strip(), "dates": r["dates"].strip(), "span": sp,
                    "months": sp[1] - sp[0], "descriptor": (r["desc"] or "").strip(),
                    "domains": [d for d, kws in cfg["domains"].items() if any(k in txt for k in kws)]})
    return out


def build(today: date | None = None) -> dict:
    today = today or date.today(); m = M.load(); cfg = json.loads(PATH.read_text(encoding="utf-8")); p = db.get_state("profile") or {}
    rs = roles(m, today)
    dom = {d: round(_union_months([r["span"] for r in rs if d in r["domains"]]) / 12, 1) for d in cfg["domains"]}
    yrs = lambda name: next((s["years"] for s in p.get("skills", []) if s["name"].lower() == name.lower()), None)
    lines = ["CANDIDATE FACTS (computed by code from the master CV and the owner's confirmed criteria; sources named)", ""]
    lines += [f"Total career: {p.get('years_experience')} years. Seniority: {p.get('seniority')}. Languages: {', '.join(f"{x['language']} ({x['level']})" for x in p.get('languages', []))}.",
              f"Target locations: {', '.join(p.get('locations', []))}.", "", "TARGET ROLES: " + "; ".join(p.get("target_roles", [])), "",
              "EXPERIENCE (title | place | dates | months | domains):"]
    lines += [f"- {r['title']} | {r['place']} | {r['dates']} | {r['months']} months | {', '.join(r['domains']) or 'general'} | {r['descriptor'][:140]}" for r in rs]
    lines += ["", "YEARS BY DOMAIN (union of role dates, computed): " + "; ".join(f"{d.replace('_', ' ')} {y} years" for d, y in dom.items()),
              "SKILL YEARS (profile): " + "; ".join(f"{s['name']} {s['years']}" for s in p.get("skills", []) if s.get("years")), "",
              "PROVEN (master CV facts):"] + [f"- {x['fact']} [{x['source']}]" for x in cfg["proven"]]
    lines += ["", "NOT EVIDENCED IN THE MASTER (the candidate cannot claim these):"] + [f"- {x['item']}" for x in cfg["not_evidenced"]]
    c = cfg["criteria"]
    lines += ["", "CANDIDATE CRITERIA (stated by the owner):", "Wanted industries: " + "; ".join(c["wanted_industries"]),
              "Avoided industries: " + "; ".join(c["avoided_industries"]), "Level floor: " + c["level_floor"], "Home area: " + (c.get("home_area") or "not stated"), "Below level: " + ", ".join(c["below_level"])]
    text = "\n".join(lines)
    return {"text": text, "tokens_est": len(text) // 4, "roles": rs, "domain_years": dom, "career_years": p.get("years_experience"),
            "saas_years": dom.get("saas_ai_software"), "profile": p, "criteria": c}
