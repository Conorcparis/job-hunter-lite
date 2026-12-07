"""Weekly clean-up of .as/memory.db (also a "Clean up now" button on the Pipeline tab).
Keeps the AI result cache: it is small and is what makes re-runs free. Removes the real bulk:
- dead jobs (filtered out, over the site cap, screened out, duplicates) older than SLIM_DAYS keep only what is needed
  to recognise them again (title, company, url, why dropped), so they never come back as "new";
- dead jobs older than DELETE_DAYS are deleted (if a posting is still up, it is re-filtered for free);
- cached AI outputs made by an older version of a skill (stale, never reused);
- resolved errors and decision-log lines older than LOG_DAYS; then the file is compacted.
Never touched: applied / interviewing / offer / rejected / skipped jobs, the digest and the backlog."""
from datetime import datetime, timedelta, timezone
from asx import db

WF = "daily_jobs"
DEAD = ["filtered_out", "capped", "jev_dropped", "expired", "applied_duplicate", "previously_decided_duplicate",
        "skipped_duplicate"]
KEEP = ["id", "title", "company", "location", "url", "source", "direct", "contract", "posted_at", "first_seen", "drop", "jev"]
SLIM_DAYS, DELETE_DAYS, LOG_DAYS, EVERY_DAYS = 7, 60, 90, 7

def _ago(days): return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")

def due():
    last = db.get_state("last_cleanup")
    return not last or last["at"] < _ago(EVERY_DAYS)

def run():
    before = db.size_mb()
    out = {"slimmed": db.slim_records("job", DEAD, _ago(SLIM_DAYS), KEEP),
           "deleted": db.delete_records("job", DEAD, _ago(DELETE_DAYS)),
           "stale_ai_outputs": db.delete_stale_outputs(), "log_lines": db.prune_logs(_ago(LOG_DAYS))}
    db.vacuum()
    out.update(before_mb=before, after_mb=db.size_mb(), at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    db.set_state("last_cleanup", out); db.log_decision(WF, "cleanup", out)
    print(f"  cleanup: {out['slimmed']} old jobs slimmed, {out['deleted']} deleted, {out['stale_ai_outputs']} stale AI outputs, "
          f"{out['log_lines']} log lines; {before} MB -> {out['after_mb']} MB")
    return out
