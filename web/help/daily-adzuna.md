---
id: daily-adzuna
title: Connect Adzuna
shelf: daily
order: 60
screens: setup, pipeline, sources
summary: A free job search for 19 countries. Get an app id and key from developer.adzuna.com and paste them in Settings.
keywords: adzuna, key, app id, app key, connect adzuna, free, countries, developer.adzuna.com
---
Adzuna is a free job search for 19 countries. Lite uses it once you add a free key.

## Steps

1. Sign up at [developer.adzuna.com](https://developer.adzuna.com/signup) and create an app.
2. Copy its **app id** and **app key**.
3. In **Settings**, on the **Adzuna** card, paste them into **App id** and **App key**.
4. Press **Connect Adzuna**. You see `Saved. Testing it for your country...`.
5. After a few seconds, the card shows **Connected** and the check says **on**.

## Good to know

- Save your place first: Adzuna searches the country in **Where you search**.
- The key is saved in the `.env` file on this computer only.
- Adzuna is searched with your job titles.
- If it says your country is not covered, Adzuna has no jobs for that country.
- A rejected key shows **not working**. Check you pasted the id and the key in the right boxes, then press **Connect Adzuna** again.

See also [Source checks](#help:daily-source-checks).
