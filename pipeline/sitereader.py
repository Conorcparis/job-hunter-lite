"""Read one careers page or job board the client gave us. Used by Target Companies and by the source finder (pipeline/finder.py).
Order: a known job platform (its public listing, no AI cost) -> an RSS/XML feed -> the built-in browser plus the
job_extract skill (cheap model). Pages that need a login or refuse automatic reading are NEVER worked around:
the result says so in plain English and the page goes to the client's manual-check list with its link.
Lite 2.0.1 (owner 30 Nov 2026): a page read with the built-in browser must also be allowed by the site's robots.txt."""
import re
import xml.etree.ElementTree as ET
from urllib import robotparser
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode
import requests
from . import http, sources
from .sources import UA, _job

PLATFORMS = [
    ("greenhouse", re.compile(r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/([^/?#]+)", re.I), sources.greenhouse),
    ("lever", re.compile(r"jobs(?:\.eu)?\.lever\.co/([^/?#]+)", re.I), sources.lever),
    ("ashby", re.compile(r"jobs\.ashbyhq\.com/([^/?#]+)", re.I), sources.ashby),
    ("workable", re.compile(r"apply\.workable\.com/([^/?#]+)", re.I), sources.workable),
    ("smartrecruiters", re.compile(r"(?:careers|jobs)\.smartrecruiters\.com/([^/?#]+)", re.I), sources.smartrecruiters),
    ("recruitee", re.compile(r"https?://([a-z0-9-]+)\.recruitee\.com", re.I), sources.recruitee),
]
PERSONIO = re.compile(r"https?://([a-z0-9-]+)\.jobs\.personio\.(de|com)", re.I)
LOGIN_WORDS = re.compile(r"\b(sign in|log in|login|se connecter|connexion|identifiez-vous|créer un compte|create an account)\b", re.I)
BLOCK_WORDS = re.compile(r"captcha|access denied|request rejected|are you a robot|verify you are human|cloudflare|enable javascript", re.I)

REASONS = {
    "working": "",
    "no_jobs": "We opened the page but found no jobs on it. Try the page that lists the jobs.",
    "needs_login": "This page asks you to sign in, so Job Hunter Lite can't read it.",
    "blocked": "This site does not allow automatic reading.",
    "timeout": "The page took too long to open.",
    "error": "We couldn't read this page.",
    "bad_address": "That doesn't look like a web address.",
    "needs_ai": "This careers page is not on a job platform, so reading it needs an AI: switch one on in Settings.",
    "robots": "This site's rules for automatic reading (its robots.txt) ask programs not to read this page, so Job Hunter Lite doesn't. Check it by hand.",
}
ROBOTS_AGENT = "JobHunterLite"
_robots = {}


def _robots_get(url):                                     # network seam (patched in tests)
    return requests.get(url, headers=UA, timeout=8, allow_redirects=True)


def robots_ok(url):
    """True when the site's robots.txt lets a program read this address. Only a robots.txt that is there and says no
    blocks a page. RFC 9309: a missing file (4xx) means no rules; a server error (5xx) means assume no. An unreachable site is
    left to the page read itself, which then fails with its own plain reason. Cached per site."""
    p = urlparse(url); base = f"{p.scheme}://{p.netloc}"
    if base not in _robots:
        rp = robotparser.RobotFileParser()
        try:
            r = _robots_get(base + "/robots.txt")
            if r.status_code >= 500: rp.disallow_all = True
            elif r.status_code < 400 and "<html" not in (r.text or "")[:500].lower(): rp.parse((r.text or "").splitlines())
            else: rp.allow_all = True
        except requests.RequestException: rp.allow_all = True
        _robots[base] = rp
    return _robots[base].can_fetch(ROBOTS_AGENT, url)

def clean_url(url):
    """Trim tracking junk, add https. Raises ValueError with a friendly message for anything that is not a web address."""
    u = (url or "").strip()
    if u and not re.match(r"https?://", u, re.I) and "." in u and " " not in u: u = "https://" + u
    p = urlparse(u)
    if p.scheme not in ("http", "https") or not p.netloc or "." not in p.netloc: raise ValueError(REASONS["bad_address"])
    q = [(k, v) for k, v in parse_qsl(p.query) if not re.match(r"(utm_|fbclid|gclid|mc_|ref$|source$|trk)", k, re.I)]
    return urlunparse((p.scheme, p.netloc.lower(), p.path.rstrip("/") or "/", "", urlencode(q), ""))

def detect(url):
    """-> (platform, slug) for a known job platform, ("personio", slug), ("feed", None) or ("page", None)."""
    for name, rx, _ in PLATFORMS:
        m = rx.search(url)
        if m: return name, m.group(1)
    m = PERSONIO.search(url)
    if m: return "personio", m.group(1)
    if re.search(r"\.(rss|xml)(\?|$)|/feed/?(\?|$)|/rss/", url, re.I): return "feed", None
    return "page", None

def personio(slug):
    root = ET.fromstring(http.get_text(f"https://{slug}.jobs.personio.de/xml", headers=UA, timeout=30).encode("utf-8"))
    out = []
    for p in root.iter("position"):
        g = lambda t: (p.findtext(t) or "").strip()
        desc = " ".join((d.findtext("value") or "") for d in p.iter("jobDescription"))
        out.append(_job(f"personio:{slug}", True, g("name"), slug, g("office"), f"https://{slug}.jobs.personio.de/job/{g('id')}",
                        desc, g("employmentType") or g("schedule"), g("createdAt")))
    return out

def feed(url):
    from .remote_boards import _rss
    out = []
    for x in _rss(url):
        out.append(_job("feed", True, x.get("title"), None, x.get("location") or "", x.get("link"), x.get("description") or x.get("encoded"), None, x.get("pubDate")))
    return out

def read(cfg, url, name=None):
    """-> {"jobs": [...], "method": "platform name" | "feed" | "browser", "status": key of REASONS, "reason": plain English, "examples": [3 titles]}"""
    kind, slug = detect(url)
    try:
        if kind == "personio": jobs, method = personio(slug), "personio"
        elif kind == "feed": jobs, method = feed(url), "feed"
        elif kind != "page":
            fn = next(f for n, _, f in PLATFORMS if n == kind); jobs, method = fn(slug), kind
        else:
            from asx import call as _call
            if not (_call.ai_on(cfg) and (cfg.get("features") or {}).get("careers_pages", True)): return _res([], "browser", "needs_ai")
            if not robots_ok(url): return _res([], "browser", "robots")
            jobs, method = sources.page(cfg, {"url": url, "company": name, "site": "own"}), "browser"
            if not jobs:
                try: text = sources.fetch.markdown(cfg, url)[:6000]
                except Exception: text = ""
                if BLOCK_WORDS.search(text): return _res([], method, "blocked")
                if LOGIN_WORDS.search(text) and len(text) < 2500: return _res([], method, "needs_login")
    except requests.HTTPError as e:
        code = getattr(e.response, "status_code", 0)
        return _res([], kind, "needs_login" if code in (401, 407) else "blocked" if code in (403, 429) else "no_jobs" if code == 404 else "error", technical=repr(e))
    except requests.Timeout as e: return _res([], kind, "timeout", technical=repr(e))
    except requests.ConnectionError as e: return _res([], kind, "error", technical=repr(e))
    except Exception as e:
        msg = repr(e).lower()
        st = "timeout" if "timeout" in msg or "timed out" in msg else "blocked" if "403" in msg or "forbidden" in msg else "needs_login" if "401" in msg else "error"
        return _res([], kind, st, technical=repr(e))
    for j in jobs:
        if name and not j.get("company"): j["company"] = name
    return _res(jobs, method, "working" if jobs else "no_jobs")

def _res(jobs, method, status, technical=None):
    return {"jobs": jobs, "method": method, "status": status, "reason": REASONS.get(status, REASONS["error"]),
            "examples": [j["title"] for j in jobs[:3]], "count": len(jobs), "technical": technical}
