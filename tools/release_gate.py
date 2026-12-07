"""The final customer test before Job Hunter Lite is given away (owner 30 Nov 2026: "we need a final customer product test
guardrail before we give it away"). tools/build_release.py runs it and refuses to make the downloads unless it passes:

  before:  every tests/test_*.py, the first-run screen test (tests/ui_first_run.py: upload a CV, approve the profile) and the
           2.0 screen test (tests/ui_lite2.py: Daily job search, Help me, Connect your AI app, Turn on, the progress bar),
           each in a real browser on a fresh copy with no AI and no key;
  after:   both .sha256 files verify; the Windows setup window is Job Fair navy (no beige); Help, skills-for-your-ai and the
           Mac double-click installer are inside; no file in either package looks personal.
A report (gate-report.json) is written next to the downloads. There is no switch to skip it.

  python tools/release_gate.py            the "before" part alone (no build)"""
import hashlib, json, re, subprocess, sys, tarfile, time, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_PRIVATE = ROOT / ".as" / "private_patterns.txt"   # the owner's own names and paths, one regex per line, never in git
_EXTRA = [l.strip() for l in _PRIVATE.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")] if _PRIVATE.exists() else []
PERSONAL = re.compile("|".join([r"@gmail\.com|\+33 ?[67] ?(?!00 ?00)\d\d ?\d\d|Users[/\\][^/\\]+[/\\](Desktop|Documents|Downloads)", *_EXTRA]).encode(), re.I)
BEIGE = (b"246, 240, 226", b"FromArgb(43, 33, 26)", b"by AI Agent Brewery")


def _run(args, timeout):
    t0 = time.time()
    p = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    tail = (p.stdout + p.stderr).strip().splitlines()[-8:]
    return {"check": " ".join(args), "ok": p.returncode == 0, "seconds": round(time.time() - t0, 1), "tail": tail}


def before():
    """Every test and both screen tests. -> list of results."""
    out = [_run([str(t.relative_to(ROOT))], 900) for t in sorted((ROOT / "tests").glob("test_*.py"))]
    out.append(_run(["tests/ui_first_run.py"], 900))
    out.append(_run(["tests/ui_lite2.py"], 900))
    return out


def after(win: Path, nix: Path):
    """The packages themselves. -> list of results. Any crash counts as a failure (the downloads are then deleted)."""
    try: return _after(win, nix)
    except Exception as e: return [{"check": "package checks ran", "ok": False, "tail": [repr(e)[:300]]}]


def _after(win: Path, nix: Path):
    res = []
    def check(name, ok, detail=""): res.append({"check": name, "ok": bool(ok), "tail": [detail] if detail else []})
    for f in (win, nix):
        want = (f.with_name(f.name + ".sha256")).read_bytes()
        check(f"{f.name}.sha256 verifies", want == f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n".encode(), want[:80].decode("ascii", "replace"))
    with zipfile.ZipFile(win) as z:
        names = z.namelist()
        top = next(n for n in names if n.endswith("setup/wizard.ps1"))[: -len("setup/wizard.ps1")]   # "" or "Job Hunter Lite/"
        wiz = z.read(top + "setup/wizard.ps1")
        check("Windows setup window is Job Fair navy, no beige or brown", b"21, 59, 102" in wiz and not any(x in wiz for x in BEIGE))
        check("Windows zip has Help, skills for your AI and the connector",
              sum(n.startswith(top + "app/web/help/") for n in names) >= 20
              and any(n.endswith("skills-for-your-ai/job-hunter-lite-cv/SKILL.md") for n in names)
              and top + "app/daily_jobs_mcp.py" in names)
        inst = z.read(top + "setup/install.ps1").decode("utf-8")
        want = re.search(r'\$PyZipSha = "([0-9A-F]{64})"', inst).group(1)
        pyz = [n for n in names if re.search(r"setup/python-[\d.]+-amd64\.zip$", n)]
        check("Windows zip carries the signed python.org Python that install.ps1 checks (2.0.7)",
              len(pyz) == 1 and hashlib.sha256(z.read(pyz[0])).hexdigest().upper() == want and top + "setup/python-LICENSE.txt" in names)
        check("no uv.exe in the Windows zip (2.0.7)", not any(n.endswith("uv.exe") for n in names))
        bad = [n for n in names if not n.endswith((".exe", "-amd64.zip")) and PERSONAL.search(z.read(n))]
        check("nothing personal in the Windows zip", not bad, ", ".join(bad[:5]))
    with tarfile.open(nix) as t:
        members = {m.name: m for m in t.getmembers()}
        cmd = members.get("job-hunter-lite/Install Job Hunter Lite.command")
        check("Mac double-click installer inside, executable, Unix line endings",
              cmd is not None and cmd.mode & 0o111 and b"\r\n" not in t.extractfile(cmd).read())
        check("Mac and Linux package has Help and skills for your AI",
              sum(n.startswith("job-hunter-lite/app/web/help/") for n in members) >= 20
              and "job-hunter-lite/app/skills-for-your-ai/job-hunter-lite-cv/SKILL.md" in members)
        bad = [n for n, m in members.items() if m.isfile() and PERSONAL.search(t.extractfile(m).read())]
        check("nothing personal in the Mac and Linux package", not bad, ", ".join(bad[:5]))
    return res


def report(results, out_dir: Path, stage: str):
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / "gate-report.json"
    old = json.loads(p.read_text(encoding="utf-8")) if p.exists() and stage == "after" else {}
    old[stage] = results
    p.write_text(json.dumps(old, indent=1, ensure_ascii=False), encoding="utf-8")
    for r in results: print(("PASS " if r["ok"] else "FAIL ") + r["check"] + ("" if r["ok"] else "\n     " + "\n     ".join(r["tail"])))
    return all(r["ok"] for r in results)


if __name__ == "__main__":
    ok = report(before(), ROOT / "dist", "before")
    sys.exit(0 if ok else "RELEASE GATE FAILED: no download may be made")
