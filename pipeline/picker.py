"""Job sites (Lite 2.0.1, owner 30 Nov 2026): every place Lite can search, as one list you tick. A tick switches a site on,
an untick switches it off; the change is saved at once and the next daily search follows it.

Groups, in the order the screen shows them:
  sites      job sites Lite reads by itself for your country, the remote boards, and the big job boards with no API
             (HelloWork, Reed, StepStone...): ticking a board makes Lite try its search page ONCE with the built-in browser
             (Crawl4AI), obeying the site's robots.txt and stopping at a login or block page. Searched daily only if it reads.
  keys       Adzuna and France Travail: switched on once their free key passes (Turn on opens the key form).
  employers  boards on a job platform (Greenhouse, Lever...) the finder found, and your Target Companies.
  own        your own sites (owner: "also add in sources option as well if they have other sites"): any job site or careers
             page address plus an optional name, read once to show what Lite finds, then ticked on, switchable, removable.
  hand       LinkedIn: a link to check by hand, never read.
Nothing here is a new reader: pipeline/finder.py (catalogue, remote boards, keys), pipeline/sitereader.py (one page, robots.txt,
login and block pages) and pipeline/targets.py do the work. Settings live in .as/config.json via asx.config:
pipeline.sources.own = [{"id", "name", "url", "kind", "on", "added_at", "found", "board"?}], pipeline.sources.paused = ["lever:acme"]."""
import re, threading, uuid
from datetime import date
from urllib.parse import quote

from asx import call, config, db
from . import finder, sitereader, targets

MAX_OWN = 25
_LOCK = threading.Lock()                               # one change to your list at a time (the server is threaded)
WF = "daily_jobs"


def _read(cfg, url, name):                                # seam (patched in tests): one real read of the page
    return sitereader.read(cfg, url, name)


def _src(cfg): return cfg["pipeline"]["sources"]


def _row(rid, label, on, note="", kind="switch", **more):
    return {"id": rid, "label": label, "on": bool(on), "note": note, "kind": kind, **more}


def _slug(s): return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")


def board_url(board, cfg=None):
    """The board's search page for your first target role and your city (catalogue 'search'), else its home page."""
    cfg = cfg or config.load_config()
    tpl = board.get("search")
    if not tpl: return board["url"]
    titles = db.get_state("titles") or (db.get_state("profile") or {}).get("target_roles") or [""]
    q, city = titles[0] or "", (cfg["pipeline"].get("place") or {}).get("city") or ""
    return tpl.format(q=quote(q), city=quote(city), q_slug=_slug(q), city_slug=_slug(city))


def _country(cfg):
    place = cfg["pipeline"].get("place") or {}
    cat = finder.catalog()
    return place, cat, (cat["countries"].get(place.get("country")) or {}).get("sources", [])


def view():
    """-> {place, ai, groups: [{id, title, note, rows}], on: how many sites are switched on, max_own}."""
    cfg = config.load_config(); s = _src(cfg)
    place, cat, country = _country(cfg)
    own = s.get("own") or []
    tries = db.get_state("board_tries") or {}
    tracks = cfg["pipeline"].get("tracks") or {}
    sites = [_row("remote", "Remote job boards", "remote" in tracks,
                  "Himalayas, Remotive, Remote OK, Working Nomads, We Work Remotely, Jobspresso. Public feeds, no key. They search by your target roles.")]
    boards, keys = [], []
    for x in country:
        if x["kind"] == "built_in":
            sites.append(_row(x["id"], x["label"], (s.get(x["id"]) or {}).get("enabled"), x.get("note", ""), flag=x.get("flag")))
        elif x["kind"] == "needs_key":
            keys.append(x)
        elif x["kind"] == "link":
            mine = next((o for o in own if o.get("board") == x["id"]), None)
            t = tries.get(x["id"]) or {}
            note = "Lite reads its search page with the built-in browser." if mine else \
                   "Lite tries its search page once when you tick it. It obeys the site's rules (robots.txt) and never signs in."
            boards.append(_row("board:" + x["id"], x["label"], mine and mine.get("on"), note, kind="board", url=x["url"],
                               status=None if mine else t.get("status"), reason="" if mine else t.get("reason")))
    groups = [{"id": "sites", "title": f"Job sites for {place['country_name']}" if place else "Job sites",
               "note": "" if place else "Save your country and city above to see the job sites for your country.", "rows": sites + boards}]
    keyed = [x for x in cat["everywhere"] if x["kind"] == "needs_key" and (not place or place.get("country") in cat["adzuna_countries"])] + keys
    groups.append({"id": "keys", "title": "Free key needed", "note": "Read automatically once you add the site's free key.",
                   "rows": [_row(x["id"], x["label"], (s.get(x["id"]) or {}).get("enabled"), x.get("note", ""), kind="key",
                                 has_key=finder._key_status(x["id"]) == "ready", signup=x.get("signup")) for x in keyed]})
    paused = set(s.get("paused") or [])
    emp = [_row(f"ats:{p}:{slug}", slug, f"{p}:{slug}" not in paused, f"Job platform: {p}. Free listing, read on every daily search.")
           for p in finder.ATS_FEEDS for slug in s.get(p) or []]
    emp += [_row("target:" + c["id"], c["name"], not c.get("paused"), "Careers page in Companies: read with the built-in browser when you check it there.",
                 url=c["url"]) for c in targets.list_companies()]
    groups.append({"id": "employers", "title": "Employers' careers pages", "note": "Found for your CV by the job-site finder, or added in Companies.", "rows": emp})
    groups.append({"id": "own", "title": "Your own sites", "note": "Any job site or careers page you use. Lite reads it once to show what it finds, then on every daily search.",
                   "rows": [_row("own:" + o["id"], o["name"], o.get("on"), o["url"], kind="own", url=o["url"], found=o.get("found"))
                            for o in own if not o.get("board")]})
    groups.append({"id": "hand", "title": "Check by hand", "note": "Lite never reads these. Paste good ads into My CVs and letters.",
                   "rows": [_row(x["id"], x["label"], False, x.get("note", ""), kind="link", url=x["url"]) for x in cat["always_links"]]})
    on = sum(1 for g in groups if g["id"] != "hand" for r in g["rows"] if r["on"])
    return {"place": place, "ai": call.ai_on(cfg), "groups": groups, "on": on, "max_own": MAX_OWN}


def count_on():
    return view()["on"]


def _set_own(own): config.update_config(["pipeline", "sources", "own"], own)


def _own_now(): return list(_src(config.load_config()).get("own") or [])


def toggle(d):
    """{id, on} -> {ok, message, view}. Turning on something that needs more (a key, a city) says what, and changes nothing."""
    rid, on = str(d.get("id") or ""), bool(d.get("on"))
    cfg = config.load_config(); s = _src(cfg); msg = ""
    if rid == "remote":
        finder.remote_on(on); msg = "Remote job boards " + ("on" if on else "off")
    elif rid in ("adzuna", "francetravail"):
        if on and finder._key_status(rid) != "ready": raise ValueError("Add its free key first: press Turn on and paste the key.")
        config.update_config(["pipeline", "sources", rid, "enabled"], on); msg = ("Adzuna" if rid == "adzuna" else "France Travail") + (" on" if on else " off")
    elif rid.startswith("ats:"):
        _, p, slug = rid.split(":", 2)
        paused = [x for x in s.get("paused") or [] if x != f"{p}:{slug}"] + ([] if on else [f"{p}:{slug}"])
        config.update_config(["pipeline", "sources", "paused"], paused); msg = f"{slug} " + ("on" if on else "off")
    elif rid.startswith("target:"):
        targets.update({"id": rid[7:], "action": "resume" if on else "pause"}); msg = "Careers page " + ("on" if on else "off")
    elif rid.startswith("own:"):
        with _LOCK:
            own = _own_now()
            if not any(o["id"] == rid[4:] for o in own): raise ValueError("That site is no longer on your list.")
            _set_own([dict(o, on=on) if o["id"] == rid[4:] else o for o in own])
        msg = "Your site " + ("on" if on else "off")
    elif rid.startswith("board:"):
        return try_board(rid[6:]) if on else _board_off(rid[6:])
    else:
        _, _, country = _country(cfg)
        x = next((c for c in country if c["id"] == rid and c["kind"] == "built_in"), None)
        if not x: raise ValueError("That site is not on your list.")
        if on and rid == "wttj" and not (s.get("wttj") or {}).get("lat_lng"):
            raise ValueError("Save your city first: this site searches around it.")
        config.update_config(["pipeline", "sources", rid, "enabled"], on); msg = x["label"] + (" on" if on else " off")
    db.log_decision(WF, "job site switched", {"id": rid, "on": on})
    return {"ok": True, "message": msg, "view": view()}


def _board_off(bid):
    with _LOCK: _set_own([dict(o, on=False) if o.get("board") == bid else o for o in _own_now()])
    db.log_decision(WF, "job site switched", {"id": "board:" + bid, "on": False})
    return {"ok": True, "message": "Switched off", "view": view()}


def try_board(bid):
    """Tick a big job board: read its search page once. It joins the daily search only if Lite could read it."""
    cfg = config.load_config()
    place, _, country = _country(cfg)
    x = next((c for c in country if c["id"] == bid and c["kind"] == "link"), None)
    if not x: raise ValueError("That job board is not on your list.")
    if not place: raise ValueError("Save your country and city first: the board is searched around your city.")
    url = board_url(x, cfg)
    res = _read(cfg, url, x["label"])
    tries = dict(db.get_state("board_tries") or {})
    tries[bid] = {"status": res["status"], "reason": res["reason"], "url": url, "at": date.today().isoformat(), "count": res.get("count", 0)}
    db.set_state("board_tries", tries)
    db.log_decision(WF, "job board tried", {"id": bid, "status": res["status"], "count": res.get("count", 0)})
    if res["status"] != "working":
        why = res["reason"] or "Lite could not read it."
        return {"ok": False, "message": f"{x['label']}: {why} It stays a link to check by hand.", "view": view()}
    with _LOCK:                                           # re-read: other changes may have been saved during the read
        own = [o for o in _own_now() if o.get("board") != bid]
        own.append({"id": uuid.uuid4().hex[:8], "name": x["label"], "url": url, "kind": res["method"], "on": True, "board": bid,
                    "added_at": date.today().isoformat(), "found": res.get("count", 0)})
        _set_own(own)
    ex = ", ".join(res.get("examples") or [])
    return {"ok": True, "message": f"{x['label']} on: {res.get('count', 0)} jobs found" + (f", e.g. {ex}" if ex else ""), "view": view()}


def add(d):
    """Your own site: {url, name?} -> read once; added and ticked on only if Lite could read jobs on it."""
    url = sitereader.clean_url(d.get("url"))
    cfg = config.load_config()
    own = list(_src(cfg).get("own") or [])
    if any(o["url"].rstrip("/") == url.rstrip("/") for o in own): raise ValueError("That site is already on your list.")
    if sum(1 for o in own if not o.get("board")) >= MAX_OWN: raise ValueError(f"You can add up to {MAX_OWN} sites of your own. Remove one first.")
    name = re.sub(r"\s+", " ", str(d.get("name") or "")).strip()[:80] or re.sub(r"^www\.", "", url.split("/")[2])
    res = _read(cfg, url, name)
    if res["status"] != "working":
        return {"ok": False, "added": False, "message": f"{name}: {res['reason'] or 'Lite could not read it.'}", "status": res["status"], "view": view()}
    entry = {"id": uuid.uuid4().hex[:8], "name": name, "url": url, "kind": res["method"], "on": True,
             "added_at": date.today().isoformat(), "found": res.get("count", 0)}
    with _LOCK:                                           # re-read: other changes may have been saved during the read
        own = _own_now()
        if any(o["url"].rstrip("/") == url.rstrip("/") for o in own): raise ValueError("That site is already on your list.")
        _set_own(own + [entry])
    db.log_decision(WF, "own job site added", {"name": name, "kind": res["method"], "found": res.get("count", 0)})
    ex = ", ".join(res.get("examples") or [])
    return {"ok": True, "added": True, "message": f"{name} added: {res.get('count', 0)} jobs found" + (f", e.g. {ex}" if ex else ""),
            "entry": entry, "view": view()}


def remove(d):
    rid = str(d.get("id") or "")
    if not rid.startswith("own:"): raise ValueError("Only your own sites can be removed here.")
    with _LOCK:
        own = _own_now()
        if not any(o["id"] == rid[4:] for o in own): raise ValueError("That site is no longer on your list.")
        _set_own([o for o in own if o["id"] != rid[4:]])
    db.log_decision(WF, "own job site removed", {"id": rid})
    return {"ok": True, "message": "Removed", "view": view()}
