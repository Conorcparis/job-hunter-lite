"""The document gate called by the writer, the edit re-check and the Claude Desktop MCP server (CV, cover letter, pitch, quote):
1. code (career/gate.py, free): numbers, verbatim quotes, career/rules.json;
2. Jev 1.14 (via asx.call, OpenRouter: Jev is the one model allowed on the API): each claim with an evidence quote is checked
   against the master block that holds the quote ("is every fact in the claim stated there?"), and the whole document against
   EVERY standing rule in the master (so a rule added in the Master CV box is enforced at once, without code). Findings are
   warnings: Jev judges, you decide. A Jev error (or no OpenRouter key) is reported as "could not run", never as a pass."""
from __future__ import annotations

from asx import call, jev
from pipeline.verify import norm
from . import gate, master as M

WF = "career"
SUPPORT_CUTOFF, RULE_CUTOFF = 0.5, 0.7
MAX_STATE = 24000


def _block_for(quote: str, m: M.Master) -> str:
    q = norm(quote)[:120]
    for b in m.blocks:
        if b.evidence and q and q in norm(b.text): return f"{b.title}\n{b.text}"[:8000]
    return ""


def claim_support(claims: list[dict], m: M.Master) -> list[gate.Finding]:
    """claims: [{"text", "evidence_quote"}]. One Jev request per batch that fits ~24 KB."""
    items = [(i, c, _block_for(c.get("evidence_quote", ""), m)) for i, c in enumerate(claims) if c.get("evidence_quote")]
    out, batch, size = [], [], 0
    def flush():
        if not batch: return
        state = {"claims": {f"c{i}": {"claim": c["text"], "evidence": ev} for i, c, ev in batch}}
        qs = {f"c{i}": jev.noul(f"Is every fact in claims.c{i}.claim (numbers, titles, employers, results) stated in claims.c{i}.evidence?",
                                "Every fact in the claim is stated in the evidence.", "Some fact in the claim is not in the evidence.")
              for i, _, _ in batch}
        ans = call.jev_call(state, qs, WF, "gate_support", full=True)
        for i, c, _ in batch:
            a = ans[f"c{i}"]
            if a["value"] < SUPPORT_CUTOFF:
                out.append(gate.Finding("warn", "jev:support", c["text"][:200],
                                        f"Jev: not clearly supported by the master block it quotes (p={a['value']:.2f})"))
    for i, c, ev in items:
        s = len((c["text"] + ev).encode("utf-8")) + 300
        if batch and size + s > MAX_STATE: flush(); batch, size = [], 0
        batch.append((i, c, ev)); size += s
    flush()
    return out


def rule_check(text: str, m: M.Master) -> list[gate.Finding]:
    rules = {f"r{i}": r[:900] for i, r in enumerate(m.rules)}
    if not rules: return []
    qs = {k: jev.noul(f"Does the document break the rule in rules.{k}? Only answer yes when the document itself contains "
                      f"wording the rule forbids.", "The document breaks this rule.", "The document does not break this rule.")
          for k in rules}
    ans = call.jev_call({"document": text[:14000], "rules": rules}, qs, WF, "gate_rules", full=True)
    return [gate.Finding("warn", "jev:rule", rules[k][:200], f"Jev thinks the document may break this standing rule (p={ans[k]['value']:.2f})")
            for k in rules if ans[k]["value"] >= RULE_CUTOFF]


def full_gate(text: str, kind: str, *, job_text: str, claims: list[dict], quotes: list[str], lang: str, judge_model: str = "",
              run_deepeval: bool = False, cv: dict | None = None) -> dict:
    """Code checks, then Jev (claim support + every standing rule). `lang`, `judge_model` and `run_deepeval` are accepted so
    existing callers keep working; deepeval is off (see the module note)."""
    m = M.load()
    res = gate.run(text, kind, job_text=job_text, quotes=quotes, master=m, lang=lang, cv=cv)      # cv: structured CV for the layout rules
    try:
        res.findings += claim_support(claims or [], m)
        res.findings += rule_check(text, m)
        jev_status = "ran"
    except call.BudgetExceeded: raise
    except Exception as e: jev_status = f"could not run: {e!r}"[:200]
    return res.as_dict() | {"layers": "code+jev", "jev": jev_status, "claims_checked": sum(1 for c in claims or [] if c.get("evidence_quote")),
                            "deepeval": {"ran": False, "error": "off: deepeval needs a non-Jev LLM on the API"}}
