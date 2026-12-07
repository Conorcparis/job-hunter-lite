"""Collectors. Each returns normalized job dicts. A failing source is logged and skipped, never fatal."""
import glob, hashlib, html, json, os, re, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from asx import db, inject
from asx.skill import run_skill
from . import fetch, http

WF = "daily_jobs"

def clean(text):
    t = html.unescape(html.unescape(text or ""))
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)).strip()

def norm(s): return re.sub(r"[^a-z0-9àâçéèêëîïôûùüÿœ]+", " ", (s or "").lower()).strip()

def job_id(job):
    city = norm(re.sub(r"\(.*?\)", "", (job.get("location") or "")).split(",")[0])   # "Paris (hybrid)" == "Paris, IDF"
    return hashlib.sha1(f"{norm(job.get('company'))}|{norm(job['title'])}|{city}".encode()).hexdigest()[:12]

def _iso(v):
    if not v: return None
    try:
        if isinstance(v, (int, float)): return datetime.fromtimestamp(v / 1000, timezone.utc).date().isoformat()
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")).date().isoformat()
    except ValueError: return None

def _job(source, direct, title, company, location, url, description, contract=None, posted=None):
    j = {"source": source, "direct": direct, "title": clean(title), "company": clean(company),
         "location": clean(location), "url": url, "description": clean(description),
         "contract": (contract or "").lower() or None, "posted_at": _iso(posted)}
    j["id"] = job_id(j); return j

def greenhouse(board):
    d = http.get_json(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs", params={"content": "true"})
    return [_job(f"greenhouse:{board}", True, x["title"], board, (x.get("location") or {}).get("name"),
                 x["absolute_url"], x.get("content"), posted=x.get("updated_at")) for x in d.get("jobs", [])]

def lever(company):
    d = http.get_json(f"https://api.lever.co/v0/postings/{company}", params={"mode": "json"})
    return [_job(f"lever:{company}", True, x["text"], company, (x.get("categories") or {}).get("location"),
                 x["hostedUrl"], x.get("descriptionPlain"), (x.get("categories") or {}).get("commitment"),
                 x.get("createdAt")) for x in d]

def ashby(org):
    d = http.get_json(f"https://api.ashbyhq.com/posting-api/job-board/{org}")
    return [_job(f"ashby:{org}", True, x["title"], org, x.get("location"), x.get("jobUrl"),
                 x.get("descriptionHtml") or x.get("descriptionPlain"), x.get("employmentType"), x.get("publishedAt"))
            for x in d.get("jobs", []) if x.get("isListed", True)]

def smartrecruiters(company):
    d = http.get_json(f"https://api.smartrecruiters.com/v1/companies/{company}/postings", params={"limit": 100})
    out = []
    for x in d.get("content", []):
        loc = x.get("location") or {}
        out.append(_job(f"smartrecruiters:{company}", True, x["name"], (x.get("company") or {}).get("name") or company,
                        ", ".join(v for v in (loc.get("city"), loc.get("country")) if v) + (" remote" if loc.get("remote") else ""),
                        f"https://jobs.smartrecruiters.com/{company}/{x['id']}",
                        " ".join(filter(None, [(x.get("function") or {}).get("label"), (x.get("experienceLevel") or {}).get("label")])),
                        (x.get("typeOfEmployment") or {}).get("label"), x.get("releasedDate")))
    return out

def recruitee(company):
    d = http.get_json(f"https://{company}.recruitee.com/api/offers/")
    return [_job(f"recruitee:{company}", True, x["title"], x.get("company_name") or company, x.get("location"),
                 x.get("careers_url"), (x.get("description") or "") + " " + (x.get("requirements") or ""),
                 x.get("employment_type_code"), x.get("published_at")) for x in d.get("offers", [])]

def workable(account):
    d = http.post_json(f"https://apply.workable.com/api/v3/accounts/{account}/jobs", {"query": "", "location": []}, timeout=30)
    return [_job(f"workable:{account}", True, x["title"], account,
                 ", ".join(v for v in ((x.get("location") or {}).get("city"), (x.get("location") or {}).get("country")) if v)
                 + (" remote" if x.get("remote") else ""),
                 f"https://apply.workable.com/{account}/j/{x['shortcode']}/", x.get("department") and " ".join(x["department"]) or "",
                 x.get("type"), x.get("published")) for x in d.get("results", [])]

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"}
WTTJ_ALGOLIA = ("https://csekhvms53-dsn.algolia.net/1/indexes/*/queries",   # public search key shipped in the site's own JS
                {"x-algolia-application-id": "CSEKHVMS53", "x-algolia-api-key": "4bd8f6215d0cc52b26430765769e65a0",
                 "Referer": "https://www.welcometothejungle.com/", "Origin": "https://www.welcometothejungle.com"})

def wttj(cfg, titles):
    """Welcome to the Jungle via the same Algolia search its website uses (no login, no LLM)."""
    a, out = cfg["pipeline"]["sources"]["wttj"], {}
    since = time.time() - a["max_days_old"] * 86400
    for t in titles[: a["max_queries"]]:
        params = (f"query={quote(t)}&hitsPerPage={a['hits']}&aroundLatLng={a['lat_lng']}"
                  f"&aroundRadius={a['radius_km'] * 1000}&numericFilters=published_at_timestamp>{int(since)}")
        d = http.post_json(WTTJ_ALGOLIA[0], {"requests": [{"indexName": a["index"], "params": params}]},
                           headers={**UA, **WTTJ_ALGOLIA[1]}, timeout=30)
        for x in d["results"][0]["hits"]:
            org = x.get("organization") or {}
            url = f"https://www.welcometothejungle.com/fr/companies/{org.get('slug')}/jobs/{x['slug']}"
            loc = ", ".join(dict.fromkeys(o.get("city") for o in x.get("offices", []) if o.get("city")))
            remote = {"fulltime": " (full remote)", "partial": " (hybrid/télétravail)", "punctual": " (télétravail ponctuel)"}.get(x.get("remote"), "")
            desc = "\n".join(filter(None, [x.get("key_missions") and "Missions: " + " ".join(x["key_missions"]), x.get("profile"),
                   x.get("salary_yearly_minimum") and f"Salary from {x['salary_yearly_minimum']} {x.get('salary_currency') or ''}"]))
            contract = {"full_time": "cdi", "temporary": "cdd", "internship": "stage", "apprenticeship": "alternance",
                        "freelance": "freelance"}.get(x.get("contract_type"), x.get("contract_type"))
            j = _job("wttj", False, x["name"], org.get("name"), loc + remote, url, desc, contract, x.get("published_at"))
            j["loc_ok"] = True                                     # the search is already radius-limited (wttj.lat_lng, radius_km)
            out[j["id"]] = j
        time.sleep(0.3)
    return list(out.values())

def describe(cfg, job):
    """Enrich (the full posting text for a thin job) is a paid Job Fair AI feature: Lite never fetches it."""
    return ""

def page_markdown(cfg, url, main=True, wait=None):
    """Crawl4AI by default; Firecrawl only when FIRECRAWL_URL / FIRECRAWL_API_KEY is set (pipeline/fetch.py)."""
    return fetch.markdown(cfg, url, main, wait)

def firecrawl_markdown(cfg, url, main=True, wait=None):
    return fetch.firecrawl(url, main, wait)

def page(cfg, entry):
    """entry: url string or {url, company?, main?: false for listing pages Firecrawl's main-content filter drops, wait?: ms}."""
    from asx import call as _call
    if not (_call.ai_on(cfg) and (cfg.get("features") or {}).get("careers_pages", True)):
        raise RuntimeError("reading a careers page needs an AI and the 'Careers pages' switch (Settings); "
                           "pages on a job platform (Greenhouse, Lever...) are read without one")
    e = {"url": entry} if isinstance(entry, str) else entry
    url, company = e["url"], e.get("company")
    md = fetch.trim(page_markdown(cfg, url, e.get("main", True), e.get("wait")))       # no images or menu rows: fewer tokens
    ctx = inject.build_context(WF, untrusted_snippets=[{"source": url, "content": md}], recent_decisions=0)
    out = run_skill("job_extract", ctx, workflow=WF, step="collect_pages")
    return [_job(f"{e.get('site', 'page')}:{url}", True, x["title"], x.get("company") or company, x.get("location"),
                 x.get("url") or url, x.get("snippet"), x.get("contract")) for x in out["jobs"]]

def adzuna(cfg, titles):
    """Normal searches, then `contract_queries` extra searches with Adzuna's contract=1 filter (fixed-term / CDD /
    mission jobs), so they are not buried under permanent roles."""
    a = cfg["pipeline"]["sources"]["adzuna"]; jobs = []
    queries = [(t, {}) for t in titles[: a.get("max_queries", 40)]] + \
              [(t, {"contract": 1}) for t in titles[: a.get("contract_queries", 4)]]
    for t, extra in queries:
        time.sleep(a.get("pause_s", 1.0))               # free tier: 25 req/min
        cc = a.get("country") or (cfg["pipeline"].get("place") or {}).get("country") or "fr"
        d = http.get_json(f"https://api.adzuna.com/v1/api/jobs/{cc}/search/1",
            params={"app_id": os.environ["ADZUNA_APP_ID"], "app_key": os.environ["ADZUNA_APP_KEY"], "what": t,
                    "where": a["where"], "max_days_old": a["max_days_old"], "results_per_page": 50,
                    "content-type": "application/json", **extra})
        jobs += [_job("adzuna", False, x["title"], (x.get("company") or {}).get("display_name"),
                      (x.get("location") or {}).get("display_name"), x["redirect_url"], x.get("description"),
                      x.get("contract_type") or x.get("contract_time") or ("contract" if extra else None), x.get("created"))
                 for x in d.get("results", [])]
    return jobs

FT_TOKEN_URL = "https://entreprise.francetravail.fr/connexion/oauth2/access_token?realm=/partenaire"
FT_SEARCH = "https://api.francetravail.io/partenaire/offresdemploi/v2/offres/search"
_ft_tok = {"v": None, "exp": 0.0}
def _pause(): time.sleep(0.15)                     # stay under France Travail's rate limit (patched in tests)

def _ft_token():
    if _ft_tok["v"] and time.time() < _ft_tok["exp"] - 30: return _ft_tok["v"]
    if not (os.environ.get("FT_CLIENT_ID") and os.environ.get("FT_CLIENT_SECRET")):
        raise RuntimeError("FT_CLIENT_ID / FT_CLIENT_SECRET not set")
    d = http.post_form(FT_TOKEN_URL, {"grant_type": "client_credentials", "client_id": os.environ["FT_CLIENT_ID"],
                                      "client_secret": os.environ["FT_CLIENT_SECRET"], "scope": "api_offresdemploiv2 o2dsoffre"})
    _ft_tok.update(v=d["access_token"], exp=time.time() + int(d.get("expires_in", 1500))); return d["access_token"]

def ft_search(params):
    _pause()
    return http.get_json(FT_SEARCH, params=params, headers={"Authorization": f"Bearer {_ft_token()}"})

def ft_map(x):
    o = x.get("origineOffre") or {}
    url = o.get("urlOrigine") or f"https://candidat.francetravail.fr/offres/recherche/detail/{x['id']}"
    j = _job("francetravail", False, x["intitule"], (x.get("entreprise") or {}).get("nom"),
             (x.get("lieuTravail") or {}).get("libelle"), url, x.get("description"), x.get("typeContrat"), x.get("dateCreation"))
    j["loc_ok"] = True                                             # we query by departement, so the API already filtered
    j["via_apec"] = "apec" in json.dumps(o).lower()                # does this offer originate from Apec?
    return j

def france_travail(cfg, titles):
    a, out = cfg["pipeline"]["sources"]["francetravail"], {}
    for t in titles[: a["max_queries"]]:
        for dep in a["departements"] or [None]:                       # no departements set = all of France
            for page in range(a["max_pages"]):
                rows = (ft_search({"motsCles": t, **({"departement": dep} if dep else {}), "publieeDepuis": a["max_days_old"],
                                   "range": f"{page * 150}-{page * 150 + 149}"}) or {}).get("resultats", [])
                for x in rows:
                    j = ft_map(x)
                    if not dep: j.pop("loc_ok", None)                  # only a departement query is already location-filtered
                    out[x["id"]] = j
                if len(rows) < 150: break
    return list(out.values())

def inbox(cfg):
    """Drop-in for your existing scraper: any .json/.jsonl in inbox/ with title, company, url, description..."""
    jobs = []
    for f in glob.glob(str(Path(cfg["pipeline"]["sources"]["inbox_dir"]) / "*.json*")):
        txt = Path(f).read_text()
        rows = [json.loads(l) for l in txt.splitlines() if l.strip()] if f.endswith("l") else json.loads(txt)
        for x in (rows if isinstance(rows, list) else [rows]):
            if x.get("title") and x.get("url"):
                jobs.append(_job(x.get("source", "inbox"), False, x["title"], x.get("company"), x.get("location"),
                                 x["url"], x.get("description"), x.get("contract"), x.get("posted_at")))
    return jobs

def own_site(cfg, o):
    """One of your own sites or a job board you ticked (Job sites screen, Lite 2.0.1): read like a Target Company page, through
    its job platform when it has one, else the built-in browser (which obeys robots.txt). A page Lite cannot read is a failed
    source in the report, not 0 jobs."""
    from . import sitereader
    r = sitereader.read(cfg, o["url"], o.get("name"))
    if r["status"] not in ("working", "no_jobs"): raise RuntimeError(r["reason"])
    return r["jobs"]

def collect(cfg, titles=()):
    s, jobs = cfg["pipeline"]["sources"], []
    paused = set(s.get("paused") or [])                    # job-platform boards switched off on the Job sites screen
    tasks = [(f"greenhouse:{b}", lambda b=b: greenhouse(b)) for b in s["greenhouse"] if f"greenhouse:{b}" not in paused] + \
            [(f"lever:{c}", lambda c=c: lever(c)) for c in s["lever"] if f"lever:{c}" not in paused] + \
            [(f"{ats}:{c}", lambda f=f, c=c: f(c)) for ats, f in (("ashby", ashby), ("smartrecruiters", smartrecruiters),
                ("recruitee", recruitee), ("workable", workable)) for c in s.get(ats, []) if f"{ats}:{c}" not in paused] + \
            [(f"page:{p if isinstance(p, str) else p.get('site', '') + ' ' + p['url']}", lambda p=p: page(cfg, p)) for p in s["pages"]] + \
            [(f"own:{o['name']}", lambda o=o: own_site(cfg, o)) for o in s.get("own") or [] if o.get("on")] + [("inbox", lambda: inbox(cfg))]
    if s["adzuna"].get("enabled") and titles: tasks.append(("adzuna", lambda: adzuna(cfg, titles)))
    if s["francetravail"].get("enabled") and titles: tasks.append(("francetravail", lambda: france_travail(cfg, titles)))
    if s.get("wttj", {}).get("enabled") and titles: tasks.append(("wttj", lambda: wttj(cfg, titles)))
    def run(task):
        name, fn = task
        try: return name, fn(), None
        except Exception as e: return name, [], e
    report = {}
    with ThreadPoolExecutor(max(1, cfg["pipeline"].get("collect_workers", 8))) as ex:   # sources are independent
        for name, got, err in ex.map(run, tasks):
            if err is None: jobs += got; report[name] = len(got); print(f"  {name}: {len(got)} jobs")
            else:
                report[name] = None
                db.log_error(WF, "collect", None, "source_failed", f"{name}: {err!r}"); print(f"  {name}: FAILED ({err!r})")
    db.set_state("collect_report", report)
    return jobs
