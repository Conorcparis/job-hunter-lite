---
id: start-install-mac-linux
title: Install on Mac and Linux
shelf: start
order: 30
summary: On a Mac, double-click Install Job Hunter Lite.command. On Linux, run ./install.sh.
keywords: install, mac, macos, linux, command, install.sh, unidentified developer, terminal, uv, start.sh
---
On a Mac, unpack the download and double-click **Install Job Hunter Lite.command**. On Linux, run `./install.sh`.

## On a Mac

1. Unpack the download (double-click it).
2. In the unpacked folder, double-click **Install Job Hunter Lite.command**. No terminal is needed.
3. If macOS says it is from an unidentified developer: right-click the file, choose **Open**, then **Open** again.
4. Job Hunter Lite installs and opens in your browser on its **Settings** page.

Start it later with **Job Hunter Lite.command** on your Desktop.

## On Linux

1. Unpack the download: `tar -xzf JobHunterLite-*-mac-linux.tar.gz`
2. Run the installer: `cd job-hunter-lite && ./install.sh`
3. If `uv` (a small free tool that installs Python) is missing, the installer offers to install it first.
4. Job Hunter Lite opens in your browser on its **Settings** page.

Start it later from your app menu, or with `~/.job-hunter-lite/start.sh`.

## What you need

- macOS 13 or newer, or a recent 64-bit Linux.
- About 2.5 GB free while installing.
- Internet for the first start: about 500 MB (a private Python, its packages and a browser that reads job sites).
- No key and no account.

## Good to know

- Everything is installed in `~/.job-hunter-lite`.
- To update or repair, run the installer again from a newer download. Your CV, settings and job history are kept.
- On Linux, if the browser step fails, run once: `sudo ~/.job-hunter-lite/venv/bin/python -m playwright install-deps chromium`

To remove it, see [Back up or remove your data](#help:data-backup-remove).
