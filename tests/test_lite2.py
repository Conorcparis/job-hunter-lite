"""Job Hunter Lite 2.0 (owner 30 Nov 2026): the new names, the progress bar, the checks with Turn on, France Travail keys,
Help me (every article valid, every link and data-help in the app resolves), Connect your AI app (four apps, backups, broken
files never overwritten), skills for your AI (generated, in sync, YAML header) and the connector (real process: tools, prompts,
rules). Lite 2.0.1: the place from the CV, robots.txt, the Job sites list (tick, your own sites, big job boards tried once),
the daily search following it, the setup steps and the first setup after approval. All local: no network. Run: python tests/test_lite2.py"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp()); os.environ["ASX_ROOT"] = str(TMP)
os.environ["JHL_HOME"] = str(TMP / "home")
os.environ["JHL_CLAUDE_CONFIG"] = str(TMP / "home" / "Claude" / "claude_desktop_config.json")
for k in ("FT_CLIENT_ID", "FT_CLIENT_SECRET"): os.environ.pop(k, None)
shutil.copytree(SRC / "skills", TMP / "skills"); os.chdir(TMP); sys.path.insert(0, str(SRC))

from asx import config, db
from pipeline import aiskills, finder, helpdocs, settings, webapp

config.write_default_config(); db.init_db()
APP = (SRC / "web" / "app.html").read_text(encoding="utf-8")
CAREER = (SRC / "web" / "career.js").read_text(encoding="utf-8")
HELPJS = (SRC / "web" / "help.js").read_text(encoding="utf-8")

# ---------------------------------------------------------------- 1. names
assert "Daily Digest" not in APP and "first digest" not in APP and ">Build<" not in APP + CAREER
assert 'data-r="digest">Daily job search</a>' in APP and "No search yet. Your first search finds jobs" in APP
assert 'data-r="build">My CVs and letters</a>' in APP and ">My CVs and letters</h1>" in CAREER
assert APP.count('href="#/build/job:${esc(j.id)}"') >= 4 and "function startForJob" in CAREER      # Create my CV on every job (card, tracker, board, job page)
assert "Write my CV" in CAREER and "Write the cover letter" in CAREER and "Analyse" not in CAREER and "V2" not in CAREER.split("function viewApp")[1].split("/* ===================== Master")[0]
print("ok: Daily job search, My CVs and letters, and Create my CV on every job")

# ---------------------------------------------------------------- 2. progress bar
lbl, i, n = webapp.run_progress("run --ack-errors", ["[preflight]", "  x", "[collect]", "  12 new jobs", "[judge]"])
assert (i, n) == (8, 11) and lbl.endswith("Scoring each job against your CV"), (lbl, i, n)
assert webapp.run_progress("run", []) == ("Daily job search: Getting ready", 1, 11)
assert webapp.run_progress("check-sources", ["[x]"]) == ("Checking your sources", 0, 0)
st = webapp.run_status(); assert {"step_label", "step_index", "step_total", "seconds"} <= set(st)
assert 'id="runBanner"' in APP and "function watchRun()" in APP and "pbar ind" in CAREER
print("ok: progress bar steps (i of 11, plain words) and the banner")

# ---------------------------------------------------------------- 3. checks with Turn on, France Travail keys
for k in ("browser", "firecrawl", "jev", "llm", "francetravail", "adzuna"): assert f"  {k}: [" in APP, k
for sec in ("secOr", "secProv", "secFt", "secAdz"): assert f'id="{sec}"' in APP, sec
try: finder.connect_francetravail("bad", "x"); raise AssertionError("bad France Travail key accepted")
except ValueError as e: assert "francetravail.io" in str(e)
envp = TMP / ".env"
finder.connect_francetravail("PAR_jobhunterlite_0123456789", "s3cr3tS3cr3tS3cr3t", env_path=envp)
txt = envp.read_text(encoding="utf-8"); assert "FT_CLIENT_ID=PAR_jobhunterlite_0123456789" in txt and "FT_CLIENT_SECRET=" in txt
print("ok: every check has plain words and a Settings card; France Travail key saved like Adzuna")

# ---------------------------------------------------------------- 4. Connect your AI app
for app in ("claude-desktop", "claude-code", "cursor", "lmstudio"):
    p = Path(settings.MCP_APPS[app][1]())
    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}, "keep": 1}), encoding="utf-8")
    r = settings.connect_app(app)
    d = json.loads(p.read_text(encoding="utf-8"))
    assert d["keep"] == 1 and "other" in d["mcpServers"] and d["mcpServers"]["job-hunter-lite"]["args"][0].endswith("daily_jobs_mcp.py"), app
    assert r["backup"] and Path(r["backup"]).exists() and app in r["app"]
st = {a["id"]: a for a in settings.mcp_status()}; assert all(a["connected"] for a in st.values())
p = Path(settings.MCP_APPS["cursor"][1]()); p.write_text("{broken", encoding="utf-8")
try: settings.connect_app("cursor"); raise AssertionError("broken file overwritten")
except ValueError as e: assert "damaged" in str(e) and p.read_text(encoding="utf-8") == "{broken"
try: settings.connect_app("chatgpt"); raise AssertionError("unknown app accepted")
except ValueError: pass
assert settings.view()["mcp"]["asked"] is True                         # connecting answers the one-time question
db.set_state("mcp_asked", False); settings.mcp_ask_done(); assert settings.view()["mcp"]["asked"] is True
assert "async function askMcpOnce()" in APP and "Connect your AI app" in APP
print("ok: four AI apps connect, other settings kept, backed up, broken files never overwritten; asked once")

# ---------------------------------------------------------------- 5. skills for your AI: generated, in sync, YAML header
out = TMP / "skills-export"; aiskills.export(out)
for name in aiskills.SKILLS:
    shipped = (SRC / "skills-for-your-ai" / name / "SKILL.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    fresh = (out / name / "SKILL.md").read_text(encoding="utf-8")
    assert shipped == fresh, f"{name}: skills-for-your-ai is out of date: run python -m pipeline.aiskills export"
    m = re.match(r"^---\nname: ([a-z0-9-]+)\ndescription: (.+)\n---\n", fresh)
    assert m and m.group(1) == name and len(m.group(2)) < 300, name
    assert "get_master_cv" in fresh and "NEEDS DATA" in fresh
r = aiskills.writing_rules("cover_letter"); assert "cover_letter" in r["rules"] and "standing_rules_note" in r
print("ok: skills-for-your-ai matches the app's own skills; each SKILL.md has a valid YAML header")

# ---------------------------------------------------------------- 6. the connector, as a real process
env = {**os.environ, "ASX_ROOT": str(TMP), "PYTHONIOENCODING": "utf-8"}
msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, {"jsonrpc": "2.0", "id": 3, "method": "prompts/list"},
        {"jsonrpc": "2.0", "id": 4, "method": "prompts/get", "params": {"name": "write_cv", "arguments": {"job_id": "abc"}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "get_writing_rules", "arguments": {"doc_type": "pitch"}}}]
pr = subprocess.run([sys.executable, str(SRC / "daily_jobs_mcp.py")], input="\n".join(json.dumps(m) for m in msgs) + "\n",
                    capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
res = {r["id"]: r for r in (json.loads(l) for l in pr.stdout.splitlines() if l.strip())}
assert set(res) == {1, 2, 3, 4, 5}, (pr.stdout[-500:], pr.stderr[-1500:])
init = res[1]["result"]; assert init["serverInfo"]["version"] == json.loads((SRC / "product.json").read_text(encoding="utf-8"))["version"]
assert "prompts" in init["capabilities"] and "get_writing_rules" in init["instructions"]
tools = {t["name"] for t in res[2]["result"]["tools"]}
assert tools == {"list_jobs", "get_job", "get_master_cv", "get_writing_rules", "save_document"}, tools
assert {p["name"] for p in res[3]["result"]["prompts"]} == {"write_cv", "write_cover_letter", "write_pitch"}
t4 = res[4]["result"]["messages"][0]["content"]["text"]; assert "abc" in t4 and "save_document" in t4 and "cv_tailor" in t4
r5 = json.loads(res[5]["result"]["content"][0]["text"]); assert r5["doc_type"] == "pitch" and "pitch" in r5["rules"]
print("ok: the connector answers: 5 tools, 3 prompts with the rules, get_writing_rules, version from product.json")

# ---------------------------------------------------------------- 7. Help me: every article valid, every link resolves
files = sorted((SRC / "web" / "help").glob("*.md")); assert len(files) >= 20, len(files)
arts = {}
for f in files:
    a = helpdocs.parse(f.read_text(encoding="utf-8"), f.name)            # raises on a bad file
    assert a["id"] == f.stem, f.name
    assert a["shelf"] in helpdocs.SHELF_IDS, (f.name, a["shelf"])
    assert a["title"] and a["summary"], f.name
    arts[a["id"]] = a
for a in arts.values():
    for target in re.findall(r"\(#help:([a-z0-9-]+)\)", a["body"]): assert target in arts, (a["id"], target)
wanted = set(re.findall(r'data-help="([a-z0-9-]+)"', APP + CAREER))
wanted |= set(re.findall(r'\["[^"]+", "([a-z0-9-]+)"\]', HELPJS.split("const FALLBACK_STUCK")[0].split("const EXAMPLES")[1]))
wanted |= set(re.findall(r'"([a-z]+-[a-z0-9-]+)"', HELPJS.split("const FALLBACK_STUCK")[1].split(";")[0]))
wanted |= {"ref-ask-for-help", "ref-whats-new", "ref-shortcuts"}
missing = sorted(w for w in wanted if w not in arts); assert not missing, missing
b = helpdocs.bundle(); assert b["version"] == json.loads((SRC / "product.json").read_text(encoding="utf-8"))["version"] and len(b["articles"]) == len(arts)
assert '<script src="/help.js" defer></script>' in APP and "Ask how Job Hunter Lite works" in HELPJS
print(f"ok: Help me: {len(arts)} articles, all valid; every Help link in the app and the articles resolves")

# Help, support and enquiries go to Job Fair AI (owner 1 Dec 2026): one address, no Brewery or personal one left in anything that ships
assert b["support_email"] == "contact@job-fairai.com" and 'id="hpMail"' in HELPJS
OLD = ("ai-agentbrewery.com/contact", "contact@ai-agentbrewery.com")
shipped = [p for p in SRC.rglob("*") if p.is_file() and p.suffix in (".md", ".txt", ".py", ".pyw", ".js", ".html", ".json", ".ps1", ".sh", ".bat", ".cs")
           and not {"tests", ".git", "dist", "docs"} & set(p.relative_to(SRC).parts)]
stale = [str(p.relative_to(SRC)) for p in shipped if any(o in p.read_text(encoding="utf-8", errors="replace") for o in OLD)]
assert not stale, stale
print("ok: help and enquiries: contact@job-fairai.com (Email support in Help me); no old contact address in the app, installer or licences")

# ================================================================ Lite 2.0.1 (owner 30 Nov 2026): first use, from the owner's feedback
import argparse, requests
from pipeline import checks, picker, sitereader, sources
from asx import call
from workflows import daily_jobs as wf

# ---------------------------------------------------------------- 8. the place, read from the CV
P = finder.place_from_profile
assert P({"locations": ["Lyon, France"]}) == ("fr", "Lyon")
assert P({"locations": ["Paris (75013), France"]}) == ("fr", "Paris")
assert P({"locations": ["Remote", "London, UK"]}) == ("gb", "London")
assert P({"locations": ["Dublin | Ireland"]}) == ("ie", "Dublin")
assert P({"locations": ["Berlin"]}) is None and P({}) is None and P({"locations": ["Lyon, Atlantis"]}) is None
assert P({"locations": ["San Francisco, CA"]}) is None and P({"locations": ["Indianapolis, IN"]}) is None    # US states, not Canada / India
print("ok: country and city read from the CV's location ('Lyon, France' -> fr + Lyon); unknown -> asked on the Job sites screen")

# ---------------------------------------------------------------- 9. robots.txt: obeyed for pages read with the built-in browser
class R:
    def __init__(self, code, text=""): self.status_code, self.text = code, text
ROBOTS = {"https://no.example": R(200, "User-agent: *\nDisallow: /jobs\n"), "https://yes.example": R(200, "User-agent: *\nAllow: /\n"),
          "https://gone.example": R(404, "<html>not found</html>"), "https://err.example": R(503, "")}
def fake_robots(url):
    base = url.rsplit("/robots.txt", 1)[0]
    if base == "https://down.example": raise requests.ConnectionError("down")
    return ROBOTS[base]
sitereader._robots_get, sitereader._robots = fake_robots, {}
assert sitereader.robots_ok("https://no.example/jobs?q=x") is False and sitereader.robots_ok("https://no.example/about") is True
assert sitereader.robots_ok("https://yes.example/jobs") and sitereader.robots_ok("https://gone.example/jobs") and sitereader.robots_ok("https://down.example/jobs")
assert sitereader.robots_ok("https://err.example/jobs") is False                       # a server error: assume no (RFC 9309)
call_ai = call.ai_on; call.ai_on = lambda cfg=None: True
PAGES = []
sources.page = lambda cfg, e: PAGES.append(e["url"]) or []
res = sitereader.read(config.load_config(), "https://no.example/jobs", "No Ltd")
assert res["status"] == "robots" and "robots.txt" in res["reason"] and not PAGES, res
call.ai_on = lambda cfg=None: False; sitereader._robots = {}; ROBOTS.pop("https://no.example")   # no AI: no robots.txt request at all
assert sitereader.read(config.load_config(), "https://no.example/jobs", "No Ltd")["status"] == "needs_ai"
call.ai_on = call_ai; ROBOTS["https://no.example"] = R(200, "User-agent: *\nDisallow: /jobs\n"); sitereader._robots = {}
print("ok: robots.txt obeyed (a 'no' blocks the page before it is opened; a missing file or a site that is down = no rules; a server error = no)")

# ---------------------------------------------------------------- 10. the Job sites list: tick on/off, keys, employers, your own sites
finder._geocode = lambda city, cc: "45.7578,4.8320"
db.set_state("profile", {"target_roles": ["Customer Success Manager"], "seniority": "senior", "years_experience": 9, "skills": [],
                         "languages": [], "locations": ["Lyon, France"], "summary": "CS"})
db.set_state("titles", None)
finder.set_place("fr", "Lyon")
v = picker.view(); G = {g["id"]: g for g in v["groups"]}
assert [g["id"] for g in v["groups"]] == ["sites", "keys", "employers", "own", "hand"] and G["sites"]["title"] == "Job sites for France"
ids = {r["id"] for r in G["sites"]["rows"]}; assert {"remote", "wttj", "board:apec", "board:hellowork"} <= ids, ids
assert {r["id"] for r in G["keys"]["rows"]} == {"adzuna", "francetravail"} and all(r["kind"] == "key" for r in G["keys"]["rows"]) and not next(r for r in G["keys"]["rows"] if r["id"] == "adzuna")["has_key"]
assert [r["id"] for r in G["hand"]["rows"]] == ["linkedin"] and v["on"] == 0
r = picker.toggle({"id": "remote", "on": True}); assert r["view"]["on"] == 1 and "remote" in config.load_config()["pipeline"]["tracks"]
r = picker.toggle({"id": "wttj", "on": True}); assert config.load_config()["pipeline"]["sources"]["wttj"]["enabled"] is True
try: picker.toggle({"id": "adzuna", "on": True}); raise AssertionError("Adzuna switched on with no key")
except ValueError as e: assert "free key" in str(e)
config.update_config(["pipeline", "sources", "greenhouse"], ["acme"])
assert next(r for r in picker.view()["groups"][2]["rows"] if r["id"] == "ats:greenhouse:acme")["on"]
picker.toggle({"id": "ats:greenhouse:acme", "on": False}); assert config.load_config()["pipeline"]["sources"]["paused"] == ["greenhouse:acme"]
# your own site: read once, added only when Lite can read jobs on it
READS = []
def fake_read(cfg, url, name):
    READS.append(url)
    if "careers.good.example" in url: return {"jobs": [], "method": "browser", "status": "working", "reason": "", "count": 12, "examples": ["CSM", "Head of CS", "Onboarding lead"]}
    if "reed" in url or "apec" in url: return {"jobs": [], "method": "browser", "status": "robots", "reason": sitereader.REASONS["robots"], "count": 0, "examples": []}
    if "hellowork" in url: return {"jobs": [], "method": "browser", "status": "working", "reason": "", "count": 30, "examples": ["CSM Lyon"]}
    return {"jobs": [], "method": "browser", "status": "needs_login", "reason": sitereader.REASONS["needs_login"], "count": 0, "examples": []}
picker._read = fake_read
r = picker.add({"url": "careers.good.example/jobs", "name": "Good Co"})
assert r["added"] and "12 jobs" in r["message"] and "CSM" in r["message"], r
own = config.load_config()["pipeline"]["sources"]["own"]; assert own[0]["name"] == "Good Co" and own[0]["on"] and own[0]["url"] == "https://careers.good.example/jobs"
r = picker.add({"url": "https://login.example/jobs"}); assert not r["added"] and "sign in" in r["message"] and len(config.load_config()["pipeline"]["sources"]["own"]) == 1
try: picker.add({"url": "https://careers.good.example/jobs"}); raise AssertionError("duplicate accepted")
except ValueError as e: assert "already" in str(e)
try: picker.add({"url": "not a web address"}); raise AssertionError("bad address accepted")
except ValueError: pass
oid = "own:" + own[0]["id"]
assert next(r for r in picker.view()["groups"][3]["rows"] if r["id"] == oid)["on"]
picker.toggle({"id": oid, "on": False}); assert config.load_config()["pipeline"]["sources"]["own"][0]["on"] is False
picker.toggle({"id": oid, "on": True})
# a big job board: ticked = tried once on its search page; on only if Lite could read it
r = picker.toggle({"id": "board:hellowork", "on": True}); assert r["ok"] and "30 jobs" in r["message"]
assert "k=Customer%20Success%20Manager" in READS[-1] and "l=Lyon" in READS[-1], READS[-1]
r = picker.toggle({"id": "board:apec", "on": True}); assert not r["ok"] and "robots.txt" in r["message"] and "check by hand" in r["message"]
rows = {x["id"]: x for x in r["view"]["groups"][0]["rows"]}
assert rows["board:hellowork"]["on"] and not rows["board:apec"]["on"] and "robots.txt" in rows["board:apec"]["reason"]
assert (db.get_state("board_tries") or {})["apec"]["status"] == "robots"
assert len(r["view"]["groups"][3]["rows"]) == 1                                         # boards are not listed as your own sites
# two slow reads at once: neither change is lost
import threading
gate = threading.Event()
def slow_read(cfg, url, name):
    if "slow" in url: gate.wait(5)
    return {"jobs": [], "method": "feed", "status": "working", "reason": "", "count": 1, "examples": []}
picker._read = slow_read
th = threading.Thread(target=lambda: picker.add({"url": "https://slow.example/jobs.rss", "name": "Slow"})); th.start()
picker.add({"url": "https://fast.example/jobs.rss", "name": "Fast"}); gate.set(); th.join(10)
names = {o["name"] for o in config.load_config()["pipeline"]["sources"]["own"]}; assert {"Slow", "Fast"} <= names, names
for o in list(config.load_config()["pipeline"]["sources"]["own"]):
    if o["name"] in ("Slow", "Fast"): picker.remove({"id": "own:" + o["id"]})
picker._read = fake_read
picker.toggle({"id": "board:hellowork", "on": False})
assert not next(o for o in config.load_config()["pipeline"]["sources"]["own"] if o.get("board") == "hellowork")["on"]
r = picker.remove({"id": oid}); assert not any(o["id"] == own[0]["id"] for o in config.load_config()["pipeline"]["sources"]["own"])
picker.add({"url": "careers.good.example/jobs", "name": "Good Co"})
print("ok: Job sites: tick on/off saved at once; keys need their key; employer boards pause; your own site read once, added only if it reads, "
      "switched off, removed; a big job board tried once on its search page (robots.txt 'no' stays a link)")

# ---------------------------------------------------------------- 11. the daily search follows the list
GOT = []
real_read = sitereader.read
sitereader.read = lambda cfg, url, name=None: GOT.append(url) or {"jobs": [sources._job("own", True, "CSM", "Good Co", "Lyon", url, "x")], "status": "working", "reason": ""}
sources.greenhouse = lambda b: GOT.append("gh:" + b) or []
cfg = config.load_config(); cfg["pipeline"]["sources"]["inbox_dir"] = str(TMP / "inbox"); (TMP / "inbox").mkdir(exist_ok=True)
jobs = sources.collect(cfg)
assert "https://careers.good.example/jobs" in GOT and "gh:acme" not in GOT and not any("hellowork" in u for u in GOT), GOT
assert any(j["title"] == "CSM" for j in jobs) and "own:Good Co" in db.get_state("collect_report")
sitereader.read = lambda cfg, url, name=None: {"jobs": [], "status": "robots", "reason": sitereader.REASONS["robots"]}
sources.collect(cfg); assert db.get_state("collect_report")["own:Good Co"] is None              # a page Lite cannot read = FAILED, not 0
sitereader.read = real_read
print("ok: the daily search reads your own sites, skips what you switched off, and reports a page it cannot read as failed")

# ---------------------------------------------------------------- 12. the setup steps and the first setup after approval
for k in ("cv_upload", "profile_approved", "first_search_done"): db.set_state(k, None)
config.update_config(["pipeline", "tracks"], {}); config.update_config(["pipeline", "sources", "own"], [])
config.update_config(["pipeline", "sources", "wttj", "enabled"], False); config.update_config(["pipeline", "sources", "greenhouse"], [])
st = webapp.setup_steps()
assert st["show"] and st["next"] == "cv" and [s["key"] for s in st["steps"]] == ["cv", "profile", "sites", "ai", "first"]
assert [s["label"] for s in st["steps"]] == ["Upload your CV", "Approve your profile", "Pick your job sites", "Choose an AI (optional)", "Run your first search"]
assert st["steps"][0]["status"] == "next" and st["steps"][3]["status"] in ("optional", "done") and st["steps"][2]["href"] == "#/sources"
db.set_state("cv_upload", {"file": "cv.docx"}); db.set_state("profile_approved", True)
assert webapp.setup_steps()["next"] == "sites"
STARTED = []
real_start = webapp.start_run
webapp.start_run = lambda args, python=None: STARTED.append(args) or True
assert webapp.start_first_setup({})["started"] and STARTED == [["first-setup"]]
db.set_state("first_setup", {"at": "2026-11-30T10:00:00"})
assert webapp.start_first_setup({}).get("skipped") and len(STARTED) == 1                           # once by itself
webapp.start_first_setup({"force": True}); assert len(STARTED) == 2                                  # again from the Job sites screen
webapp.start_run = real_start
# the first setup itself: place from the CV, the free sources on, the checks once (no AI, no network)
db.set_state("first_setup", None)
config.update_config(["pipeline", "place"], None)
for k in list(checks.CHECKS): checks.CHECKS[k] = lambda cfg, title=None: (None, "skipped in the test")
real_ai = call.ai_on; call.ai_on = lambda cfg=None: False
wf.cmd_first_setup(argparse.Namespace())
call.ai_on = real_ai
c2 = config.load_config()["pipeline"]
assert c2["place"]["country"] == "fr" and c2["place"]["city"] == "Lyon" and "remote" in c2["tracks"]
assert not c2["sources"]["wttj"]["enabled"]                                                         # unofficial: off until ticked
fs = db.get_state("first_setup"); assert fs["place"] == "from_cv" and "remote boards (Remote tab)" in fs["enabled"], fs
picker.toggle({"id": "remote", "on": False}); finder.apply(finder.suggest(use_ai=False))               # you said off: it stays off
assert "remote" not in config.load_config()["pipeline"]["tracks"]
picker.toggle({"id": "remote", "on": True}); assert "remote" in config.load_config()["pipeline"]["tracks"]
assert set(db.get_state("source_checks")) == set(checks.CHECKS)
st = webapp.setup_steps(); assert st["next"] == "first" and st["sites_on"] >= 1 and st["steps"][2]["status"] == "done"
db.set_state("first_search_done", "2026-11-30"); assert webapp.setup_steps()["show"] is False
assert webapp.run_progress("first-setup", []) == ("Setting up your job sites", 0, 0)
print("ok: setup steps (1 CV, 2 profile, 3 job sites, 4 AI optional, 5 first search; hidden after it); first setup runs once after "
      "approval: place from the CV, free sources on, WTTJ left off, checks once")

# ---------------------------------------------------------------- 13. the screens
for s in ('id="setupSteps"', "function renderSteps()", "function firstCard(", "Run my first search", "async function viewSources()",
          "sources: viewSources", 'href="#/sources"', "Add sources", "Your job sites", 'id="ownAdd"', "/api/sources/toggle",
          "/api/sources/add", "/api/sources/remove", "/api/setup/first", "Trying it once with the built-in browser", "/api/setup/steps"):
    assert s in APP, s
assert "Press Run now" not in APP and "#0B1B3F" in APP                               # navy, no beige
W = (SRC / "pipeline" / "webapp.py").read_text(encoding="utf-8"); assert '"/api/sources/list": picker.view' in W and '"/api/setup/steps": setup_steps' in W
cat = finder.catalog()
assert all(s.get("search") for c in cat["countries"].values() for s in c["sources"] if s["kind"] == "link" and s["id"] not in ("vdab", "forem", "actiris", "werk"))
# only Lite's own page may change things
import http.client, threading as _th
srv = webapp.ThreadingHTTPServer(("127.0.0.1", 0), webapp.Handler); _th.Thread(target=srv.serve_forever, daemon=True).start()
port = srv.server_address[1]
def post(headers):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10); c.request("POST", "/api/sources/remove", body=b'{"id": "own:none"}', headers=headers)
    r = c.getresponse(); r.read(); return r.status
assert post({"Origin": "https://evil.example", "Content-Type": "text/plain"}) == 403
assert post({"Host": "evil.example:80"}) == 403
assert post({"Origin": f"http://127.0.0.1:{port}"}) == 400 and post({}) == 400            # own page / no Origin: reaches the route
def get(path, host):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10); c.request("GET", path, headers={"Host": host})
    r = c.getresponse(); r.read(); return r.status
for p in ("/api/settings", "/api/history", "/api/profile/draft", "/api/attachment?id=x&aid=y", "/api/career/apps", "/"):
    assert get(p, "evil.example") == 403, p                                             # DNS rebinding: no reads either
assert get("/api/settings", f"127.0.0.1:{port}") == 200 and get("/api/settings", f"localhost:{port}") == 200
srv.shutdown()
print("ok: POSTs from another web page or another host name are refused (403); GETs under another host name too; Lite's own page passes")
import tempfile as _tf
from career import pdf_export as _pe
_real = _pe.subprocess.run
def _no_ps(*a, **k): raise FileNotFoundError("powershell")
_pe.subprocess.run = _no_ps
try: _pe.docx_to_pdf(SRC / "README.md", Path(_tf.mkdtemp()) / "x.pdf"); raise SystemExit("PDF without Word did not stop")
except ValueError as e: assert "Download Word" in str(e) and "Errno" not in str(e)
finally: _pe.subprocess.run = _real
print("ok: no Word (or a Mac): Make a PDF says in plain words to download the Word file and save it as PDF")
print("ok: the screens: setup steps, Run my first search, Job sites (tick, add your own, remove), Add sources on the Pipeline")

# ---------------------------------------------------------------- Remove from tracker (owner 30 Nov 2026)
assert "async function removeFromTracker(j, redraw = viewTracker)" in APP and 'mark(j.id, "skipped", {bookmarked: false})' in APP      # kept, never erased
assert APP.count("removeFromTracker(j)") >= 2 and "removeFromTracker(j, () => viewJob(j.id))" in APP and APP.count("data-rm") >= 4 and "undoBar(" in APP   # rows, board, the job page, Undo
webapp.mark({"id": "trk-rm-1", "status": "applied"}); webapp.mark({"id": "trk-rm-1", "status": "skipped", "bookmarked": False})
st, j = db.get_record("job", "trk-rm-1"); assert st == "skipped" and j["bookmarked"] is False     # off the tracker, still known to Lite
webapp.mark({"id": "trk-rm-1", "status": "applied", "bookmarked": False}); assert db.get_record("job", "trk-rm-1")[0] == "applied"   # Undo
print("ok: Remove from tracker on every row and card, kept as skipped (never comes back), Undo puts it back")

print("\nALL LITE 2.0 TESTS PASSED")
