"""Hard rules in plain code: deterministic, repeatable, free. Return a drop reason or None."""
import re
ALIAS = {"anglais": "english", "français": "french", "francais": "french", "allemand": "german",
         "espagnol": "spanish", "italien": "italian", "néerlandais": "dutch", "portugais": "portuguese"}
REMOTE_WORDS = ("remote", "télétravail", "teletravail")

# A remote job tied to another region: the posting names it in the location or title, or says applicants must live there.
REGION = re.compile(r"\b(united states|usa|u\.s\.a?\.?|us|north america|americas?|amer|canada|latam|latin america|apac|asia|anz|australia|"
                    r"india|singapore|japan|brazil|mexico)\b", re.I)
US_ONLY_TEXT = re.compile(r"(must|need to|required to) (be|reside|live) (located |based )?in the (us|u\.s\.|usa|united states)|"
                          r"\b(us|u\.s\.|usa)[- ](only|based) (candidates|applicants|role|position)|authorized to work in the (us|united states)|"
                          r"\b(us|u\.s\.) work authori[sz]ation", re.I)


def remote_elsewhere(job, locations):
    """The other region a 'remote' job is limited to, or None. A region the person searches in (their locations list) is never 'other'."""
    mine = " ".join(locations or []).lower()
    for text in (job.get("location") or "", job.get("title") or ""):
        for m in REGION.finditer(text):
            w = m.group(0)
            if w.lower() == "us" and w != "US": continue          # the bare word "us" counts only in capitals ("Remote - US")
            if not re.search(r"\b" + re.escape(w.lower()) + r"\b", mine): return w
    if US_ONLY_TEXT.search((job.get("description") or "")[:4000]) and not re.search(r"united states|usa|\bus\b", mine): return "the US"
    return None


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
    places = [l for l in p["locations"] if l and l.lower() not in REMOTE_WORDS + ("hybrid", "hybride")]   # ways of working, not places
    if loc and p["locations"] and not job.get("loc_ok") and not any(l.lower() in loc for l in places):   # no locations set = no location rule
        # not in one of the person's places: only a remote job can pass, and only one open to where they live
        # (9 Dec 2026: "United States, Remote" matched the word "remote" in the person's list: 2 of 6 digest slots)
        text = (title + " " + loc + " " + job["description"][:2000].lower())
        if not (any(w in p["locations"] for w in REMOTE_WORDS) and any(w in text for w in REMOTE_WORDS)):
            return f"location '{job['location']}'"
        far = remote_elsewhere(job, places)
        if far: return f"remote, but only for {far}"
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
