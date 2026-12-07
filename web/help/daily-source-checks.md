---
id: daily-source-checks
title: Source checks, and how to turn each one on
shelf: daily
order: 50
screens: pipeline, setup, sources
summary: What each check means (Built-in browser, Firecrawl, Jev, AI, France Travail, Adzuna) and how to switch it on.
keywords: source checks, check sources, on, off, not working, not needed, turn on, fix in settings, built-in browser, firecrawl, jev, AI, france travail, adzuna
---
**Source checks** tests each source and helper live. It is on the **Pipeline** tab, and each check also shows in its own card in **Settings**. Press **Check sources** on **Pipeline** to run them again. They also run once by themselves after you approve your profile.

To choose which job sites are searched, use **Add sources** on **Pipeline**. See [Pick your job sites](#help:start-pick-job-sites).

## What the labels mean

| Label | Meaning |
|---|---|
| **on** | It works and is used |
| **off** | Not set up yet. Nothing is broken |
| **not working** | Set up, but the test failed. The reason is shown under it |
| **not needed** | Firecrawl only: the built-in browser already does its job |

An **off** check has a **Turn on** button, and a **not working** one has **Fix in Settings**. Both open the right Settings card.

## Each check

| Check | How to turn it on |
|---|---|
| **Built-in browser** | Nothing to set up. It reads job sites and careers pages on this computer |
| **Firecrawl** | Not needed. The built-in browser already reads pages |
| **Jev quick screen** | Add an OpenRouter key in Settings. See [OpenRouter and Jev](#help:ai-openrouter-jev) |
| **AI for judging and writing** | Choose an AI in Settings: a model on this computer (Ollama or LM Studio, free), OpenRouter (your key), or your Claude plan. See [Choose your AI](#help:ai-choose) |
| **France Travail** (France only, free) | Create an app on francetravail.io, then connect it in Settings. See [France Travail](#help:daily-france-travail) |
| **Adzuna** (free, 19 countries) | Get a key at developer.adzuna.com, then connect it in Settings. See [Adzuna](#help:daily-adzuna) |

## Good to know

- France Travail and Adzuna are switched on when their check passes, and switched off if it fails.
- An **off** check does not stop your search. Lite uses what works.

A check that stays off or not working: see [A source check says off or not working](#help:stuck-check-skipped).
