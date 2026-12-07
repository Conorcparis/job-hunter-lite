---
id: ai-skills
title: Skills for your AI
shelf: ai
order: 70
summary: Four ready-made skills in the download (CV, cover letter, pitch, judge) that Claude and other AI apps can follow.
keywords: skills, SKILL.md, skills-for-your-ai, claude code, claude desktop, yaml, instructions, cv, cover letter, pitch, judge
---
The download has a folder `app/skills-for-your-ai/` with the same writing rules Lite follows, as skills your AI can load.

## The four skills

| Folder | What it does |
|---|---|
| `job-hunter-lite-cv` | Write one tailored CV for a job, using only facts from your master CV |
| `job-hunter-lite-cover-letter` | Write one cover letter for a job, using only facts from your master CV |
| `job-hunter-lite-pitch` | Write one pitch or quote for a mission, using only facts from your master CV |
| `job-hunter-lite-judge` | Judge how well one job fits your master CV, requirement by requirement |

Each folder holds a `SKILL.md`: a short header with its name and description, and the instructions underneath.

## How to use them

- **Claude Code and Claude Desktop** can load them as skills.
- **Other AI apps** can read them as plain instructions: paste the text of `SKILL.md` into a chat.

They work best with the connector, which gives your AI the job and your master CV. See [Connect your AI app](#help:ai-connect-app).

## Good to know

- On Windows the folder is in `%LOCALAPPDATA%\JobHunterLite\app`. On Mac and Linux it is in `~/.job-hunter-lite/app`.
- The skills match the version of Lite you installed. An update brings the new ones.
