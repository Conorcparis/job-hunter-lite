"""PDF option: export the DOCX itself through Microsoft Word (identical to the editable file), so there is one layout.
Word runs hidden via COM (PowerShell). Without Word (or on a Mac or Linux) there is no PDF: the person is told, in plain words,
to download the Word file and save it as PDF themselves."""
from __future__ import annotations

import subprocess
from pathlib import Path

PS = r"""$ErrorActionPreference='Stop'; $w = New-Object -ComObject Word.Application; $w.Visible = $false; $w.DisplayAlerts = 0
try { $d = $w.Documents.Open('{src}', $false, $true); $d.ExportAsFixedFormat('{dst}', 17); $n = $d.ComputeStatistics(2); $d.Close(0); "pages=$n" }
finally { $w.Quit() }"""
NO_WORD = ("Making a PDF here needs Microsoft Word on this computer, and it could not be used. "
           "Press Download Word, open the file (in Word, LibreOffice, Pages or Google Docs) and save it as PDF.")


def word_available() -> bool:
    r = subprocess.run(["powershell", "-NoProfile", "-Command", "try { $w = New-Object -ComObject Word.Application; $w.Quit(); 'yes' } catch { 'no' }"],
                       capture_output=True, text=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return r.stdout.strip() == "yes"


def docx_to_pdf(src: Path, dst: Path | None = None) -> tuple[Path, int | None]:
    """Returns (pdf path, page count from Word)."""
    dst = dst or src.with_suffix(".pdf")
    cmd = PS.replace("{src}", str(Path(src).resolve()).replace("'", "''")).replace("{dst}", str(Path(dst).resolve()).replace("'", "''"))
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=180,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (FileNotFoundError, subprocess.TimeoutExpired): r = None             # no PowerShell (Mac, Linux) or Word hung
    if r is None or r.returncode != 0 or not Path(dst).exists(): raise ValueError(NO_WORD)   # ValueError: shown as written
    pages = next((int(x.split("=")[1]) for x in r.stdout.split() if x.startswith("pages=")), None)
    return Path(dst), pages
