"""python -m asx.report --since 24h [--workflow X] [--json]"""
import argparse, json, re
from datetime import datetime, timedelta, timezone
from . import config, db

def _since(s):
    m = re.fullmatch(r"(\d+)([hdm])", s)
    n, u = int(m.group(1)), m.group(2)
    d = {"h": timedelta(hours=n), "d": timedelta(days=n), "m": timedelta(minutes=n)}[u]
    return (datetime.now(timezone.utc) - d).strftime("%Y-%m-%dT%H:%M:%S")

def build(since="24h", workflow=None):
    cfg, since_ts = config.load_config(), _since(since)
    b = cfg["budget"]
    wfs = {r["workflow"]: dict(r, errors={}) for r in db.call_stats(since_ts, workflow)}
    for e in db.error_stats(since_ts, workflow):
        wfs.setdefault(e["workflow"], {"workflow": e["workflow"], "calls": 0, "tin": 0, "tout": 0,
                                       "cost": 0, "schema_invalid": 0, "errors": {}})["errors"][e["error_type"]] = e["n"]
    for w, r in wfs.items():
        r["spend_today"], r["cap_workflow"] = db.spend(w), b["per_workflow_usd"]
    return {"since": since, "workflows": list(wfs.values()), "daily_spend": db.spend(),
            "daily_cap": b["daily_usd"], "on_exceed": b["on_exceed"], "stale_outputs": db.stale_outputs(),
            "unresolved_errors": len(db.unresolved_errors(workflow))}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--since", default="24h")
    ap.add_argument("--workflow"); ap.add_argument("--json", action="store_true")
    a = ap.parse_args(); r = build(a.since, a.workflow)
    if a.json: print(json.dumps(r, indent=2)); return
    print(f"Report, last {r['since']}  |  daily spend ${r['daily_spend']:.4f} / ${r['daily_cap']} ({r['on_exceed']})")
    for w in r["workflows"]:
        print(f"\n[{w['workflow']}] {w['calls']} calls, {w['tin']} in / {w['tout']} out tokens, ${w['cost']:.4f}"
              f"  (today ${w['spend_today']:.4f} / cap ${w['cap_workflow']})")
        print(f"  schema-invalid: {w['schema_invalid']}   errors: {w['errors'] or 'none'}")
    print(f"\nStale outputs: {r['stale_outputs'] or 'none'}   Unresolved errors: {r['unresolved_errors']}")

if __name__ == "__main__": main()
