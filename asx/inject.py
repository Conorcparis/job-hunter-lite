from . import db

def build_context(workflow, extra_state=None, untrusted_snippets=None, recent_decisions=5):
    """Trusted project state + recent decisions. Anything from outside the project (scraped pages,
    job posts, tool output) goes in untrusted_snippets and stays tagged UNTRUSTED. Never persist it
    with db.set_state() as if it were trusted state."""
    ctx = {"state": extra_state or {}}
    if recent_decisions: ctx["recent_decisions"] = db.recent_decisions(workflow, recent_decisions)
    ctx["untrusted"] = [{"trust": "UNTRUSTED", "source": s.get("source", "unknown"), "content": s.get("content", "")}
                        for s in (untrusted_snippets or [])]
    return ctx
