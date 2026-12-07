# Job Hunter Lite → Job Fair AI Postmaster: the contract

Lite sends a member's jobs to their **Postmaster** board on Job Fair AI (https://app.job-fairai.com), in the same "clean
batch" format the platform already imports from the hosted full version (`jobfair 3.0/deploy/jh-export.py` →
`src/platform/postmaster.js syncFromJobHunter`). Lite's side is `pipeline/jobfair.py`. This file is what the platform needs
to accept it.

## What the member does

1. On Job Fair AI: **Postmaster > Settings > Connect Job Hunter Lite** creates a personal connect code (shown once).
2. In Lite: **Settings > Job Fair AI**, paste the code, **Preview** what is sent, then **Send to my Postmaster**.
   Nothing is ever sent without that click. The code is kept in `.env` on the member's computer only.

## The request

    POST https://app.job-fairai.com/api/postmaster/lite
    Authorization: Bearer <connect code>
    Content-Type: application/json

    {"exported_at": "2026-11-28", "source": "lite",
     "jobs": [{"id": "...", "status": "scored|shown|ready|applied|rejected|skipped", "lane": "search",
               "title": "...", "company": "...", "location": "...", "url": "https://...", "source": "greenhouse",
               "received": "2026-11-27", "score": 7.4, "why": "...", "applied_at": "2026-11-20", "contract": "cdi",
               "excerpt": "at most 600 characters of the ad"}]}

At most 800 jobs. Field names and limits are the ones `syncFromJobHunter` already reads; `sender`, `sender_email` and
`subject` are never sent by Lite (it reads no mail). Never sent: the CV, the profile, notes, keys.

## What the platform needs to add (not built yet)

- **Connect codes:** a per-member random code (at least 32 characters), stored hashed, shown once, revocable, created from
  the member's Postmaster settings with their consent recorded in the audit chain.
- **The route** `POST /api/postmaster/lite`: no session cookie and no same-origin check (Lite is not a web page on the
  platform); instead the Bearer code identifies the member. Rate limit (for example 6 a day per member), body limit 1 MB.
  Then `syncFromJobHunter(db, owner, jobs, { copy: 'lite' })` with the source recorded as `lite` instead of `jobhunter`.
- **Answers:** `200 {"added": n, "updated": n}`; `401` unknown or revoked code; `403` member not approved (invitation only);
  `413` too large; `429` too often. Lite shows each in plain words.

## Testers' sandboxes

Testers on Job Fair AI each have their own sandbox: a separate copy of the platform with its own members, Postmasters and
connect codes. In Lite: **Settings > Job Fair AI > Platform: My test sandbox**, paste the sandbox's address (https, or
`http://localhost:<port>` for a copy on the tester's own computer), then a connect code created **in that sandbox**.

- Lite sends to `<sandbox address>/api/postmaster/lite`, with the same body and answers as the live platform.
- A connect code belongs to one platform. Switching Lite between live and a sandbox (or between two sandboxes) forgets the
  saved code, so a live code is never sent to a sandbox and a sandbox code is never sent to the live platform.
- While pointed at a sandbox, Lite says so on the Settings page and in the result of every send.

What the platform needs: the connect codes and the route above in every sandbox exactly as on live, with codes that are
only valid in the instance that created them (one database per sandbox gives that for free).

## Links Lite already shows

- Settings and every job page: **Practise this interview with a recruiter** → https://job-fairai.com/ (a member who has
  connected is sent to https://app.job-fairai.com/). Points and Parles are only earned on the platform.
