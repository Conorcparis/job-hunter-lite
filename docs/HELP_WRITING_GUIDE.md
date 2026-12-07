# Job Hunter Lite Help: how the articles are written

One Markdown file per article in `web/help/`. They feed the in-app **Help me** panel (`web/help.js`, served by
`/api/help` from `pipeline/helpdocs.py`). Adapted from the full version's guide for Lite 2.0.

`pipeline/helpdocs.py` skips a file it cannot read. Check every rule below by hand until Lite has its own help test.

## File format

```
---
id: daily-score
title: What the score means
shelf: daily
order: 30
screens: digest, job
summary: The 0 to 10 score, how it is made, and why 6.0 is the bar.
keywords: score, 6.0, bar, freshness, unverified
---
Body in Markdown.
```

- Allowed fields only: `id`, `title`, `shelf`, `order`, `screens`, `summary`, `keywords`, `audience`, `needs`, `beta`.
  Any other line makes the file unreadable.
- `id` = the file name without `.md`. Lower case, words joined by `-`.
- `shelf`: one of `start`, `daily`, `apply`, `docs`, `ai`, `data`, `stuck`, `ref`.
- `order`: position on its shelf (10, 20, 30...).
- `screens`: the screens where the article is offered under "On this screen". The hash names: `digest` (the Daily job
  search screen), `job`, `tracker`, `history`, `pipeline`, `companies`, `setup` (Settings), `focus`, `track` (a saved
  search tab), `build` (Document creation), `master`. Optional.
- `summary`: one sentence, shown in lists and search results. Under 200 characters.
- `keywords`: extra words people might search with (synonyms, French words, messages). Optional.
- `audience`, `needs`: not used in Lite (it has no owner-only articles). Leave them out.
- `beta: yes` puts a "Beta" tag on the article. Optional.

## Markdown you may use (the panel's renderer knows only this)

- `## Heading` and `### Heading` (no `#` titles: the title comes from the front matter).
- Paragraphs, `- ` bullet lists, `1. ` numbered lists (one level only).
- `**bold**` for on-screen labels, exactly as the app shows them. `` `code` `` for file names, keys and messages.
- Links: `[text](#help:other-id)` to another article (the id must exist), `[text](#/setup)` to a screen,
  `[text](https://...)` to the web.
- Callouts: a line starting `> ` is a note box. Start it with `**Note:**`, `**Tip:**`, `**Warning:**`, `**Beta:**` or
  `**To fill in:**` (a gap only the publisher can fill).
- Simple tables: `| a | b |` rows with a `|---|---|` line under the header.

## House style

- Plain English, short sentences, "you". No em dashes. No emoji.
- No personal names or e-mail addresses. Say "support".
- Describe Lite 2.0 as it is on the person's own computer. If an on-screen message is wrong, quote it, then say what is
  really true and what to do.
- Lite is a different product from the full version. Never describe a full-version feature Lite lacks (Enrich,
  Postmaster, licences, Job Fair features: those are on Job Fair AI, https://job-fairai.com). When unsure whether Lite
  does something, leave it out.
- Never invent a number, label or behaviour: check the code (`web/app.html`, `web/career.js`, `pipeline/*.py`,
  `workflows/daily_jobs.py`).

## Article shapes

- **How-to:** one-line answer first, then numbered steps, then "What happens next" or "Good to know".
- **Concept:** what it is, why it matters to you, an example, then links.
- **Help, I'm stuck:** `## What you see` (the exact message), `## Why it happens`, `## How to fix it` (numbered),
  then a last line linking [Ask for help](#help:ref-ask-for-help).

## Article list (ids are fixed: link to them freely)

`web/help.js` uses `start-how-it-works`, `daily-score`, `ai-choose`, `docs-create`, `stuck-few-jobs`,
`stuck-check-skipped`, `stuck-not-reachable`, `stuck-setup-stopped`, `ref-ask-for-help`, `ref-whats-new` and
`ref-shortcuts` by name: never rename them.

| Shelf | ids |
|---|---|
| start | start-how-it-works, start-install-windows, start-install-mac-linux, start-upload-cv, start-profile-approval, start-where-you-search, start-first-search |
| daily | daily-digest, daily-how-search-works, daily-score, daily-focus, daily-source-checks, daily-adzuna, daily-france-travail, daily-companies, daily-search-tabs |
| apply | apply-job-detail, apply-tracker |
| docs | docs-master-cv, docs-create, docs-checks |
| ai | ai-choose, ai-no-ai, ai-openrouter-jev, ai-local-model, ai-claude-plan, ai-connect-app, ai-skills |
| data | data-what-stored, data-who-sees, data-backup-remove |
| stuck | stuck-few-jobs, stuck-check-skipped, stuck-not-reachable, stuck-setup-stopped |
| ref | ref-ask-for-help, ref-whats-new, ref-shortcuts, ref-glossary, ref-faq |
