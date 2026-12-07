"""Daily Commute Radar: home -> job office. Home is pipeline.home in .as/config.json ({address, lat, lon}).
Geocoding: OpenStreetMap Nominatim (free, no key; max 1 request per second, cached forever in records ns 'geo').
Only for jobs the user opens (pipeline/prep.py check). The most precise place wins: the office location
job_details read from the posting, else the job's location field.
Distance is real (great circle). Transit time is an ESTIMATE from distance (labelled as such in the app), not a
timetable route. "Paris" without an arrondissement, a region or "Remote" is city-level: no commute number is shown."""
import math, re, threading, time
from asx import db
from . import http

NOMINATIM = "https://nominatim.openstreetmap.org/search"
UA = {"User-Agent": "DailyJobs/1.0 (personal job radar; geocodes job locations once, cached)"}
_lock, _last = threading.Lock(), [0.0]
REMOTE = re.compile(r"\((?:[^)]*(?:remote|télétravail|teletravail|hybrid)[^)]*)\)|\b(?:full\s+)?remote\b|\bhybrid\b|\boffice\b", re.I)
VAGUE = {"", "paris", "france", "ile-de-france", "île-de-france", "all france", "remote", "europe", "emea", "remote job",
         "us", "usa", "united states", "uk", "london"}
ORD = r"(?:e|er|ère|ème|eme|th|st|nd|rd)?"

def arrondissement(text):
    """'Paris 10e', '75 - PARIS 08', '9th arrondissement of Paris', '75009', 'Paris 01 (75)' -> 9 (int), else None."""
    t = text.lower()
    for pat in (rf"\b(\d{{1,2}}){ORD}\s*arrondissement", rf"arrondissement\s*(?:de\s*paris\s*)?(\d{{1,2}})\b",
                r"\b750(\d{2})\b", rf"paris\s*-?\s*0?(\d{{1,2}}){ORD}\b(?!\s*\))", rf"75\s*-\s*paris\s*0?(\d{{1,2}}){ORD}\b",
                rf"paris\s*0?(\d{{1,2}}){ORD}\s*\(75\)"):
        m = re.search(pat, t)
        if m and 1 <= int(m.group(1)) <= 20: return int(m.group(1))
    return None

def area_label(n): return "1er" if n == 1 else f"{n}e"

def normalise(loc):
    """Location text -> (query or None, key, area label, precision). precision: 'district' | 'city' | 'vague'."""
    raw = (loc or "").strip()
    first = re.split(r";|\s/\s|\s\|\s", raw)[0]
    n = arrondissement(first)
    if n: return f"750{n:02d} Paris, France", f"paris-{n:02d}", area_label(n), "district"
    t = REMOTE.sub("", first)
    t = re.sub(r"\(\d{2}\)|\b75\s*-\s*|\s-\s*\d{2}$|,\s*(fr|france)$", "", t, flags=re.I)
    t = re.sub(r"\s+", " ", t).strip(" ,-")
    parts = [p.strip() for p in re.split(r"\s+-\s+", t) if p.strip()]                  # "Massy - France", "Paris - Saint-Michel"
    t = next((p for p in parts if p.split(",")[0].strip().lower() not in VAGUE), parts[0] if parts else "")
    city = t.split(",")[0].strip()
    if city.lower() in VAGUE or not city: return None, city.lower() or "unknown", city or "Unknown", "vague"
    return f"{t}, France" if "france" not in t.lower() and len(t.split(",")) < 3 else t, city.lower(), city, "district"

def _nominatim(q):
    with _lock:
        wait = 1.1 - (time.time() - _last[0])
        if wait > 0: time.sleep(wait)
        _last[0] = time.time()
        # viewbox = Ile-de-France, bounded=0: prefer it ("Saint-Denis" 93, not Reunion) without excluding the rest of France
        r = http.get_json(NOMINATIM, params={"q": q, "format": "jsonv2", "limit": 1, "addressdetails": 1,
                                             "viewbox": "1.40,49.25,3.60,48.10", "bounded": 0}, headers=UA, timeout=20)
    return r[0] if r else None

def geocode(loc):
    query, key, area, precision = normalise(loc)
    if precision == "vague": return {"area": area, "precision": "vague"}
    _, hit = db.get_record("geo", key)
    if hit is not None: return hit
    try: r = _nominatim(query)
    except Exception: return {"area": area, "precision": "unknown"}           # not cached: retried next time
    if r and r.get("addresstype") in ("city", "state", "region", "country") and r.get("place_rank", 30) < 16: r = None
    g = {"area": area, "precision": "district", "lat": float(r["lat"]), "lon": float(r["lon"])} if r else {"area": area, "precision": "notfound"}
    db.put_record("geo", key, g, g["precision"]); return g

def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))

def commute(home, g):
    """Estimates for the Paris region: ~10 min of walking/waiting plus ~3 min per km by metro/RER; bike ~15 km/h."""
    if not (home and g.get("lat")): return {"precision": g.get("precision", "unknown"), "area": g.get("area")}
    d = km(home, g)
    out = {"precision": "district", "area": g["area"], "km": round(d, 1), "lat": g["lat"], "lon": g["lon"]}
    if d > 60: out["far"] = True
    else: out.update(transit_min=round(10 + 3 * d), bike_min=round(d / 15 * 60), walk_min=round(d / 5 * 60) if d < 2.5 else None)
    return out

def annotate(job, home):
    """Attach job['commute'] from the most precise place known. Returns True if the job changed."""
    places = [((job.get("details") or {}).get("office_location") or ""), job.get("location") or ""]
    best = None
    for p in places:
        if not p: continue
        g = geocode(p)
        if g.get("lat"): best = g; break
        best = best or g
    c = commute(home, best or {"precision": "vague", "area": job.get("location")})
    if job.get("commute") == c: return False
    job["commute"] = c; return True
