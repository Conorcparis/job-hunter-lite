"""Live source/model checks. Each returns (ok, message): True = works, False = broken, None = skipped (no credentials).
Only True links a source into the pipeline (see `check-sources`)."""
import json, os
import requests
from asx import call
from . import http, sources

def _http_msg(e):
    code = getattr(getattr(e, "response", None), "status_code", None)
    hint = {401: "credentials rejected", 403: "key refused, or the app is not subscribed to Offres d'emploi v2", 402: "out of credit",
            429: "rate limited"}.get(code, "")
    return f"HTTP {code} {hint}".strip() if code else repr(e)

def check_francetravail(cfg, title):
    if not (os.environ.get("FT_CLIENT_ID") and os.environ.get("FT_CLIENT_SECRET")):
        return None, ("FT_CLIENT_ID / FT_CLIENT_SECRET not set. Create an app on francetravail.io and subscribe it to "
                      "'Offres d'emploi v2'.")
    deps = cfg["pipeline"]["sources"]["francetravail"]["departements"]
    try:
        rows = []
        for q in (title, "manager"):
            rows = (sources.ft_search({"motsCles": q, **({"departement": deps[0]} if deps else {}), "publieeDepuis": 7, "range": "0-49"}) or {}).get("resultats", [])
            if rows: break
        if not rows: return None, "auth OK but 0 results for two queries: inconclusive, not linked"
        mapped = [sources.ft_map(x) for x in rows[:10]]
        n_apec = sum(1 for x in rows if "apec" in json.dumps(x.get("origineOffre") or {}).lower())
        return True, (f"auth + search + field mapping OK; {len(rows)} results, {n_apec} appear to originate from Apec "
                      f"({'Apec partly covered' if n_apec else 'no Apec offers seen in this sample'})")
    except requests.RequestException as e: return False, _http_msg(e)
    except (KeyError, TypeError) as e: return False, f"unexpected answer (missing {e}); the service may have changed"
    except Exception as e: return False, repr(e)

def check_firecrawl(cfg, title=None):
    if not (os.environ.get("FIRECRAWL_URL") or os.environ.get("FIRECRAWL_API_KEY")):
        return None, "not set up (optional): Lite reads pages with its built-in browser (Crawl4AI)"
    where = os.environ.get("FIRECRAWL_URL") or "Firecrawl cloud"
    try:
        md = sources.firecrawl_markdown(cfg, "https://example.com")
        return (True, f"scraped example.com ({len(md)} chars) via {where}") if "xample" in md \
            else (False, f"reachable but no usable markdown ({len(md)} chars)")
    except requests.RequestException as e: return False, f"{where}: {_http_msg(e)}"
    except Exception as e: return False, repr(e)

def check_adzuna(cfg, title=None):
    if not (os.environ.get("ADZUNA_APP_ID") and os.environ.get("ADZUNA_APP_KEY")):
        return None, "ADZUNA_APP_ID / ADZUNA_APP_KEY not set. Free key: https://developer.adzuna.com/signup, then connect-adzuna"
    a = cfg["pipeline"]["sources"]["adzuna"]; cc = a.get("country") or (cfg["pipeline"].get("place") or {}).get("country") or "fr"
    try:
        d = http.get_json(f"https://api.adzuna.com/v1/api/jobs/{cc}/search/1",
                          params={"app_id": os.environ["ADZUNA_APP_ID"], "app_key": os.environ["ADZUNA_APP_KEY"], "what": title or "manager",
                                  "results_per_page": 5, "content-type": "application/json"})
        if not isinstance(d.get("results"), list): return False, "unexpected answer (no list of jobs); the service may have changed"
        return True, f"key OK for country '{cc}': {d.get('count', len(d['results']))} results for '{title}'"
    except requests.RequestException as e:
        code = getattr(getattr(e, "response", None), "status_code", 0)
        if code == 404: return False, f"Adzuna does not cover country '{cc}'"
        return False, _http_msg(e)
    except Exception as e: return False, repr(e)

def check_browser(cfg, title=None):
    """The built-in browser (Crawl4AI + Chromium) reads a tiny local test page: no outside website involved."""
    try:
        from pipeline import fetch
        md = fetch.selftest(); fetch.close()
        return True, f"built-in browser OK (read the local test page, {len(md)} chars)"
    except ImportError: return False, "Crawl4AI is not installed: pip install -r requirements.txt, then run crawl4ai-setup once"
    except Exception as e: return False, f"built-in browser could not start: {str(e)[:200]} (run crawl4ai-setup once)"

def check_jev(cfg, title=None):
    if not call.jev_on(cfg): return None, "Jev is off, or no OpenRouter key is set (Settings): the free screen is used"
    try:
        r = call.jev_call("CANDIDATE: product marketing manager.\n\nJOB POSTING:\nMarketing Manager at Acme",
                          {"match": {"type": "noul", "instructions": "Is this a marketing job?"}}, "check_sources", "jev")
        return True, f"{cfg['jev_model']} answered noul={r['match']:.2f} (typed output parsed OK)"
    except Exception as e: return False, str(e)

def check_llm(cfg, title=None):
    if not call.ai_on(cfg): return None, "no AI provider chosen (Settings): search, the free screen and the tracker still work"
    try:
        r = call.llm_call('Reply with JSON {"ok": true} and nothing else.', "ping", "check_sources", "llm",
                          expected_schema={"type": "object", "required": ["ok"], "properties": {"ok": {"type": "boolean"}}})
        return True, f"{call.provider(cfg)} answered correctly"
    except Exception as e: return False, str(e)

CHECKS = {"browser": check_browser, "firecrawl": check_firecrawl, "jev": check_jev, "llm": check_llm,
          "francetravail": check_francetravail, "adzuna": check_adzuna}
LINKABLE = {"francetravail", "adzuna"}          # sources that get switched on/off by their check result
