"""Screen test for Lite 2.0 (owner 30 Nov 2026): a real browser on a fresh copy, no AI and no key. Checks what a person sees:
the Daily job search name, Help me (opens, searches, shows an article, closes), Settings (Connect your AI app, France Travail),
the Pipeline checks in plain words with Turn on buttons that open Settings, and the progress bar while a real run goes.
Lite 2.0.1: the setup steps and the 'Next: Upload your CV' button on the empty Daily job search, Your job sites and Add sources.
Lite 2.0.2: Choose your AI (six ways, the breadcrumb per way, Next and its hint, Back), the best-results card, the locked tracker option.
Fails on any error on the page. Used before every release (tools/release_gate.py).

  python tests/ui_lite2.py [--shots <folder>]
Copyright (c) 2026 Conor Corcoran (HI AI Design). Apache License 2.0: see LICENSE."""
import argparse, json, shutil, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ui_first_run import free_port, fresh_install                          # noqa: E402  the same fresh copy as the first-run test

SKIPPED = {"browser": {"ok": True, "msg": "built-in browser OK (read the local test page, 99 chars)"},
           "firecrawl": {"ok": None, "msg": "not set up (optional)"}, "jev": {"ok": None, "msg": "Jev is off"},
           "llm": {"ok": None, "msg": "no AI provider chosen"}, "francetravail": {"ok": None, "msg": "FT_CLIENT_ID not set"},
           "adzuna": {"ok": None, "msg": "ADZUNA_APP_ID not set"}}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--shots"); a = ap.parse_args()
    root = Path(tempfile.mkdtemp(prefix="jhl-ui2-"))
    env = fresh_install(root)
    subprocess.run([sys.executable, "-c", "from asx import db; import json,sys; db.init_db(); db.set_state('source_checks', json.loads(sys.argv[1]))",
                    json.dumps(SKIPPED)], cwd=root, env=env, check=True, capture_output=True)
    port = free_port(); log = open(root / "ui_test_server.log", "w", encoding="utf-8")
    srv = subprocess.Popen([sys.executable, "-m", "workflows.daily_jobs", "serve", "--port", str(port)], cwd=root, env=env, stdout=log, stderr=log)
    errors, steps, base = [], [], f"http://127.0.0.1:{port}"
    try:
        for _ in range(240):
            try: urllib.request.urlopen(base + "/api/run", timeout=1); break
            except Exception: time.sleep(0.25)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 900})
            pg.on("pageerror", lambda e: errors.append(f"page error: {e}"))
            pg.on("console", lambda m: m.type == "error" and errors.append(f"console: {m.text}"))
            def shot(n):
                if a.shots: Path(a.shots).mkdir(parents=True, exist_ok=True); pg.screenshot(path=str(Path(a.shots) / f"{n}.png"), full_page=True)

            pg.goto(base + "/#/digest"); pg.wait_for_selector("#tabs a[data-r=digest]", timeout=20000)
            assert pg.inner_text("#tabs a[data-r=digest]").strip() == "Daily job search"
            pg.wait_for_selector("#firstRun #firstBtn", timeout=20000); shot("1-daily-job-search")
            assert pg.inner_text("#firstBtn").strip().endswith("Next: Upload your CV"), pg.inner_text("#firstBtn")
            assert pg.locator("#setupSteps li.next").inner_text().find("Upload your CV") >= 0 and pg.locator("#setupSteps a[data-step]").count() == 5
            steps.append("the first tab is 'Daily job search'; with no search yet: the 5 setup steps on top and a big button 'Next: Upload your CV'")
            pg.click("#firstBtn"); pg.wait_for_selector("#cvFile", state="attached", timeout=10000)
            assert pg.evaluate("location.hash") == "#/setup"
            steps.append("the button opens step 1 (Settings, Upload your CV)")
            pg.goto(base + "/#/pipeline"); pg.wait_for_selector("#mySites", timeout=20000)
            assert "No job sites are switched on yet" in pg.inner_text("#mySites")
            pg.click("#mySites a[href='#/sources']"); pg.wait_for_selector("#grp-own #ownAdd", timeout=20000)
            assert pg.locator("#grp-keys [data-key]").count() == 1                # Adzuna (no place yet: no country-only sites)
            steps.append("Pipeline: 'Your job sites' with Add sources, which opens the Job sites screen")

            pg.wait_for_selector("#helpBtn", timeout=20000); pg.click("#helpBtn"); pg.wait_for_selector("#helpPanel .hp-shelf", timeout=20000)
            n_shelves = pg.locator("#helpPanel .hp-shelf").count(); assert n_shelves >= 5, n_shelves
            pg.fill("#hpQ", "connect claude"); pg.wait_for_selector("#helpPanel .hp-row", timeout=5000)
            pg.evaluate("openHelp('start-how-it-works')"); pg.wait_for_selector("#helpPanel .hp-art h1", timeout=5000); shot("2-help")
            title = pg.inner_text("#helpPanel .hp-art h1"); pg.keyboard.press("Escape")
            assert pg.locator("#helpPanel").is_hidden(), "Esc closes Help"
            steps.append(f"Help me opens ({n_shelves} shelves), finds 'connect claude', shows '{title}', Esc closes it")

            pg.goto(base + "/#/setup"); pg.wait_for_selector("#secMcp", timeout=20000)
            assert "Connect your AI app" in pg.inner_text("#secMcp") and pg.locator("#secMcp [data-mcp]").count() == 4
            assert "France Travail" in pg.inner_text("#secFt") and pg.locator("#ftSave").count() == 1; shot("3-settings")
            steps.append("Settings: 'Connect your AI app' with 4 apps, and the France Travail card with its key fields")

            # Lite 2.0.2: Choose your AI (setup step 4), the best-results card, the locked tracker option
            assert pg.locator("#bestCard").count() == 1 and "For the best results" in pg.inner_text("#bestCard")
            pg.click("#secProv a[href='#/ai']"); pg.wait_for_selector("#wzCrumb", timeout=10000)
            assert pg.locator("[data-wz]").count() == 6 and pg.locator(".wzgroup").count() == 2
            assert pg.is_disabled("#wzNext") and "Pick one of the ways" in pg.inner_text("#wzHint")
            pg.click("[data-wz=copy]"); assert pg.locator("#wzCrumb > span").count() == 2   # Choose, Copy & Go only
            pg.click("[data-wz=free]"); crumb = pg.inner_text("#wzCrumb")
            assert "Get Free Key" in crumb and "Test Connection" in crumb and "Copy & Go" not in crumb; shot("6-choose-your-ai")
            pg.click("#wzNext"); pg.wait_for_selector("#wzKey", timeout=5000)
            assert pg.is_disabled("#wzNext") and "Paste your access key" in pg.inner_text("#wzHint")
            pg.fill("#wzKey", "sk-or-v1-" + "a" * 40); assert pg.is_enabled("#wzNext")
            pg.click("#wzBack"); pg.wait_for_selector("[data-wz=free].on", timeout=5000)
            steps.append("Choose your AI: 6 ways in 2 groups; the breadcrumb shows only the picked way's steps; Next greyed with a hint until the key is pasted; Back works")
            pg.goto(base + "/#/tracker"); pg.wait_for_selector("#trkMoreBtn", timeout=20000)
            assert pg.locator("#addJobLocked").count() == 0 and pg.locator("#trkMore").is_hidden()
            pg.click("#trkMoreBtn"); assert pg.locator("#trkMore #xlsx").is_visible() and pg.locator("#trkMore #csv").is_visible()
            steps.append("Applied Tracker: one More menu (Export all my jobs to Excel / CSV, Customize columns); no locked button")

            pg.goto(base + "/#/pipeline"); pg.wait_for_selector("text=Source checks", timeout=20000)
            turn_on = pg.locator("[data-check] button:has-text('Turn on')").count()
            assert turn_on == 4, turn_on                                          # jev, llm, France Travail, Adzuna
            assert pg.locator("[data-check=firecrawl]").inner_text().count("not needed") >= 1; shot("4-checks")
            pg.locator("[data-check=adzuna] button").click(); pg.wait_for_selector("#secAdz", timeout=10000)
            assert pg.evaluate("location.hash") == "#/setup"
            steps.append(f"Pipeline: checks in plain words, {turn_on} 'Turn on' buttons, Firecrawl 'not needed'; Turn on opens Settings")

            pg.goto(base + "/#/digest"); pg.wait_for_selector("#tabs", timeout=20000)
            pg.evaluate("fetch('/api/run', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({cmd: 'check-sources'})}).then(() => watchRun())")
            pg.wait_for_selector("#runBanner:not([hidden])", timeout=8000); label = pg.inner_text("#runLabel"); shot("5-progress")
            assert label == "Checking your sources", label
            steps.append(f"the progress bar shows under the header while a real run goes: '{label}'")
            b.close()
    finally:
        srv.terminate(); srv.wait(10); log.close(); shutil.rmtree(root, ignore_errors=True)
    for s in steps: print("PASS", s)
    if errors: print("\n".join(errors)); sys.exit("SCREEN TEST FAILED: errors on the page")
    print("\nLITE 2.0 SCREEN TEST PASSED")


if __name__ == "__main__":
    main()
