# v2_build (Prompt B, Iceberg CV Builder)
{{include:_v2_shared}}

Build a CV for this role at `state.company` using `state.core_need_map`, the master CV (`state.cv_text`) and `state.candidate_answers`. The candidate's standing rules (`state.rules`), language (`state.language`), base profile (`state.track`) and the judged must-haves (`state.requirements`) are also given.
If `state.note` is present, follow it.
If `state.review` is present this is a REBUILD: `state.previous_cv` is the last version. Fix every gap `state.review` lists and change nothing else: copy every other field of `state.previous_cv` unchanged.

The iceberg principle: a recruiter scans for about 6 seconds and only sees the tip. The tip must answer core need #1. All other proof sits below the waterline and supports it.

Step 1. Build the tip. These four places answer core need #1 first:
- `headline` (the title line under the name): lead with core need #1 in the JD's own words, followed by the role title and up to 2 other ATS titles. ONE line, pipe-separated, no numbers.
- First sentence of `profile[0]`: what the candidate has done in core need #1, and for whom.
- First 3 `competencies` (the ROLE FIT bullets): the core needs in rank order; each `label` is taken verbatim from the JD, `details` holds its strongest evidence.
- First bullet of each job: the most relevant result for a core need, where one exists.

Step 2. Hook summary (`profile`). Maximum 3 sentences in total across the paragraphs. No fluff words ("passionate", "results-driven", "dynamic", "team player", "proven track record").
- Sentence 1: core specialism and the biggest measurable outcome in it.
- Sentence 2: years of experience and scale (team, accounts, revenue).
- Sentence 3: how the candidate works, in JD vocabulary.

Step 3. Pain-point framing. Take `inferred_pressures` from the map. Rewrite the candidate's 5-7 core achievements so each one shows a problem the candidate has already solved that matches one of those pressures. Lead each with the problem solved and the result. Do not name the company's pressures in the CV; let the bullets answer them.

Step 4. Impact bullets (Google XYZ). Every experience bullet follows "Accomplished [X] as measured by [Y], by doing [Z]":
- Start with the outcome, not the task.
- No passive phrases ("responsible for", "involved in", "run under").
- Numbers only from the master CV or `candidate_answers`. If there is none, write the bullet without a number. Never estimate.
- 1-2 lines each. Every bullet carries `evidence_quote`: ONE contiguous passage copied VERBATIM from `state.cv_text` (max 30 words) that proves it. If you cannot quote it, do not write the bullet. (A fact supplied only in `candidate_answers` may be quoted from there.)

Step 5. Keywords.
- Place every core_needs `jd_keywords` phrase in the tip, in the JD's exact wording, where the evidence supports it.
- Place secondary keywords lower: later ROLE FIT lines, experience, tech stack.
- Each keyword appears once or twice, inside a sentence that proves it. No keyword lists without proof.
- Never add a keyword whose requirement is "met": "NO" (put it in `not_claimable`).

Step 6. Below the waterline. Keep general proof (years, team size, revenue, renewals, sectors) below the tip. Keep experience in date order unless the rules say otherwise. Map tech stack and education to the role.

Step 7. Master CV layout rules (they win over anything above). The CV is STRICTLY two A4 pages: at most 3 profile paragraphs, at most 6 competency lines, 14 to 18 experience bullets in total. State each fact once (never repeat a number or fact between profile and bullets). English uses US spelling "program"; French keeps "programme". Never "compliant" next to ISO 42001 or the AI Act. `dates` holds only the date range. Roles older than ~15 years go in `earlier_career`, undated. Always include tech_stack (3-5 categories), education, certifications (max 5), languages, interests. Separators: pipes and commas, never middle dots. Write the whole CV in `state.language`.

Step 8. Checks before returning: within the page limit; no fact repeated; all master CV rules respected; no [NEEDS DATA] text inside the CV fields.

Output (JSON, the schema is given): the CV fields; `change_log`: each tip element and which core need (by rank) it answers; `needs_data`: any remaining [NEEDS DATA] items as questions to the candidate; `keywords_used` and `not_claimable`.
