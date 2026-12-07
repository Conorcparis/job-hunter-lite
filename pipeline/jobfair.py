"""Job Hunter Lite -> your Postmaster on Job Fair AI (https://app.job-fairai.com).

On the platform every member has a Postmaster: one board of every job they track, whatever the source. The hosted full version
already feeds it with a "clean batch" (the platform's deploy/jh-export.py). Lite sends the SAME batch, in the same format,
so the platform imports it with its existing sync (source "lite"):
  - jobs still open in Lite (ready, scored, shown) and your own decisions of the last 90 days (applied, rejected, skipped);
  - per job: id, status, lane, title, company, location, link, source, date, score, the one-line reason, contract, and at
    most 600 characters of the ad. Never your CV, your profile, your notes or any key.
It is sent ONLY when you click "Send to my Postmaster" (or run `jobfair-send`), with the connect code you create on the
platform (Postmaster > Settings > Connect Job Hunter Lite), kept in .env on this computer. Preview shows exactly what goes.
Contract for the platform side: docs/JOBFAIR_LINK.md."""
import os, re
from datetime import date, timedelta

import requests

from asx import config, db

DEFAULT_URL = "https://app.job-fairai.com"
PATH = "/api/postmaster/lite"
OPEN = ("ready", "scored", "shown")
DECIDED = ("applied", "rejected", "skipped", "interviewing", "offer", "accepted")
MAX_JOBS = 800


def _t(v, n): return (v[:n] or None) if isinstance(v, str) else None


def _score(j):
    v = j.get("final")
    if isinstance(v, (int, float)): return round(max(0, min(10, v)), 1)
    v = j.get("jev")
    return round(max(0, min(10, v * 10)), 1) if isinstance(v, (int, float)) else None


def batch(today=None):
    """The clean batch, exactly the platform's format: {"exported_at", "source": "lite", "jobs": [...]}."""
    today = today or date.today()
    since90 = (today - timedelta(days=90)).isoformat()
    out = []
    for k, st, j in db.list_records("job", list(OPEN + DECIDED)):
        seen = str(j.get("posted_at") or j.get("first_seen") or "")[:10]
        if st in DECIDED and (str(j.get("applied_at") or "")[:10] or seen) < since90: continue
        out.append({"id": str(k), "status": "applied" if st in ("interviewing", "offer", "accepted") else st, "lane": "search",
                    "title": _t(j.get("title"), 200), "company": _t(j.get("company"), 120), "location": _t(j.get("location"), 120),
                    "url": _t(j.get("url"), 500), "source": _t(re.sub(r":.*$", "", j.get("source") or ""), 60),
                    "received": seen or None, "score": _score(j), "why": _t(j.get("reason"), 400),
                    "applied_at": _t(str(j.get("applied_at") or ""), 10), "contract": _t(j.get("contract"), 40),
                    "excerpt": _t(j.get("description"), 600)})
    out.sort(key=lambda r: r["received"] or "", reverse=True)
    return {"exported_at": today.isoformat(), "source": "lite", "jobs": out[:MAX_JOBS]}


def preview():
    b = batch()
    by = {}
    for j in b["jobs"]: by[j["status"]] = by.get(j["status"], 0) + 1
    return {"count": len(b["jobs"]), "by_status": by, "examples": [f"{j['title']} at {j['company']}" for j in b["jobs"][:5]],
            "fields": ["title", "company", "location", "link", "source", "date", "score", "reason", "status", "contract",
                       "first 600 characters of the ad"],
            "never": ["your CV", "your profile", "your notes", "your keys"]}


def status():
    s = db.get_state("jobfair_link") or {}
    u = url()
    return {"connected": bool(os.environ.get("JOBFAIR_TOKEN")), "url": u, "sandbox": u != DEFAULT_URL, "live_url": DEFAULT_URL,
            "last_sent": s.get("last_sent"), "last_result": s.get("last_result")}


def url():
    return ((config.load_config().get("jobfair") or {}).get("url") or DEFAULT_URL).rstrip("/")


SERVER = re.compile(r"^(https://[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+(:\d{2,5})?|http://(127\.0\.0\.1|localhost)(:\d{2,5})?)$")


def set_platform(server=None):
    """Live (no address, or the live one) or a tester's own sandbox (its https address, or a local copy on this PC).
    A connect code belongs to ONE platform: changing the address forgets the saved code, so a live code is never sent to
    a sandbox, or a sandbox code to the live platform."""
    from . import settings
    new = (server or DEFAULT_URL).strip().rstrip("/").lower()
    if not SERVER.match(new):
        raise ValueError("Platform address: https://app.job-fairai.com for the live platform, or the https address of your "
                         "test sandbox (a copy on this computer: http://localhost:<port>).")
    if new != url():
        config.update_config(["jobfair", "url"], None if new == DEFAULT_URL else new)
        settings.set_env({"JOBFAIR_TOKEN": ""})
        db.set_state("jobfair_link", {})
        db.log_decision("jobfair", "platform address changed", {"sandbox": new != DEFAULT_URL})
    return status()


def connect(token, server=None):
    """Save the connect code (in .env, this computer only), for the live platform or the sandbox chosen with set_platform."""
    from . import settings
    if server is not None: set_platform(server)
    token = (token or "").strip()
    if token and not re.fullmatch(r"[A-Za-z0-9_\-.]{16,200}", token):
        raise ValueError("That does not look like a Job Fair AI connect code. Create one on the platform: Postmaster > Settings > Connect Job Hunter Lite.")
    settings.set_env({"JOBFAIR_TOKEN": token})
    return status()


def _post(full_url, token, payload):                    # network seam (patched in tests)
    r = requests.post(full_url, json=payload, headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                                                       "User-Agent": "JobHunterLite/0.1"}, timeout=60)
    try: body = r.json()
    except ValueError: body = {}
    return r.status_code, body


def send():
    """Send the clean batch to your Postmaster. -> {"added", "updated"} from the platform, or a plain-words error."""
    token = os.environ.get("JOBFAIR_TOKEN")
    if not token: raise ValueError("Connect first: paste your Job Fair AI connect code in Settings.")
    b = batch()
    try: code, body = _post(url() + PATH, token, b)
    except requests.RequestException: raise ValueError(f"Could not reach {url()}. Check your connection and try again.")
    msg = {401: "Job Fair AI did not accept your connect code: create a new one on the platform (Postmaster > Settings).",
           403: "Your Job Fair AI account cannot receive jobs from Lite yet (sign-up is by invitation).",
           404: "This Job Fair AI server does not accept Job Hunter Lite yet.",
           413: "Too many jobs at once.", 429: "Sent too often: try again in a few minutes."}.get(code)
    if code >= 400 or not isinstance(body, dict):
        raise ValueError(msg or f"Job Fair AI answered HTTP {code}: {str(body.get('error') if isinstance(body, dict) else '')[:200]}")
    res = {"added": int(body.get("added", 0)), "updated": int(body.get("updated", 0)), "sent": len(b["jobs"]), "sandbox": url() != DEFAULT_URL}
    db.set_state("jobfair_link", {"last_sent": date.today().isoformat(), "last_result": res})
    db.log_decision("jobfair", "clean batch sent to the Job Fair AI Postmaster (clicked by you)", res)
    return res
