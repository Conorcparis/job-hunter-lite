"""Source finder (pipeline/finder.py), the careers-page reader on Target Companies, and Adzuna connect/check.
All network faked. Run: python tests/test_finder.py"""
import json, os, shutil, sys, tempfile
from pathlib import Path
from types import SimpleNamespace as NS

SRC = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp()); os.environ["ASX_ROOT"] = str(TMP); os.environ["OPENROUTER_API_KEY"] = "test"
os.environ["ASX_LLM_PROVIDER"] = "openrouter"
for k in ("ADZUNA_APP_ID", "ADZUNA_APP_KEY", "FT_CLIENT_ID", "FT_CLIENT_SECRET"): os.environ.pop(k, None)
shutil.copytree(SRC / "skills", TMP / "skills"); os.chdir(TMP); sys.path.insert(0, str(SRC))

import requests
from asx import call, config, db
from pipeline import finder, http, targets
from workflows import daily_jobs as wf

config.write_default_config(); db.init_db()
db.set_state("profile", {"target_roles": ["Head of Customer Success"], "seniority": "senior", "years_experience": 12,
                         "skills": [{"name": "customer success", "years": 8}], "languages": [], "locations": ["Lyon"], "summary": "CS lead"})

# ---------------------------------------------------------------- fakes
SENT, GETS = [], []
SUGGEST = {"companies": [
    {"name": "Brightdesk", "careers_url": "https://boards.greenhouse.io/brightdesk", "why": "B2B SaaS, hires CS leads"},
    {"name": "Northwind", "careers_url": "northwind.example/careers", "why": "SaaS scale-up in Lyon"},
    {"name": "Contoso", "careers_url": "https://contoso.example/jobs", "why": "Large employer"},
    {"name": "Ghost Corp", "careers_url": "https://ghost.example/careers", "why": "does not exist"},
    {"name": "Already Watched", "careers_url": "https://watched.example/careers", "why": "dup"}]}
def fake_post(url, headers, payload, timeout):
    SENT.append(payload)
    return 200, {"choices": [{"message": {"content": json.dumps(SUGGEST)}, "finish_reason": "stop"}], "usage": {"cost": 0.002}}
class R:
    def __init__(self, url, code, text=""): self.url, self.status_code, self.text = url, code, text
def fake_page(url):
    GETS.append(url)
    if "northwind" in url: return R("https://northwind.example/careers", 200, '<a href="https://jobs.lever.co/northwind/abc">Open roles</a>')
    if "contoso" in url: return R("https://contoso.example/jobs", 200, "<h1>Jobs at Contoso</h1>")
    if "ghost" in url: raise requests.ConnectionError("no such host")
    raise AssertionError(url)
def fake_get_json(url, params=None, headers=None, timeout=30):
    if "nominatim" in url:
        assert params["countrycodes"] in ("fr", "jp") and "JobHunterLite" in headers["User-Agent"]
        return [{"lat": "45.7578", "lon": "4.8320"}] if params["q"] == "Lyon" else []
    if "adzuna" in url:
        if "/jobs/jp/" in url: raise http_err(404)
        return {"count": 321, "results": [{"title": "x"}]}
    if "greenhouse" in url:
        return {"jobs": [{"title": "Head of Customer Success", "location": {"name": "Lyon"}, "absolute_url": "https://boards.greenhouse.io/brightdesk/jobs/1",
                          "content": "Lead our CS team. " * 30, "updated_at": "2026-11-20T10:00:00Z"}]}
    raise AssertionError(url)
def http_err(code): r = requests.Response(); r.status_code = code; return requests.HTTPError(response=r)
call._post, call._sleep, finder._get, http.get_json = fake_post, lambda s: None, fake_page, fake_get_json

# ---------------------------------------------------------------- 1. lock in the place
try: finder.suggest(); raise AssertionError("suggest without a place")
except ValueError as e: assert "set-place" in str(e)
wf.cmd_set_place(NS(country="FR", city="Lyon", radius_km=25, no_remote=False))
cfg = config.load_config(); pl = cfg["pipeline"]["place"]; s = cfg["pipeline"]["sources"]
assert pl == {"country": "fr", "country_name": "France", "city": "Lyon", "radius_km": 25, "remote": True, "lat_lng": "45.7578,4.8320"}, pl
assert cfg["pipeline"]["locations"][0] == "lyon" and "remote" in cfg["pipeline"]["locations"]
assert s["adzuna"]["country"] == "fr" and s["adzuna"]["where"] == "Lyon" and not s["adzuna"]["enabled"]
assert s["wttj"]["lat_lng"] == "45.7578,4.8320" and s["wttj"]["radius_km"] == 25 and s["wttj"]["enabled"] is False, "WTTJ prepared, never switched on"
print("ok: set-place fills the location rule, Adzuna country/city and the WTTJ centre (WTTJ stays off)")

# ---------------------------------------------------------------- 2. the proposal for this place and CV
targets.add({"name": "Already Watched", "url": "https://watched.example/careers"})
p = finder.suggest()
src = {x["id"]: x for x in p["sources"]}
assert src["adzuna"]["status"] == "needs_key" and src["adzuna"]["signup"] == "https://developer.adzuna.com/signup"
assert src["francetravail"]["status"] == "needs_key" and src["remote"]["status"] == "ready" and src["wttj"].get("flag")
assert {x["id"] for x in p["links"]} >= {"apec", "hellowork", "linkedin"}, "sources Lite does not read are links, LinkedIn always one"
st = SENT[-1]["messages"][-1]["content"]
assert "Head of Customer Success" in st and "Lyon" in st and "Already Watched" in st, "CV roles, place and exclusions reach the skill"
by = {c["name"]: c for c in p["companies"]}
assert "Already Watched" not in by, "a company already watched is not suggested again"
assert by["Brightdesk"]["ok"] and by["Brightdesk"]["platform"] == "greenhouse" and by["Brightdesk"]["slug"] == "brightdesk"
assert by["Northwind"]["ok"] and by["Northwind"]["platform"] == "lever" and by["Northwind"]["slug"] == "northwind", "ATS found inside the careers page"
assert by["Contoso"]["ok"] and by["Contoso"]["platform"] == "page" and "browser" in by["Contoso"]["how"]
assert not by["Ghost Corp"]["ok"] and "did not load" in by["Ghost Corp"]["reason"], "an address that does not load is dropped"
assert not any("greenhouse" in g for g in GETS), "a known platform URL is not even fetched"
print("ok: proposal = catalogue sources (honest kinds) + suggested employers, each opened: ATS detected, dead links dropped")

# ---------------------------------------------------------------- 3. apply
done = finder.apply()
cfg = config.load_config(); s = cfg["pipeline"]["sources"]
assert s["greenhouse"] == ["brightdesk"] and s["lever"] == ["northwind"], (s["greenhouse"], s["lever"])
assert "Contoso" in done["targets"] and any(c["name"] == "Contoso" for c in targets.list_companies())
assert cfg["pipeline"]["tracks"]["remote"]["titles"] == ["Head of Customer Success"] and "remote boards (Remote tab)" in done["enabled"]
assert not s["adzuna"]["enabled"] and any("Adzuna" in x and "signup" in x for x in done["skipped"])
assert not s["wttj"]["enabled"] and any("Welcome to the Jungle" in x for x in done["skipped"])
again = finder.apply(); assert not again["ats"] and not again["targets"], "applying twice adds nothing twice"
print("ok: apply -> ATS boards read daily for free, other pages to Target Companies, remote tab; keyed / flagged sources wait")

# ---------------------------------------------------------------- 4. Adzuna: sign up, connect, live check, linked in
wf.cmd_connect_adzuna(NS(app_id="abcd1234", app_key="0123456789abcdef0123"))
env = (TMP / ".env").read_text(encoding="utf-8")
assert "ADZUNA_APP_ID=abcd1234" in env and os.environ["ADZUNA_APP_KEY"] == "0123456789abcdef0123"
assert config.load_config()["pipeline"]["sources"]["adzuna"]["enabled"] is True, "a passing check links Adzuna in"
assert finder.suggest(use_ai=False)["sources"][0]["status"] == "ready"
try: finder.connect_adzuna("x", "y"); raise AssertionError("bad key accepted")
except ValueError as e: assert "developer.adzuna.com" in str(e)
wf.cmd_connect_adzuna(NS(app_id="abcd1234", app_key="fedcba98765432100000"))
assert (TMP / ".env").read_text(encoding="utf-8").count("ADZUNA_APP_KEY=") == 1, "reconnecting replaces the key, never duplicates it"
print("ok: connect-adzuna saves the key in .env, tests it live for the country, links Adzuna in")

# ---------------------------------------------------------------- 5. a country with no catalogue entry and no Adzuna
wf.cmd_set_place(NS(country="jp", city="Nowhere-ville", radius_km=10, no_remote=True))
p = finder.suggest(use_ai=False)
assert config.load_config()["pipeline"]["place"]["lat_lng"] is None
assert not any(x["id"] in ("adzuna", "remote") for x in p["sources"]) and any("Adzuna does not cover" in n for n in p["notes"])
assert any("No country-specific sources" in n for n in p["notes"]) and any("no AI" in n for n in p["notes"])
from pipeline import checks
ok, msg = checks.check_adzuna(config.load_config(), "manager"); assert ok is False and "does not cover" in msg
print("ok: an uncovered country says so plainly (no Adzuna, no catalogue yet); employers' own pages still work")

# ---------------------------------------------------------------- 6. Target Companies read through the job platform (no AI, no browser)
targets.add({"name": "Brightdesk", "url": "https://boards.greenhouse.io/brightdesk"})
cfg = config.load_config(); n = targets.check(cfg, [c["id"] for c in targets.list_companies() if c["name"] == "Brightdesk"])
c = next(c for c in targets.list_companies() if c["name"] == "Brightdesk")
assert n == 1 and c["method"] == "greenhouse" and c["status"] == "working" and c["roles"][0]["title"] == "Head of Customer Success"
print("ok: a target company on a known job platform is read through its public listing (free)")
print("\nFINDER TESTS PASSED")
