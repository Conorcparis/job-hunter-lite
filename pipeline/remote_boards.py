"""Remote job boards for the Remote tab (a track, pipeline/tracks.py). Public feeds only, no keys, tested live
2026-10-13: Himalayas (JSON API + search), Remotive (JSON API + search), Remote OK (JSON, newest ~100), Working Nomads
(JSON, newest ~50), We Work Remotely (RSS per category), Jobspresso (RSS). Remote.co timed out and NoDesk has no
working feed, so they are not used. Each returns normalised job dicts; region_ok() keeps only roles open to someone
in France (worldwide / Europe / EMEA / France), because many remote roles are US-only."""
import html, re, time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote
from . import http
from .sources import UA, _job, clean

def _date(v):
    """epoch seconds / ms, ISO or RFC 822 -> YYYY-MM-DD."""
    if v in (None, ""): return None
    try:
        if isinstance(v, (int, float)) or str(v).isdigit():
            v = float(v); return datetime.fromtimestamp(v / 1000 if v > 1e11 else v, timezone.utc).date().isoformat()
        s = str(v)
        if re.match(r"\d{4}-\d{2}-\d{2}", s): return s[:10]
        return parsedate_to_datetime(s).date().isoformat()
    except (ValueError, TypeError, OverflowError): return None

def _mk(source, title, company, location, url, desc, contract, posted, salary=None, restrictions=None):
    contract = re.sub(r"[\s_]+", "-", contract.strip().lower()) if contract else None     # "full_time" / "Full Time" -> "full-time"
    j = _job(source, False, title, company, location or "Remote", url, desc, contract, None)
    j["posted_at"], j["remote_board"] = _date(posted), True
    if restrictions is not None: j["restrictions"] = restrictions
    if salary: j["salary_text"] = salary
    return j

def himalayas(titles, max_queries=8):
    out = {}
    for t in titles[:max_queries]:
        d = http.get_json(f"https://himalayas.app/jobs/api/search?q={quote(t)}&limit=20", headers=UA, timeout=30)
        for x in d.get("jobs", []):
            sal = f"{x.get('minSalary')}-{x.get('maxSalary')} {x.get('currency') or ''} {x.get('salaryPeriod') or ''}" if x.get("minSalary") else None
            r = x.get("locationRestrictions") or []
            j = _mk("himalayas", x["title"], x.get("companyName"), ", ".join(r) or "Worldwide", x.get("applicationLink") or x.get("guid"),
                    x.get("description") or x.get("excerpt"), x.get("employmentType"), x.get("pubDate"), sal, r)
            out[j["id"]] = j
        time.sleep(0.5)
    return list(out.values())

def remotive(titles, max_queries=8):
    out = {}
    for t in titles[:max_queries]:
        d = http.get_json(f"https://remotive.com/api/remote-jobs?search={quote(t)}&limit=50", headers=UA, timeout=30)
        for x in d.get("jobs", []):
            j = _mk("remotive", x["title"], x.get("company_name"), x.get("candidate_required_location") or "Worldwide", x["url"],
                    x.get("description"), x.get("job_type"), x.get("publication_date"), x.get("salary"))
            out[j["id"]] = j
        time.sleep(0.5)
    return list(out.values())

def remoteok(titles=None):
    d = http.get_json("https://remoteok.com/api", headers=UA, timeout=30)
    return [_mk("remoteok", x["position"], x.get("company"), x.get("location") or "", x.get("url"), x.get("description"), None,
                x.get("date") or x.get("epoch"), f"{x['salary_min']}-{x['salary_max']} USD" if x.get("salary_min") else None)
            for x in d if isinstance(d, list) and isinstance(x, dict) and x.get("position")]

def workingnomads(titles=None):
    d = http.get_json("https://www.workingnomads.com/api/exposed_jobs/", headers=UA, timeout=30)
    return [_mk("workingnomads", x["title"], x.get("company_name"), x.get("location") or "", x["url"], x.get("description"), None,
                x.get("pub_date")) for x in d if x.get("title")]

def _rss(url):
    root = ET.fromstring(http.get_text(url, headers=UA, timeout=30).encode("utf-8"))
    for it in root.iter("item"):
        yield {c.tag.split("}")[-1]: (c.text or "") for c in it}

WWR = ["remote-sales-and-marketing-jobs", "remote-management-and-finance-jobs", "remote-customer-support-jobs", "remote-product-jobs"]
def weworkremotely(titles=None, categories=WWR):
    out = []
    for cat in categories:
        for x in _rss(f"https://weworkremotely.com/categories/{cat}.rss"):
            company, _, role = x.get("title", "").partition(": ")
            out.append(_mk("weworkremotely", role or company, company if role else None, x.get("region") or "", x.get("link"),
                           x.get("description"), x.get("type"), x.get("pubDate")))
    return out

def jobspresso(titles=None):
    out = []
    for x in _rss("https://jobspresso.co/feed/?post_type=job_listing"):
        company, _, loc = html.unescape(x.get("creator", "")).partition("<br>")
        out.append(_mk("jobspresso", x.get("title"), clean(company), clean(loc).replace("⚲", "").strip(), x.get("link"),
                       x.get("encoded") or x.get("description"), None, x.get("pubDate")))
    return out

BOARDS = {"himalayas": himalayas, "remotive": remotive, "remoteok": remoteok, "workingnomads": workingnomads,
          "weworkremotely": weworkremotely, "jobspresso": jobspresso}

OPEN = re.compile(r"worldwide|anywhere|global|europe|emea|\beu\b|france|french|cet|cest|gmt\+[12]|utc\+[12]", re.I)
US_ONLY_TEXT = re.compile(r"(must|need to|required to) (be|reside|live) (located )?in the (us|u\.s\.|usa|united states)|"
                          r"\b(us|u\.s\.|usa)[- ](only|based) (candidates|applicants|role|position)|authorized to work in the (us|united states)", re.I)

TERRITORY_TITLE = re.compile(r"\b(us|usa|u\.s\.|north america|amer|americas|canada|latam|apac|anz|ohio|texas|california|"
                             r"new york|nyc|midwest|northeast|southeast|southwest|pacific northwest|east coast|west coast|"
                             r"mid[- ]atlantic|new england|great lakes|tri[- ]state|bay area|rockies|mountain west|"
                             r"chicago|boston|seattle|austin|dallas|atlanta|denver|florida|carolinas?|ohio valley)\b", re.I)

def region_ok(j):
    """True if someone living in France can take the job. Himalayas gives explicit country lists; the others free text.
    A named place must explicitly be open (worldwide, Europe, EMEA, France or a European time zone): a role listed
    for "United Kingdom" or "Germany" usually needs the right to work there."""
    r = j.get("restrictions")
    if r: return any(re.search(r"france|europe|emea|worldwide", c, re.I) for c in r)
    if TERRITORY_TITLE.search(j.get("title") or ""): return False
    loc = re.sub(r"(?i)\b(remote|anywhere in the world)\b", lambda m: m.group(0) if "anywhere" in m.group(0).lower() else "", j.get("location") or "").strip(" ,-/")
    if loc and not OPEN.search(loc): return False
    return not US_ONLY_TEXT.search((j.get("description") or "")[:4000])
