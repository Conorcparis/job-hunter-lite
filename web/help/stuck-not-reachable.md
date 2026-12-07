---
id: stuck-not-reachable
title: Could not reach the local server
shelf: stuck
order: 30
summary: The page says it could not reach the local server. Job Hunter Lite has stopped: start it again from its icon.
keywords: could not reach the local server, is job hunter lite still running, not reachable, did not start, app.log, blank page, offline, server stopped, restart
---
## What you see

`Could not reach the local server (...). Is Job Hunter Lite still running?`

Or, when you start Lite, a box that says `Job Hunter Lite did not start.` with the last lines of `.as/app.log`.

## Why it happens

Job Hunter Lite runs a small server on your own computer, and the page in your browser talks to it. The message means that server is not running: the computer restarted or went to sleep, or Lite was closed.

## How to fix it

1. Close this browser tab.
2. Start Job Hunter Lite again: the **Job Hunter Lite** icon on your desktop or in the Start menu (Windows), **Job Hunter Lite.command** on your Desktop (Mac), or `~/.job-hunter-lite/start.sh` (Linux).
3. It opens in a new tab. Your data is all there.

## If it says "Job Hunter Lite did not start."

1. Run **Repair Job Hunter Lite** from the Start menu (Windows), or the installer again (Mac and Linux). It keeps your data.
2. Start Lite again.
3. If it still fails, copy the lines shown in the box and send them with your question.

[Ask for help](#help:ref-ask-for-help)
