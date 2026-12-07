"""Choose your AI (Lite 2.0.2, owner 30 Nov 2026): the first-run wizard behind setup step 4. Four paths, plain words only:
  free     Quickest free setup: an OpenRouter access key, every writing call on OpenRouter's free router (openrouter/free),
           Jev switched off (it is paid). Free cap (openrouter.ai/pricing, checked 30 Nov 2026): 20 a minute, 50 a day.
  private  100% private and offline: Ollama on this computer, found, a model picked or downloaded with progress.
  claude   Use inside Claude Desktop: a Claude Desktop extension file (.mcpb) written with THIS computer's paths.
  copy     Zero-setup copy and paste: the skills for your AI as one text, to paste into any chat app.
The choice is kept (state ai_setup) so the wizard is offered once; Settings > Change setup opens it again.
Nothing here sends anything anywhere except: the access-key test (to OpenRouter, with the person's own key) and the
questions to Ollama on this computer."""
import io, json, os, re, shutil, subprocess, sys, threading, zipfile
from datetime import datetime
from pathlib import Path

import requests

from asx import call, config, db
from . import aiskills, settings

PATHS = ("free", "private", "claude", "copy", "plan", "router")
FREE_MODEL = "openrouter/free"
OPENROUTER = "https://openrouter.ai/api/v1"
_OH = (os.environ.get("OLLAMA_HOST") or "127.0.0.1:11434").strip().rstrip("/")   # Ollama's own setting for its address
OLLAMA = _OH if _OH.startswith("http") else "http://" + _OH.replace("0.0.0.0", "127.0.0.1")
OLLAMA_CHAT = OLLAMA + "/v1/chat/completions"
RECOMMENDED = "gemma3"                                   # Ollama's recommended small model (about 3 GB)
PREFER = ("gemma3", "llama3.1", "qwen2.5", "llama3.2", "mistral", "llama3")
ROOT = Path(__file__).resolve().parent.parent
BAD_KEY = "That key didn't work. Make sure you copied the whole thing starting with sk-or-."
LIMIT = "You've used today's 50 free cloud actions. Come back tomorrow or switch to Private Local AI."
_PULL = {"model": None, "status": "", "total": 0, "completed": 0, "done": False, "error": None}
_PULL_LOCK = threading.Lock()


# ---------------------------------------------------------------- network seams (patched in tests)
def _get(url, headers=None, timeout=8):
    return requests.get(url, headers=headers or {}, timeout=timeout)


def _post(url, payload, headers=None, timeout=60, stream=False):
    return requests.post(url, json=payload, headers=headers or {}, timeout=timeout, stream=stream)


def _connector_tools():
    """Start the CV & Search Engine (the connector, daily_jobs_mcp.py) the way an AI app does and list its tools."""
    msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"}, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}]
    env = {**os.environ, "ASX_ROOT": str(config.ROOT), "PYTHONIOENCODING": "utf-8"}
    p = subprocess.run([_python(), str(ROOT / "daily_jobs_mcp.py")], input="\n".join(json.dumps(m) for m in msgs) + "\n",
                       capture_output=True, text=True, encoding="utf-8", env=env, timeout=60,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for line in p.stdout.splitlines():
        try: r = json.loads(line)
        except ValueError: continue
        if r.get("id") == 2: return [t["name"] for t in r["result"]["tools"]]
    return []


def _python():
    exe = Path(sys.executable)
    return str(exe.with_name("python.exe") if exe.name.lower() == "pythonw.exe" else exe)


# ---------------------------------------------------------------- the wizard's state
def state():
    cfg = config.load_config()
    return {"choice": db.get_state("ai_setup"), "provider": call.provider(cfg), "has_key": bool(os.environ.get("OPENROUTER_API_KEY")),
            "free": bool(cfg.get("openrouter_free")), "local": cfg.get("local_llm") or {}, "free_model": FREE_MODEL,
            "recommended": RECOMMENDED, "desktop": str(_desktop()), "router_model": router_model()}


def finish(d):
    path = d.get("path")
    if path not in PATHS: raise ValueError("Pick one of the ways first.")
    if path in ("private", "claude", "copy"):                # no access key promised: nothing goes to OpenRouter
        config.update_config(["features", "jev"], False); config.update_config(["openrouter_free"], False)
    choice = {"path": path, "at": datetime.now().isoformat(timespec="seconds")}
    db.set_state("ai_setup", choice); db.log_decision("settings", "AI setup chosen", choice)
    return {"ok": True, "choice": choice}


# ---------------------------------------------------------------- Path A: quickest free setup
def save_key(d):
    """The access key for three paths. mode free: OpenRouter's free router, Jev off. router: everything on OpenRouter
    (the person's credit), Jev on. jev: the key only runs Jev; the AI Brain stays the person's Claude plan."""
    mode = d.get("mode") or "free"
    if mode not in ("free", "router", "jev"): raise ValueError("Unknown setup.")
    key = (d.get("key") or "").strip() or (os.environ.get("OPENROUTER_API_KEY", "") if d.get("keep") else "")
    if not re.fullmatch(r"sk-or-[A-Za-z0-9_-]{16,200}", key): raise ValueError(BAD_KEY)
    default = FREE_MODEL if mode == "free" else router_model()
    model = (d.get("model") or default).strip()
    if mode != "jev" and not settings.SLUG.match(model): raise ValueError("Advanced: an AI Brain name like " + default + ".")
    settings.save_openrouter_key(key)
    if mode == "jev":
        config.update_config(["openrouter_free"], False); config.update_config(["features", "jev"], True)
        if config.load_config().get("model") == FREE_MODEL: config.update_config(["model"], config.DEFAULT["model"])
        db.log_decision("settings", "access key saved (wizard)", {"mode": mode}); return {"ok": True, "mode": mode}
    config.update_config(["provider"], "openrouter")
    config.update_config(["openrouter_free"], model == FREE_MODEL)
    config.update_config(["model"], model)
    config.update_config(["features", "jev"], mode == "router")      # Jev is paid: on for "everything through OpenRouter" only
    db.log_decision("settings", "access key saved (wizard)", {"mode": mode, "model": model})
    return {"ok": True, "mode": mode, "model": model}


def router_model():
    """The AI Brain for "everything through OpenRouter": the one already chosen, unless it is the free router."""
    m = config.load_config().get("model")
    return m if m and m != FREE_MODEL else config.DEFAULT["model"]


def test_brain():
    """One tiny real question to the AI Brain with the saved key. -> {"ok", "message"} in plain words."""
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key: return {"ok": False, "message": "Paste your access key first."}
    cfg = config.load_config(); model = cfg.get("model") if not cfg.get("openrouter_free") else FREE_MODEL
    h = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    try:
        r = _post(f"{OPENROUTER}/chat/completions", {"model": model, "max_tokens": 16,
                  "messages": [{"role": "user", "content": "Reply with the single word OK."}]}, headers=h, timeout=60)
    except requests.RequestException:
        return {"ok": False, "message": "No answer from the internet. Check your connection, then press Try again."}
    if r.status_code in (401, 403): return {"ok": False, "message": BAD_KEY}
    if r.status_code == 429: return {"ok": False, "message": LIMIT}
    if r.status_code == 402: return {"ok": False, "message": "That model needs credit on your account. Leave the model as it is (Advanced) to stay free."}
    if r.status_code >= 400: return {"ok": False, "message": f"The AI Brain did not answer (error {r.status_code}). Press Try again in a minute."}
    try: text = r.json()["choices"][0]["message"]["content"] or ""
    except (ValueError, KeyError, IndexError, TypeError): text = ""
    return {"ok": True, "message": "AI Brain responding." + (f" It said: {text.strip()[:40]}" if text.strip() else "")}


def test_engine():
    try: tools = _connector_tools()
    except Exception as e:                                  # noqa: BLE001  shown in plain words, never as a crash
        return {"ok": False, "message": f"The CV & Search Engine did not start ({type(e).__name__}). Restart Job Hunter Lite and try again."}
    ok = {"list_jobs", "get_master_cv", "save_document"} <= set(tools)
    return {"ok": ok, "message": "CV & Search Engine ready." if ok else "The CV & Search Engine started but is missing its tools. Reinstall Job Hunter Lite."}


def _plain(msg):
    m = (msg or "").lower()
    if re.search(r"\b401\b|unauthori[sz]ed|invalid (api )?key", m): return BAD_KEY
    if re.search(r"\b402\b|\bcredits?\b|insufficient", m): return "This needs credit on your access key. Add a little on openrouter.ai/settings/credits, then press Try again."
    if re.search(r"\b429\b|rate.?limit|too many requests", m): return "Too many questions at once. Wait a minute, then press Try again."
    return ""


def test_jev():
    from . import checks
    ok, msg = checks.check_jev(config.load_config())
    if ok is None: return {"ok": False, "message": "Jev is off: paste your access key first."}
    if not ok: return {"ok": False, "message": _plain(msg) or "Jev did not answer. Press Try again in a minute."}
    return {"ok": True, "message": "Jev responding."}


def test_plan():
    from . import checks
    cfg = config.load_config()
    if call.provider(cfg) != "claude-code": return {"ok": False, "message": "Choose your Claude plan first (Back)."}
    ok, msg = checks.check_llm(cfg)
    if not ok: return {"ok": False, "message": "Your Claude plan did not answer. Open Claude Code once and sign in, then press Try again."}
    return {"ok": True, "message": "AI Brain responding (your Claude plan)."}


TESTS = {"brain": test_brain, "engine": test_engine, "jev": test_jev, "plan": test_plan}


def test(d=None):
    d = d or {}
    parts = d.get("parts") or (["brain", "engine"] if d.get("brain", True) else ["engine"])
    parts = [p for p in parts if isinstance(p, str) and p in TESTS] if isinstance(parts, list) else []
    out = {p: TESTS[p]() for p in parts}
    out["ok"] = bool(parts) and all(v["ok"] for v in out.values())
    return out


# ---------------------------------------------------------------- Your Claude plan + Jev
def claude_plan():
    cfg = config.load_config(); b = call.claude_bin(cfg)
    found = b != "claude" or bool(shutil.which("claude"))
    return {"found": found}


def use_plan(d=None):
    if not claude_plan()["found"]: raise ValueError("Claude Code was not found on this computer. Install it, then press Check Again.")
    settings.save({"provider": "claude-code"})
    return {"ok": True}


# ---------------------------------------------------------------- Path B: 100% private and offline (Ollama)
def _best(models):
    for p in PREFER:
        for m in models:
            if m.split(":")[0] == p: return m
    return models[0] if models else None


def ollama():
    """Is Ollama running on this computer, and which AI brains does it have? -> {"found", "models", "best"}"""
    try:
        r = _get(f"{OLLAMA}/api/tags", timeout=2)
        models = [m.get("name") for m in (r.json().get("models") or []) if m.get("name")] if r.status_code == 200 else []
        found = r.status_code == 200
    except (requests.RequestException, ValueError):
        found, models = False, []
    return {"found": found, "models": models, "best": _best(models), "pull": dict(_PULL)}


def _pull(model):
    try:
        with _post(f"{OLLAMA}/api/pull", {"model": model, "stream": True}, timeout=3600, stream=True) as r:
            if r.status_code >= 400: raise RuntimeError(f"Ollama answered {r.status_code}")
            for line in r.iter_lines(chunk_size=64):        # small chunks: the progress bar moves at once
                if not line: continue
                x = json.loads(line)
                if x.get("error"): raise RuntimeError(x["error"])
                with _PULL_LOCK:
                    _PULL["status"] = x.get("status") or _PULL["status"]
                    if x.get("total"): _PULL["total"], _PULL["completed"] = x["total"], x.get("completed") or 0
        with _PULL_LOCK:
            if _PULL["status"] != "success": raise RuntimeError("the download ended before it finished")
            _PULL.update(done=True)
    except Exception as e:                                  # noqa: BLE001
        with _PULL_LOCK: _PULL.update(done=True, error=f"The download stopped ({str(e)[:120]}). Check your internet, then press Download again.")


def pull_start(d):
    model = (d.get("model") or RECOMMENDED).strip()
    if not re.fullmatch(r"[\w.:/-]{1,80}", model): raise ValueError("That is not an AI brain name.")
    with _PULL_LOCK:
        if _PULL["model"] and not _PULL["done"]: return dict(_PULL)
        _PULL.update(model=model, status="starting", total=0, completed=0, done=False, error=None)
    threading.Thread(target=_pull, args=(model,), daemon=True).start()
    return dict(_PULL)


def pull_state():
    with _PULL_LOCK: return dict(_PULL)


def use_local(d):
    model = (d.get("model") or "").strip()
    found = ollama()
    if not found["found"]: raise ValueError("Ollama is not running. Open Ollama, then try again.")
    if model not in found["models"]: raise ValueError("Pick one of the AI brains in the list.")
    settings.save({"provider": "local", "local_llm": {"url": OLLAMA_CHAT, "model": model}})
    config.update_config(["features", "jev"], False); config.update_config(["openrouter_free"], False)   # "nothing leaves it"
    return {"ok": True, "model": model}


# ---------------------------------------------------------------- Path C: Claude Desktop extension (.mcpb)
LAUNCH = '''"""Starts Job Hunter Lite's CV & Search Engine for Claude Desktop (written by Job Hunter Lite)."""
import os, runpy, sys
code = os.environ.get("JHL_CODE") or os.environ["ASX_ROOT"]      # the program folder; ASX_ROOT is your data
sys.path.insert(0, code)
runpy.run_path(os.path.join(code, "daily_jobs_mcp.py"), run_name="__main__")
'''


def extension_bytes():
    version = json.loads((ROOT / "product.json").read_text(encoding="utf-8"))["version"]
    manifest = {"manifest_version": "0.3", "name": "job-hunter-lite", "display_name": "Job Hunter Lite", "version": version,
                "description": "Your jobs and your CV from Job Hunter Lite on this computer: today's best jobs, your master CV, "
                               "the writing rules, and documents saved back to the job.",
                "author": {"name": "Job Fair AI"}, "homepage": "https://job-fairai.com/job-hunter-lite",
                "server": {"type": "python", "entry_point": "server/launch.py",
                           "mcp_config": {"command": _python(), "args": ["${__dirname}/server/launch.py"],
                                          "env": {"ASX_ROOT": str(config.ROOT), "JHL_CODE": str(ROOT), "PYTHONIOENCODING": "utf-8"}}},
                "tools": [{"name": n, "description": d} for n, d in (
                    ("list_jobs", "Today's best jobs and your backlog"), ("get_job", "One job with its requirements"),
                    ("get_master_cv", "Your master CV, the only source of facts"), ("get_writing_rules", "The writing rules"),
                    ("save_document", "Save a CV, letter or pitch to the job"))],
                "compatibility": {"platforms": [sys.platform if sys.platform in ("win32", "darwin") else "linux"]}}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False))
        z.writestr("server/launch.py", LAUNCH)
    return buf.getvalue(), manifest


def _desktop():
    home = Path(os.environ.get("JHL_HOME") or Path.home())
    for d in (home / "Desktop", home / "OneDrive" / "Desktop", home / "Bureau"):
        if d.is_dir(): return d
    return home


def save_extension(d=None):
    data, _ = extension_bytes()
    p = _desktop() / "Job Hunter Lite.mcpb"
    try: p.write_bytes(data)
    except OSError: raise ValueError(f"Job Hunter Lite could not save the file in {p.parent}. Close anything that uses it, or check the folder, then try again.")
    db.log_decision("settings", "Claude Desktop extension saved", {"path": str(p)})
    return {"ok": True, "path": str(p), "folder": str(p.parent)}


# ---------------------------------------------------------------- Path D: copy and paste
CHAT = ROOT / "web" / "chat_instructions.md"


def skills_text():
    """The instructions for a plain chat app (ChatGPT, Gemini, Claude): the same writing rules as Lite, written for pasting.
    Not skills-for-your-ai: those call the connector's tools, which a plain chat does not have."""
    return CHAT.read_text(encoding="utf-8")
