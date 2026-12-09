@echo off
rem Job Hunter Lite for Windows: opens the setup window (checks this computer, installs what is missing the first time, then opens the app).
rem Copyright (c) 2026 Conor Corcoran (HI AI Design). Apache License 2.0: see app\LICENSE.
setlocal
cd /d "%~dp0"
if not exist "%~dp0setup\wizard.ps1" goto notextracted
if not exist "%~dp0setup\install.ps1" goto notextracted
rem 2.0.7: Windows 11 opens PowerShell in Windows Terminal, which ignores -WindowStyle Hidden (a black window stayed open).
rem conhost --headless runs it with no console window at all; older Windows without it falls back to the hidden window.
rem No ( ) blocks here: a download folder named "... (1)" would break them.
if not exist "%SystemRoot%\System32\conhost.exe" goto nohead
start "" "%SystemRoot%\System32\conhost.exe" --headless powershell.exe -NoProfile -ExecutionPolicy Bypass -STA -WindowStyle Hidden -File "%~dp0setup\wizard.ps1" -Source "%~dp0."
exit /b 0

:nohead
start "" powershell.exe -NoProfile -ExecutionPolicy Bypass -STA -WindowStyle Hidden -File "%~dp0setup\wizard.ps1" -Source "%~dp0."
exit /b 0

:notextracted
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Add-Type -AssemblyName System.Windows.Forms; [void][System.Windows.Forms.MessageBox]::Show('Job Hunter Lite has not been unpacked yet.' + [Environment]::NewLine + [Environment]::NewLine + 'Close the zip window. Right-click the zip file, choose Extract All, click Extract, then open the extracted folder and double-click Start Job Hunter Lite again.', 'Job Hunter Lite', 'OK', 'Information')"
exit /b 1
