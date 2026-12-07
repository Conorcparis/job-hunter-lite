"""The free screen: Jev's five quick-screen answers estimated by plain rules, no model and no key. Used when Jev is switched
off or no OpenRouter key is set (Settings > Functions). Same answer keys as skills/jev_screen.questions.json, so the rest of
the pipeline (composite, ranking, the digest) is unchanged.

Measured on 2,911 jobs against Jev's own answers (26 Nov 2026, rules version "A"): seniority, field and wrong function agree
reasonably with Jev (AUC 0.70-0.76); the skills answer is weak (0.49), because skills like "P&L management" rarely appear word
for word in an ad. So this screen does not use a fixed bar: it keeps the best `pipeline.free_screen_keep` share of each run
(default 70%, Jev's own keep rate) and lets the judge (if an AI is on) or the score (if not) do the rest.
On top of it, pipeline/learner.py learns from your Applied / Skipped clicks and is blended in once it clearly beats this
screen on your own decisions. A small multilingual embedding model (paraphrase-multilingual-MiniLM-L12-v2) was measured
for skills and field on 907 real jobs (27 Nov 2026) and did not beat these rules (AUC 0.40-0.60 against Jev), so it is not used."""
import re, unicodedata

STOP = set("and of the de du des la le les en et a an for to in at with sur pour h f hf m w x our you your we nous vous".split())
SYN = {"directeur": "director", "directrice": "director", "responsable": "head", "chef": "head", "commercial": "sales",
       "commerciale": "sales", "ventes": "sales", "vente": "sales", "developpement": "development", "ingenieur": "engineer",
       "developpeur": "developer", "chargee": "officer", "charge": "officer", "marketing": "marketing", "vp": "vp", "vice": "vp"}
SENIOR = {"director", "head", "vp", "chief", "lead", "principal", "senior", "manager", "president", "partner"}
JUNIOR = re.compile(r"\b(junior|jr|stagiaire|stage|intern|internship|alternan\w*|apprenti\w*|graduate|debutant\w*|trainee|entry[- ]level)\b")
YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:-\s*\d{1,2}\s*)?(?:years|yrs|ans|annees)")


def _norm(s):
    s = unicodedata.normalize("NFKD", (s or "").lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def toks(s):
    return [SYN.get(t, t) for t in re.findall(r"[a-z0-9&+#]+", _norm(s)) if t not in STOP and len(t) > 1]


def _phrases(roles):
    return [set(toks(x)) for r in roles for x in re.split(r"[/,|]", r) if toks(x)]


def title_fit(title, roles):
    t = set(toks(title))
    if not t or not roles: return 0.5
    best = max((len(t & ph) / len(ph) for ph in _phrases(roles)), default=0.0)
    vocab = {w for ph in _phrases(roles) for w in ph}
    return min(1.0, 0.7 * best + 0.3 * sum(1 for w in t if w in vocab) / len(t))


def answers(profile, job, cv_text=""):
    """-> {"skills_fit", "seniority_fit", "domain_fit", "wrong_function", "already_applied"} in 0..1, like Jev's answers."""
    roles = profile.get("target_roles") or []
    title, desc = job.get("title") or "", job.get("description") or ""
    dt = set(toks(desc + " " + title))
    skills = [set(toks(s.get("name") if isinstance(s, dict) else s)) for s in profile.get("skills") or []]
    skills = [s for s in skills if s]
    hit = sum(1 for s in skills if s <= dt)
    skills_fit = min(1.0, hit / max(3, 0.35 * len(skills))) if skills else 0.5
    my_years = float(profile.get("years_experience") or 0)
    if JUNIOR.search(_norm(title)): seniority = 0.05
    else:
        asked = [int(m) for m in YEARS.findall(_norm(desc)) if 0 < int(m) < 40]
        seniority = 0.6
        if asked and my_years:
            need = max(asked)
            seniority = 1.0 if my_years / 4 <= need <= my_years + 2 else 0.4 if need < my_years / 4 else 0.3
        if set(toks(title)) & SENIOR and (profile.get("seniority") or "").lower() in ("senior", "lead", "director", "executive", "manager", ""):
            seniority = max(seniority, 0.8)
    cv = set(toks(cv_text or profile.get("summary") or ""))
    domain = min(1.0, len(cv & dt) / max(25, 0.08 * len(cv))) if cv else 0.5
    tf = title_fit(title, roles)
    return {"skills_fit": round(skills_fit, 3), "seniority_fit": round(seniority, 3), "domain_fit": round(domain, 3),
            "wrong_function": round(1 - min(1.0, tf * 1.6), 3), "already_applied": 0.0}


def keep_bar(composites, share):
    """The composite a job needs to be in the best `share` of this run (never below 0.15)."""
    if not composites: return 0.15
    s = sorted(composites, reverse=True)
    return max(0.15, s[max(0, min(len(s) - 1, int(round(len(s) * share)) - 1))])
