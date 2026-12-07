"""Web page -> markdown, for careers pages and job-board listing pages. Crawl4AI (built in, free, a local headless Chromium)
by default; Firecrawl only when you set FIRECRAWL_URL or FIRECRAWL_API_KEY.
pipeline.fetch_engine: "auto" (Crawl4AI, then Firecrawl if one is set and Crawl4AI failed) | "crawl4ai" | "firecrawl".
Env JOBS_FETCH_ENGINE overrides it for one run (the cross-check uses it). Pages that need a login or a captcha are never
worked around (pipeline/sitereader.py says so and lists the page for a manual check).
Crawl4AI: https://github.com/unclecode/crawl4ai (Apache-2.0 + attribution, see THIRD-PARTY-NOTICES.txt)."""
import asyncio, os, re, threading, time
from urllib.parse import urljoin
from . import http

FIRECRAWL_CLOUD = "https://api.firecrawl.dev"
HOSTED = os.environ.get("JOBHUNTER_HOSTED") == "1"     # a shared server: fewer pages open at once
# perf 18 Nov 2026: a hosted copy (2 vCPU / 3.8 GB shared by 8 copies) opens at most 2 pages at once instead of 4; Chromium's
# peak memory grows with open pages (~0.9 GB at 4). The Windows app is unchanged.
_browsers = threading.Semaphore(2 if HOSTED else 4)   # pages open at once in the shared browser (collect runs pages in parallel)
# perf 18 Nov 2026: the shared browser is restarted after this many pages (Chromium's memory creeps up over a long search).
# The restart waits for the pages still open on it, so no page is cut; same pages, same results.
RESTART_EVERY = 150

def engine(cfg): return os.environ.get("JOBS_FETCH_ENGINE") or cfg["pipeline"].get("fetch_engine", "auto")


def markdown(cfg, url, main=True, wait=None):
    engine = globals()["engine"](cfg)
    has_fc = bool(os.environ.get("FIRECRAWL_API_KEY") or os.environ.get("FIRECRAWL_URL"))
    if engine == "firecrawl": return firecrawl(url, main, wait)
    try:
        md = crawl4ai(url, main, wait)
        if md.strip() or engine == "crawl4ai" or not has_fc: return md
    except Exception:
        if engine == "crawl4ai" or not has_fc: raise
    return firecrawl(url, main, wait)

def firecrawl(url, main=True, wait=None):
    base = os.environ.get("FIRECRAWL_URL") or FIRECRAWL_CLOUD
    hdr = {"Authorization": f"Bearer {os.environ['FIRECRAWL_API_KEY']}"} if os.environ.get("FIRECRAWL_API_KEY") else None
    body = {"url": url, "formats": ["markdown"], "onlyMainContent": main, "timeout": 60000}
    if wait: body["waitFor"] = wait
    d = http.post_json(f"{base.rstrip('/')}/v2/scrape", body, headers=hdr, timeout=90)
    return (d.get("data") or {}).get("markdown", "")

async def _crawl(url, main, wait):
    from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig
    rc = CrawlerRunConfig(cache_mode=CacheMode.BYPASS, page_timeout=60000, verbose=False,
                          excluded_tags=["nav", "footer", "header", "aside", "script", "style", "form"] if main else ["script", "style"],
                          delay_before_return_html=(wait or 0) / 1000)
    async with AsyncWebCrawler(config=BrowserConfig(headless=True, verbose=False)) as c:
        r = await c.arun(url, config=rc)
    if not r.success: raise RuntimeError(f"crawl4ai: {r.error_message}")
    return r.markdown.raw_markdown or ""

def crawl4ai(url, main=True, wait=None):               # network seam (patched in tests)
    """1.5.1: every page of a search shares ONE browser (it used to start a new one per page: on 14 Nov a hosted copy
    collected 370 dead browser processes). If that browser dies, one fresh one is started and the page is tried again;
    if the shared browser cannot start at all, the old one-browser-per-page way is used."""
    with _browsers:
        with _use_lock: _use["busy"] += 1
        try:
            md = _shared_run(url, main, wait)
        except _NoShared:
            md = asyncio.run(_crawl(url, main, wait))
        except Exception as e:
            if not _browser_gone(e): raise
            close(); md = _shared_run(url, main, wait)
        finally:
            with _use_lock: _use["busy"] -= 1; _use["last"] = time.monotonic()
            _arm_idle_close()
    return absolute_links(md, url)

# Perf audit 18 Nov 2026: the web server process (setup page website reading for the master CV, sites/companies checks, CV
# builder) used the same shared browser, but only the search process ever closed it, so a hosted copy kept ~1 GB of
# Chromium for good after one master-CV build (seen on a hosted copy, 17 Nov). The web server sets IDLE_CLOSE_S; the browser then
# closes after that many idle seconds and the next page starts a fresh one (same pages, same results).
# None (the default, and always in the search process) = only close() closes it, as before.
IDLE_CLOSE_S = None
_use, _use_lock = {"busy": 0, "last": 0.0, "timer": False}, threading.Lock()

def _arm_idle_close():
    if not IDLE_CLOSE_S or _use["timer"] or _shared["crawler"] is None: return
    _use["timer"] = True
    def watch():
        try:
            while _shared["crawler"] is not None:
                time.sleep(max(1.0, IDLE_CLOSE_S / 4))
                if _use["busy"] == 0 and time.monotonic() - _use["last"] >= IDLE_CLOSE_S:
                    close(); return       # a page starting at this instant sees "browser closed" and is retried on a fresh one
        finally:
            _use["timer"] = False
    threading.Thread(target=watch, daemon=True, name="jhl-browser-idle").start()

class _NoShared(Exception): pass
_shared, _shared_lock = {"loop": None, "crawler": None, "pages": 0, "inflight": 0}, threading.Lock()
_shared_cond = threading.Condition(_shared_lock)      # perf 18 Nov 2026: the restart every RESTART_EVERY pages waits on it

def _browser_gone(e):
    s = repr(e).lower()
    return any(w in s for w in ("has been closed", "target closed", "browser closed", "connection closed", "targetclosederror"))

def _shared_crawler():
    """The shared browser for one more page (counted as in flight until _page_done). perf 18 Nov 2026: once it has served
    RESTART_EVERY pages, the next page waits (at most 3 minutes) for the pages still open on it, closes it and starts a fresh one."""
    with _shared_cond:
        if _shared["crawler"] is not None and _shared["pages"] >= RESTART_EVERY:
            deadline = time.monotonic() + 180
            while _shared["inflight"] > 0 and _shared["crawler"] is not None and time.monotonic() < deadline:
                _shared_cond.wait(5)
            if _shared["inflight"] == 0 and _shared["crawler"] is not None:
                _close_locked()
        if _shared["crawler"] is None:
            try:
                from crawl4ai import AsyncWebCrawler, BrowserConfig
                loop = asyncio.new_event_loop()
                threading.Thread(target=loop.run_forever, daemon=True, name="jhl-browser").start()
                c = AsyncWebCrawler(config=BrowserConfig(headless=True, verbose=False))
                asyncio.run_coroutine_threadsafe(c.start(), loop).result(120)
            except Exception as e:
                raise _NoShared(repr(e))
            _shared.update(loop=loop, crawler=c, pages=0)
        _shared["pages"] += 1; _shared["inflight"] += 1
        return _shared["loop"], _shared["crawler"]

def _page_done():
    with _shared_cond:
        _shared["inflight"] = max(0, _shared["inflight"] - 1); _shared_cond.notify_all()

async def _page(c, url, main, wait):
    from crawl4ai import CacheMode, CrawlerRunConfig
    rc = CrawlerRunConfig(cache_mode=CacheMode.BYPASS, page_timeout=60000, verbose=False,
                          excluded_tags=["nav", "footer", "header", "aside", "script", "style", "form"] if main else ["script", "style"],
                          delay_before_return_html=(wait or 0) / 1000)
    r = await c.arun(url, config=rc)
    if not r.success: raise RuntimeError(f"crawl4ai: {r.error_message}")
    return r.markdown.raw_markdown or ""

def _shared_run(url, main, wait):
    loop, c = _shared_crawler()
    try: return asyncio.run_coroutine_threadsafe(_page(c, url, main, wait), loop).result(60 + (wait or 0) / 1000 + 60)
    finally: _page_done()

def close():
    """Close the shared browser (end of a search, or before a fresh one). Safe to call at any time."""
    with _shared_lock:
        _close_locked()

def _close_locked():
    loop, c = _shared["loop"], _shared["crawler"]; _shared.update(loop=None, crawler=None, pages=0)
    if not c: return
    try: asyncio.run_coroutine_threadsafe(c.close(), loop).result(30)
    except Exception: pass
    try: loop.call_soon_threadsafe(loop.stop)
    except Exception: pass

def absolute_links(md, base):
    """Firecrawl returns absolute links; Crawl4AI keeps the page's relative ones, which would break job links."""
    return re.sub(r"\]\((/[^)\s]*)", lambda m: "](" + urljoin(base, m.group(1)), md)

TEST_PAGE = b"""<!doctype html><html><head><title>Job Hunter Lite self-test</title></head><body><nav><a href="/">Home</a></nav>
<main><h1>Open positions</h1><ul><li><a href="/jobs/42">Marketing Manager H/F</a> - Acme - Lyon - CDI</li></ul></main></body></html>"""

def selftest():
    """Built-in browser check that depends on no outside website: serve a tiny job page on 127.0.0.1 and read it.
    Returns the markdown; raises if the browser cannot start or the page is not read correctly."""
    from http.server import BaseHTTPRequestHandler, HTTPServer
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers(); self.wfile.write(TEST_PAGE)
        def log_message(self, *a): pass
    srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        md = crawl4ai(base + "/careers")
        if "Marketing Manager H/F" not in md or base + "/jobs/42" not in md:
            raise RuntimeError(f"built-in browser read the test page wrongly ({len(md)} chars): {md[:200]!r}")
        return md
    finally:
        srv.shutdown()

IMG = re.compile(r"!\[[^\]]*\]\([^)]*\)")
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")

def _menu_row(s):
    """4+ short links and almost nothing else: a nav bar or footer row. Job cards (title + company + city links) have
    longer link texts, so they stay."""
    texts = LINK.findall(s)
    return len(texts) >= 4 and len(LINK.sub("", s).strip(" |*-·•")) < 10 and sum(map(len, texts)) / len(texts) < 18

def trim(md, limit=30000):
    """Fewer tokens for job_extract: drop images, menus (lines that are mostly links) and blank runs.
    Repeated short lines are kept on purpose: "CDI" or a city repeats on every job card."""
    out = []
    for line in IMG.sub("", md).splitlines():
        s = line.strip()
        if not s:
            if out and out[-1] != "": out.append("")
            continue
        if _menu_row(s): continue
        out.append(line.rstrip())
    return "\n".join(out).strip()[:limit]
