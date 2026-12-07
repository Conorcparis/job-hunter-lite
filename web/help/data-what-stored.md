---
id: data-what-stored
title: What is stored, and where
shelf: data
order: 10
screens: setup, pipeline
summary: Everything stays in one folder on your computer: your CV, settings, keys, jobs and documents.
keywords: data, storage, folder, where, localappdata, cv folder, .env, keys, database, memory.db, outputs, clean up, privacy
---
Everything Job Hunter Lite keeps is in one folder on your computer.

| Computer | Folder |
|---|---|
| Windows | `%LOCALAPPDATA%\JobHunterLite\app` |
| Mac and Linux | `~/.job-hunter-lite/app` |

## Inside it

| Folder or file | What it holds |
|---|---|
| `cv` | Your uploaded CV and every version of your master CV |
| `.as` | Your jobs, statuses, notes, settings and run history |
| `.env` | Your keys (OpenRouter, Adzuna, France Travail) |
| `outputs` | The documents you made |

## Good to know

- Keys are only ever written to `.env`, on this computer.
- Old set-aside jobs are tidied once a week: slimmed, then deleted after 60 days. Your applications, daily job search and backlog are never touched. See **Storage & clean-up** on the **Pipeline** tab, and **Clean up now**.
- Updating or repairing Lite keeps all of this.

See also [Who sees your data](#help:data-who-sees) and [Back up or remove your data](#help:data-backup-remove).
