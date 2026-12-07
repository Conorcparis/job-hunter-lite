"""The ONLY module that touches .as/memory.db. SQLite, WAL, one connection per operation."""
import json, sqlite3
from datetime import datetime, timedelta, timezone
from . import config

def _now(): return datetime.now(timezone.utc).isoformat(timespec="seconds")
def day_start(): return datetime.now(timezone.utc).strftime("%Y-%m-%dT00:00:00")

def connect():
    config.AS_DIR.mkdir(exist_ok=True)
    c = sqlite3.connect(config.AS_DIR / "memory.db", timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA busy_timeout=30000")
    return c

SCHEMA = """
CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY, value TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS decisions(id INTEGER PRIMARY KEY, ts TEXT, workflow TEXT, summary TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS calls(id INTEGER PRIMARY KEY, ts TEXT, workflow TEXT, step TEXT, skill TEXT,
  model TEXT, kind TEXT, input_tokens INT, output_tokens INT, cost_usd REAL, ok INT,
  error_type TEXT, attempt INT, latency_ms INT);
CREATE TABLE IF NOT EXISTS errors(id INTEGER PRIMARY KEY, ts TEXT, workflow TEXT, step TEXT, skill TEXT,
  error_type TEXT, message TEXT, resolved INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS skill_outputs(skill TEXT, input_hash TEXT, spec_hash TEXT, output TEXT,
  stale INT DEFAULT 0, ts TEXT, PRIMARY KEY(skill, input_hash));
CREATE TABLE IF NOT EXISTS records(ns TEXT, key TEXT, status TEXT, data TEXT, updated_at TEXT,
  PRIMARY KEY(ns, key));
CREATE INDEX IF NOT EXISTS idx_records_status ON records(ns, status);
CREATE INDEX IF NOT EXISTS idx_calls_ts ON calls(ts);
"""

def init_db():
    with connect() as c: c.executescript(SCHEMA)

# ---- state / decisions
def set_state(key, value):
    with connect() as c:
        c.execute("INSERT OR REPLACE INTO state VALUES(?,?,?)", (key, json.dumps(value), _now()))

def get_state(key, default=None):
    with connect() as c:
        r = c.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
    return json.loads(r["value"]) if r else default

def log_decision(workflow, summary, data=None):
    with connect() as c:
        c.execute("INSERT INTO decisions(ts,workflow,summary,data) VALUES(?,?,?,?)",
                  (_now(), workflow, summary, json.dumps(data) if data is not None else None))

def recent_decisions(workflow, n=5):
    with connect() as c:
        rows = c.execute("SELECT ts,summary FROM decisions WHERE workflow=? ORDER BY id DESC LIMIT ?",
                         (workflow, n)).fetchall()
    return [dict(r) for r in rows]

# ---- calls / errors
def log_call(workflow, step, skill, model, kind, input_tokens, output_tokens, cost_usd,
             ok, error_type=None, attempt=1, latency_ms=0):
    with connect() as c:
        c.execute("INSERT INTO calls(ts,workflow,step,skill,model,kind,input_tokens,output_tokens,"
                  "cost_usd,ok,error_type,attempt,latency_ms) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (_now(), workflow, step, skill, model, kind, input_tokens, output_tokens,
                   cost_usd, int(ok), error_type, attempt, latency_ms))

def log_error(workflow, step, skill, error_type, message):
    with connect() as c:
        c.execute("INSERT INTO errors(ts,workflow,step,skill,error_type,message) VALUES(?,?,?,?,?,?)",
                  (_now(), workflow, step, skill, error_type, str(message)[:1000]))

def mark_error_resolved(error_id=None, workflow=None):
    with connect() as c:
        if error_id: c.execute("UPDATE errors SET resolved=1 WHERE id=?", (error_id,))
        elif workflow: c.execute("UPDATE errors SET resolved=1 WHERE workflow=? AND resolved=0", (workflow,))
        else: c.execute("UPDATE errors SET resolved=1 WHERE resolved=0")

def unresolved_errors(workflow=None):
    q, a = "SELECT * FROM errors WHERE resolved=0", ()
    if workflow: q, a = q + " AND workflow=?", (workflow,)
    with connect() as c: return [dict(r) for r in c.execute(q + " ORDER BY id", a)]

def spend(workflow=None, since=None, exclude=None):
    q, a = "SELECT COALESCE(SUM(cost_usd),0) s FROM calls WHERE ts>=?", [since or day_start()]
    if workflow: q, a = q + " AND workflow=?", a + [workflow]
    if exclude: q, a = q + " AND workflow!=?", a + [exclude]
    with connect() as c: return float(c.execute(q, a).fetchone()["s"])

def call_stats(since, workflow=None):
    q = ("SELECT workflow, COUNT(*) calls, COALESCE(SUM(input_tokens),0) tin, COALESCE(SUM(output_tokens),0) tout,"
         " COALESCE(SUM(cost_usd),0) cost, SUM(CASE WHEN error_type='invalid_schema' THEN 1 ELSE 0 END) schema_invalid"
         " FROM calls WHERE ts>=?")
    a = [since]
    if workflow: q, a = q + " AND workflow=?", a + [workflow]
    with connect() as c: return [dict(r) for r in c.execute(q + " GROUP BY workflow", a)]

def error_stats(since, workflow=None):
    q, a = "SELECT workflow, error_type, COUNT(*) n FROM errors WHERE ts>=?", [since]
    if workflow: q, a = q + " AND workflow=?", a + [workflow]
    with connect() as c: return [dict(r) for r in c.execute(q + " GROUP BY workflow, error_type", a)]

def kind_stats(since, until=None, kind=None):
    """Calls and $ per (kind, workflow) since `since` (kind: jev | llm = OpenRouter chat | claude-plan = Claude Code, $0)."""
    q, a = "SELECT kind, workflow, COUNT(*) calls, COALESCE(SUM(cost_usd),0) cost FROM calls WHERE ts>=?", [since]
    if until: q, a = q + " AND ts<?", a + [until]
    if kind: q, a = q + " AND kind=?", a + [kind]
    with connect() as c: return [dict(r) for r in c.execute(q + " GROUP BY kind, workflow", a)]

def daily_kind_stats(since):
    """Per UTC day and kind (for the spend panel's 'each run' rows)."""
    with connect() as c:
        return [dict(r) for r in c.execute("SELECT substr(ts,1,10) day, kind, workflow, COUNT(*) calls, COALESCE(SUM(cost_usd),0) cost "
                                           "FROM calls WHERE ts>=? GROUP BY day, kind, workflow ORDER BY day DESC", (since,))]

# ---- skill output cache with spec-hash staleness
def mark_stale_if_spec_changed(skill, spec_hash):
    with connect() as c:
        cur = c.execute("UPDATE skill_outputs SET stale=1 WHERE skill=? AND spec_hash!=? AND stale=0",
                        (skill, spec_hash))
        return cur.rowcount

def get_cached_output(skill, input_hash):
    with connect() as c:
        r = c.execute("SELECT output FROM skill_outputs WHERE skill=? AND input_hash=? AND stale=0",
                      (skill, input_hash)).fetchone()
    return json.loads(r["output"]) if r else None

def save_output(skill, input_hash, spec_hash, output):
    with connect() as c:
        c.execute("INSERT OR REPLACE INTO skill_outputs VALUES(?,?,?,?,0,?)",
                  (skill, input_hash, spec_hash, json.dumps(output, ensure_ascii=False), _now()))

def stale_outputs():
    with connect() as c:
        return [dict(r) for r in c.execute(
            "SELECT skill, COUNT(*) n FROM skill_outputs WHERE stale=1 GROUP BY skill")]

# ---- generic records (jobs live here, namespace "job")
def put_record(ns, key, data, status=None):
    with connect() as c:
        c.execute("INSERT OR REPLACE INTO records VALUES(?,?,?,?,?)",
                  (ns, key, status, json.dumps(data, ensure_ascii=False), _now()))

def get_record(ns, key):
    with connect() as c:
        r = c.execute("SELECT status,data FROM records WHERE ns=? AND key=?", (ns, key)).fetchone()
    return (r["status"], json.loads(r["data"])) if r else (None, None)

def delete_record(ns, key):
    with connect() as c: return c.execute("DELETE FROM records WHERE ns=? AND key=?", (ns, key)).rowcount

def list_records(ns, status=None):
    q, a = "SELECT key,status,data FROM records WHERE ns=?", [ns]
    if status:
        sts = [status] if isinstance(status, str) else list(status)
        q += " AND status IN (%s)" % ",".join("?" * len(sts)); a += sts
    with connect() as c:
        return [(r["key"], r["status"], json.loads(r["data"])) for r in c.execute(q, a)]

# ---- housekeeping (policy in pipeline/cleanup.py)
def _in(statuses): return ",".join("?" * len(statuses))

def slim_records(ns, statuses, before, keep):
    """Old records in these statuses keep only `keep` keys (drops descriptions etc.). updated_at is left as it was."""
    n = 0
    with connect() as c:
        rows = c.execute(f"SELECT key,data FROM records WHERE ns=? AND status IN ({_in(statuses)}) AND updated_at<?",
                         (ns, *statuses, before)).fetchall()
        for r in rows:
            d = json.loads(r["data"])
            if d.get("slimmed"): continue
            c.execute("UPDATE records SET data=? WHERE ns=? AND key=?",
                      (json.dumps(dict({k: d[k] for k in keep if k in d}, slimmed=True), ensure_ascii=False), ns, r["key"]))
            n += 1
    return n

def delete_records(ns, statuses, before):
    with connect() as c:
        return c.execute(f"DELETE FROM records WHERE ns=? AND status IN ({_in(statuses)}) AND updated_at<?", (ns, *statuses, before)).rowcount

def delete_stale_outputs():
    with connect() as c: return c.execute("DELETE FROM skill_outputs WHERE stale=1").rowcount

def prune_logs(before):
    """Resolved errors and decision-log lines older than `before`. AI call records are kept (spend history)."""
    with connect() as c:
        return (c.execute("DELETE FROM errors WHERE resolved=1 AND ts<?", (before,)).rowcount +
                c.execute("DELETE FROM decisions WHERE ts<?", (before,)).rowcount)

def vacuum():
    c = sqlite3.connect(config.AS_DIR / "memory.db", timeout=30, isolation_level=None)
    try: c.execute("PRAGMA wal_checkpoint(TRUNCATE)"); c.execute("VACUUM")
    finally: c.close()

def size_mb():
    return round(sum(p.stat().st_size for p in config.AS_DIR.glob("memory.db*")) / 1048576, 1)

def set_record_status(ns, key, status):
    with connect() as c:
        c.execute("UPDATE records SET status=?, updated_at=? WHERE ns=? AND key=?", (status, _now(), ns, key))
