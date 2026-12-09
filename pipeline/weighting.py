"""What matters most in a posting, and how that moves the score (Job Hunter Lite 2.1, ported from the full product's weighting).

A posting never says which requirement is key, so job_struct tags each one from the posting's own words:
  gate  - a hard screen a recruiter filters on (a stated number of years, a licence or degree, "must", "required", a language level)
  core  - central to the daily work (the default)
  nice  - "a plus", "ideally", "bonus"
Weights gate 3, core 2, nice 0.5; credit met 1, partial 0.5, missing 0. A met or partial verdict whose quote is NOT found in the CV
counts as missing. The judge's score may not exceed 3 + 7 x (weighted coverage); a missing gate caps it at 5, a gate only partly
shown at 6.5. Style traits (EQ, culture) are never a gate: a CV cannot show them. Pure arithmetic, no AI call.
Copyright (c) 2026 Conor Corcoran (HI AI Design). Apache License 2.0: see LICENSE."""
import re

TIERS = ("gate", "core", "nice")
WEIGHT = {"gate": 3.0, "core": 2.0, "nice": 0.5}
CREDIT = {"met": 1.0, "partial": 0.5, "missing": 0.0}
GATE_MISSING_CAP, GATE_PARTIAL_CAP = 5.0, 6.5
FUNCTION_CAP = {"different": 4.0, "adjacent": 7.0}      # the judge's function_fit: is the job's core work something the person has done?
MAX_REQS, MAX_NICE, MAX_GATES = 12, 3, 3
HARD = re.compile(r"\d|\b(must|required|mandatory|essential|minimum|degree|bachelor|master|msc|mba|licen[cs]e|certified|certification|"
                  r"fluent|native)\b|diplôme|obligatoire|exigé|indispensable|bilingue", re.I)
SOFT = re.compile(r"\b(eq|emotional|communication|leadership style|culture|personality|team player|attitude|passion|supportive|"
                  r"curious|curiosity|autonom\w*|rigou?r\w*|savoir[- ]être)\b", re.I)


def key(text): return re.sub(r"\s+", " ", (text or "").lower()).strip()[:160]


def plan(struct):
    """The requirements to judge, each {text, tier, cue}. Older saved jobs only have must_haves / nice_to_haves: those are core / nice."""
    out, seen = [], set()
    def add(text, tier, cue=""):
        text = (text or "").strip()
        if not text or key(text) in seen: return
        seen.add(key(text))
        if tier not in TIERS: tier = "core"
        if tier == "gate" and SOFT.search(text): tier = "core"
        out.append({"text": text, "tier": tier, "cue": (cue or "")[:140]})
    for r in struct.get("requirements") or []: add(r.get("text"), r.get("tier"), r.get("cue"))
    for t in struct.get("must_haves") or []: add(t, "core")
    for t in struct.get("nice_to_haves") or []: add(t, "nice")
    for r in out:                                   # a heading such as "You have" is not a hard screen: it needs a number, a credential or a must-word
        if r["tier"] == "gate" and not HARD.search(r["text"] + " " + r["cue"]): r["tier"] = "core"
    gates = [r for r in out if r["tier"] == "gate"]
    for r in sorted(gates, key=lambda r: (not re.search(r"\d", r["text"]), gates.index(r)))[MAX_GATES:]: r["tier"] = "core"
    firm = [r for r in out if r["tier"] != "nice"][: MAX_REQS - MAX_NICE]
    return firm + [r for r in out if r["tier"] == "nice"][:MAX_NICE]


def tag(judgement, reqs_plan):
    """Puts each plan item's tier on the judge's answer (matched by text, else by position)."""
    by_text = {key(p["text"]): p for p in reqs_plan}
    same = len(judgement.get("requirements") or []) == len(reqs_plan)
    for i, r in enumerate(judgement.get("requirements") or []):
        p = by_text.get(key(r.get("requirement"))) or (reqs_plan[i] if same else None) or {"tier": "core", "cue": ""}
        r["tier"], r["cue"] = p["tier"], p.get("cue", "")
        if r["tier"] == "gate" and SOFT.search(r.get("requirement") or ""): r["tier"] = "core"
    return judgement


def _counted(r):
    """The verdict that counts: a met/partial whose quote is not in the CV is worth nothing."""
    return "missing" if r.get("verified") is False else r["verdict"]


def finish(judgement):
    """Scores a verified, tagged judgement: sets coverage, cap, cap_reason and judge_adj (and a better gap). Safe to run again."""
    reqs = judgement.get("requirements") or []
    for r in reqs: r.setdefault("tier", "core")
    tot = sum(WEIGHT[r["tier"]] for r in reqs)
    cov = (sum(WEIGHT[r["tier"]] * CREDIT[_counted(r)] for r in reqs) / tot) if tot else 1.0
    base = max(0.0, float(judgement["overall_score"]) - 1.0 * judgement.get("unverified", 0))
    caps, why = [3 + 7 * cov if reqs else 10.0], ""
    gates = [r for r in reqs if r["tier"] == "gate"]
    miss = [r for r in gates if _counted(r) == "missing"]; part = [r for r in gates if _counted(r) == "partial"]
    if miss: caps.append(GATE_MISSING_CAP); why = f"Capped at {GATE_MISSING_CAP:g}: a must-have is missing - {miss[0]['requirement'][:120]}"
    elif part: caps.append(GATE_PARTIAL_CAP); why = f"Capped at {GATE_PARTIAL_CAP:g}: a must-have is only partly shown - {part[0]['requirement'][:120]}"
    ff = judgement.get("function_fit")
    if ff in FUNCTION_CAP and FUNCTION_CAP[ff] < min(caps):           # 9 Dec 2026: a finance due-diligence job scored like a sales-leadership one
        caps.append(FUNCTION_CAP[ff])
        why = f"Capped at {FUNCTION_CAP[ff]:g}: " + ("the job is another profession" if ff == "different" else "the job's main work is next to yours, not yours")
    cap = min(caps)
    if cap < base and not why: why = f"Limited to {cap:.1f} by how much of the weighted requirements the CV covers ({round(cov * 100)}%)"
    judgement.update(coverage=round(cov, 2), cap=round(cap, 2), cap_reason=why if cap < base else "", judge_base=round(base, 2),
                     judge_adj=round(min(base, cap), 2))
    def lost(r): return WEIGHT[r["tier"]] * (1 - CREDIT[_counted(r)])
    open_ = [r for r in reqs if _counted(r) != "met"]
    pick = sorted([r for r in open_ if not SOFT.search(r["requirement"])] or open_, key=lambda r: -lost(r))
    if pick: judgement["gap"] = pick[0]["requirement"][:200]
    elif reqs: judgement["gap"] = "none"
    return judgement


def judge_job(run_skill, job_ctx, j, cv_text, profile, wf, step):
    """One job through the judge: the posting's requirements with their tiers, the candidate's evidence (all of it when it fits, else
    the passages that bear on these requirements), every quote checked against ALL the evidence, then weighted and capped."""
    from pipeline import verify, wiki
    reqs = plan(j["struct"])
    texts = [r["text"] for r in reqs]
    ctx = job_ctx({"cv_text": wiki.judge_text(cv_text, texts), "profile": profile, "must_haves": texts}, j)
    return finish(tag(verify.verify_judgement(run_skill("judge", ctx, workflow=wf, step=step), cv_text), reqs))
