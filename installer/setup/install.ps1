# Job Hunter Lite installer and launcher for Windows 10/11. Started hidden by setup\wizard.ps1 (the setup window, which reads
# this script's log file: keep the "[n/7]", "[ok]" and "[FAILED]" log lines as they are), or directly as console fallback.
# Checks this computer, installs whatever is missing into ONE folder (default %LOCALAPPDATA%\JobHunter), then opens
# the app. Safe to run again at any time: it repairs anything missing and never touches the client's own data
# (app\.as, app\.env, app\cv, app\outputs, app\digests, app\inbox).
# Nothing needs administrator rights. Python is inside the download (2.0.7): the official python.org build, signed by the
# Python Software Foundation (an unsigned Python fetched at install time is what antivirus software flagged in 2.0.6).
# Keep this file ASCII-only: Windows PowerShell 5.1 misreads UTF-8 files without a BOM.
param(
    [string]$Source = (Split-Path -Parent $PSScriptRoot),
    [string]$InstallDir = $(if ($env:JOBHUNTER_LITE_HOME) { $env:JOBHUNTER_LITE_HOME } else { Join-Path $env:LOCALAPPDATA "JobHunterLite" }),
    [switch]$NoLaunch,
    [switch]$NoShortcuts
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
if ($env:JOBHUNTER_LITE_NO_LAUNCH -eq "1") { $NoLaunch = $true }          # test installs (build checks, support)
if ($env:JOBHUNTER_LITE_NO_SHORTCUTS -eq "1") { $NoShortcuts = $true }
$JH = $InstallDir.TrimEnd("\")
$App = Join-Path $JH "app"
$PyDir = Join-Path $JH "runtime\python"
$Py = Join-Path $PyDir "python.exe"
$Pyw = Join-Path $PyDir "pythonw.exe"
$PyZipName = "python-3.12.10-amd64.zip"          # python.org's NuGet package "python" 3.12.10, unchanged
$PyZipSha = "0EB85C2DFCCCCF1B17352DE4C397F69194035B7D37149EACC16F1147D93DE3B8"
$MarkerFile = Join-Path $JH "installed.json"
$Log = Join-Path $env:TEMP "JobHunterLite-setup-log.txt"
$CODE_DIRS = @("asx", "career", "pipeline", "workflows", "skills", "skills-for-your-ai", "web", "examples", "docs")
$CODE_FILES = @("launch.pyw", "daily_jobs_mcp.py", "product.json", "requirements.lock", "requirements.txt", "LICENSE", "NOTICE", "TRADEMARKS.md", "THIRD-PARTY-NOTICES.md", "README.md")
$SETUP_FILES = @("install.ps1", "wizard.ps1", "uninstall.ps1", $PyZipName, "python-LICENSE.txt")

# 2.0.10 (owner 9 Dec 2026: "log all errors, we need a way to catch all possible errors"). Setup stopped at step 4 on the
# owner's PC with no reason: an error the script did not expect ended it before it could log one. Now:
#  - writing the log can never stop setup (the setup window and antivirus read the file while it is written: retry, then go on)
#  - the trap below turns ANY unexpected error into a [FAILED] line with the message, the script line and the call stack
#  - the last line of a full run is "[done]": a log with neither [done] nor [FAILED] means something outside killed setup
$script:StepNow = 0
$script:Failing = $false
function Write-LogText([string[]]$lines) {
    $text = (($lines | ForEach-Object { "$_" }) -join "`r`n") + "`r`n"
    for ($i = 0; $i -lt 30; $i++) {
        try {
            $fs = [System.IO.File]::Open($Log, [System.IO.FileMode]::Append, [System.IO.FileAccess]::Write, [System.IO.FileShare]::ReadWrite)
            try { $b = [System.Text.Encoding]::UTF8.GetBytes($text); $fs.Write($b, 0, $b.Length) } finally { $fs.Dispose() }
            return
        } catch { Start-Sleep -Milliseconds 100 }
    }
}
function Log([string]$m) { Write-LogText ("{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $m) }
function Show([string]$m, [string]$color = "Gray") { try { Write-Host $m -ForegroundColor $color } catch {} }   # no console is not an error
function Say([string]$m, [string]$color = "Gray") {
    if ($m -match '^\[(\d)/7\]') { $script:StepNow = [int]$matches[1] }
    Show $m $color; Log $m
    # release checks only: JOBHUNTER_LITE_TEST_CRASH=4 throws at step 4 (an unexpected error); =kill4 ends the process at step 4
    # with no chance to log (what an antivirus or a closed window does), to prove the setup window still explains it
    if ($env:JOBHUNTER_LITE_TEST_CRASH -and $m -match '^\[\d/7\]') {
        if ($env:JOBHUNTER_LITE_TEST_CRASH -eq "$script:StepNow") { throw ("test crash at step " + $script:StepNow) }
        if ($env:JOBHUNTER_LITE_TEST_CRASH -eq ("kill" + $script:StepNow)) { [Environment]::Exit(3) }
    }
}
function Ok([string]$m) { Show ("  [ok] " + $m) "Green"; Log ("[ok] " + $m) }
function OneLine([string]$m) { return (($m -replace "[\r\n]+", " ") -replace "\|", "/").Trim() }   # the setup window reads "what | why | fix"

function Fail([string]$what, [string]$why, [string]$fix) {
    if ($script:Failing) { exit 1 }
    $script:Failing = $true
    $what = OneLine $what; $why = OneLine $why; $fix = OneLine $fix
    Show ""
    Show ("  [!!] " + $what) "Red"
    Show ("       " + $why) "Red"
    if ($fix) { Show ("       What to do: " + $fix) "Yellow" }
    Log ("[FAILED] $what | $why | $fix")
    try { Copy-Item $Log (Join-Path $Source "setup-log.txt") -Force } catch {}
    Show ""
    Show ("  A log was saved to: " + (Join-Path $Source "setup-log.txt")) "Yellow"
    Show "  If you need help, email that file to contact@job-fairai.com" "Yellow"
    exit 1
}

# Every error nothing else caught lands here: its details go into the log, then the plain [FAILED] line the window shows.
trap {
    $e = $_
    if ($script:Failing) { exit 1 }
    try {
        $at = if ($e.InvocationInfo -and $e.InvocationInfo.ScriptLineNumber) { "line " + $e.InvocationInfo.ScriptLineNumber + ": " + (OneLine $e.InvocationInfo.Line) } else { "unknown line" }
        Log ("[error] " + $e.Exception.GetType().FullName + ": " + (OneLine $e.Exception.Message))
        Log ("[error] at " + $at)
        if ($e.ScriptStackTrace) { Log ("[error] stack: " + (OneLine ($e.ScriptStackTrace -replace "`r?`n", " <- "))) }
        $inner = $e.Exception.InnerException
        while ($inner) { Log ("[error] caused by " + $inner.GetType().FullName + ": " + (OneLine $inner.Message)); $inner = $inner.InnerException }
    } catch {}
    $stepName = if ($script:StepNow -gt 0) { "step " + $script:StepNow + " of 7" } else { "the start" }
    Fail ("Setup hit an unexpected problem at " + $stepName + ".") $e.Exception.Message "Click Try again: setup carries on where it stopped. If it happens again, click Copy details and email them to contact@job-fairai.com"
}

function Run([string]$exe, [string[]]$argv, [string]$what) {
    # Windows PowerShell 5.1 turns native stderr into errors when ErrorActionPreference is Stop: relax it here.
    $old = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    Log ("> " + $exe + " " + ($argv -join " "))
    $out = & $exe @argv 2>&1 | ForEach-Object { "$_" }
    $code = $LASTEXITCODE
    $ErrorActionPreference = $old
    if ($out) { Write-LogText $out }
    if ($code -ne 0) { throw ("{0} failed (exit {1}): {2}" -f $what, $code, (($out | Select-Object -Last 4) -join " / ")) }
    return $out
}

function Reachable([string]$url) {
    try { Invoke-WebRequest -UseBasicParsing -Method Head -Uri $url -TimeoutSec 20 | Out-Null; return $true }
    catch { if ($_.Exception.Response) { return $true } else { Log ("unreachable " + $url + ": " + $_.Exception.Message); return $false } }
}

function Read-Marker { if (Test-Path $MarkerFile) { try { return Get-Content $MarkerFile -Raw | ConvertFrom-Json } catch {} } return $null }

for ($i = 0; $i -lt 30; $i++) { try { Set-Content -Path $Log -Value ("Job Hunter Lite setup log, " + (Get-Date)) -Encoding UTF8 -ErrorAction Stop; break } catch { Start-Sleep -Milliseconds 100 } }
$product = $null
try { $product = Get-Content (Join-Path $Source "app\product.json") -Raw | ConvertFrom-Json } catch {}
$fromInstall = ((Resolve-Path $Source).Path.TrimEnd("\") -eq $JH)
if ($fromInstall) { try { $product = Get-Content (Join-Path $App "product.json") -Raw | ConvertFrom-Json } catch {} }
$ver = if ($product) { $product.version } else { "?" }

Show ""
Show ("  Job Hunter Lite " + $ver + " - setup and start") "Cyan"
Show "  ------------------------------------------" "Cyan"
Log ("source=" + $Source + " install=" + $JH)
try { Log ("version=" + $ver + " windows=" + [Environment]::OSVersion.Version + " powershell=" + $PSVersionTable.PSVersion + " pid=" + $PID + " culture=" + (Get-Culture).Name) } catch {}

# ---------------------------------------------------------------- 1. this computer
Say "[1/7] Checking this computer"
if ($Source -match "\.zip\\" -or $Source -match "\\Temp\d*_") {
    Fail "Job Hunter Lite is being run from inside the zip file." "Windows only unpacked this one file, not the whole product." "Close this window. Right-click the zip file, choose 'Extract All...', open the extracted folder and double-click 'Start Job Hunter Lite.bat' again."
}
if (-not $product) { Fail "Some Job Hunter Lite files are missing next to this launcher." ("Expected app\product.json in " + $Source) "Extract the whole zip again (right-click > Extract All...) and run 'Start Job Hunter Lite.bat' from the extracted folder." }
$os = [Environment]::OSVersion.Version
if ($os.Major -lt 10) { Fail "This Windows version is too old." ("Found Windows " + $os + ".") "Job Hunter Lite needs Windows 10 or 11 (64-bit)." }
if (-not [Environment]::Is64BitOperatingSystem) { Fail "This is a 32-bit Windows." "Job Hunter Lite needs 64-bit Windows 10 or 11." "Use a 64-bit computer." }
if ($JH.Length -gt 90) { Fail "The install folder path is too long." $JH "Set a shorter folder: open PowerShell, run  setx JOBHUNTER_LITE_HOME C:\JobHunter  then start again." }
$prev = Read-Marker
$fresh = -not ($prev -and (Test-Path $Py))
$drive = (Split-Path -Qualifier $JH).TrimEnd(":")
$freeGB = [math]::Round((Get-PSDrive -Name $drive).Free / 1GB, 1)
$needGB = if ($fresh) { 2.5 } else { 0.5 }
if ($freeGB -lt $needGB) { Fail "Not enough free disk space." ("Drive " + $drive + ": has " + $freeGB + " GB free; Job Hunter Lite needs " + $needGB + " GB.") "Free up some space (empty the Recycle Bin, remove large downloads) and start again." }
$winName = if ($os.Build -ge 22000) { "11" } else { "10" }
Ok ("Windows " + $winName + " 64-bit, " + $freeGB + " GB free on " + $drive + ":, install folder " + $JH)

# ---------------------------------------------------------------- 2. app files
Say "[2/7] Copying Job Hunter Lite into its folder"
# An update must not leave the old server running behind the new files: stop Job Hunter Lite's own server (this install only).
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like "*workflows.daily_jobs*serve*" -and $_.ExecutablePath -like ($JH + "\*") } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
try {
    New-Item -ItemType Directory -Force -Path $App, (Join-Path $App "cv"), (Join-Path $JH "setup") | Out-Null   # cv = where Upload your CV keeps your CV and master CV
    if (-not $fromInstall) {
        foreach ($d in $CODE_DIRS) {
            $dst = Join-Path $App $d
            if (Test-Path $dst) { Remove-Item -Recurse -Force $dst }
            Copy-Item -Recurse -Force (Join-Path $Source ("app\" + $d)) $dst
        }
        foreach ($f in $CODE_FILES) { Copy-Item -Force (Join-Path $Source ("app\" + $f)) (Join-Path $App $f) }
        foreach ($f in $SETUP_FILES) { Copy-Item -Force (Join-Path $Source ("setup\" + $f)) (Join-Path $JH ("setup\" + $f)) }
        Get-ChildItem -Recurse -File $JH -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notmatch "\\(venv|python|browsers|cache)\\" } | Unblock-File -ErrorAction SilentlyContinue
    }
} catch {
    Fail "Could not copy the app files." $_.Exception.Message "If Job Hunter Lite is open, close its browser tab and any 'Job Hunter Lite' window, then start again. Antivirus software can also block this: allow the folder and retry."
}
Ok ("app files in " + $App + " (your data there is kept)")

$lockSha = (Get-FileHash (Join-Path $App "requirements.lock") -Algorithm SHA256).Hash
$env:PIP_CACHE_DIR = Join-Path $JH "cache"
$env:PIP_DISABLE_PIP_VERSION_CHECK = "1"
$env:PIP_NO_INPUT = "1"
$env:PYTHONNOUSERSITE = "1"                         # never mix in packages from another Python 3.12 on this computer
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $JH "browsers"
$env:CRAWL4_AI_BASE_DIRECTORY = Join-Path $JH "crawl4ai"
$env:ASX_ROOT = $App
$env:PYTHONIOENCODING = "utf-8"
New-Item -ItemType Directory -Force -Path $env:CRAWL4_AI_BASE_DIRECTORY | Out-Null

$needPy = $fresh -or -not (Test-Path $Py)
$needPkgs = $needPy -or -not $prev -or $prev.lock_sha256 -ne $lockSha
$needBrowser = $needPy -or -not $prev -or -not $prev.browser_ok -or -not (Get-ChildItem $env:PLAYWRIGHT_BROWSERS_PATH -Directory -Filter "chromium_headless_shell*" -ErrorAction SilentlyContinue)

# ---------------------------------------------------------------- 3. internet (only when something must be downloaded)
Say "[3/7] Checking the internet connection"
if ($needPy -or $needPkgs -or $needBrowser) {
    $sites = @{ "pypi.org (Python packages)" = "https://pypi.org/simple/requests/"; "files.pythonhosted.org (Python packages)" = "https://files.pythonhosted.org"; "cdn.playwright.dev (built-in browser)" = "https://cdn.playwright.dev" }
    foreach ($k in $sites.Keys) {
        if (-not (Reachable $sites[$k])) { Fail "Cannot reach $k." "The first start downloads about 450 MB (packages and a browser)." "Check the internet connection. On a work network, a firewall or proxy may block it: try from home, or ask IT to allow pypi.org, files.pythonhosted.org and cdn.playwright.dev." }
    }
    Ok "internet OK (first start downloads about 450 MB; later starts download nothing)"
} else { Ok "nothing to download" }

# ---------------------------------------------------------------- 4. Python (private copy, inside the download)
Say "[4/7] Python"
if ($needPy) {
    Say "      setting up the private Python 3.12 that comes with Job Hunter Lite..."
    try {
        $zip = Join-Path $JH ("setup\" + $PyZipName)
        if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $PyZipSha) { throw "the Python package in the download is damaged (checksum)" }
        $tmp = Join-Path $JH "runtime\unpack"
        if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
        if (Test-Path $PyDir) { Remove-Item -Recurse -Force $PyDir }
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [System.IO.Compression.ZipFile]::ExtractToDirectory($zip, $tmp)   # works on any file name (Expand-Archive wants .zip only)
        Move-Item (Join-Path $tmp "tools") $PyDir
        Remove-Item -Recurse -Force $tmp
        Get-ChildItem -Recurse -File $PyDir | Unblock-File -ErrorAction SilentlyContinue
        $sig = Get-AuthenticodeSignature $Py
        Log ("python.exe signature: " + $sig.Status + " " + $sig.SignerCertificate.Subject)
    } catch { Fail "Python could not be set up." $_.Exception.Message "Extract the whole zip again and start again. If an antivirus quarantined a file in the JobHunterLite folder, restore and allow it, then retry." }
}
try { $pv = Run $Py @("-s", "-c", "import sys; print(sys.version.split()[0])") "Python check" } catch { Fail "The private Python does not start." $_.Exception.Message "Run 'Repair Job Hunter Lite' from the Start menu, or start this launcher again." }
Ok ("Python " + ($pv | Select-Object -Last 1))

# ---------------------------------------------------------------- 5. packages (exact versions from requirements.lock)
Say "[5/7] Packages"
if ($needPkgs) {
    Say "      installing about 100 packages (3-6 minutes)..."
    try { Run $Py @("-s", "-m", "pip", "install", "--no-warn-script-location", "--prefer-binary", "-r", (Join-Path $App "requirements.lock")) "Package install" | Out-Null }
    catch { Fail "The packages could not be installed." $_.Exception.Message "Check the internet connection and start again; it resumes where it stopped." }
}
Ok "packages installed (versions pinned)"

# ---------------------------------------------------------------- 6. built-in browser (Chromium, for reading job sites)
Say "[6/7] Built-in browser"
$browserOk = $false
if ($needBrowser) {
    Say "      downloading the built-in browser (about 150 MB, 1-3 minutes)..."
    # headless shell only: Crawl4AI runs headless, so the full Chromium (another ~400 MB) is not needed
    try { Run $Py @("-s", "-m", "playwright", "install", "--only-shell", "chromium") "Browser download" | Out-Null }
    catch { Fail "The built-in browser could not be downloaded." $_.Exception.Message "Check the internet connection and start again. A work firewall may block cdn.playwright.dev." }
}
try {
    Push-Location $App
    $st = Run $Py @("-s", "-m", "workflows.daily_jobs", "selftest") "Self-test"
    if (-not (Test-Path (Join-Path $App ".as\memory.db"))) { Run $Py @("-s", "-m", "workflows.daily_jobs", "init") "First start" | Out-Null }
    Pop-Location
    $browserOk = $true
} catch {
    Pop-Location
    Fail "The self-test failed: the built-in browser could not open a web page." $_.Exception.Message "Start again once. If it still fails, an antivirus may be blocking the browser in $JH\browsers: allow that folder."
}
Ok ($st | Select-Object -Last 1)

@{ version = $ver; lock_sha256 = $lockSha; python = "$($pv | Select-Object -Last 1)"; browser_ok = $browserOk; installed_at = (Get-Date -Format s); install_dir = $JH } |
    ConvertTo-Json | Set-Content -Path $MarkerFile -Encoding UTF8
# the download cache is only needed while installing (a repair downloads again): give the disk space back
if ($needPy -or $needPkgs) { Remove-Item -Recurse -Force $env:PIP_CACHE_DIR -ErrorAction SilentlyContinue }
# before 2.0.7: a uv-made venv, uv's Python and uv.exe. Not used any more: give the space back (about 400 MB)
foreach ($old in @((Join-Path $JH "venv"), (Join-Path $JH "python"), (Join-Path $JH "setup\uv.exe"), (Join-Path $JH "setup\uv-LICENSE-MIT.txt"))) {
    if (Test-Path $old) { try { Remove-Item -Recurse -Force $old; Log ("removed old " + $old) } catch { Log ("could not remove old " + $old + ": " + $_.Exception.Message) } }
}

# ---------------------------------------------------------------- 7. shortcuts and start
Say "[7/7] Shortcuts"
if (-not $NoShortcuts) {
    try {
        $sh = New-Object -ComObject WScript.Shell
        $menu = Join-Path ([Environment]::GetFolderPath("Programs")) "Job Hunter Lite"
        New-Item -ItemType Directory -Force -Path $menu | Out-Null
        $ico = Join-Path $App "web\daily_jobs.ico"
        $ps = Join-Path $env:WINDIR "System32\WindowsPowerShell\v1.0\powershell.exe"
        $conhost = Join-Path $env:WINDIR "System32\conhost.exe"   # 2.0.7: no black window on Windows 11 (Windows Terminal ignores -WindowStyle Hidden)
        $links = @(
            @{ path = Join-Path ([Environment]::GetFolderPath("Desktop")) "Job Hunter Lite.lnk"; target = $Pyw; args = "-s `"$App\launch.pyw`""; desc = "Job Hunter Lite: your job matches" },
            @{ path = Join-Path $menu "Job Hunter Lite.lnk"; target = $Pyw; args = "-s `"$App\launch.pyw`""; desc = "Job Hunter Lite: your job matches" },
            @{ path = Join-Path $menu "Repair Job Hunter Lite.lnk"; target = $(if (Test-Path $conhost) { $conhost } else { $ps }); args = $(if (Test-Path $conhost) { "--headless `"$ps`" " } else { "" }) + "-NoProfile -ExecutionPolicy Bypass -STA -WindowStyle Hidden -File `"$JH\setup\wizard.ps1`" -Source `"$JH`""; desc = "Check and repair the Job Hunter Lite installation" },
            @{ path = Join-Path $menu "Uninstall Job Hunter Lite.lnk"; target = $ps; args = "-NoProfile -ExecutionPolicy Bypass -File `"$JH\setup\uninstall.ps1`""; desc = "Remove Job Hunter Lite from this computer" }
        )
        foreach ($l in $links) {
            $s = $sh.CreateShortcut($l.path); $s.TargetPath = $l.target; $s.Arguments = $l.args
            $s.WorkingDirectory = $App; $s.IconLocation = $ico; $s.Description = $l.desc; $s.Save()
        }
        Ok "Desktop and Start menu shortcuts: Job Hunter Lite, Repair Job Hunter Lite, Uninstall Job Hunter Lite"
    } catch { Say ("  [--] shortcuts could not be created (" + $_.Exception.Message + "). Start Job Hunter Lite with this launcher instead.") "Yellow" }
}

Show ""
Show "  Job Hunter Lite is ready." "Green"
if (-not $NoLaunch) {
    Show "  Opening it in your browser... Next time, use the 'Job Hunter Lite' icon on your desktop." "Green"
    try { Start-Process -FilePath $Pyw -ArgumentList "-s `"$App\launch.pyw`"" -WorkingDirectory $App }
    catch { Fail "Job Hunter Lite is installed but could not be opened." $_.Exception.Message "Double-click the Job Hunter Lite icon on your desktop. If an antivirus blocked it, allow the JobHunterLite folder." }
}
Log "[done] setup finished"
try { Copy-Item $Log (Join-Path $JH "setup-log.txt") -Force } catch {}
exit 0
