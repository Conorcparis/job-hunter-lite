"""Source finder: once your country and city are locked in (`set-place`), work out where to look for the kind of CV you have.

1. Place  -> settings every source needs: the location rule, Adzuna's country and city, the WTTJ search centre (France).
2. Catalogue (pipeline/source_catalog.json) -> the sources for your country, each said honestly:
     built_in  read automatically, no key        needs_key  read automatically once you add a free key
     link      no route Lite is allowed or able to read: a link for you to check by hand (LinkedIn is always one).
3. Employers -> the AI (skill company_suggest) proposes employers in your area that hire your target roles at your level.
   Every suggestion is then OPENED by code: an address that does not load is dropped; a page that links to a known job
   platform (Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee, Personio) is read through that platform's
   public listing, for free, on every daily run; any other careers page goes to Target Companies and is read with the
   built-in browser when you check it. Nothing is invented and nothing is switched on until you apply the proposal.
Pages that need a login or refuse automatic reading are never worked around (pipeline/sitereader.py)."""
import json, os, re
from pathlib import Path

import requests

from asx import config, db, inject
from asx.skill import run_skill
from . import http, sitereader, targets
from .commute import NOMINATIM
from .sources import UA

WF = "daily_jobs"
CATALOG = Path(__file__).with_name("source_catalog.json")
MAX_COMPANIES = 25
GEO_UA = {"User-Agent": "JobHunterLite/0.1 (personal job search; geocodes your chosen city once)"}
ATS_FEEDS = ("greenhouse", "lever", "ashby", "workable", "smartrecruiters", "recruitee")     # pipeline.sources.<name>: [slug]
ATS_IN_PAGE = re.compile(
    r"https?://(?:(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io|jobs(?:\.eu)?\.lever\.co|jobs\.ashbyhq\.com|apply\.workable\.com|"
    r"(?:careers|jobs)\.smartrecruiters\.com)/[A-Za-z0-9_.\-]+|https?://[a-z0-9-]+\.recruitee\.com|https?://[a-z0-9-]+\.jobs\.personio\.(?:de|com)", re.I)
KEYS = {"adzuna": ("ADZUNA_APP_ID", "ADZUNA_APP_KEY"), "francetravail": ("FT_CLIENT_ID", "FT_CLIENT_SECRET")}


def catalog():
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def _geocode(city, cc):
    """'Lyon', 'fr' -> '45.7578,4.8320' (OpenStreetMap Nominatim, once per set-place), or None."""
    try:
        r = http.get_json(NOMINATIM, params={"q": city, "countrycodes": cc, "format": "jsonv2", "limit": 1}, headers=GEO_UA, timeout=20)
        return f"{float(r[0]['lat']):.4f},{float(r[0]['lon']):.4f}" if r else None
    except Exception:
        return None


def set_place(country, city, radius_km=30, remote=True):
    """Lock in where you search. Fills the settings each source needs; your own later edits in .as/config.json win."""
    cc, city = (country or "").strip().lower()[:2], (city or "").strip()
    if not re.fullmatch(r"[a-z]{2}", cc): raise ValueError("Country: a two-letter code, for example fr, gb, de, us.")
    if not city: raise ValueError("City: for example Lyon.")
    cat = catalog()
    place = {"country": cc, "country_name": (cat["countries"].get(cc) or {}).get("label") or cc.upper(), "city": city,
             "radius_km": int(radius_km), "remote": bool(remote), "lat_lng": _geocode(city, cc)}
    config.update_config(["pipeline", "place"], place)
    config.update_config(["pipeline", "locations"], [city.lower()] + (["remote", "télétravail", "teletravail", "hybrid", "hybride"] if remote else []))
    config.update_config(["pipeline", "sources", "adzuna", "country"], cc)
    config.update_config(["pipeline", "sources", "adzuna", "where"], city)
    if cc == "fr" and place["lat_lng"]:
        w = config.load_config()["pipeline"]["sources"].get("wttj") or {}
        config.update_config(["pipeline", "sources", "wttj"], {"enabled": bool(w.get("enabled")), "index": w.get("index") or "wttj_jobs_production_fr",
                                                             "lat_lng": place["lat_lng"], "radius_km": int(radius_km), "max_days_old": 14,
                                                             "hits": 100, "max_queries": 8})
    db.log_decision(WF, "place set", {k: place[k] for k in ("country", "city", "radius_km", "remote")})
    return place


def _key_status(sid):
    names = KEYS.get(sid)
    return "ready" if names and all(os.environ.get(n) for n in names) else "needs_key"


def _get(url):                                         # network seam (patched in tests)
    return requests.get(url, headers=UA, timeout=20, allow_redirects=True)


def verify(company):
    """Open one suggested careers page. -> the suggestion plus ok, url, platform, slug, how it will be read (or why not)."""
    c = {k: company.get(k) for k in ("name", "careers_url", "why")}
    try: url = sitereader.clean_url(c["careers_url"])
    except ValueError as e: return dict(c, ok=False, status="bad_address", reason=str(e))
    kind, slug = sitereader.detect(url)
    if kind == "page":
        try: r = _get(url)
        except requests.Timeout: return dict(c, ok=False, status="timeout", reason=sitereader.REASONS["timeout"])
        except requests.RequestException: return dict(c, ok=False, status="error", reason="The address did not load.")
        if r.status_code >= 400:
            st = "needs_login" if r.status_code in (401, 407) else "blocked" if r.status_code in (403, 429) else "error"
            return dict(c, ok=False, status=st, reason=sitereader.REASONS[st] + f" (HTTP {r.status_code})")
        url = r.url or url
        kind, slug = sitereader.detect(url)
        if kind == "page":
            m = ATS_IN_PAGE.search(r.text or "")              # a careers page that embeds or links its job platform
            if m: kind, slug = sitereader.detect(m.group(0))
            if kind != "page": url = m.group(0)
    how = "free job-platform listing, read on every daily run" if kind in ATS_FEEDS or kind == "personio" else \
          "feed, read on every daily run" if kind == "feed" else "built-in browser, read when you check Target Companies"
    return dict(c, ok=True, status="found", url=url, platform=kind, slug=slug, how=how)


def suggest(cfg=None, use_ai=True, max_companies=MAX_COMPANIES):
    """The proposal for your place and CV. Saved in state 'source_proposal'; nothing is switched on here."""
    cfg = cfg or config.load_config()
    place = cfg["pipeline"].get("place")
    if not place: raise ValueError("Set your country and city first: python -m workflows.daily_jobs set-place --country fr --city Lyon")
    cat, cc = catalog(), place["country"]
    out = {"place": place, "sources": [], "links": [], "companies": [], "notes": []}
    for s in cat["everywhere"]:
        if s["id"] == "adzuna":
            if cc in cat["adzuna_countries"]: out["sources"].append(dict(s, status=_key_status("adzuna")))
            else: out["notes"].append(f"Adzuna does not cover {place['country_name']}.")
        elif s.get("when") == "remote" and not place.get("remote"): continue
        else: out["sources"].append(dict(s, status="ready"))
    country = cat["countries"].get(cc)
    if not country: out["notes"].append(f"No country-specific sources for {place['country_name']} in the catalogue yet "
                                        "(pipeline/source_catalog.json): Adzuna, remote boards and employers' own pages still work.")
    for s in (country or {}).get("sources", []):
        if s["kind"] == "link": out["links"].append(s)
        else: out["sources"].append(dict(s, status=_key_status(s["id"]) if s["kind"] == "needs_key" else "ready"))
    out["links"] += cat["always_links"]
    if use_ai:
        profile = db.get_state("profile") or {}
        if not profile:
            out["notes"].append("No approved profile yet, so no employers were suggested: run build-profile and approve-profile first.")
        else:
            out["companies"] = _companies(cfg, place, profile, max_companies)
    else:
        out["notes"].append("Employers were not suggested (no AI). Add the companies you want in Target Companies.")
    db.set_state("source_proposal", out)
    return out


def _companies(cfg, place, profile, max_companies):
    tracks, criteria = [], {}
    try:
        from career import master as M
        tracks = [{"track": t["track"], "headline": t.get("headline", "")} for t in M.load().tracks]
    except Exception: pass
    try:
        from career import jevfacts
        criteria = {k: v for k, v in json.loads(jevfacts.PATH.read_text(encoding="utf-8")).get("criteria", {}).items() if k != "source" and v}
    except Exception: pass
    exclude = [c["name"] for c in targets.list_companies()] + list(cfg["pipeline"].get("exclude_companies") or [])
    state = {"place": {k: place.get(k) for k in ("country", "country_name", "city", "radius_km", "remote")},
             "profile": {k: profile.get(k) for k in ("target_roles", "seniority", "years_experience", "skills", "languages")},
             "tracks": tracks, "criteria": criteria, "exclude": exclude, "max": max_companies}
    res = run_skill("company_suggest", inject.build_context(WF, extra_state=state, recent_decisions=0), workflow=WF, step="find_sources")
    seen, out = {n.lower() for n in exclude}, []
    for c in res.get("companies", []):
        if c["name"].lower() in seen: continue
        seen.add(c["name"].lower()); out.append(verify(c))
        if len(out) >= max_companies: break
    return out


def apply(proposal=None, sources=True, companies=True, opt_in=()):
    """Switch on what the proposal found. Keyed sources are linked only once their key passes check-sources;
    a flagged source (WTTJ: not an official API) is switched on only when the person ticks it (`opt_in` ids). -> what changed."""
    p = proposal or db.get_state("source_proposal") or {}
    if not p: raise ValueError("No proposal yet: run find-sources first.")
    cfg, done = config.load_config(), {"enabled": [], "ats": [], "targets": [], "skipped": []}
    if sources:
        for s in p.get("sources", []):
            if s["id"] == "remote":
                if cfg["pipeline"]["sources"].get("remote_off"): done["skipped"].append("remote boards: you switched them off"); continue
                if "remote" not in (cfg["pipeline"].get("tracks") or {}):
                    try: remote_on(True)
                    except ValueError as e: done["skipped"].append(f"remote boards: {e}"); continue
                    done["enabled"].append("remote boards (Remote tab)")
            elif s.get("status") == "ready" and s["kind"] == "needs_key":
                config.update_config(["pipeline", "sources", s["id"], "enabled"], True); done["enabled"].append(s["label"])
            elif s["kind"] == "needs_key":
                done["skipped"].append(f"{s['label']}: add its free key first ({s.get('signup')})")
            elif s.get("flag") and s["id"] in opt_in and s["id"] in cfg["pipeline"]["sources"]:
                config.update_config(["pipeline", "sources", s["id"], "enabled"], True); done["enabled"].append(s["label"] + " (you ticked it)")
            elif s.get("flag"):
                done["skipped"].append(f"{s['label']}: {s['flag']}")
    if companies:
        ps = config.load_config()["pipeline"]["sources"]
        for c in (x for x in p.get("companies", []) if x.get("ok")):
            if c["platform"] in ATS_FEEDS:
                cur = list(ps.get(c["platform"]) or [])
                if c["slug"] not in cur:
                    cur.append(c["slug"]); ps[c["platform"]] = cur
                    config.update_config(["pipeline", "sources", c["platform"]], cur); done["ats"].append(f"{c['name']} ({c['platform']})")
            else:
                try: targets.add({"name": c["name"], "url": c["url"]}); done["targets"].append(c["name"])
                except ValueError as e: done["skipped"].append(f"{c['name']}: {e}")
    db.log_decision(WF, "source proposal applied", done)
    return done


REMOTE_BOARDS = ["himalayas", "remotive", "remoteok", "workingnomads", "weworkremotely", "jobspresso"]


def remote_on(on=True):
    """Switch the remote job boards (the Remote tab) on or off. They search by your target roles."""
    tr = dict(config.load_config()["pipeline"].get("tracks") or {})
    config.update_config(["pipeline", "sources", "remote_off"], not on)       # remembered: the finder never undoes your choice
    if not on:
        tr.pop("remote", None); config.update_config(["pipeline", "tracks"], tr); return False
    if "remote" in tr: return True
    titles = (db.get_state("titles") or (db.get_state("profile") or {}).get("target_roles") or [])[:8]
    if not titles: raise ValueError("approve your profile first (they search by your target roles)")
    tr["remote"] = {"label": "Remote", "titles": titles, "sources": list(REMOTE_BOARDS),
                    "top": 5, "judge_n": 6, "max_age_days": 14, "new_each_day": True}
    config.update_config(["pipeline", "tracks"], tr)
    return True


# Country names as CVs write them (English and the country's own language) -> the two-letter code set_place needs.
COUNTRY_NAMES = {"france": "fr", "united kingdom": "gb", "uk": "gb", "great britain": "gb", "england": "gb", "scotland": "gb",
                 "wales": "gb", "northern ireland": "gb", "royaume-uni": "gb", "ireland": "ie", "irlande": "ie", "germany": "de",
                 "deutschland": "de", "allemagne": "de", "switzerland": "ch", "suisse": "ch", "schweiz": "ch", "belgium": "be",
                 "belgique": "be", "belgië": "be", "netherlands": "nl", "the netherlands": "nl", "nederland": "nl", "pays-bas": "nl",
                 "united states": "us", "usa": "us", "united states of america": "us", "états-unis": "us", "etats-unis": "us",
                 "spain": "es", "españa": "es", "espagne": "es", "italy": "it", "italia": "it", "italie": "it", "austria": "at",
                 "österreich": "at", "autriche": "at", "poland": "pl", "polska": "pl", "pologne": "pl", "canada": "ca",
                 "australia": "au", "new zealand": "nz", "brazil": "br", "brasil": "br", "mexico": "mx", "méxico": "mx",
                 "india": "in", "singapore": "sg", "south africa": "za", "luxembourg": "lu", "portugal": "pt"}


def place_from_profile(profile):
    """'Lyon, France' (the first location on the approved profile, read from the CV) -> ('fr', 'Lyon'), or None when the CV
    does not say both a city and a country Lite knows. The person can change it on the Job sites screen."""
    for loc in (profile or {}).get("locations") or []:
        parts = [x.strip() for x in re.split(r"[,|/]", str(loc)) if x.strip()]
        if len(parts) < 2: continue
        cc = COUNTRY_NAMES.get(parts[-1].lower())         # names only: "CA" or "IN" in "San Francisco, CA" are states, not countries
        city = re.sub(r"\s*\(.*?\)|\b\d{4,5}\b", "", parts[0]).strip()
        if cc and city and not re.search(r"remote|télétravail|hybrid", city, re.I): return cc, city
    return None


def connect_francetravail(client_id, client_secret, env_path=None):
    """Save your France Travail app's client id and secret in .env (this computer only), like Adzuna (Lite 2.0)."""
    client_id, client_secret = (client_id or "").strip(), (client_secret or "").strip()
    if not (re.fullmatch(r"[A-Za-z0-9_\-]{8,120}", client_id) and re.fullmatch(r"[A-Za-z0-9_\-]{8,200}", client_secret)):
        raise ValueError("That does not look like a France Travail client id and secret (from francetravail.io > Mes applications).")
    from . import settings
    return {"saved": settings.set_env({"FT_CLIENT_ID": client_id, "FT_CLIENT_SECRET": client_secret}, env_path)}

def connect_adzuna(app_id, app_key, env_path=None):
    """Save your Adzuna app id and key in .env (this computer only) and make them live for this process."""
    app_id, app_key = (app_id or "").strip(), (app_key or "").strip()
    if not (re.fullmatch(r"[A-Za-z0-9]{4,40}", app_id) and re.fullmatch(r"[A-Za-z0-9]{8,80}", app_key)):
        raise ValueError("That does not look like an Adzuna app id and key (letters and digits, from developer.adzuna.com > Dashboard > API Access Details).")
    from . import settings
    return {"saved": settings.set_env({"ADZUNA_APP_ID": app_id, "ADZUNA_APP_KEY": app_key}, env_path)}
