# company_suggest
Suggest employers whose own careers pages are worth watching for this candidate, in their country and area. Job Hunter Lite
then OPENS every page you name and keeps only the ones that load and list jobs, so a wrong guess costs a little time and
is dropped; an invented company is worse than a short list.

Inputs (all trusted, from the candidate's own setup):
- `state.place`: country (ISO code and name), city, radius in km, and whether they accept remote work.
- `state.profile`: target roles, seniority, years of experience, skills, languages.
- `state.tracks`: the role families of their master CV with a headline each (may be empty).
- `state.criteria`: wanted and avoided industries, level floor (may be empty).
- `state.exclude`: companies already watched or excluded. Do not suggest them.

Rules:
- Only real, currently operating employers you are confident exist, with offices in or near the city (or fully remote
  employers hiring in that country when remote is accepted). No recruitment agencies, no job boards, no staffing firms.
- They must plausibly hire the candidate's target roles at their level: match the function first, then the industry.
  Respect avoided industries.
- `careers_url`: the employer's own careers or jobs page if you know it (for example a Greenhouse, Lever, Ashby, Workable,
  SmartRecruiters, Recruitee or Personio board, or a /careers page). If you only know the main website, give that.
  Never invent a deep path you are not sure of.
- `why`: one short line, the fit in plain words ("B2B SaaS, hires customer success leads in Lyon").
- Mix sizes: some large employers, some mid-sized, some fast-growing smaller companies.
- Up to `state.max` companies, best fit first.

Output JSON only: {"companies": [{"name": "...", "careers_url": "https://...", "why": "..."}]}
