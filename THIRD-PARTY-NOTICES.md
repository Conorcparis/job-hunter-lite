# Third-party notices

Job Hunter Lite is © 2026 HI AI Design, licensed for personal, non-commercial use (`LICENSE`,
`COMMERCIAL-LICENSE.md`). It uses the open-source components and outside services
below. Components are not modified and each remains under its own licence. Services are used under their own terms,
which you accept with the provider when you use them (for example when you add your own key).

## Installed with `pip install -r requirements.txt`

| Component | Licence | Notes |
| --- | --- | --- |
| [Crawl4AI](https://github.com/unclecode/crawl4ai) 0.9.4 | Apache License 2.0, with an attribution requirement | This product includes software developed by UncleCode (https://x.com/unclecode) as part of the Crawl4AI project (https://github.com/unclecode/crawl4ai). |
| [Playwright for Python](https://github.com/microsoft/playwright-python) (installed by Crawl4AI) | Apache License 2.0 | Copyright (c) Microsoft Corporation |
| [Chromium](https://www.chromium.org) (downloaded by `crawl4ai-setup`) | BSD-style licence, plus the licences of its components | |
| [requests](https://github.com/psf/requests) | Apache License 2.0 | |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | MIT | |
| [python-docx](https://github.com/python-openxml/python-docx) | MIT | |
| [pypdf](https://github.com/py-pdf/pypdf) | BSD 3-Clause | |
| [MarkItDown](https://github.com/microsoft/markitdown) | MIT | Copyright (c) Microsoft Corporation |
| [Python](https://www.python.org) 3.12.10 (Windows: inside the download, the python.org NuGet package, signed by the Python Software Foundation) | Python Software Foundation License | text in `setup/python-LICENSE.txt` |

Their own dependencies are installed by pip, each under its own licence; the licence text of every installed package is in
its `<package>.dist-info` folder.

## Loaded by the app page (`web/app.html`) from public CDNs

| Component | Licence |
| --- | --- |
| [Leaflet](https://leafletjs.com) 1.9.4 (commute map) | BSD 2-Clause |
| [SheetJS Community Edition](https://sheetjs.com) 0.18.5 (Excel export) | Apache License 2.0 |
| Hanken Grotesk and Material Symbols (Google Fonts) | SIL Open Font License 1.1; Apache License 2.0 |
| Map tiles from [OpenStreetMap](https://www.openstreetmap.org/copyright) | © OpenStreetMap contributors, ODbL; tile use under the OSM Tile Usage Policy |

## Services Lite can call (only when you switch them on)

| Service | Used for | Terms |
| --- | --- | --- |
| [OpenRouter](https://openrouter.ai) | AI models and Jev, with your own key | OpenRouter's terms and the model providers' terms |
| TypeSafe Jev (through OpenRouter) | the quick screen and CV claim checks | TypeSafe's terms |
| [Adzuna API](https://developer.adzuna.com) | job search, with your own free key | Adzuna's API terms |
| [France Travail API](https://francetravail.io) | job search in France, with your own app | France Travail's API terms |
| Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee, Personio | employers' public job listings | each platform's public API terms |
| Himalayas, Remotive, Remote OK, Working Nomads, We Work Remotely, Jobspresso | remote job feeds | each board's terms; Lite shows the source of every job and links to the original ad |
| Welcome to the Jungle | job search (off by default) | read through the public search its website uses; not an official API |
| [OpenStreetMap Nominatim](https://nominatim.org) | finding your city on the map, once | Nominatim Usage Policy (max 1 request a second, identified client) |
| Ollama, LM Studio, Claude Code | your own local or Claude-plan AI | their own licences and terms |

## Content written for Job Hunter Lite

The Master CV Builder (`web/master_cv_builder_prompt.md`), the skills (`skills/`), the sample CVs and the code are
© 2026 HI AI Design, under the same terms as the rest of the project. "Job Hunter Lite", "Job Fair AI",
"AI Agent Brewery" and "HI AI Works" are names of HI AI Design; the licence grants no right to use them as trade marks.
