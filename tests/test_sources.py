"""France Travail collector and the check-sources link/unlink logic. All network faked. (Lite has no LinkedIn or Apec scraping.)"""
import json, os, shutil, sys, tempfile
from pathlib import Path
from types import SimpleNamespace as NS
import requests

SRC = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp()); os.environ["ASX_ROOT"] = str(TMP); os.environ["OPENROUTER_API_KEY"] = "test"
os.environ["ASX_LLM_PROVIDER"] = "openrouter"          # these tests fake OpenRouter (call._post); the Claude-plan path has its own seam (call._cc_exec)
for k in ("FT_CLIENT_ID", "FT_CLIENT_SECRET"): os.environ.pop(k, None)
shutil.copytree(SRC / "skills", TMP / "skills"); os.chdir(TMP); sys.path.insert(0, str(SRC))

from asx import call, config, db
from pipeline import filters, http, sources
from workflows import daily_jobs as wf

CAP = {"ft_calls": []}
def http_err(code): r = requests.Response(); r.status_code = code; return requests.HTTPError(response=r)
MODE = {"ft": "ok"}

FT_ROWS = [
  {"id": "A1", "intitule": "Content Marketing Manager", "description": "B2B SaaS " * 60, "dateCreation": "2026-10-05T08:00:00.000Z",
   "lieuTravail": {"libelle": "75 - PARIS 08"}, "entreprise": {"nom": "Zeta"}, "typeContrat": "CDI",
   "origineOffre": {"origine": "2", "urlOrigine": "https://www.apec.fr/candidat/recherche-emploi.html/emploi/detail-offre/178W", "partenaires": [{"nom": "APEC"}]}},
  {"id": "A2", "intitule": "Marketing Manager", "lieuTravail": {"libelle": "75 - PARIS 01"}, "entreprise": {}, "typeContrat": "CDD", "origineOffre": {"origine": "1"}},
  {"id": "A3", "intitule": "Brand Manager", "lieuTravail": {"libelle": "92 - NANTERRE"}, "entreprise": {"nom": "Eta"}, "typeContrat": "CDI", "origineOffre": {"origine": "1"}},
]
def fake_post_form(url, data, timeout=30):
    assert "realm=/partenaire" in url and data["grant_type"] == "client_credentials" and "api_offresdemploiv2" in data["scope"]
    if MODE["ft"] == "auth_fail": raise http_err(401)
    return {"access_token": "tok", "expires_in": 1499}
def fake_get_json(url, params=None, headers=None, timeout=30):
    assert "francetravail.io" in url and headers["Authorization"] == "Bearer tok"; CAP["ft_calls"].append(params)
    if MODE["ft"] == "shape": return {"resultats": [{"id": "X"}]}                      # missing intitule
    return {"resultats": FT_ROWS}
def fake_post_json(url, payload, headers=None, timeout=90):
    return {"data": {"markdown": "# Example Domain\n" + "This domain is for examples. " * 10}}   # firecrawl
def fake_llm_post(url, headers, payload, timeout):
    if "questions" in payload: return 200, {"answers": {"match": {"type": "noul", "noul": 0.97}}, "usage": {"cost": 0.00003}}
    return 200, {"choices": [{"message": {"content": '{"ok": true}'}}], "usage": {"cost": 0.0001}}

http.post_form, http.get_json, http.post_json = fake_post_form, fake_get_json, fake_post_json
call._post, call._sleep, sources._pause = fake_llm_post, lambda s: None, lambda: None
config.write_default_config(); config.update_config(["pipeline", "sources", "francetravail", "departements"], ["75", "92"])
config.update_config(["pipeline", "locations"], ["paris"]); db.init_db()
db.set_state("profile", {"target_roles": ["Product Marketing Manager"]})
def enabled(n): return config.load_config()["pipeline"]["sources"][n]["enabled"]

# 1. no credentials: skipped, nothing linked
try: wf.cmd_check_sources(NS(only=["francetravail"]))
except SystemExit: raise AssertionError("skipped sources must not fail the run")
assert not enabled("francetravail"); print("ok: no credentials -> SKIP, not linked")

# 2. credentials + healthy APIs: PASS and linked in; Apec coverage measured
os.environ.update(FT_CLIENT_ID="id", FT_CLIENT_SECRET="sec")
wf.cmd_check_sources(NS(only=["francetravail", "firecrawl", "jev", "llm"]))
assert enabled("francetravail"); assert db.get_state("source_checks")["francetravail"]["ok"] is True
assert "1 appear to originate from Apec" in db.get_state("source_checks")["francetravail"]["msg"]
print("ok: healthy -> PASS, LINKED IN, Apec coverage reported")

# 3. collection through the real collector + hard rules
cfg = config.load_config(); jobs = sources.collect(cfg, ["Product Marketing Manager"])
by = {j["title"]: j for j in jobs}
assert {"Content Marketing Manager", "Marketing Manager", "Brand Manager"} <= set(by)
assert by["Content Marketing Manager"]["via_apec"] is True and by["Brand Manager"]["via_apec"] is False
assert filters.hard_filter(by["Brand Manager"], cfg) is None, "Nanterre must pass: API already filtered by departement"
assert "contract" in filters.hard_filter(by["Marketing Manager"], cfg), "CDD must be dropped"
print("ok: collectors map fields, location trust, CDD dropped")
nolocs = dict(cfg, pipeline=dict(cfg["pipeline"], locations=[]))
assert filters.hard_filter(dict(by["Brand Manager"], loc_ok=False, location="Lyon"), nolocs) is None, "no locations set = no location rule"
assert "location" in filters.hard_filter(dict(by["Brand Manager"], loc_ok=False, location="Lyon"), cfg), "a set location list still filters"
print("ok: an empty location list means no location rule")

# 4. API breaks later: FAIL and UNLINKED
MODE["ft"] = "shape"
try: wf.cmd_check_sources(NS(only=["francetravail"])); raise AssertionError("should exit 1")
except SystemExit as e: assert e.code == 1
assert not enabled("francetravail"); r = db.get_state("source_checks")
assert "unexpected answer" in r["francetravail"]["msg"]
print("ok: broken shape -> FAIL and UNLINKED:", r["francetravail"]["msg"][:40])

# 5. a source that fails during a daily run is logged, never fatal
config.update_config(["pipeline", "sources", "francetravail", "enabled"], True); MODE["ft"] = "shape"
jobs = sources.collect(config.load_config(), ["x"]); assert any(e["step"] == "collect" for e in db.unresolved_errors("daily_jobs"))
print("ok: runtime source failure logged, run continues")
print("\nSOURCE TESTS PASSED")
