"""Settings page backend: the AI provider, the function switches, OpenRouter, where you search and the Claude Desktop connector.
Every switch changes what actually runs (asx/call.py, workflows/daily_jobs.py); a switch whose need is missing is shown
greyed out with the reason, and cannot be saved on. Keys are written to .env on this computer only, never to config.json."""
import json, os, re, shutil, sys
from datetime import datetime
from pathlib import Path

import requests

from asx import call, config, db

JOBFAIR = "https://job-fairai.com/"
SIGNUP = {"openrouter": "https://openrouter.ai/keys", "adzuna": "https://developer.adzuna.com/signup",
          "francetravail": "https://francetravail.io/", "ollama": "https://ollama.com/download", "lmstudio": "https://lmstudio.ai/"}
FEATURES = [   # id, label, what it does, what it needs ("ai" | "openrouter" | "profile" | None)
    ("jev", "Jev quick screen", "TypeSafe's Jev screens every new job and checks each claim in your CVs. About {jev} a day. "
     "Off: the free rules screen is used instead.", "openrouter"),
    ("judge", "AI judge of the best jobs", "Reads the best jobs against your master CV; every 'met' is quoted from your CV and checked. "
     "Off: jobs are scored by the screen alone.", "ai"),
    ("careers_pages", "Careers pages", "Reads employers' own careers pages with the built-in browser. Pages on a job platform "
     "(Greenhouse, Lever...) never need it.", "ai"),
    ("writing", "CVs, cover letters and the Iceberg build", "Writes a tailored CV and cover letter per job, checked against your master CV.", "ai"),
    ("remote_tab", "Remote job boards", "A Remote tab fed by Himalayas, Remotive, Remote OK, Working Nomads, We Work Remotely, Jobspresso.", "profile"),
    ("jobfair_link", "Practise with a recruiter", "A Job Fair AI card on each job: earn your fairness points there to unlock a 10-minute trial interview "
     "with a human recruiter. Nothing is sent until you click and agree.", None),
]
LOCKED = [("Add a job from another site to the tracker, with its job description and your CV", "Job Fair AI"),
          ("Enrich: the full ad text for thin postings", "Job Fair AI"), ("Email connector and recruiter inbox", "Job Fair AI"),
          ("Recruiters, matching and Parles", "Job Fair AI"), ("ATS score cards and verified roles", "Job Fair AI")]
REMOTE_BOARDS = ["himalayas", "remotive", "remoteok", "workingnomads", "weworkremotely", "jobspresso"]


# ---------------------------------------------------------------- helpers
def set_env(values, env_path=None):
    """Write NAME=value lines into .env (replacing old ones) and make them live for this process."""
    env = Path(env_path or config.ROOT / ".env")
    lines = env.read_text(encoding="utf-8-sig").splitlines() if env.exists() else []
    names = set(values)
    lines = [l for l in lines if not any(re.match(rf"\s*#?\s*{n}\s*=", l) for n in names)] + [f"{k}={v}" for k, v in values.items() if v]
    env.write_text("\n".join(lines) + "\n", encoding="utf-8")
    for k, v in values.items():
        if v: os.environ[k] = v
        else: os.environ.pop(k, None)
    return str(env)


def _mask(k): return (k[:6] + "…" + k[-4:]) if len(k or "") > 12 else ("set" if k else "")


def _needs_ok(need, cfg):
    if need == "ai": return call.ai_on(cfg), "Choose an AI provider first."
    if need == "openrouter": return bool(os.environ.get("OPENROUTER_API_KEY")), "Add your OpenRouter key first."
    if need == "profile": return bool((db.get_state("profile") or {}).get("target_roles")), "Approve your profile first."
    return True, ""


def _feature_on(fid, cfg):
    if fid == "remote_tab": return "remote" in (cfg["pipeline"].get("tracks") or {})
    return bool((cfg.get("features") or {}).get(fid, True))


def claude_desktop_config_path():
    if os.environ.get("JHL_CLAUDE_CONFIG"): return Path(os.environ["JHL_CLAUDE_CONFIG"])
    if sys.platform == "win32": return Path(os.environ.get("APPDATA", Path.home())) / "Claude" / "claude_desktop_config.json"
    if sys.platform == "darwin": return Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    return Path.home() / ".config" / "Claude" / "claude_desktop_config.json"


# Lite 2.0 "Connect your AI app": every app below keeps its local MCP servers under "mcpServers" in one JSON file.
def _home():
    return Path(os.environ.get("JHL_HOME") or Path.home())

MCP_APPS = {"claude-desktop": ("Claude Desktop", lambda: claude_desktop_config_path()),
            "claude-code": ("Claude Code", lambda: _home() / ".claude.json"),
            "cursor": ("Cursor", lambda: _home() / ".cursor" / "mcp.json"),
            "lmstudio": ("LM Studio", lambda: _home() / ".lmstudio" / "mcp.json")}


def mcp_status():
    """Each AI app: where its settings file is, whether that app looks installed, and whether Lite is in it."""
    out = []
    for aid, (label, where) in MCP_APPS.items():
        p = where()
        try: connected = "job-hunter-lite" in (json.loads(p.read_text(encoding="utf-8-sig")).get("mcpServers") or {})
        except Exception: connected = False
        out.append({"id": aid, "label": label, "path": str(p), "installed": p.exists() or p.parent.exists(), "connected": connected})
    return out


def mcp_entry():
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe": exe = exe.with_name("python.exe")
    return {"command": str(exe), "args": [str(Path(__file__).resolve().parent.parent / "daily_jobs_mcp.py")],
            "env": {"PYTHONIOENCODING": "utf-8", "ASX_ROOT": str(config.ROOT)}}


# ---------------------------------------------------------------- the page
def view():
    cfg = config.load_config(); prov = call.provider(cfg)
    binp = call.claude_bin(cfg)
    key = os.environ.get("OPENROUTER_API_KEY") or ""
    feats = []
    for fid, label, what, need in FEATURES:
        ok, why = _needs_ok(need, cfg)
        if "{jev}" in what:
            from . import money
            what = what.replace("{jev}", money.about(0.12))
        feats.append({"id": fid, "label": label, "what": what, "need": need, "available": ok, "why_not": "" if ok else why,
                      "on": _feature_on(fid, cfg) and ok, "saved_on": _feature_on(fid, cfg)})
    mp = claude_desktop_config_path()
    try: connected = "job-hunter-lite" in (json.loads(mp.read_text(encoding="utf-8")).get("mcpServers") or {})
    except Exception: connected = False
    try:
        from career import master as M
        m = M.load(); master = {"file": m.path.name, "version": m.version, "issues": M.issues(m)}
    except Exception as e: master = {"error": str(e)[:200]}
    s = cfg["pipeline"]["sources"]
    return {
        "provider": prov,
        "providers": {"none": {"ok": True},
                      "local": {"ok": bool((cfg.get("local_llm") or {}).get("model")), **(cfg.get("local_llm") or {}),
                                "signup": {"ollama": SIGNUP["ollama"], "lmstudio": SIGNUP["lmstudio"]}},
                      "openrouter": {"ok": bool(key), "key": _mask(key), "signup": SIGNUP["openrouter"]},
                      "claude-code": {"ok": binp != "claude" or bool(shutil.which("claude")), "bin": binp,
                                      "max_calls_per_day": (cfg.get("claude_code") or {}).get("max_calls_per_day", 400)}},
        "features": feats, "locked": [{"label": l, "where": w} for l, w in LOCKED], "jobfair": JOBFAIR,
        "openrouter": {"key": _mask(key), "has_key": bool(key), "free": bool(cfg.get("openrouter_free")), "jev_model": cfg["jev_model"], "judge_model": cfg["skill_models"].get("judge") or cfg["model"],
                       "writer_models": cfg["career"]["writer_models"], "writer_default": cfg["career"].get("default_model") or cfg["model"],
                       "daily_usd": cfg["budget"]["daily_usd"], "career_total_usd": cfg["budget"].get("career_total_usd", 5.4)},
        "place": cfg["pipeline"].get("place"), "proposal": db.get_state("source_proposal"),
        "adzuna": {"has_key": bool(os.environ.get("ADZUNA_APP_ID") and os.environ.get("ADZUNA_APP_KEY")), "enabled": bool(s["adzuna"].get("enabled")),
                   "signup": SIGNUP["adzuna"]},
        "francetravail": {"has_key": bool(os.environ.get("FT_CLIENT_ID")), "enabled": bool(s["francetravail"].get("enabled")), "signup": SIGNUP["francetravail"]},
        "checks": db.get_state("source_checks") or {},
        "mcp": {"entry": mcp_entry(), "config_path": str(mp), "connected": connected, "apps": mcp_status(),
                "asked": bool(db.get_state("mcp_asked"))},
        "profile_approved": bool(db.get_state("profile_approved")), "profile": db.get_state("profile"), "master": master,
        "min_score": cfg["pipeline"]["min_score"], "mark_applied_on_save": cfg["career"].get("mark_applied_on_save", False),
        "free_screen": _free_screen_state(cfg), "jobfair_link": _jobfair_state(),
    }


def _jobfair_state():
    from . import jobfair
    return jobfair.status()


def _free_screen_state(cfg):
    m = db.get_state("free_screen_model") or {}
    return {"learner": {k: m.get(k) for k in ("active", "decisions", "applied", "skipped", "why", "cv_auc", "screen_auc", "trained_on")}}


SLUG = re.compile(r"^[a-z0-9][a-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._:-]*$")


def save(d):
    """Only these keys can change from the page; everything else stays a deliberate edit of .as/config.json."""
    u, out, cfg = config.update_config, {}, config.load_config()
    if "provider" in d:
        if d["provider"] not in call.PROVIDERS: raise ValueError("AI provider: none, local, openrouter or claude-code.")
        u(["provider"], d["provider"]); out["provider"] = d["provider"]
    if "local_llm" in d:
        url, model = str(d["local_llm"].get("url") or "").strip(), str(d["local_llm"].get("model") or "").strip()
        if not re.match(r"^https?://[^\s]+/chat/completions$", url):
            raise ValueError("Local model address: the full chat address, e.g. http://localhost:11434/v1/chat/completions")
        if model and not re.fullmatch(r"[\w.:/@+-]{1,120}", model): raise ValueError("Model name: letters, digits and . : / - only.")
        u(["local_llm"], {"url": url, "model": model}); out["local_llm"] = {"url": url, "model": model}
    for fid, on in (d.get("features") or {}).items():
        meta = next((f for f in FEATURES if f[0] == fid), None)
        if not meta: raise ValueError(f"Unknown function: {fid}")
        on = bool(on)
        if on:
            ok, why = _needs_ok(meta[3], config.load_config())
            if not ok: raise ValueError(f"{meta[1]}: {why}")
        if fid == "remote_tab": _remote_tab(on)
        else: u(["features", fid], on)
        out.setdefault("features", {})[fid] = on
    if "judge_model" in d:
        m = str(d["judge_model"]).strip()
        if not SLUG.match(m): raise ValueError("Model: an OpenRouter model id like anthropic/claude-haiku-5.5 (see openrouter.ai/models).")
        sm = dict(cfg["skill_models"]); sm["judge"] = m; u(["skill_models"], sm); out["judge_model"] = m
    if "writer_model" in d:
        if d["writer_model"] not in [m for m, _ in cfg["career"]["writer_models"]]: raise ValueError("Unknown writing model.")
        u(["career", "default_model"], d["writer_model"]); out["writer_model"] = d["writer_model"]
    if "jev_model" in d:
        m = str(d["jev_model"]).strip()
        if not re.fullmatch(r"typesafe/jev-[0-9][0-9.]*", m): raise ValueError("Jev model: an exact version like typesafe/jev-1.14.")
        u(["jev_model"], m); out["jev_model"] = m
    if "daily_usd" in d:
        v = round(float(d["daily_usd"]), 2)
        if not 0.05 <= v <= 50: raise ValueError("Daily OpenRouter limit: between $0.05 and $50.")
        u(["budget", "daily_usd"], v); u(["budget", "per_workflow_usd"], v); out["daily_usd"] = v
    if "max_calls_per_day" in d:
        n = int(d["max_calls_per_day"])
        if not 0 <= n <= 5000: raise ValueError("Claude plan calls per day: between 0 (no limit) and 5000.")
        u(["claude_code", "max_calls_per_day"], n); out["max_calls_per_day"] = n
    if "mark_applied_on_save" in d:
        u(["career", "mark_applied_on_save"], bool(d["mark_applied_on_save"])); out["mark_applied_on_save"] = bool(d["mark_applied_on_save"])
    db.log_decision("settings", "settings saved from the page", out)
    return out


def _remote_tab(on):
    tr = dict(config.load_config()["pipeline"].get("tracks") or {})
    if on and "remote" not in tr:
        titles = (db.get_state("titles") or (db.get_state("profile") or {}).get("target_roles") or [])[:8]
        tr["remote"] = {"label": "Remote", "titles": titles, "sources": REMOTE_BOARDS, "top": 5, "judge_n": 6,
                        "max_age_days": 14, "new_each_day": True}
    elif not on: tr.pop("remote", None)
    config.update_config(["pipeline", "tracks"], tr)


def save_openrouter_key(key):
    key = (key or "").strip()
    if key and not re.fullmatch(r"sk-or-[A-Za-z0-9_-]{16,200}", key):
        raise ValueError("That does not look like an OpenRouter key (it starts with sk-or-). Create one at openrouter.ai/keys.")
    return {"saved": set_env({"OPENROUTER_API_KEY": key}), "key": _mask(key), "removed": not key}


def _get(url):                                        # network seam (patched in tests)
    return requests.get(url, timeout=8)


def local_models(url=None):
    """Ask the local server which models it has (OpenAI-compatible GET /models). -> {"ok", "models", "message"}"""
    url = url or (config.load_config().get("local_llm") or {}).get("url") or ""
    base = re.sub(r"/chat/completions/?$", "", url.strip())
    try:
        r = _get(base + "/models")
        if r.status_code >= 500: return {"ok": False, "models": [], "message": f"A local AI server is running at {base} but it reports an error "
                                                                     f"(HTTP {r.status_code}). Open Ollama or LM Studio and check that a model is installed."}
        if r.status_code >= 400: return {"ok": False, "models": [], "message": f"The server answered HTTP {r.status_code} at {base}/models: is this the right address?"}
        names = [m.get("id") for m in (r.json().get("data") or []) if m.get("id")]
        return {"ok": True, "models": names, "message": f"{len(names)} model(s) found." if names else "The server runs but has no model yet."}
    except requests.RequestException:
        return {"ok": False, "models": [], "message": f"Nothing answers at {base}. Start Ollama or LM Studio's local server first."}
    except ValueError:
        return {"ok": False, "models": [], "message": "Something answers there, but it is not an OpenAI-compatible server."}


def connect_app(app="claude-desktop", path=None):
    """Add (or update) Job Hunter Lite in one AI app's MCP servers. The old file is kept as a dated backup first; a broken file is
    never overwritten (the person fixes it or adds the snippet by hand)."""
    if app not in MCP_APPS: raise ValueError(f"unknown app {app!r}; one of {sorted(MCP_APPS)}")
    label, where = MCP_APPS[app]
    p = Path(path) if path else where()
    data = {}
    if p.exists():
        raw = p.read_text(encoding="utf-8-sig")
        try: data = json.loads(raw) if raw.strip() else {}
        except ValueError: raise ValueError(f"{label}'s settings file is damaged and could not be read ({p}). Fix it or add the snippet by hand.")
        if not isinstance(data, dict): raise ValueError(f"{label}'s settings file is not in the expected form ({p}). Add the snippet by hand.")
        bak = p.with_name(p.name + ".bak-" + datetime.now().strftime("%Y%m%d-%H%M%S")); bak.write_text(raw, encoding="utf-8")
    else:
        p.parent.mkdir(parents=True, exist_ok=True); bak = None
    data.setdefault("mcpServers", {})["job-hunter-lite"] = mcp_entry()
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    db.log_decision("settings", f"connected to {label}", {"path": str(p), "backup": str(bak) if bak else None})
    db.set_state("mcp_asked", True)
    return {"app": app, "path": str(p), "backup": str(bak) if bak else None, "restart": f"Restart {label} to see the Job Hunter Lite tools."}


def connect_claude_desktop(path=None):
    return connect_app("claude-desktop", path)


def mcp_ask_done():
    """The one-time "Connect Job Hunter Lite to Claude Desktop?" question was answered (Not now): never ask again."""
    db.set_state("mcp_asked", True); return {"ok": True}
