import re
from datetime import date

def _k(s): return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()

def jev_composite(a):
    return (a["skills_fit"] + a["seniority_fit"] + a["domain_fit"] + (1 - a["wrong_function"])) / 4

def freshness(job, today):
    d = job.get("posted_at") or job.get("first_seen")
    days = (today - date.fromisoformat(d)).days if d else 7
    return 1.0 if days <= 2 else max(0.0, 1 - (days - 2) / 12)

# A junior title for someone with JUNIOR_YEARS or more years is marked down (the full product's rule, 21 Nov 2026), and so is an
# assistant role (9 Dec 2026: "Assistant(e) commercial(e)" was judged 6 for a managing director).
JUNIOR = re.compile(r"\b(junior|jr|stagiaire|stage|intern|internship|alternan\w*|apprenti\w*|graduate|d[ée]butant\w*|trainee|"
                    r"entry[- ]level|assistante?(?! (director|vice|manager|general)))\b", re.I)
JUNIOR_YEARS = 6
SCREEN_ONLY_JEV = 0.1          # the free rules screen (no Jev) only counts shared words: it may not move a judged job much


def _years(profile):
    if profile is None:
        try:
            from asx import db
            profile = db.get_state("profile") or {}
        except Exception: profile = {}
    try: return float(profile.get("years_experience") or 0)
    except (TypeError, ValueError, AttributeError): return 0.0


def final_score(job, cfg, today, profile=None):
    p, w = cfg["pipeline"], dict(cfg["pipeline"]["weights"])
    if "judge_adj" not in job:                 # no AI judge (Settings): the screen carries the judge's weight too
        score = 10 * ((w["judge"] + w["jev"]) * job["jev"] + w["fresh"] * freshness(job, today))
    else:
        if str(job.get("screened_by") or "").startswith("free") and w["jev"] > SCREEN_ONLY_JEV:     # the judge read the CV; the free screen only counted words
            w["judge"], w["jev"] = w["judge"] + w["jev"] - SCREEN_ONLY_JEV, SCREEN_ONLY_JEV
        score = 10 * (w["judge"] * job["judge_adj"] / 10 + w["jev"] * job["jev"] + w["fresh"] * freshness(job, today))
    years = _years(profile)
    if years >= JUNIOR_YEARS and JUNIOR.search(job.get("title") or ""):
        score -= p.get("junior_penalty", 2.0); job["score_note"] = f"Lower because it is a junior role for your {years:g} years' experience."
    else: job.pop("score_note", None)
    return round(max(0.0, score), 2)

def select(jobs, cfg, n=None):
    """Top N above min_score: per-company cap, and at least one direct-source job if one qualifies."""
    p, n = cfg["pipeline"], n or cfg["pipeline"]["daily_cap"]
    ranked = sorted([j for j in jobs if j["final"] >= p["min_score"]], key=lambda j: -j["final"])
    out, per, seen = [], {}, set()
    for j in ranked:
        c = (j.get("company") or j["id"]).lower()
        same = (_k(j["title"]), _k((j.get("location") or "").split(",")[0].split("(")[0]))   # one post seen via 2 sites
        if per.get(c, 0) >= p["max_per_company"] or len(out) >= n or same in seen: continue
        out.append(j); per[c] = per.get(c, 0) + 1; seen.add(same)
    if out and not any(j["direct"] for j in out):
        direct = next((j for j in ranked if j["direct"] and j not in out), None)
        if direct and len(out) >= n: out[-1] = direct
        elif direct: out.append(direct)
    return sorted(out, key=lambda j: -j["final"])
