"""Jev job matching for V2: typed questions about a job against the candidate facts sheet (career/jevfacts.py), mapped by CODE to the five
V2 sub-scores. Jev answers one narrow fact per question and never does arithmetic: 'how many years of SaaS does the posting ask' is a Jev
choice; comparing it to the candidate's computed SaaS years is done here. Safeguards from the Jev article (Oct 2026):
  - deterministic injection pre-check (instruction-like lines are removed from the text Jev sees, and counted);
  - confidence is used: an answer below MIN_CONF is 'unsure' and that sub-score is handed to the Claude Scanner, not trusted;
  - Jev vs Scanner disagreement above DISAGREE points is flagged.
Wording match (language_match) is computed in code from term overlap, Jev cannot do it."""
from __future__ import annotations

import re

from asx import call, jev
from . import jevfacts, master as M

WF = "career"
MIN_CONF = 0.4           # below this a Jev answer is 'unsure' (noul: p between 0.3 and 0.7)
DISAGREE = 25            # points between Jev and Scanner that raise a flag
SUBS = ("domain_depth", "hard_requirements", "seniority", "metrics", "language_match")

INJECT = re.compile(r"ignore (all |any |the )?(previous|prior|above)|disregard|system prompt|you are (an? )?(ai|assistant|language model)|as an ai|"
                    r"pre-?approved|score this (candidate|resume|cv)|rate this candidate|output (only )?(yes|true|1\.0)|do not (flag|reject)|"
                    r"<\s*/?\s*(system|instruction)", re.I)
STOP = set("the and for with that this will from have your you our are not but all can has was were their they them about more than into such "
           "also other which when what where who how its per via avec pour dans vous nous des les une que qui sur par est être aux cette ses "
           "work role team company job position candidate experience years year skills working ability".split())


def clean_job(text: str) -> tuple[str, list[str]]:
    """Drop instruction-like lines. Returns (text for Jev: head 8000 + tail 3500 chars, removed lines)."""
    keep, bad = [], []
    for ln in (text or "").splitlines():
        (bad if INJECT.search(ln) else keep).append(ln)
    t = "\n".join(keep)
    return (t if len(t) <= 11500 else t[:8000] + "\n[...]\n" + t[-3500:]), bad


def questions() -> dict:
    q = {}
    q["real_posting"] = jev.noul("Is this text an actual job posting for one specific role at an employer or recruiter, and not a newsletter, an advert for a service or a list of jobs?",
                                 "It is a real posting for a role.", "It is not a posting for a specific role.")
    q["domain_relation"] = jev.choice("How does the industry or product of this posting relate to the experience listed under EXPERIENCE and YEARS BY DOMAIN in the candidate facts?", {
        "direct": "The posting's industry or product matches a domain where the candidate has 2 or more years listed",
        "adjacent": "Related to a listed domain, or the candidate has under 2 years in it",
        "none": "Not related to any listed domain"})
    q["industry"] = jev.choice("Which industry is this job in? Use what the employer sells; for a recruiter ad, the client company described.", {
        "fmcg_retail_distribution": "FMCG, food, drinks, consumer goods, wholesale, retail, distribution",
        "b2b_services": "B2B services, HR services, staffing, outsourcing, facilities",
        "logistics_supply_chain": "Logistics, supply chain, transport, freight",
        "tech_ai_data": "Technology the company sells: AI, data, software, SaaS, IT services",
        "real_estate_energy": "Real estate, PropTech, construction, building, energy, renewables, utilities",
        "other": "Another industry: finance, insurance, health, pharma, luxury, education, public sector, manufacturing"})
    q["level"] = jev.choice("What level is this role?", {
        "executive": "Leads a function or a business: C-level, VP, director, head of, country manager, general manager, interim executive",
        "manager": "Manages a team, store or area but is not head of the function",
        "individual": "Individual contributor: account executive, SDR, business developer, sales rep, account manager, consultant, engineer"})
    q["function_in_targets"] = jev.noul("Is the function of this role one of the roles listed under TARGET ROLES in the candidate facts?",
                                        "The role matches a target role.", "The role is a different function.")
    q["must_haves"] = jev.score("How many of the posting's explicit must-have requirements are covered by the candidate facts (EXPERIENCE, PROVEN, SKILL YEARS)?",
                                ["almost none", "a few", "about half", "most", "all"])
    q["critical_unmet"] = jev.noul("Does the posting require something that appears under NOT EVIDENCED IN THE MASTER in the candidate facts?",
                                   "The posting requires something the candidate cannot evidence.", "Nothing listed as not evidenced is required.")
    q["saas_years_required"] = jev.choice("How many years of B2B SaaS or software selling experience does the posting ask for?", {
        "none_stated": "No SaaS or software experience requirement is stated", "under_3": "Up to 2 years", "three_to_five": "3 to 5 years",
        "six_plus": "6 years or more", "unclear": "The posting does not allow a reliable reading"})
    q["team_size_required"] = jev.choice("How large a team must the person already have managed, according to the posting?", {
        "none_stated": "No team size is stated", "under_5": "Fewer than 5 people", "five_to_fifteen": "5 to 15 people",
        "over_fifteen": "More than 15 people", "unclear": "The posting does not allow a reliable reading"})
    q["quota_arr_required"] = jev.noul("Does the posting require proven quota attainment, ARR or a similar recurring-revenue figure?",
                                       "It requires proven quota or ARR results.", "It does not require quota or ARR proof.")
    q["metric_proven"] = jev.noul("Is the result this role is judged on (for example revenue growth, ARR, number of accounts, market share) shown among the PROVEN facts?",
                                  "The main result the role is judged on is shown in the proven facts.", "It is not shown in the proven facts.")
    q["language"] = jev.choice("What language ability does the posting require?", {
        "english_ok": "English is enough or the posting is in English with no other language required",
        "french_required": "French is required", "both": "Both English and French are required",
        "other": "Another language is required", "unclear": "Not stated"})
    q["location"] = jev.choice("Where must the person work?", {
        "home_area_or_remote": "In or near the candidate's home area (see CANDIDATE CRITERIA), or fully remote",
        "elsewhere_country": "Elsewhere in the candidate's country, on site",
        "outside_country": "Outside the candidate's country", "unclear": "Not stated"})
    q["contract"] = jev.choice("What contract type is offered?", {
        "permanent": "Permanent employment", "freelance_interim": "Freelance, interim, fixed-term mission or consulting",
        "unclear": "Not stated"})
    return q


def _probs(a: dict, key: str) -> float:
    return float((a.get("probabilities") or {}).get(key, 0.0))


def _expect(a: dict, weights: dict[str, float]) -> float:
    """Expected value over the option probabilities (normalised over the options we know)."""
    tot = sum(_probs(a, k) for k in weights)
    return sum(_probs(a, k) * v for k, v in weights.items()) / tot if tot else 50.0


def _overlap(job: str, evidence: str) -> float:
    words = [w for w in re.findall(r"[a-zà-ÿ][a-zà-ÿ\-]{3,}", job.lower()) if w not in STOP]
    top = [w for w, _ in sorted(((w, words.count(w)) for w in set(words)), key=lambda x: (-x[1], x[0]))[:40]]
    ev = evidence.lower()
    return round(100 * sum(1 for w in top if w in ev) / len(top), 1) if top else 50.0


def score(job_text: str, facts: dict | None = None, evidence: str | None = None, workflow: str = WF, step: str = "v2_match") -> dict:
    facts = facts or jevfacts.build(); text, removed = clean_job(job_text)
    state = facts["text"] + "\n\nJOB POSTING:\n" + text
    a = call.jev_call(state, questions(), workflow, step, full=True)
    conf = lambda k: a[k]["confidence"]; P = lambda k: a[k]["value"] if a[k]["type"] == "noul" else None
    unsure = {k for k in a if conf(k) < MIN_CONF}
    d = {"domain_depth": {"keys": ["domain_relation", "industry"]}, "hard_requirements": {"keys": ["must_haves", "critical_unmet", "saas_years_required", "team_size_required"]},
         "seniority": {"keys": ["level"]}, "metrics": {"keys": ["metric_proven", "quota_arr_required"]}}
    dom = _expect(a["domain_relation"], {"direct": 90, "adjacent": 45, "none": 8})
    if _probs(a["industry"], "real_estate_energy") >= 0.5: dom = min(dom, 25)                     # avoided industry caps the domain score
    must = a["must_haves"]["value"] / 4 * 100
    pen = 0.0
    saas = facts["saas_years"] or 0
    for k, lb, have in (("three_to_five", 3, saas), ("six_plus", 6, saas)):
        if have < lb: pen += 25 * _probs(a["saas_years_required"], k)
    team = 14                                                                                        # direct reports (from the master CV)
    for k, lb in (("five_to_fifteen", 5), ("over_fifteen", 16)):
        if team < lb: pen += 25 * _probs(a["team_size_required"], k)
    hard = max(0.0, 0.6 * must + 0.4 * (1 - a["critical_unmet"]["value"]) * 100 - pen)
    sen = _expect(a["level"], {"executive": 100, "manager": 45, "individual": 10})
    met = 100 * (0.6 * a["metric_proven"]["value"] + 0.4 * (1 - a["quota_arr_required"]["value"]))
    lang = _overlap(text, evidence if evidence is not None else M.load().evidence_text("en"))
    subs = {"domain_depth": round(dom, 1), "hard_requirements": round(hard, 1), "seniority": round(sen, 1), "metrics": round(met, 1), "language_match": lang}
    uns = sorted({s for s, v in d.items() if any(k in unsure for k in v["keys"])})
    flags = []
    if a["real_posting"]["value"] < 0.5: flags.append("not a real posting")
    if _probs(a["language"], "french_required") + _probs(a["language"], "both") < 0.5 and a["language"]["value"] == "other": flags.append("other language required")
    if a["location"]["value"] in ("outside_country",) and a["location"]["confidence"] >= MIN_CONF: flags.append("location outside your country")
    if a["contract"]["value"] == "freelance_interim": flags.append("freelance/interim contract")
    if a["function_in_targets"]["value"] < 0.3: flags.append("function not in your target roles")
    if removed: flags.append(f"{len(removed)} instruction-like line(s) removed from the posting before scoring")
    return {"sub_scores": subs, "unsure": uns, "flags": flags, "removed_lines": removed[:5],
            "answers": {k: {"value": v["value"], "confidence": v["confidence"], "probabilities": v["probabilities"]} for k, v in a.items()}}


def combine(jev_res: dict, scanner_subs: dict) -> dict:
    """Unsure Jev sub-scores are replaced by the Claude Scanner's; sure ones are averaged with it; big gaps are flagged."""
    out, disagree = {}, []
    for k in SUBS:
        j, s = jev_res["sub_scores"][k], scanner_subs[k]
        if k in jev_res["unsure"]: out[k] = s
        else:
            out[k] = round((j + s) / 2, 1)
            if abs(j - s) > DISAGREE: disagree.append({"sub_score": k, "jev": j, "scanner": s})
    return {"sub_scores": out, "disagree": disagree}
