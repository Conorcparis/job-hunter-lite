"""A reason for every score with no AI: the lines of YOUR CV that share the most words with the job ad, quoted exactly.
Used when the AI judge is off (Settings) or there is no AI. Each quote is a line copied from the matching CV text, so
it can always be found in your CV; the words in brackets are the ad's words it shares. It shows overlap, not proof that
you meet a requirement: the AI judge does that.
Copyright (c) 2026 Conor Corcoran (HI AI Design). Apache License 2.0: see LICENSE."""
import re
from .localscreen import toks

GENERIC = set("""experience experienced years year team teams work working job role roles position company client clients
business new strong good great skills skill ability able including include based level within across help support using use
will must can also well high key full time part day days week weeks month months office people candidate candidates profile
looking join offer offers missions mission poste equipe entreprise experience annees ans travail profil candidat vos votre
notre nos sein plus tres bonne bon niveau""".split())
MAX_QUOTE = 220


def _cv_lines(cv_text):
    for raw in (cv_text or "").splitlines():
        line = raw.strip(" \t-*•#>|")
        if len(line) >= 25 and not re.fullmatch(r"[\W\d_]+", line): yield line


def quotes(job, cv_text, n=2):
    """-> [{"quote": exact CV line (trimmed at a whole word), "terms": [shared ad words]}], best first."""
    title = {t for t in toks(job.get("title")) if len(t) > 2 and t not in GENERIC}
    ad = {t for t in toks((job.get("title") or "") + " " + (job.get("description") or "")) if len(t) > 2 and t not in GENERIC}
    scored = []
    for line in _cv_lines(cv_text):
        lt = set(toks(line)); shared = lt & ad
        score = len(shared) + 2 * len(lt & title)
        if score >= 2: scored.append((score, sorted(shared, key=lambda t: (t not in title, t)), line))
    out, used = [], set()
    for _, shared, line in sorted(scored, key=lambda s: -s[0]):
        if line in used: continue
        used.add(line)
        q = line if len(line) <= MAX_QUOTE else line[:MAX_QUOTE].rsplit(" ", 1)[0] + " …"
        out.append({"quote": q, "terms": shared[:6]})
        if len(out) >= n: break
    return out


def reason(job, cv_text, screened_by="free screen"):
    """The digest's reason line for a job scored with no AI judge."""
    qs = quotes(job, cv_text)
    if not qs:
        return (f"Scored by the {screened_by} only: no line of your CV shares the ad's key words. "
                "Switch on an AI and the judge in Settings for a reasoned score.")
    parts = [f"Your CV: “{q['quote']}” (shares: {', '.join(q['terms'])})" for q in qs]
    return " · ".join(parts) + f". Scored by the {screened_by} (no AI): these lines share words with the ad; check them against it."
