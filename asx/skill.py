import hashlib, json, re
from pathlib import Path
from . import call, config, db

SKILLS = config.ROOT / "skills"
def _h(s): return hashlib.sha256(s.encode()).hexdigest()[:16]

def _read(p):
    t = p.read_text(encoding="utf-8") if p.exists() else ""
    # {{include:name}} pulls skills/name.md in (V2: one Shared Rules file for every prompt); it is part of the spec hash
    return re.sub(r"\{\{include:([\w-]+)\}\}", lambda m: (SKILLS / f"{m.group(1)}.md").read_text(encoding="utf-8"), t)

def model_for(name, cfg=None, jev=False):
    """The model a skill runs on. Part of the spec hash: switching a model re-runs the skill like a spec edit would."""
    cfg = cfg or config.load_config()
    return cfg["jev_model"] if jev else (cfg["skill_models"].get(name) or cfg["model"])

def spec_hash(name, cfg=None, model=None):
    md, sch, qs = (_read(SKILLS / f"{name}{x}") for x in (".md", ".schema.json", ".questions.json"))
    return _h(md + sch + qs + "|" + (model or model_for(name, cfg, jev=bool(qs))))

def refresh_staleness():
    """Hash every skill spec (+ its model) now and flag cached outputs made under an older one. Returns stale_outputs()."""
    cfg = config.load_config()
    for md in sorted(SKILLS.glob("*.md")) + sorted(SKILLS.glob("*.questions.json")):
        name = md.name.split(".")[0]
        db.mark_stale_if_spec_changed(name, spec_hash(name, cfg))
    return db.stale_outputs()

def run_skill(name, input_context, workflow=None, step=None, force=False, model=None):
    """Spec hash + input hash cache. Spec or model change => cached outputs go stale and are re-run.
    A skill with skills/<name>.questions.json is a Jev skill (input_context['state'] is the text).
    `model`: one-off model for this call (the add-on's model picker); it is part of the cache key."""
    md, sch, qs = (SKILLS / f"{name}.md", SKILLS / f"{name}.schema.json", SKILLS / f"{name}.questions.json")
    spec, schema_txt, questions_txt = _read(md), _read(sch), _read(qs)
    if not (spec or questions_txt): raise FileNotFoundError(f"skills/{name}.md (or .questions.json) not found")
    s_hash = spec_hash(name, model=model)
    input_hash = _h(json.dumps(input_context, sort_keys=True, ensure_ascii=False) + (f"|{model}" if model else ""))
    if not model: db.mark_stale_if_spec_changed(name, s_hash)       # a one-off model never invalidates the default's cache
    if not force:
        hit = db.get_cached_output(name, input_hash)
        if hit is not None: return hit
    wf, st = workflow or "adhoc", step or name
    if questions_txt:
        out = call.jev_call(input_context["state"], json.loads(questions_txt), wf, st, skill=name)
    else:
        ctx, cached = input_context, None
        if "cv_text" in (input_context.get("state") or {}):   # same CV every call: move it to the cached system prefix
            ctx = dict(input_context, state={k: v for k, v in input_context["state"].items() if k != "cv_text"})
            cached = "state.cv_text (the candidate's master CV, TRUSTED):\n\n" + input_context["state"]["cv_text"]
        out = call.llm_call(spec, ctx, wf, st, skill=name, cached=cached, model=model,
                            expected_schema=json.loads(schema_txt) if schema_txt else None)
    db.save_output(name, input_hash, s_hash, out)
    db.log_decision(wf, f"skill {name} ran (step {st})", {"input_hash": input_hash, "spec_hash": s_hash})
    return out
