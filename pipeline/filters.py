"""Hard rules in plain code: deterministic, repeatable, free. Return a drop reason or None."""
ALIAS = {"anglais": "english", "français": "french", "francais": "french", "allemand": "german",
         "espagnol": "spanish", "italien": "italian", "néerlandais": "dutch", "portugais": "portuguese"}
REMOTE_WORDS = ("remote", "télétravail", "teletravail")

def _lang(s): s = s.strip().lower(); return ALIAS.get(s, s)

def hard_filter(job, cfg):
    p, title = cfg["pipeline"], job["title"].lower()
    for kw in p["exclude_keywords"]:
        if kw in title + " ": return f"excluded keyword '{kw.strip()}'"
    co = (job.get("company") or "").lower()
    for c in p.get("exclude_companies") or []:              # Focus wizard step 4 (2026-10-23)
        if c and c.lower() in co: return f"excluded company '{c}'"
    if p.get("title_keywords") and not any(kw in title for kw in p["title_keywords"]):
        return "title outside target functions"
    loc = job["location"].lower()
    if loc and p["locations"] and not job.get("loc_ok") and not any(l in loc for l in p["locations"]):   # no locations set = no location rule
        text = (title + " " + job["description"][:2000].lower())
        if not (any(w in p["locations"] for w in REMOTE_WORDS + ("remote",)) and any(w in text for w in REMOTE_WORDS)):
            return f"location '{job['location']}'"
    c = job.get("contract")
    if c and not any(a in c for a in p["contracts"]): return f"contract '{c}'"
    return None

def struct_filter(struct, profile, cfg):
    tol = cfg["pipeline"]["years_tolerance"]
    y = struct.get("years_required")
    if y is not None and y > profile["years_experience"] + tol:
        return f"asks {y}y, profile has {profile['years_experience']}y"
    have = {_lang(l["language"]) for l in profile["languages"]}
    miss = [l for l in struct.get("languages_required", []) if _lang(l) not in have]
    if miss: return f"language required: {', '.join(miss)}"
    c = (struct.get("contract") or "").lower()
    if c in ("stage", "alternance"): return f"contract '{c}'"
    return None
