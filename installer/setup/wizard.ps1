# Job Hunter Lite setup window for Windows 10/11. Started by "Start Job Hunter Lite.bat" (and the Repair shortcut).
# It shows the 7 setup steps with progress and plain-language errors. The real work is done by install.ps1, which runs
# hidden; this window reads its log file. If this window cannot open, the console installer is started instead.
# Keep this file ASCII-only: Windows PowerShell 5.1 misreads UTF-8 files without a BOM.
param(
    [string]$Source = (Split-Path -Parent $PSScriptRoot)
)
$ErrorActionPreference = "Stop"
$InstallScript = Join-Path $PSScriptRoot "install.ps1"
$PsExe = Join-Path $env:WINDIR "System32\WindowsPowerShell\v1.0\powershell.exe"

try {
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing
    try {
        Add-Type -TypeDefinition 'using System.Runtime.InteropServices; public static class JhDpi { [DllImport("user32.dll")] public static extern bool SetProcessDPIAware(); }'
        [void][JhDpi]::SetProcessDPIAware()
    } catch {}
    [System.Windows.Forms.Application]::EnableVisualStyles()

    $Source = (Resolve-Path $Source).Path.TrimEnd("\")
    # one setup window at a time: a second double-click on the launcher just exits
    $createdNew = $false
    $script:Mutex = New-Object System.Threading.Mutex($true, "Local\JobHunterLiteSetupWizard", [ref]$createdNew)
    if (-not $createdNew) { exit 0 }
    $JH = if ($env:JOBHUNTER_LITE_HOME) { $env:JOBHUNTER_LITE_HOME.TrimEnd("\") } else { Join-Path $env:LOCALAPPDATA "JobHunterLite" }
    $Log = Join-Path $env:TEMP "JobHunterLite-setup-log.txt"
    $installed = (Test-Path (Join-Path $JH "installed.json")) -and (Test-Path (Join-Path $JH "runtime\python\python.exe"))
    $version = "1.0"
    try { $version = (Get-Content (Join-Path $Source "app\product.json") -Raw | ConvertFrom-Json).version } catch {}

    $StepTitles = @(
        "Check this computer",
        "Copy Job Hunter Lite to its folder",
        "Check the internet connection",
        "Set up Python (included in the download)",
        "Install the packages",
        "Install the built-in browser",
        "Create the shortcuts and open Job Hunter Lite"
    )

    # Job Fair AI navy (owner 30 Nov 2026: no beige, no brown, no pale cards): a navy window with lighter navy step cards,
    # white text, mint for done and the main button, sky for the step that is running, a light red that reads on navy.
    $ink = [System.Drawing.Color]::FromArgb(14, 40, 70)            # header
    $parchment = [System.Drawing.Color]::FromArgb(21, 59, 102)     # window (Job Fair navy #153B66)
    $bronze = [System.Drawing.Color]::FromArgb(150, 199, 232)      # sky: running, "keep this window open"
    $green = [System.Drawing.Color]::FromArgb(182, 230, 203)       # mint #B6E6CB: done, ready, main button
    $red = [System.Drawing.Color]::FromArgb(255, 170, 170)
    $grey = [System.Drawing.Color]::FromArgb(176, 192, 208)
    $white = [System.Drawing.Color]::White
    # step cards: Job Fair AI light greens (job-fairai.com: #EEF5F1 card, #DFF2E8 done, #1D5F46 tick, #153B66 navy, #4B5563 muted).
    # Contrast (WCAG AA): muted on card 6.8:1, navy on done 9.7:1, tick on done 6.5:1, red on failed 5.8:1.
    $cardBg = [System.Drawing.Color]::FromArgb(30, 74, 122)
    $cardDone = [System.Drawing.Color]::FromArgb(36, 92, 148)
    $cardFail = [System.Drawing.Color]::FromArgb(96, 44, 58)
    $jfTick = [System.Drawing.Color]::FromArgb(182, 230, 203)
    $jfNavy = [System.Drawing.Color]::White                     # text on the step cards
    $jfMuted = [System.Drawing.Color]::FromArgb(176, 192, 208)
    $jfBad = [System.Drawing.Color]::FromArgb(255, 170, 170)
    $font = New-Object System.Drawing.Font("Segoe UI", 10)
    $fontBold = New-Object System.Drawing.Font("Segoe UI", 10, [System.Drawing.FontStyle]::Bold)
    $fontBig = New-Object System.Drawing.Font("Segoe UI", 17, [System.Drawing.FontStyle]::Bold)
    $fontIcon = New-Object System.Drawing.Font("Segoe UI Symbol", 11, [System.Drawing.FontStyle]::Bold)

    function New-Label([string]$text, $x, $y, $w, $h, $f = $font) {
        $l = New-Object System.Windows.Forms.Label
        $l.Text = $text; $l.Location = New-Object System.Drawing.Point($x, $y); $l.Size = New-Object System.Drawing.Size($w, $h); $l.Font = $f
        return $l
    }

    $form = New-Object System.Windows.Forms.Form
    $form.Text = "Job Hunter Lite setup"
    $form.ClientSize = New-Object System.Drawing.Size(620, 470)
    $form.StartPosition = "CenterScreen"
    $form.FormBorderStyle = "FixedDialog"
    $form.MaximizeBox = $false
    $form.Font = $font
    $form.BackColor = $parchment; $form.ForeColor = $white
    try { $form.Icon = New-Object System.Drawing.Icon((Join-Path $Source "app\web\daily_jobs.ico")) } catch {}

    # header
    $header = New-Object System.Windows.Forms.Panel
    $header.Location = New-Object System.Drawing.Point(0, 0); $header.Size = New-Object System.Drawing.Size(620, 80); $header.BackColor = $ink
    $hTitle = New-Label "Job Hunter Lite" 24 14 560 36 $fontBig; $hTitle.ForeColor = $white
    $hSub = New-Label ("Version " + $version + "  -  by Job Fair AI") 26 50 560 22; $hSub.ForeColor = $green
    $header.Controls.AddRange(@($hTitle, $hSub))
    $form.Controls.Add($header)

    # welcome page
    $pWelcome = New-Object System.Windows.Forms.Panel
    $pWelcome.Location = New-Object System.Drawing.Point(0, 80); $pWelcome.Size = New-Object System.Drawing.Size(620, 340)
    $welcomeText = if ($installed) {
        "Job Hunter Lite is already installed on this computer.`r`n`r`nClick the button below to check it, repair anything that is missing, and open it."
    } else {
        "Welcome. This sets up Job Hunter Lite on your computer. You do not need to install anything else yourself.`r`n`r`nThe first time it takes 5 to 10 minutes and downloads about 500 MB (a private copy of Python, its packages and a browser that reads job sites). Later starts download nothing.`r`n`r`nYou will see every step here. Click Install to begin."
    }
    $lblWelcome = New-Label $welcomeText 28 28 564 250
    $pWelcome.Controls.Add($lblWelcome)
    $form.Controls.Add($pWelcome)

    # progress page
    $pProgress = New-Object System.Windows.Forms.Panel
    $pProgress.Location = New-Object System.Drawing.Point(0, 80); $pProgress.Size = New-Object System.Drawing.Size(620, 340)
    $stepIcons = @(); $stepLabels = @(); $stepCards = @()
    for ($i = 0; $i -lt 7; $i++) {
        $card = New-Object System.Windows.Forms.Panel
        $card.Location = New-Object System.Drawing.Point(28, (10 + $i * 29)); $card.Size = New-Object System.Drawing.Size(564, 26); $card.BackColor = $cardBg
        $ic = New-Label "" 8 0 26 26 $fontIcon; $ic.BackColor = [System.Drawing.Color]::Transparent
        $tl = New-Label ("Step " + ($i + 1) + " of 7:  " + $StepTitles[$i]) 38 3 520 22; $tl.BackColor = [System.Drawing.Color]::Transparent
        $card.Controls.AddRange(@($ic, $tl)); $pProgress.Controls.Add($card); $stepIcons += $ic; $stepLabels += $tl; $stepCards += $card
    }
    $lblDetail = New-Label "" 28 222 564 44
    $bar = New-Object System.Windows.Forms.ProgressBar
    $bar.Location = New-Object System.Drawing.Point(28, 272); $bar.Size = New-Object System.Drawing.Size(564, 18); $bar.Minimum = 0; $bar.Maximum = 100
    $lblElapsed = New-Label "" 28 298 564 22; $lblElapsed.ForeColor = $grey
    $chkDetails = New-Object System.Windows.Forms.CheckBox
    $chkDetails.Text = "Show technical details"; $chkDetails.Location = New-Object System.Drawing.Point(28, 314); $chkDetails.Size = New-Object System.Drawing.Size(250, 22)
    $pProgress.Controls.AddRange(@($lblDetail, $bar, $lblElapsed, $chkDetails))
    $form.Controls.Add($pProgress)

    # result page (done or failed)
    $pResult = New-Object System.Windows.Forms.Panel
    $pResult.Location = New-Object System.Drawing.Point(0, 80); $pResult.Size = New-Object System.Drawing.Size(620, 340)
    $lblResTitle = New-Label "" 28 22 564 36 $fontBig
    $lblResBody = New-Label "" 28 72 564 120
    $lblResFix = New-Label "" 28 196 564 120 $fontBold
    $pResult.Controls.AddRange(@($lblResTitle, $lblResBody, $lblResFix))
    $form.Controls.Add($pResult)

    # technical details box (only when asked for)
    $txtLog = New-Object System.Windows.Forms.TextBox
    $txtLog.Multiline = $true; $txtLog.ReadOnly = $true; $txtLog.ScrollBars = "Vertical"; $txtLog.Font = New-Object System.Drawing.Font("Consolas", 9)
    $txtLog.Location = New-Object System.Drawing.Point(12, 420); $txtLog.Size = New-Object System.Drawing.Size(596, 130); $txtLog.Visible = $false
    $form.Controls.Add($txtLog)

    # buttons
    $bottom = New-Object System.Windows.Forms.Panel
    $bottom.Dock = "Bottom"; $bottom.Height = 50
    $btnA = New-Object System.Windows.Forms.Button; $btnA.Size = New-Object System.Drawing.Size(150, 34); $btnA.Location = New-Object System.Drawing.Point(300, 8)
    $btnB = New-Object System.Windows.Forms.Button; $btnB.Size = New-Object System.Drawing.Size(130, 34); $btnB.Location = New-Object System.Drawing.Point(468, 8)
    $btnC = New-Object System.Windows.Forms.Button; $btnC.Size = New-Object System.Drawing.Size(150, 34); $btnC.Location = New-Object System.Drawing.Point(20, 8)
    $btnA.BackColor = $green; $btnA.ForeColor = $parchment; $btnA.FlatStyle = "Flat"; $btnA.FlatAppearance.BorderSize = 0; $btnA.Font = $fontBold
    foreach ($b in @($btnB, $btnC)) { $b.BackColor = $ink; $b.ForeColor = $white; $b.FlatStyle = "Flat"; $b.FlatAppearance.BorderColor = $grey }
    $bottom.Controls.AddRange(@($btnA, $btnB, $btnC))
    $form.Controls.Add($bottom)

    # state
    $script:state = "welcome"
    $script:proc = $null
    $script:pos = 0
    $script:t0 = Get-Date
    $script:stepState = @("pending", "pending", "pending", "pending", "pending", "pending", "pending")
    $script:current = 0
    $script:failWhat = ""; $script:failWhy = ""; $script:failFix = ""
    $script:allText = New-Object System.Text.StringBuilder
    # 2.0.10 (owner 9 Dec 2026: "log all errors"): the installer's own error output, its exit code, and this window's errors
    # all reach the setup log, "Copy details" and setup-report.txt, so no failure is ever reported without its reason.
    $script:errTask = $null; $script:exitCode = $null; $script:errText = ""
    $WizErr = Join-Path $env:TEMP "JobHunterLite-wizard-error.txt"

    function OneLine([string]$m) { return (($m -replace "[\r\n]+", " ") -replace "\|", "/").Trim() }
    function Add-LogLine([string]$m) {
        for ($i = 0; $i -lt 20; $i++) {
            try {
                $fs = [System.IO.File]::Open($Log, [System.IO.FileMode]::Append, [System.IO.FileAccess]::Write, [System.IO.FileShare]::ReadWrite)
                try { $b = [System.Text.Encoding]::UTF8.GetBytes(("{0}  {1}`r`n" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $m)); $fs.Write($b, 0, $b.Length) } finally { $fs.Dispose() }
                return
            } catch { Start-Sleep -Milliseconds 50 }
        }
    }
    function Write-WizardError([string]$where, $err) {
        $msg = "{0}  {1}: {2}`r`n{3}`r`n" -f (Get-Date), $where, $err.Exception.Message, $err.ScriptStackTrace
        try { Add-Content -Path $WizErr -Value $msg -Encoding UTF8 } catch {}
        Add-LogLine ("[wizard error] " + $where + ": " + (OneLine $err.Exception.Message))
    }
    function Read-Whole([string]$path) {
        if (-not (Test-Path $path)) { return "" }
        try {
            $fs = [System.IO.File]::Open($path, "Open", "Read", "ReadWrite")
            try { $sr = New-Object System.IO.StreamReader($fs, [System.Text.Encoding]::UTF8); return $sr.ReadToEnd() } finally { $fs.Dispose() }
        } catch { return ("(could not read " + $path + ": " + $_.Exception.Message + ")") }
    }
    function Get-Report {
        $sb = New-Object System.Text.StringBuilder
        [void]$sb.AppendLine("Job Hunter Lite setup problem")
        [void]$sb.AppendLine($script:failWhat); [void]$sb.AppendLine($script:failWhy); [void]$sb.AppendLine($script:failFix)
        [void]$sb.AppendLine("")
        $stepTxt = if ($script:current -gt 0) { [string]$script:current + " (" + $StepTitles[$script:current - 1] + ")" } else { "none" }
        try { [void]$sb.AppendLine(("Version {0}, Windows {1}, PowerShell {2}, exit code {3}, last step {4}" -f $version, [Environment]::OSVersion.Version, $PSVersionTable.PSVersion, $script:exitCode, $stepTxt)) } catch {}
        [void]$sb.AppendLine(""); [void]$sb.AppendLine("--- setup log ---"); [void]$sb.AppendLine((Read-Whole $Log))
        if ($script:errText) { [void]$sb.AppendLine("--- error output ---"); [void]$sb.AppendLine($script:errText) }
        $we = Read-Whole $WizErr
        if ($we) { [void]$sb.AppendLine("--- setup window errors ---"); [void]$sb.AppendLine($we) }
        return $sb.ToString()
    }

    function Refresh-Steps {
        $done = 0
        for ($i = 0; $i -lt 7; $i++) {
            switch ($script:stepState[$i]) {
                "done"    { $stepCards[$i].BackColor = $cardDone; $stepIcons[$i].Text = [string][char]0x2713; $stepIcons[$i].ForeColor = $jfTick; $stepLabels[$i].ForeColor = $jfNavy; $stepLabels[$i].Font = $font; $done++ }
                "running" { $stepCards[$i].BackColor = $cardDone; $stepIcons[$i].Text = [string][char]0x25B6; $stepIcons[$i].ForeColor = $jfTick; $stepLabels[$i].ForeColor = $jfNavy; $stepLabels[$i].Font = $fontBold }
                "failed"  { $stepCards[$i].BackColor = $cardFail; $stepIcons[$i].Text = [string][char]0x2717; $stepIcons[$i].ForeColor = $jfBad; $stepLabels[$i].ForeColor = $jfBad; $stepLabels[$i].Font = $fontBold }
                default   { $stepCards[$i].BackColor = $cardBg; $stepIcons[$i].Text = [string][char]0x25CB; $stepIcons[$i].ForeColor = $jfMuted; $stepLabels[$i].ForeColor = $jfMuted; $stepLabels[$i].Font = $font }
            }
        }
        $extra = if ($script:current -gt 0 -and $script:stepState[$script:current - 1] -eq "running") { 0.5 } else { 0 }
        $bar.Value = [int][math]::Min(100, [math]::Round(($done + $extra) * 100 / 7))
    }

    function Show-State([string]$s) {
        $script:state = $s
        $pWelcome.Visible = ($s -eq "welcome")
        $pProgress.Visible = ($s -eq "running")
        $pResult.Visible = ($s -eq "done" -or $s -eq "failed")
        $chkDetails.Visible = ($s -eq "running")
        $btnA.Visible = $true; $btnB.Visible = $true; $btnC.Visible = $false
        switch ($s) {
            "welcome" { $btnA.Text = $(if ($installed) { "Check and open" } else { "Install" }); $btnB.Text = "Cancel"; $form.AcceptButton = $btnA }
            "running" { $btnA.Visible = $false; $btnB.Text = "Cancel" }
            "done"    { $btnA.Visible = $false; $btnB.Text = "Close"; $form.AcceptButton = $btnB }
            "failed"  { $btnA.Text = "Try again"; $btnB.Text = "Close"; $btnC.Text = "Copy details"; $btnC.Visible = $true }
        }
    }

    function Add-Detail([string]$line) {
        [void]$script:allText.AppendLine($line)
        $txtLog.AppendText($line + "`r`n")
    }

    function Handle-Line([string]$msg) {
        if ($msg -match '^\[(\d)/7\]\s+(.*)$') {
            $n = [int]$matches[1]
            for ($k = 0; $k -lt $n - 1; $k++) { if ($script:stepState[$k] -ne "done") { $script:stepState[$k] = "done" } }
            $script:stepState[$n - 1] = "running"; $script:current = $n
            $lblDetail.Text = $matches[2]; $lblDetail.ForeColor = $white
        } elseif ($msg -match '^\[ok\]\s+(.*)$') {
            if ($script:current -gt 0) { $script:stepState[$script:current - 1] = "done" }
            $lblDetail.Text = $matches[1]; $lblDetail.ForeColor = $green
        } elseif ($msg -match '^\[FAILED\]\s+(.*)$') {
            $parts = $matches[1] -split ' \| ', 3
            $script:failWhat = $parts[0]
            if ($parts.Count -gt 1) { $script:failWhy = $parts[1] }
            if ($parts.Count -gt 2) { $script:failFix = $parts[2] }
            if ($script:current -gt 0) { $script:stepState[$script:current - 1] = "failed" }
        } elseif ($msg -match '^\s{2,}\S') {
            $lblDetail.Text = $msg.Trim() + "  Please keep this window open: nothing is frozen."; $lblDetail.ForeColor = $bronze
        } else { return }
        Add-Detail $msg
    }

    function Read-Log {
        if (-not (Test-Path $Log)) { return }
        try { $fs = [System.IO.File]::Open($Log, "Open", "Read", "ReadWrite") } catch { return }
        try {
            if ($fs.Length -lt $script:pos) { $script:pos = 0 }
            $n = [int]($fs.Length - $script:pos)
            if ($n -le 0) { return }
            $fs.Position = $script:pos
            $bytes = New-Object byte[] $n
            $got = $fs.Read($bytes, 0, $n)
        } finally { $fs.Dispose() }
        $last = [Array]::LastIndexOf($bytes, [byte]10, $got - 1)       # only whole lines
        if ($last -lt 0) { return }
        $script:pos += ($last + 1)
        $text = [System.Text.Encoding]::UTF8.GetString($bytes, 0, $last + 1).TrimStart([char]0xFEFF)
        foreach ($raw in ($text -split "`r?`n")) {
            if ($raw -match '^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}  (.*)$') { Handle-Line $matches[1] }
        }
    }

    function Stop-Child {
        if ($script:proc -and -not $script:proc.HasExited) { & taskkill.exe /PID $script:proc.Id /T /F 2>&1 | Out-Null }
    }

    function Finish-Done {
        $lblResTitle.Text = "Job Hunter Lite is ready"; $lblResTitle.ForeColor = $green
        $lblResBody.Text = "Job Hunter Lite is opening in your web browser, on its Settings page.`r`n`r`nNext time, use the Job Hunter Lite icon on your desktop or in the Start menu.`r`n`r`nYou can now delete the zip file and the extracted folder."
        $lblResFix.Text = ""
        Show-State "done"
    }

    function Finish-Failed {
        if (-not $script:failWhat) {
            # the installer ended without telling us why: it was stopped from outside, or it crashed before its own error handler
            $stepTxt = if ($script:current -gt 0) { " during step " + $script:current + " (" + $StepTitles[$script:current - 1] + ")" } else { "" }
            $first = if ($script:errText) { " Error: " + (OneLine ($script:errText -split "`r?`n" | Where-Object { $_.Trim() } | Select-Object -First 1)) } else { "" }
            $script:failWhat = "Setup stopped unexpectedly."
            $script:failWhy = "The setup program closed" + $stepTxt + " before it finished (exit code " + $script:exitCode + ")." + $first + " Antivirus software can stop it like this."
            $script:failFix = "Click Try again: setup carries on where it stopped. If it happens again, click Copy details and email them to contact@job-fairai.com"
            Add-LogLine ("[wizard] the installer ended with exit code " + $script:exitCode + $stepTxt + " without logging a reason")
        }
        if ($script:errText) { foreach ($l in ($script:errText -split "`r?`n" | Where-Object { $_.Trim() } | Select-Object -First 20)) { Add-LogLine ("[stderr] " + $l) } }
        try { [System.IO.File]::WriteAllText((Join-Path $Source "setup-report.txt"), (Get-Report), [System.Text.Encoding]::UTF8) } catch {}
        $lblResTitle.Text = "Setup stopped"; $lblResTitle.ForeColor = $red
        $lblResBody.Text = $script:failWhat + "`r`n`r`n" + $script:failWhy
        $lblResFix.Text = $(if ($script:failFix) { "What to do:  " + $script:failFix } else { "" })
        Show-State "failed"
    }

    function Start-Install {
        for ($i = 0; $i -lt 7; $i++) { $script:stepState[$i] = "pending" }
        $script:current = 0; $script:pos = 0; $script:failWhat = ""; $script:failWhy = ""; $script:failFix = ""
        $script:errTask = $null; $script:exitCode = $null; $script:errText = ""
        $script:allText.Clear() | Out-Null; $txtLog.Clear()
        $lblDetail.Text = "Starting..."; $lblDetail.ForeColor = $white
        Remove-Item $Log -Force -ErrorAction SilentlyContinue
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = $PsExe
        $psi.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$InstallScript`" -Source `"$Source`""
        $psi.UseShellExecute = $false; $psi.CreateNoWindow = $true
        $psi.RedirectStandardError = $true          # errors PowerShell itself prints (a script that cannot even start) are kept
        $script:t0 = Get-Date
        Refresh-Steps
        Show-State "running"
        try {
            $script:proc = [System.Diagnostics.Process]::Start($psi)
            $script:errTask = $script:proc.StandardError.ReadToEndAsync()   # read in the background: a full pipe never blocks setup
        } catch {
            Write-WizardError "starting the installer" $_
            $script:failWhat = "Setup could not start."
            $script:failWhy = OneLine $_.Exception.Message
            $script:failFix = "An antivirus may be blocking PowerShell: allow this folder, then start again. If it happens again, click Copy details and email them to contact@job-fairai.com"
            Finish-Failed; return
        }
        $timer.Start()
    }

    $timer = New-Object System.Windows.Forms.Timer
    $timer.Interval = 400
    $timer.Add_Tick({
        try {
            Read-Log
            Refresh-Steps
            $el = (Get-Date) - $script:t0
            $lblElapsed.Text = "Time so far: " + $el.ToString("m\:ss") + "   -   usually 5 to 10 minutes in total the first time."
            if ($script:proc -and $script:proc.HasExited) {
                $timer.Stop()
                Start-Sleep -Milliseconds 300
                Read-Log
                $script:exitCode = $script:proc.ExitCode
                try { if ($script:errTask -and $script:errTask.Wait(2000)) { $script:errText = $script:errTask.Result } } catch {}
                if ($script:exitCode -eq 0) {
                    for ($i = 0; $i -lt 7; $i++) { $script:stepState[$i] = "done" }
                    Refresh-Steps
                    Finish-Done
                } else { Refresh-Steps; Finish-Failed }
            }
        } catch {
            $timer.Stop()
            Write-WizardError "setup window" $_
            if (-not $script:failWhat) {
                $script:failWhat = "The setup window hit a problem."
                $script:failWhy = OneLine $_.Exception.Message
                $script:failFix = "Close this window and start again. If it happens again, click Copy details and email them to contact@job-fairai.com"
            }
            try { Stop-Child } catch {}
            try { Finish-Failed } catch {}
        }
    })

    $chkDetails.Add_CheckedChanged({
        if ($chkDetails.Checked) { $form.ClientSize = New-Object System.Drawing.Size(620, 610); $txtLog.Visible = $true }
        else { $txtLog.Visible = $false; $form.ClientSize = New-Object System.Drawing.Size(620, 470) }
    })
    $btnA.Add_Click({ try { if ($script:state -eq "welcome" -or $script:state -eq "failed") { Start-Install } } catch { Write-WizardError "Install button" $_ } })
    $btnB.Add_Click({ $form.Close() })
    $btnC.Add_Click({
        $t = Get-Report      # the WHOLE setup log, the error output and this window's errors, not only the lines shown here
        try { [System.Windows.Forms.Clipboard]::SetText($t); $btnC.Text = "Copied" } catch { Write-WizardError "Copy details" $_ }
    })
    $form.Add_FormClosing({
        param($sender, $e)
        if ($script:state -eq "running" -and $script:proc -and -not $script:proc.HasExited) {
            $r = [System.Windows.Forms.MessageBox]::Show("Setup is still running. Stop it?`r`n`r`nYou can start it again later and it carries on where it stopped.", "Job Hunter Lite setup", "YesNo", "Question")
            if ($r -ne "Yes") { $e.Cancel = $true; return }
            $timer.Stop(); Stop-Child
        }
    })
    $form.Add_Shown({ $form.TopMost = $true; $form.Activate(); $form.TopMost = $false })

    Refresh-Steps
    Show-State "welcome"
    [void]$form.ShowDialog()
    exit 0
} catch {
    # the window itself failed: fall back to the plain console installer so the client is never stuck
    try { ("{0}  {1}`r`n{2}" -f (Get-Date), $_.Exception.Message, $_.ScriptStackTrace) | Set-Content -Path (Join-Path $env:TEMP "JobHunterLite-wizard-error.txt") -Encoding UTF8 } catch {}
    try { Start-Process -FilePath $PsExe -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$InstallScript`" -Source `"$Source`"" } catch {}
    exit 1
}
