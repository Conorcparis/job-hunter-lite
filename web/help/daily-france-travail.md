---
id: daily-france-travail
title: Connect France Travail
shelf: daily
order: 70
screens: setup, pipeline, sources
summary: Free job offers from France Travail (France only). Create an app on francetravail.io and paste its id and secret.
keywords: france travail, pole emploi, offres d'emploi v2, client id, client secret, francetravail.io, connect france travail, france
---
France Travail gives free job offers in France. Lite uses them once you connect your own free app.

## Steps

1. Create an app on [francetravail.io](https://francetravail.io/).
2. Subscribe the app to **Offres d'emploi v2**.
3. Copy the app's **client id** and **client secret**.
4. In **Settings**, on the **France Travail** card, paste them into **Client id** and **Client secret**.
5. Press **Connect France Travail**. You see `Saved. Testing it...`.
6. After a few seconds, the card shows **Connected** and the check says **on**.

## Good to know

- For France only.
- The id and secret are saved in the `.env` file on this computer only.
- France Travail is searched with your job titles.
- **not working** with "key refused, or the app is not subscribed to Offres d'emploi v2" means the app is not subscribed to **Offres d'emploi v2**. Subscribe it, then press **Connect France Travail** again.
- If the test finds no results, it stays off: try again after your next search, or check your job titles.

See also [Source checks](#help:daily-source-checks).
