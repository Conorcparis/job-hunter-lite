"""Config load/merge. Model ids are OpenRouter slugs: verify at openrouter.ai/models."""
import copy, json, os
from pathlib import Path

ROOT = Path(os.environ.get("ASX_ROOT", ".")).resolve()
AS_DIR = ROOT / ".as"
CONFIG_PATH = AS_DIR / "config.json"

DEFAULT = {
    # Who runs the LLM skills (2026-10-23, "API is Jev only"): "claude-code" = the owner's Claude plan through headless
    # Claude Code (`claude -p`, no API key, logged as kind "claude-plan" at $0); "openrouter" = the old paid route, kept as a
    # fallback. Jev (jev_call) is ALWAYS OpenRouter. Env ASX_LLM_PROVIDER overrides (the tests set it to openrouter).
    "provider": "none",                       # Lite: none | local | openrouter | claude-code (Settings > AI provider)
    "local_llm": {"url": "http://localhost:11434/v1/chat/completions", "model": ""},     # Ollama default; LM Studio: :1234
    # Settings > Functions. Each switch changes what runs; locked functions (enrich, email, recruiters) are not in Lite.
    "features": {"jev": True,               # Jev quick screen + CV-gate claim checks (also needs OPENROUTER_API_KEY)
                 "judge": True,             # AI judge of the best jobs (needs an AI provider); off = free screen scores only
                 "careers_pages": True,     # read careers pages with the built-in browser + AI extraction (needs an AI)
                 "writing": True,           # CVs, cover letters, Iceberg build (needs an AI)
                 "jobfair_link": True},     # "Practise with a recruiter" button on each job (a link: nothing is sent until you agree)
    "claude_code": {"bin": None,                       # None: env CLAUDE_CODE_BIN, else the newest VS Code extension's claude.exe
                    "timeout_s": 300, "max_parallel": 3,
                    "max_calls_per_day": 400,          # plan-quota guard: 0 = no limit. Counted from the calls table.
                    # OpenRouter slug -> Claude Code model alias (the model picker keeps its slugs; anything else -> default)
                    "models": {"anthropic/claude-haiku-5.5": "haiku", "anthropic/claude-sonnet-5.5": "sonnet",
                               "anthropic/claude-opus-5.5": "opus"},
                    "default_model": "haiku"},
    "model": "anthropic/claude-haiku-5.5",
    "skill_models": {"judge": "anthropic/claude-haiku-5.5",
                     "cv_profile": "anthropic/claude-haiku-5.5", "job_prep": "anthropic/claude-haiku-5.5"},
    "max_tokens": 1500,
    "skill_max_tokens": {"cv_profile": 4000, "job_extract": 6000, "title_expand": 2500, "job_details": 2000, "job_prep": 2000,
                         # writing skills: room for reasoning + a full 2-page CV as JSON (only used tokens are billed)
                         "cv_tailor": 32000, "cover_letter": 12000, "pitch": 16000, "brief_extract": 4000,
                         "master_cv": 16000},
    "temperature": 0,
    # Per-model request extras. Haiku 5.5 reasons by default and its hidden reasoning counts against max_tokens: with the
    # old 1500 cap the judge JSON was cut off. Low effort gave fully verified CV quotes on a real job (2026-10-18), and
    # min_max_tokens leaves room for reasoning + answer (only used tokens are billed). It ignores temperature.
    "model_params": {"anthropic/claude-haiku-5.5": {"reasoning": {"effort": "low"}, "min_max_tokens": 8000},
                     "anthropic/claude-sonnet-5.5": {"reasoning": {"effort": "low"}, "min_max_tokens": 12000},
                     "anthropic/claude-opus-5.5": {"reasoning": {"effort": "medium"}, "min_max_tokens": 16000}},
    # CV / quote add-on (workflow "career"). writer_models = the Build tab's model picker, cheapest first.
    "career": {"writer_models": [["anthropic/claude-haiku-5.5", "Haiku 5.5 (default, cheapest)"],
                                 ["anthropic/claude-sonnet-5.5", "Sonnet 5.5 (stronger writing, ~10x)"],
                                 ["anthropic/claude-opus-5.5", "Opus 5.5 (best, ~20x)"]],
               "day_rate_eur": 600, "quote_validity_days": 30, "city": "", "vat_rate": None, "master_dir": None,
               "output_dir": "outputs/applications",
               "mark_applied_on_save": False,      # off (owner 1 Dec 2026): a CV stays In progress until you mark it applied / Finished
               "default_model": None,
               # V2 (Scanner -> Iceberg CV Builder -> Recruiter View). Every number is a default the candidate can change.
               "v2": {"enabled": True,
                      "weights": {"domain_depth": 30, "hard_requirements": 25, "seniority": 15, "metrics": 15, "language_match": 15},
                      "fit_threshold": 60, "min_ats_pct": 80, "min_score": 75, "require_glance_pass": True, "max_rebuilds": 2}},
               # writers' default (Setup tab); None = "model". Not part of any skill cache key
    "timeout_s": 60,
    "openrouter_url": "https://openrouter.ai/api/v1/chat/completions",
    "jev_url": "https://openrouter.ai/api/v1/systemone",
    "jev_model": "typesafe/jev-1.14",          # pin an exact version: probabilities shift between versions
    # fill real $/M-token rates before trusting fallback cost reports.
    # OpenRouter returns usage.cost itself, which is preferred when present.
    "pricing": {},
    # career = the CV / quote add-on: a cumulative cap of its own (about 5 EUR), never counted against daily_usd
    "budget": {"per_workflow_usd": 0.8, "daily_usd": 0.8, "on_exceed": "halt", "career_total_usd": 5.4},
    "retry_policy": {
        "rate_limit":      {"max": 4, "backoff_s": 2.0},
        "server_error":    {"max": 3, "backoff_s": 2.0},
        "timeout":         {"max": 2, "backoff_s": 1.0},
        "invalid_schema":  {"max": 1, "backoff_s": 0.0},
        "invalid_request": {"max": 0, "backoff_s": 0.0},
        "unknown":         {"max": 1, "backoff_s": 1.0},
    },
    "pipeline": {
        "daily_cap": 15, "min_score": 6.0, "max_per_company": 2,
        "backlog_days": 10, "judge_top_n": 30, "jev_floor": 0.30,
        "weights": {"judge": 0.6, "jev": 0.3, "fresh": 0.1},
        "locations": [],                     # set on the Setup page, e.g. ["lyon", "remote", "hybrid"]; empty = no location rule
        "contracts": ["cdi", "permanent", "full-time", "freelance", "indefinite"],
        "exclude_keywords": ["stage", "alternance", "internship", "apprenti", "intern "],
        "years_tolerance": 2,
        "fetch_engine": "auto",              # careers / listing pages: "auto" = built-in browser (Crawl4AI), Firecrawl only if set
        "firecrawl_url": "",                 # optional: env FIRECRAWL_URL (self-hosted) or FIRECRAWL_API_KEY (cloud)
        "sources": {"greenhouse": [], "lever": [], "pages": [],
                    "adzuna": {"enabled": False, "country": "", "where": "", "max_days_old": 3},   # country + where: set-place
                    # off until `check-sources` passes it (needs FT_CLIENT_ID/FT_CLIENT_SECRET from francetravail.io)
                    "francetravail": {"enabled": False, "departements": [], "max_days_old": 3,
                                      "max_pages": 2, "max_queries": 8},
                    "inbox_dir": "inbox"},
    },
}


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


# Always UTF-8: Windows' default (cp1252) turned "intérim" into "intÃ©rim" in memory, so accented contract, location
# and title words in the config never matched (fixed 2026-10-13).
def load_config():
    over = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig")) if CONFIG_PATH.exists() else {}
    cfg = _merge(DEFAULT, over)
    if os.environ.get("FIRECRAWL_URL"):
        cfg["pipeline"]["firecrawl_url"] = os.environ["FIRECRAWL_URL"]
    if os.environ.get("ASX_LLM_PROVIDER"):
        cfg["provider"] = os.environ["ASX_LLM_PROVIDER"]
    return cfg


def write_default_config():
    AS_DIR.mkdir(exist_ok=True)
    if not CONFIG_PATH.exists():
        CONFIG_PATH.write_text(json.dumps(DEFAULT, indent=2, ensure_ascii=False), encoding="utf-8")
    return CONFIG_PATH


def update_config(path, value):
    """Set one nested key in .as/config.json (user overrides only; defaults stay in code)."""
    over = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig")) if CONFIG_PATH.exists() else {}
    d = over
    for k in path[:-1]: d = d.setdefault(k, {})
    d[path[-1]] = value
    AS_DIR.mkdir(exist_ok=True); CONFIG_PATH.write_text(json.dumps(over, indent=2, ensure_ascii=False), encoding="utf-8")
