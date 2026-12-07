# Removes Job Hunter Lite from this computer: the shortcuts and the install folder (including your
# master CV, documents and job history). Asks first. Keep this file ASCII-only (Windows PowerShell 5.1).
$JH = Split-Path -Parent $PSScriptRoot
Write-Host ""
Write-Host "  Uninstall Job Hunter Lite" -ForegroundColor Cyan
Write-Host ("  This removes " + $JH + " including your master CV, your documents and your job history.") -ForegroundColor Yellow
Write-Host "  To keep a copy, first copy the folders app\cv and app\outputs somewhere else." -ForegroundColor Yellow
$a = Read-Host "  Type DELETE to remove Job Hunter Lite, or press Enter to cancel"
if ($a -ne "DELETE") { Write-Host "  Cancelled. Nothing was removed."; Start-Sleep 3; exit 0 }

Get-Process pythonw, python -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($JH, [StringComparison]::OrdinalIgnoreCase) } | Stop-Process -Force -ErrorAction SilentlyContinue
Remove-Item (Join-Path ([Environment]::GetFolderPath("Desktop")) "Job Hunter Lite.lnk") -ErrorAction SilentlyContinue
Remove-Item -Recurse (Join-Path ([Environment]::GetFolderPath("Programs")) "Job Hunter Lite") -ErrorAction SilentlyContinue
Start-Sleep 2
Set-Location $env:TEMP
Remove-Item -Recurse -Force $JH -ErrorAction SilentlyContinue
if (Test-Path $JH) { Write-Host ("  Some files are still in use. Restart the computer and delete " + $JH + " by hand.") -ForegroundColor Yellow }
else { Write-Host "  Job Hunter Lite was removed. Your OpenRouter and other keys are still active on those services' own websites." -ForegroundColor Green }
Start-Sleep 5
