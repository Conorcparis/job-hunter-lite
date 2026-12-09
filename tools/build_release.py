"""Build the two free downloads of Job Hunter Lite from what is COMMITTED in git (never a stray .env, database or CV):

  dist/JobHunterLite-<version>-windows.zip       top level: Start Job Hunter Lite.bat, READ ME FIRST.txt,
                                                  app/ (the code and licence files) and setup/ (installer + Python)
  dist/JobHunterLite-<version>-mac-linux.tar.gz  "job-hunter-lite/" with install.sh, READ ME FIRST.txt and app/
  + a .sha256 file for each (publish them next to the downloads).

usage:  python tools/build_release.py --python-zip <python.3.12.10.nupkg> [--out dist]
2.0.7: the Windows download carries Python itself, the official python.org build signed by the Python Software Foundation
(NuGet package "python" 3.12.10, https://api.nuget.org/v3-flatcontainer/python/3.12.10/python.3.12.10.nupkg). It is not
kept in git (14 MB); its SHA-256 must equal $PyZipSha in installer/setup/install.ps1 or nothing is built. uv.exe is no
longer shipped (it was unsigned and fetched an unsigned Python at install time, which antivirus software flagged).
Copyright (c) 2026 Conor Corcoran (HI AI Design). Apache License 2.0: see LICENSE."""
import argparse, hashlib, io, json, re, subprocess, sys, tarfile, zipfile

PY_ZIP_NAME = "python-3.12.10-amd64.zip"
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_DIRS = ("asx", "career", "pipeline", "workflows", "skills", "skills-for-your-ai", "web", "examples", "docs")
APP_FILES = ("launch.pyw", "daily_jobs_mcp.py", "product.json", "requirements.lock", "requirements.txt", "LICENSE",
             "NOTICE", "TRADEMARKS.md", "THIRD-PARTY-NOTICES.md", "README.md")
NEVER = re.compile(r"(^|/)(\.env|\.as/|cv/|outputs/|digests/|inbox/[^.]|profile_draft\.json|__pycache__/)|\.pyc$|\.db$")
# Generic patterns here; the owner's own names and paths go in .as/private_patterns.txt (one regex per line, never in git).
_PRIVATE = ROOT / ".as" / "private_patterns.txt"
_EXTRA = [l.strip() for l in _PRIVATE.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")] if _PRIVATE.exists() else []
PERSONAL = re.compile("|".join([r"@gmail\.com|\+33 ?[67] ?(?!00 ?00)\d\d ?\d\d|Users[/\\][^/\\]+[/\\](Desktop|Documents|Downloads)", *_EXTRA]), re.I)   # extra guard on contents (all-zero placeholders pass)


def tracked():
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8")
    return [p for p in out.split("\0") if p]


def app_files():
    files = [p for p in tracked() if p.split("/")[0] in APP_DIRS or p in APP_FILES]
    bad = [p for p in files if NEVER.search(p)]
    if bad: sys.exit(f"refusing to ship: {bad[:5]}")
    missing = [f for f in APP_FILES if f not in files]
    if missing: sys.exit(f"not committed yet: {missing}")
    for p in files:
        b = (ROOT / p).read_bytes()
        if p.endswith((".py", ".md", ".json", ".js", ".html", ".txt", ".pyw")) and PERSONAL.search(b.decode("utf-8", "replace")):
            sys.exit(f"refusing to ship: {p} looks like it holds personal data")
    return files


def data(p, crlf=False, lf=False):
    b = (ROOT / p).read_bytes() if isinstance(p, str) else Path(p).read_bytes()
    return b.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n") if crlf else b.replace(b"\r\n", b"\n") if (lf or str(p).endswith(".sh")) else b


def sha(path):
    h = hashlib.sha256(path.read_bytes()).hexdigest()
    # newline="\n": a Windows build must still write a checksum file that `sha256sum -c` reads on Mac and Linux
    path.with_name(path.name + ".sha256").write_text(f"{h}  {path.name}\n", encoding="ascii", newline="\n")
    return h


def python_package(path):
    """The python.org package, checked against the checksum install.ps1 will check on the person's computer."""
    b = Path(path).read_bytes()
    want = re.search(r'\$PyZipSha = "([0-9A-F]{64})"', (ROOT / "installer/setup/install.ps1").read_text(encoding="utf-8")).group(1)
    if hashlib.sha256(b).hexdigest().upper() != want: sys.exit(f"{path}: SHA-256 is not the one install.ps1 expects ({want[:12]}...)")
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        if not {"tools/python.exe", "tools/pythonw.exe", "tools/Lib/site-packages/pip/__init__.py"} <= set(z.namelist()): sys.exit("not the python.org package")
        licence = z.read("tools/LICENSE.txt")
    return b, licence


def build(python_zip, out):
    version = json.loads((ROOT / "product.json").read_text(encoding="utf-8"))["version"]
    files, out = app_files(), Path(out); out.mkdir(parents=True, exist_ok=True)
    py_bytes, py_licence = python_package(python_zip)

    win = out / f"JobHunterLite-{version}-windows.zip"
    with zipfile.ZipFile(win, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        top = ""   # no wrapper folder: READ ME FIRST and Start Job Hunter Lite are the first things seen after Extract All
        z.writestr(top + "Start Job Hunter Lite.bat", data("installer/Start Job Hunter Lite.bat", crlf=True))
        z.writestr(top + "READ ME FIRST.txt", data("installer/READ ME FIRST.txt", crlf=True))
        for p in files: z.writestr(top + "app/" + p, data(p))
        for s in ("install.ps1", "wizard.ps1", "uninstall.ps1"): z.writestr(top + "setup/" + s, data(f"installer/setup/{s}", crlf=True))
        z.writestr(zipfile.ZipInfo(top + "setup/" + PY_ZIP_NAME, (2026, 1, 1, 0, 0, 0)), py_bytes, compress_type=zipfile.ZIP_STORED)   # already compressed
        z.writestr(top + "setup/python-LICENSE.txt", py_licence)

    nix = out / f"JobHunterLite-{version}-mac-linux.tar.gz"
    with tarfile.open(nix, "w:gz") as t:
        def add(name, b, mode=0o644):
            ti = tarfile.TarInfo("job-hunter-lite/" + name); ti.size = len(b); ti.mode = mode; t.addfile(ti, io.BytesIO(b))
        add("install.sh", data("installer/install.sh"), 0o755)
        add("Install Job Hunter Lite.command", data("installer/Install Job Hunter Lite.command", lf=True), 0o755)   # Mac: double-click (2.0)
        add("READ ME FIRST.txt", data("installer/READ ME FIRST (Mac and Linux).txt"))
        for p in files: add("app/" + p, data(p))

    for f in (win, nix): print(f"{f.name}  {f.stat().st_size / 1e6:.1f} MB  sha256 {sha(f)[:16]}...")
    return win, nix


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--python-zip", required=True); ap.add_argument("--out", default=str(ROOT / "dist"))
    a = ap.parse_args()
    # Lite 2.0 (owner 30 Nov 2026): the final customer test first; no download is made unless it passes, and none is kept if the
    # finished packages fail their own checks. There is no switch to skip it.
    sys.path.insert(0, str(ROOT / "tools")); import release_gate as gate
    if not gate.report(gate.before(), Path(a.out), "before"): sys.exit("RELEASE GATE FAILED: tests or screen tests did not pass, no download made")
    win, nix = build(a.python_zip, a.out)
    if not gate.report(gate.after(win, nix), Path(a.out), "after"):
        for f in (win, nix, win.with_name(win.name + ".sha256"), nix.with_name(nix.name + ".sha256")): f.unlink(missing_ok=True)
        sys.exit("RELEASE GATE FAILED: the finished packages failed their checks, downloads deleted")
    print("RELEASE GATE PASSED: report in", Path(a.out) / "gate-report.json")
