"""Quote verification: every 'met'/'partial' claim must quote the CV verbatim, checked by code."""
import re, unicodedata

def norm(s):
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = re.sub(r"[\u2010-\u2015]", "-", s)
    # markdown is layout, not wording: models quote "a - b" bullets and **bold** text without the markers
    s = re.sub(r"[*_`#>|]+", " ", s)
    s = re.sub(r"(^|\s)[-\u2022\u00b7]\s", " ", s, flags=re.M)
    return re.sub(r"\s+", " ", s).strip()

def verify_judgement(judgement, cv_text):
    cv, unverified = norm(cv_text), 0
    for r in judgement["requirements"]:
        # "a ... b" splices are allowed only if EVERY fragment (3+ words) is verbatim in the CV
        parts = [p.strip(" .,;") for p in re.split(r"\.\.\.|…", norm(r["evidence_quote"]))]
        parts = [p for p in parts if p]
        ok = bool(parts) and all(len(p.split()) >= 3 and p in cv for p in parts)
        r["verified"] = ok if r["verdict"] in ("met", "partial") else None
        if r["verdict"] in ("met", "partial") and not r["verified"]: unverified += 1
    judgement["unverified"] = unverified
    judgement["judge_adj"] = max(0.0, judgement["overall_score"] - 1.0 * unverified)
    return judgement
