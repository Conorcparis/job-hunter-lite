"""Screen test: a real browser does a first run the way a person does, with no AI and no key.
Opens the app on Settings (where the launcher opens it the first time) -> Upload your CV (a real file through the file
button) -> waits for the profile draft -> approves it -> checks "Profile approved" and the Master CV tab. Fails on any
error on the page. Uses the built-in browser (Playwright headless shell) that the installer downloads.
Lite 2.0.1: the setup steps on every screen, the first setup after approval (place read from the CV, free sources on,
checks once), the Job sites screen (untick and tick a site, add your own site by its address, remove it) and the big
Run my first search button on the empty Daily job search.

  python tests/ui_first_run.py                       fictional CV (made here, Word .docx); used before every release
  python tests/ui_first_run.py --cv my_cv.pdf --root <empty folder> --keep
                                                     your own CV, in a data folder you choose (nothing leaves it)
Copyright (c) 2026 Conor Corcoran (HI AI Design). Apache License 2.0: see LICENSE."""
import argparse, http.server, json, os, shutil, socket, subprocess, sys, tempfile, threading, time, urllib.request
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
APP = ("asx", "career", "pipeline", "workflows", "skills", "skills-for-your-ai", "web", "examples", "docs")
FILES = ("launch.pyw", "daily_jobs_mcp.py", "product.json")


def fictional_cv(path):
    import docx
    d = docx.Document()
    d.add_heading("Jane Doe", 0)
    for line in ("Lyon, France | jane.doe@example.com", "Languages: English (Native) | French (Fluent)"): d.add_paragraph(line)
    d.add_heading("PROFESSIONAL PROFILE", 1)
    d.add_paragraph("Customer Success Manager with 9 years in B2B SaaS. Led onboarding and renewals for mid-market accounts.")
    d.add_heading("CORE SKILLS", 1); d.add_paragraph("Customer onboarding • Renewals & churn reduction • Salesforce • QBR facilitation")
    d.add_heading("PROFESSIONAL EXPERIENCE", 1)
    d.add_paragraph("Senior Customer Success Manager — Brightdesk")
    d.add_paragraph("Cut churn on 120 mid-market accounts from 11% to 6% with a renewal playbook in Salesforce.", style="List Bullet")
    d.save(path); return path


FEED = (b'<?xml version="1.0"?><rss version="2.0"><channel><title>Test jobs</title>'
        b'<item><title>Customer Success Manager</title><link>https://jobs.example/1</link><description>Lyon, B2B SaaS</description></item>'
        b'<item><title>Head of Customer Success</title><link>https://jobs.example/2</link><description>Remote</description></item>'
        b'</channel></rss>')


def feed_server():
    """A job feed on this computer (127.0.0.1): what 'Add this site' reads in the test. Nothing leaves the computer."""
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.send_header("Content-Type", "application/rss+xml"); self.send_header("Content-Length", str(len(FEED)))
            self.end_headers(); self.wfile.write(FEED)
        def log_message(self, *a): pass
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, f"http://127.0.0.1:{s.server_address[1]}/jobs.rss"


def free_port():
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); return s.getsockname()[1]


def fresh_install(root):
    """The app files as the installer lays them out (code + data in one folder), plus the empty cv/ it creates."""
    root.mkdir(parents=True, exist_ok=True)
    for d in APP: shutil.copytree(SRC / d, root / d, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    for f in FILES: shutil.copy2(SRC / f, root / f)
    (root / "cv").mkdir(exist_ok=True)
    env = {**os.environ, "ASX_ROOT": str(root), "PYTHONIOENCODING": "utf-8", "ASX_LLM_PROVIDER": "none"}
    env.pop("OPENROUTER_API_KEY", None)
    subprocess.run([sys.executable, "-m", "workflows.daily_jobs", "init"], cwd=root, env=env, check=True, capture_output=True)
    return env


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--cv"); ap.add_argument("--root"); ap.add_argument("--keep", action="store_true")
    ap.add_argument("--shots", help="folder for screenshots")
    a = ap.parse_args()
    root = Path(a.root) if a.root else Path(tempfile.mkdtemp(prefix="jhl-ui-"))
    if root.exists() and any(root.iterdir()) and not (root / ".as").exists(): sys.exit(f"{root} is not empty: give an empty folder")
    env = fresh_install(root)
    cv = Path(a.cv) if a.cv else fictional_cv(Path(tempfile.mkdtemp()) / "Jane Doe CV.docx")
    port = free_port(); log = open(root / "ui_test_server.log", "w", encoding="utf-8")
    srv = subprocess.Popen([sys.executable, "-m", "workflows.daily_jobs", "serve", "--port", str(port)], cwd=root, env=env, stdout=log, stderr=log)
    errors, steps = [], []
    try:
        for _ in range(240):                                   # a cold first start can take 20-40 s
            try: urllib.request.urlopen(f"http://127.0.0.1:{port}/api/run", timeout=1); break
            except Exception: time.sleep(0.25)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 900})
            pg.on("pageerror", lambda e: errors.append(f"page error: {e}"))
            pg.on("console", lambda m: m.type == "error" and errors.append(f"console: {m.text}"))
            def shot(n):
                if a.shots: Path(a.shots).mkdir(parents=True, exist_ok=True); pg.screenshot(path=str(Path(a.shots) / f"{n}.png"), full_page=True)
            pg.goto(f"http://127.0.0.1:{port}/#/setup"); pg.wait_for_selector("#cvFile", state="attached", timeout=20000)
            assert pg.locator("text=Upload your CV").first.is_visible(), "the first-run card shows Upload your CV"
            steps.append("Settings opens with 'Start here: 1. Upload your CV'"); shot("1-start")
            pg.set_input_files("#cvFile", str(cv)); steps.append(f"uploaded a {cv.suffix} file through the file button")
            pg.wait_for_selector("#pfRoles", timeout=180000); shot("2-profile")
            roles = pg.input_value("#pfRoles").splitlines()
            assert roles, "the profile draft has target roles"
            steps.append(f"profile draft shown: {len(roles)} target roles")
            pg.click("#pfApprove"); pg.wait_for_selector("text=Profile approved.", timeout=20000); shot("3-approved")
            steps.append("approved: 'Profile approved. Next: 3. Pick your job sites ... 5. Run your first search'")

            # ---- Lite 2.0.1: the setup steps and the first setup that starts by itself after approval
            pg.wait_for_selector("#setupSteps:not([hidden]) li.done", timeout=20000)
            st = None
            for _ in range(300):                                 # the checks open the built-in browser once: up to a few minutes
                st = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/setup/steps", timeout=5).read())
                if st["first_setup"] and not st["setting_up"]: break
                time.sleep(1)
            assert st["first_setup"], "the first setup ran by itself after approval"
            assert [s["status"] for s in st["steps"]][:3] == ["done", "done", "done"] and st["next"] == "first", st
            steps.append(f"first setup ran by itself: place {st['first_setup'].get('place')}, {st['sites_on']} job site(s) on; "
                         "steps 1-3 done, next: Run your first search")

            # ---- the Job sites screen
            pg.goto(f"http://127.0.0.1:{port}/#/sources"); pg.wait_for_selector("#grp-sites [data-src=remote]", timeout=20000)
            assert "Job sites for France" in pg.inner_text("#grp-sites"), "the place was read from the CV (Lyon, France)"
            assert pg.is_checked("[data-src=remote]"), "the remote boards were switched on by the first setup"
            assert pg.locator("#grp-keys [data-key]").count() >= 1 and "LinkedIn" in pg.inner_text("#grp-hand")
            pg.wait_for_selector("#setupSteps:not([hidden]) li.next", timeout=10000); shot("5-job-sites")
            pg.click("[data-row=remote] .sw"); pg.wait_for_function("!document.querySelector('[data-src=remote]').checked && !document.querySelector('[data-src=remote]').disabled", timeout=20000)
            pg.click("[data-row=remote] .sw"); pg.wait_for_function("document.querySelector('[data-src=remote]').checked && !document.querySelector('[data-src=remote]').disabled", timeout=20000)
            steps.append("Job sites: 'Job sites for France', remote boards ticked; unticked and ticked again (saved at once)")
            fs, feed_url = feed_server()
            try:
                pg.fill("#ownUrl", feed_url); pg.fill("#ownName", "Test feed"); pg.click("#ownAdd")
                pg.wait_for_selector("#ownMsg .ok-t", timeout=60000); msg = pg.inner_text("#ownMsg")
                assert "Test feed added: 2 jobs found" in msg, msg
                row = pg.locator("#grp-own .site", has_text="Test feed"); assert row.count() == 1 and row.locator("[data-src]").is_checked()
                shot("6-own-site")
                pg.once("dialog", lambda d: d.accept()); row.locator("[data-rm]").click()
                pg.wait_for_function("!document.querySelector('#grp-own').innerText.includes('Test feed')", timeout=20000)
            finally: fs.shutdown()
            steps.append(f"your own site: added by its address ('{msg.strip()}'), ticked on, removed")

            # ---- the empty Daily job search: the big button
            pg.goto(f"http://127.0.0.1:{port}/#/digest"); pg.wait_for_selector("#firstRun #firstBtn", timeout=20000)
            assert "Run my first search" in pg.inner_text("#firstBtn") and pg.is_enabled("#firstBtn")
            pg.wait_for_function("document.getElementById('runBanner').hidden", timeout=8000)          # nothing runs: no stale bar
            assert pg.evaluate("(() => { const s = document.getElementById('setupSteps').getBoundingClientRect(), a = document.getElementById('spend').getBoundingClientRect();"
                               " const last = [...document.querySelectorAll('#setupSteps li')].pop().getBoundingClientRect();"
                               " return getComputedStyle(document.getElementById('spend')).position !== 'fixed' || last.right <= a.left || last.top > a.bottom; })()"),                 "the setup steps are not hidden under the AI usage panel"
            shot("7-run-my-first-search")
            steps.append("Daily job search with no search yet: a big 'Run my first search' button")
            pg.goto(f"http://127.0.0.1:{port}/#/master"); pg.wait_for_selector("#cvSlot .card", timeout=20000); shot("4-master")
            assert pg.locator("text=Upload new CVs").first.is_visible(), "the Master CV tab offers the upload"
            steps.append("Master CV tab shows the master and 'Upload new CVs'")
            b.close()
    finally:
        srv.terminate(); srv.wait(10); log.close()
        if not a.keep and not a.root: shutil.rmtree(root, ignore_errors=True)
    for s in steps: print("PASS", s)
    if errors: print("\n".join(errors)); sys.exit("SCREEN TEST FAILED: errors on the page")
    print(f"\nSCREEN TEST PASSED (data folder: {root if a.keep or a.root else 'removed'})")


if __name__ == "__main__":
    main()
