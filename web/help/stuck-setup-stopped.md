---
id: stuck-setup-stopped
title: Setup stopped
shelf: stuck
order: 40
summary: The Windows setup window says Setup stopped. Read What to do, fix it, then press Try again: it resumes safely.
keywords: setup stopped, install failed, installer, try again, copy details, not enough disk space, cannot reach, inside the zip, packages could not be installed, built-in browser could not be downloaded, antivirus, proxy, firewall
---
## What you see

The **Job Hunter Lite setup** window turns red and says **Setup stopped**, with what went wrong, why, and **What to do:**. The step that failed shows a cross.

## Why it happens, and what to do

| Message | What to do |
|---|---|
| `Job Hunter Lite is being run from inside the zip file.` | Close the window. Right-click the zip, **Extract All...**, then double-click "Start Job Hunter Lite.bat" in the extracted folder |
| `Some Job Hunter Lite files are missing next to this launcher.` | Extract the whole zip again and run the launcher from the extracted folder |
| `This Windows version is too old.` or `This is a 32-bit Windows.` | Lite needs 64-bit Windows 10 or 11 |
| `Not enough free disk space.` | Free up space (empty the Recycle Bin, remove large downloads) and start again |
| `Could not copy the app files.` | Close Job Hunter Lite's browser tab, then start again. An antivirus can block this: allow the folder |
| `Cannot reach ...` | Check the internet connection. On a work network, a firewall or proxy may block it: try from home |
| `Python could not be installed.` or `The packages could not be installed.` | Check the internet connection and start again. It resumes where it stopped |
| `The built-in browser could not be downloaded.` | Check the internet connection. A work firewall may block it |
| `The self-test failed: the built-in browser could not open a web page.` | Start again once. If it still fails, an antivirus may be blocking the browser: allow the Job Hunter Lite folder |

## How to fix it

1. Do what **What to do:** says.
2. Press **Try again**. The steps already done are quick the second time.
3. If it stops again, press **Copy details** and paste them into your question. **Show technical details** shows them in the window.

> **Note:** A slow step is not a stopped one. While it works, the window says "Please keep this window open: nothing is frozen."

[Ask for help](#help:ref-ask-for-help)
