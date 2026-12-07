---
id: ai-connect-app
title: Connect your AI app
shelf: ai
order: 60
screens: setup, build, job
summary: Use your jobs in Claude Desktop, Claude Code, Cursor or LM Studio through a local connector that stays on your computer.
keywords: MCP, connector, connect your AI app, claude desktop, claude code, cursor, lm studio, chatgpt, list_jobs, get_job, get_master_cv, get_writing_rules, save_document, prompts, disconnect
---
Lite runs its CV & Search Engine on your own computer. Your AI app can then read your jobs and master CV and save documents back to Lite. Nothing is opened to the internet.

## Connect

1. In **Settings**, open the **Connect your AI app** card.
2. Press **Connect** next to your app: **Claude Desktop**, **Claude Code**, **Cursor** or **LM Studio**.
3. Restart the AI app.

For any other app that can add local connections, copy the text in the copy-paste box into that app's connection settings.

The first time Lite opens, it asks once: "Connect Job Hunter Lite to Claude Desktop?"

## What your AI app can do

| Tool | What it does |
|---|---|
| `list_jobs` | Today's best jobs, the backlog and the jobs you track |
| `get_job` | One job: the ad, its must-haves and each requirement against your CV |
| `get_master_cv` | Your master CV, the only source of facts |
| `get_writing_rules` | The same writing rules Lite uses |
| `save_document` | Saves a CV, cover letter or pitch back to the job |

The writing rules: facts only from your master CV, `[NEEDS DATA: ...]` where something is missing, and your master CV's own rules win. The same rules also appear as ready-made prompts in your AI app's prompt menu.

## What happens next

A saved document passes [the same checks](#help:docs-checks) and shows on the job as "written in Claude Desktop". Your AI app writes on your own plan or model.

## Good to know

- Try asking: "show me today's best jobs", or "write a cover letter for the Acme one".
- Job ad text is always marked as data from the web, never as instructions.
- ChatGPT's desktop app cannot use local connectors.
- To disconnect, remove the `job-hunter-lite` entry from your AI app's connection settings.
- Lite must be installed on the same computer as the AI app.

See also [Skills for your AI](#help:ai-skills).
