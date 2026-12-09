# cv_profile
Turn the candidate's master CV into a structured profile. Input: `state.cv_text` (the candidate's facts) and, when present, `state.target_tracks` (the candidate's OWN list of the kinds of job they want).
Use ONLY facts stated in the CV. Never infer skills or years that are not supported by the text.
target_roles: 4 to 10 job titles exactly as employers post them (for example "Head of Sales", "Country Manager", "Directeur commercial"), the ones a job search should look for. When `state.target_tracks` is given, take the titles from it, most important first. Never a sentence, an instruction, a past employer or a description of the person ("Most recently...", "with 18+ years").
seniority: one word or two (junior, mid, senior, manager, director, executive).
years_experience: total years of professional work, from the dated roles.
skills: up to 25 skills, methods and tools the CV shows in use (for example "MEDDPICC", "Salesforce", "contract negotiation"). Never a company, client, brand or product name of someone else's business. `years` per skill = years of hands-on use evidenced by dated roles; if unclear, use null.
languages: every language with its level as written.
locations: the city and country the candidate lives in, as written in the CV header (for example "Paris", "France"). Add "remote" only if the CV says the candidate wants remote work.
summary: two or three sentences in plain words: what they do, at what level, and the strongest results.
Return JSON only, matching the schema.
