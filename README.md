# Job Hunter Lite

## Download

- **[Download for Windows](https://github.com/Conorcparis/job-hunter-lite/releases/download/v2.1.0-download/JobHunterLite-2.1.0-windows.zip)** (.zip, 15 MB)
- **[Download for Mac and Linux](https://github.com/Conorcparis/job-hunter-lite/releases/download/v2.1.0-download/JobHunterLite-2.1.0-mac-linux.tar.gz)** (.tar.gz, 0.5 MB)

Free. No email, no account.

**Start it:**

- **Windows:** right-click the download > Extract All, open the folder, then double-click **Start Job Hunter Lite.bat**.
  Windows may warn that the launcher is not code-signed: More info > Run anyway.
- **Mac:** double-click the download to unpack it, then double-click **Install Job Hunter Lite.command**.
- **Linux:** unpack it, then run `./install.sh` in the `job-hunter-lite` folder.

You need about 2.5 GB free while installing. The first start takes 5 to 10 minutes: it downloads the rest of what it needs.

**Watch the video: [Job Hunter Lite on YouTube](https://www.youtube.com/watch?v=5ZC7AWcLv9Y)**

A free, open-source job hunter that runs on your own computer. It finds jobs, scores every one against your master CV with
reasons you can check, tracks your applications, and writes tailored CVs and cover letters. It has its own window and an MCP
connector, so your own AI (Claude Desktop or a local model) can work with the same jobs.

Job Hunter Lite is made by [Job Fair AI](https://job-fairai.com/), the recruitment platform where candidates and recruiters
meet on quality, not volume. Use Lite on its own, free, for as long as you like; when you are ready, it creates your Job
Fair AI profile for you (below). Recruiters, Parles and matching are on the platform.

> Status: early. Works with no AI and no key; add a local model, OpenRouter or your Claude plan on the Settings page for
> judging and writing. See "Roadmap" below.

## What it does

| Free in Lite | The full version (EUR 49) and Job Fair AI |
| --- | --- |
| Job search from job-board APIs (Greenhouse, Lever, Ashby, SmartRecruiters, Recruitee, Workable, Adzuna, France Travail, remote boards, your own `inbox/` files) | Enrich: the full ad text for thin postings |
| A full score for every job: hard rules, a first screen, an AI judge whose every "met" is quoted from your CV, a final score with reasons | Email connector and recruiter inbox |
| Master CV in markdown, with your own standing rules | Recruiters: verified roles, matching, ATS score cards |
| A tailored CV and cover letter per job (Word), checked by a gate that blocks numbers not in your CV | Parles, messages, video calls |
| The Iceberg CV build: Scanner, fit gate, Iceberg CV Builder and Recruiter View loop | The full version: LinkedIn, Apec, Enrich, daily report, support |
| Application tracker (table and board) and an MCP connector | Ratings and the Fair Seal |

Your data stays in this folder. Nothing is sent anywhere unless you switch on a source or an AI provider that sends it.

## Create your Job Fair AI profile from Job Hunter Lite

Job Hunter Lite already knows your CV, your target roles and where you search. One click turns that into your Job Fair AI
profile, so you do not type it all again.

1. In Job Hunter Lite, open **Settings > Job Fair AI** and press **Create my Job Fair profile**.
2. Tick what goes in. Ticked for you: your name, email, city and LinkedIn; your summary; target roles; seniority and years;
   skills; languages; where you search; your master CV. Offered, not ticked: your latest CV for each job and your tracked
   jobs. Never included: AI keys, passwords, notes, cover letters, AI costs, skipped jobs or search history.
3. Lite saves one file, `job-fair-profile.json`, to your **Downloads** folder. **Nothing is sent from Lite.**
4. On [Job Fair AI](https://job-fairai.com), choose **Sign up with Job Hunter Lite** (or go straight to
   [app.job-fairai.com](https://app.job-fairai.com/login?mode=register&lite=1)) and pick the file. Your browser reads it,
   fills in the sign-up form and shows you a preview. Only **Sign up free** stores anything.

Your Job Fair AI profile shows recruiters your skills, right to work and location, never your name, photo or contact
details, until you both agree to a Parle. The file format is `job-hunter-lite/profile` version 1 (`pipeline/jfprofile.py`).


## Install

Get the file for your computer from [Download](#download) at the top of this page.

**Windows 10/11 (easiest):** download `JobHunterLite-<version>-windows.zip`, right-click > Extract All, open the folder and
double-click **Start Job Hunter Lite.bat**. A setup window installs everything into `%LOCALAPPDATA%\JobHunterLite` (Python
is in the download: the official python.org build, signed by the Python Software Foundation; the packages and the built-in
browser are about 450 MB the first time, 5 to 10 minutes, no admin rights) and opens the app. Then use the Job Hunter Lite icon on your desktop. Windows may warn that the launcher is not code-signed:
More info > Run anyway.

**macOS and Linux:** download `JobHunterLite-<version>-mac-linux.tar.gz`, then

```bash
tar -xzf JobHunterLite-*-mac-linux.tar.gz && cd job-hunter-lite && ./install.sh
```

It installs into `~/.job-hunter-lite` (it offers to install [uv](https://docs.astral.sh/uv) first if you do not have it)
and opens the app; start it later with `~/.job-hunter-lite/start.sh`.

Running the installer again repairs or updates Job Hunter Lite and keeps your CV, settings and job history.

**From source (developers):** Python 3.12 or 3.13.

```bash
git clone <this repo> job-hunter-lite && cd job-hunter-lite
pip install -r requirements.lock
python -m playwright install --only-shell chromium   # the built-in browser that reads careers pages
cp .env.example .env                                  # optional keys: OpenRouter (Jev + models), Adzuna, France Travail
python -m workflows.daily_jobs init
python -m workflows.daily_jobs selftest               # checks the browser on a local test page
```

Careers pages and job-board listing pages are read by a built-in browser ([Crawl4AI](https://github.com/unclecode/crawl4ai),
Apache-2.0) on your own computer. Firecrawl is optional (`FIRECRAWL_URL` or `FIRECRAWL_API_KEY`).

**Building the downloads:** `python tools/build_release.py --python-zip <python.3.12.10.nupkg from nuget.org>`
writes both files and their `.sha256` to `dist/`, from committed files only (it refuses to ship `.env`, databases, CVs or
anything that looks like personal data). They are published on this repo's
[Releases page](https://github.com/Conorcparis/job-hunter-lite/releases).

## First run

### 1. Upload your CV (in the app)

The app opens on **Settings** the first time, with **Start here: 1. Upload your CV**. Choose your CV (Word .docx, PDF, .txt or
.md; up to 10 MB). It is kept in `cv/uploads/` and becomes your master CV in `cv/`:
- a finished master CV (the builder format below, or the multi-section format of `examples/`) is saved as it is;
- an ordinary CV is turned into a master CV by your AI if you set one in Settings; with **no AI** it is saved as written and
  matching uses all of it (you can turn it into a full master later with the builder below).

Then **2. Check your profile, then approve it**: target roles (the job titles searched for), place, years, level, skills,
languages. With no AI they are read from your CV by plain rules, so check the roles. Then **3. Where you search** (country,
city, Find job sites, Switch on) and **4. Run now**. The same upload is on the Master CV tab (a new CV = the next version;
the old one is kept).

**With no AI and no key** (tested 29 Nov 2026 with a real CV, Paris): the search runs on Welcome to the Jungle (France; tick
it, it is not an official API) and the remote boards (Remote tab); every job is scored by the free screen, and the reason
quotes the lines of your CV that share words with the ad (overlap, not proof: the AI judge checks requirements one by one).
Adzuna and France Travail need a free key; employers' careers pages need an AI to suggest them, or add them yourself on
Target Companies.

### Your master CV by hand or on the command line (the Super CV)

Every score and every document is built only from your master CV. Other ways to make it:

- **In any AI chat (free):** open `web/master_cv_builder_prompt.md` (also a download button on the Master CV tab), paste it
  into Claude, ChatGPT, Gemini or any chat, answer the questions, type **SHOW MASTER**, and save the file it gives you in `cv/`
  as `master_cv_<your_name>_v1_0.md`.
- **From your documents:** `python -m workflows.daily_jobs build-master --docs my_cv.pdf linkedin.pdf --notes "hybrid, Lyon"`.
  It writes `cv/master_cv_<your_name>_v1_0.md` in the same format. Every `[ASK]` left is a question for you; answer it in the
  file or take the file into an AI chat with the builder. A rebuild writes the next version and never overwrites.

Part B of the master is your facts, Part C your rules (the builder's 14 starter rules plus your own). Fields still `[ASK]`,
non-claimable terms (B13), open questions (B15) and the changelog (B16) are never used as evidence.

### 2. Profile

```bash
python -m workflows.daily_jobs build-profile --cv cv/master_cv_<your_name>_v1_0.md
#   check profile_draft.json, correct it, then:
python -m workflows.daily_jobs approve-profile
```

### 3. Where to look

```bash
python -m workflows.daily_jobs set-place --country fr --city Lyon --radius-km 30     # add --no-remote if you want on-site only
python -m workflows.daily_jobs find-sources          # job sites for your country + employers for your CV, each checked
python -m workflows.daily_jobs find-sources --apply  # switch on what it found
```

The source finder:
- lists the job sites for your country, each said honestly: read automatically, read once you add a free key, or a link
  for you to check by hand (LinkedIn is always a link: Lite never scrapes it);
- asks your AI for employers in your area that hire your target roles at your level, then opens every careers page itself.
  Pages on a known job platform (Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee, Personio) are read
  through its public listing on every run, for free. Other careers pages go to **Target Companies**, read by the built-in
  browser when you check them. Addresses that don't load are dropped. Nothing is switched on until you `--apply`.

You can add your own employers on the Target Companies tab at any time (up to 25 careers pages).

**Adzuna** (a job search API for 19 countries): sign up free at https://developer.adzuna.com/signup, create an app, then

```bash
python -m workflows.daily_jobs connect-adzuna --app-id <id> --app-key <key>
```

It saves the key in `.env` on this computer, tests it live for your country, and switches Adzuna on if it passes.

### 4. Run

```bash
python -m workflows.daily_jobs run
python -m workflows.daily_jobs serve        # opens the app: digest, job detail, tracker, Build, Master CV, Target Companies
```

## Settings: which AI, and which functions

Open the app (`serve`) and go to **Settings**. Everything there is saved on this computer; keys go in `.env`, never in
`.as/config.json`.

**AI provider** (who judges the best jobs, reads careers pages and writes your CVs):

| Choice | Costs | Notes |
| --- | --- | --- |
| No AI (the default) | Free | Search, the free screen, scores, the tracker, Target Companies on job platforms, Claude Desktop through the connector |
| A model on this computer | Free | Ollama or LM Studio (any OpenAI-compatible server). "Find models" lists what it has. Smaller models judge and write less well |
| OpenRouter | Pay per use, your key | Any model on openrouter.ai; choose the judge and writing models and a daily spending limit |
| Your Claude plan | Your plan | Claude Code on this computer, headless; a calls-per-day guard |

**Functions** (each switch changes what runs, and is greyed out with the reason until what it needs is set up):

- **Jev quick screen** (your OpenRouter key, about 12 cents a day): TypeSafe's Jev screens every new job and checks each
  claim in your CVs. Off, or no key: the **free screen** estimates the same five answers with plain rules and keeps the best
  70% of each run. It is weaker on skills than Jev (see `pipeline/localscreen.py`). It also **learns from your Applied and
  Skipped clicks** (`pipeline/learner.py`), but only switches that on after 20 decisions, and only when a repeated 5-fold check
  on your own clicks shows it clearly beats the plain screen. Settings shows what it has learned and why it is or isn't used.
- **AI judge** (any AI): reads the best jobs against your master CV, every "met" quoted from your CV and checked. Off: jobs
  are scored by the screen alone and say so.
- **Careers pages** (any AI): employers' own pages read with the built-in browser. Pages on a job platform never need it.
- **CVs, cover letters and the Iceberg build** (any AI). Claude Desktop can still write through the connector.
- **Remote job boards**: a Remote tab.
- **Practise with a recruiter**: a button on each job that opens Job Fair AI. Nothing about the job is sent.

The same page sets **where you search**, runs the **job-site finder**, connects **Adzuna**, sends your jobs to your
**Job Fair AI Postmaster**, and **connects Claude Desktop** in one click (it adds Job Hunter Lite to Claude Desktop's settings file and keeps a dated backup of the old one).

You deal with TypeSafe's and OpenRouter's terms directly when you use your own key.

## Job Fair AI: your Postmaster and a recruiter

- **Practise with a recruiter:** a Job Fair AI card on each job opens Job Fair AI. Earn your fairness points there to unlock a
  10-minute trial interview with a human recruiter. Points are only earned on the platform.
- **Your Postmaster:** on Job Fair AI every member has a Postmaster, one board of every job they track. Create a connect code
  there (Postmaster > Settings > Connect Job Hunter Lite), paste it in Lite's Settings, preview, and click **Send to my
  Postmaster** (or run `python -m workflows.daily_jobs jobfair-send`). Lite sends your open jobs and your last 90 days of
  decisions: title, company, place, link, score, reason, status and the first 600 characters of the ad. Never your CV,
  profile, notes or keys, and never without your click. The format is in `docs/JOBFAIR_LINK.md`.
- **Testing in your own sandbox:** testers on Job Fair AI each have a sandbox. In Settings > Job Fair AI choose **My test
  sandbox**, paste its address and a connect code made in that sandbox. Lite then sends there, says so on every send, and
  forgets the code when you switch back to live, so test and live never mix.

## Use it from your AI app (MCP)

`daily_jobs_mcp.py` is a local stdio MCP server named `job-hunter-lite`. Claude Desktop, Claude Code, Cursor, LM Studio or
any MCP client on the same computer can read the jobs Lite found and scored, read your master CV, and save tailored CVs and
cover letters back to the job, checked by the same gate as the app. Your AI writes on your own plan or model.

**Connect:** in Lite, **Settings > Connect your AI app > Connect**, then restart the AI app. Or add it by hand:

```json
{ "mcpServers": { "job-hunter-lite": { "command": "python", "args": ["/path/to/job-hunter-lite/daily_jobs_mcp.py"] } } }
```

| Tool | What it does | Access |
| --- | --- | --- |
| `list_jobs` | Today's picks, backlog and tracked jobs, best score first; filter by status or text | Read |
| `get_job` | One job: the ad (marked untrusted), must-haves, each requirement against your CV with quotes | Read |
| `get_master_cv` | Your master CV: the only source of facts, plus your standing rules | Read |
| `get_writing_rules` | The rules Lite writes by, for a CV, cover letter, pitch or judge | Read |
| `save_document` | Checks a CV, letter or pitch, saves it on the job and renders the Word file | Write (local) |

Plus three prompts: `write_cv`, `write_cover_letter`, `write_pitch`.

The server does not search or score: run Lite's search first. It runs on your computer and opens no port. Its one
outbound call is Jev checking a saved document, only with your OpenRouter key. Saving never marks a job Applied unless
you turned that on.

Try: "Show me today's best jobs in Job Hunter Lite and explain the top three scores with the quotes from my CV", or
"Write a cover letter for the Example SaaS job and save it."

Full reference, with parameters, return values, examples and privacy details: **[docs/MCP.md](docs/MCP.md)**.

## Tests

All network calls are faked.

```bash
python tests/test_e2e.py
python tests/test_sources.py
python tests/test_career.py
python tests/test_tracker_docs.py
python tests/test_master_builder.py
python tests/test_finder.py
python tests/test_settings.py
python tests/test_learner.py
python tests/test_jobfair.py
```

## Known gaps

- The remote boards' region rule still means "open to someone in France" (pipeline/remote_boards.py `region_ok`).
- The free screen is plain rules: good on wrong function, weaker on skills. Measured on 907 real jobs against Jev (27 Nov
  2026): rank agreement 0.11, same keep/drop 92%, wrong function AUC 0.78, skills 0.42. A small multilingual embedding model
  was tried for skills and field and did not do better, so it is not shipped. A larger local model is untested.
- Job details on a job page (salary, office, culture) and the intro hook need an AI; with no AI they are simply not shown.
- The country catalogue (`pipeline/source_catalog.json`) has eight countries; others get Adzuna (where covered), remote
  boards and employers' own pages. Additions welcome.

## Roadmap

1. Clean fork of the Daily Jobs tracker, with no personal data. **Done.**
2. A free local screen that works with no key, and a learner trained on your Applied and Skipped clicks. **Done**
   (rules + learner; the embedding model was measured and left out).
3. Settings page with toggles and an AI provider box (none, local model, OpenRouter, Claude), and a one-click "Connect to
   Claude Desktop". **Done.**
4. The Job Fair AI link: the practise button, **Create my Job Fair profile** (done, and live on the platform's sign-up), and
   sending your jobs to your Postmaster (**Lite's side done**; the platform's connect codes and `/api/postmaster/lite` are
   still to build, `docs/JOBFAIR_LINK.md`).
5. Packaged installers for Windows and Mac, then listings in the Claude and ChatGPT app stores.

## What Lite does not do

- No LinkedIn scraping and no unofficial scrapers. Sources are public job-board APIs, keyed APIs you sign up for, or files
  you drop in `inbox/`.
- It never sends anything on your behalf. It drafts; you send.

## Licence

Job Hunter Lite is a Job Fair AI product. Job Fair AI is by HI AI Design, Paris, part of HI AI Works.
Copyright (c) 2026 Conor Corcoran (HI AI Design).

Job Hunter Lite is **open source under the Apache License 2.0** (`LICENSE`): free to use, change and share, for
yourself or for your business. If you share it or a changed version, keep `LICENSE` and `NOTICE` with it.

The licence covers the code, not the names: "Job Hunter Lite", "Job Fair AI" and their logos are not licensed. Give
your own version its own name. See `TRADEMARKS.md`.

Components and services Lite uses keep their own licences and terms: see `THIRD-PARTY-NOTICES.md`.
