---
id: stuck-check-skipped
title: A source check says off or not working
shelf: stuck
order: 20
screens: pipeline, setup
summary: A check under Source checks is off or not working. Press Turn on or Fix in Settings, then check again.
keywords: off, skipped, not working, failed, check sources, turn on, fix in settings, credentials rejected, not subscribed, does not cover country, built-in browser could not start, firecrawl not needed
---
## What you see

On **Pipeline**, under **Source checks** (or on a card in **Settings**), a check shows **off** or **not working**, with a **Turn on** or **Fix in Settings** button.

## Why it happens

- **off**: it is not set up yet: no key, or no AI chosen. Nothing is broken, and your search still runs with what works.
- **not working**: it is set up but the test failed. The reason is shown under it, for example `credentials rejected` or `does not cover country`.
- **Firecrawl** always says **not needed** unless you set it up. That is normal: the built-in browser already reads pages.

## How to fix it

1. Press **Turn on** or **Fix in Settings**. It opens the right Settings card.
2. Follow the card (see the table below).
3. On **Pipeline**, press **Check sources** to test again.

| Check | What to do |
|---|---|
| **Jev quick screen** | Add an OpenRouter key. See [OpenRouter and Jev](#help:ai-openrouter-jev) |
| **AI for judging and writing** | Choose an AI. See [Choose your AI](#help:ai-choose) |
| **France Travail** | See [Connect France Travail](#help:daily-france-travail) |
| **Adzuna** | See [Connect Adzuna](#help:daily-adzuna) |

## If it still fails

- `credentials rejected`: paste the key or id again, without spaces, and connect again.
- `key refused, or the app is not subscribed to Offres d'emploi v2` (France Travail): subscribe your app to **Offres d'emploi v2**.
- `Adzuna does not cover country`: Adzuna has no jobs for your country. Use the other sources.
- **Built-in browser** not working: run **Repair Job Hunter Lite** (Windows) or the installer again (Mac and Linux). An antivirus may be blocking the browser: allow the Job Hunter Lite folder.

[Ask for help](#help:ref-ask-for-help)
