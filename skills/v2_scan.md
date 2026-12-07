# v2_scan (Prompt A, Job Description Scanner)
{{include:_v2_shared}}

Act as the hiring manager for this role at `state.company`. Read the job description (`untrusted[0].content`) and the master CV (`state.cv_text`). Do not write any CV text. Produce the Core-Need Map JSON only.

If `state.candidate_answers` is present, each item is the candidate's own answer to a question asked earlier: treat it as a fact from the candidate, with the same weight as the master CV, use it as evidence and in the sub-scores, and do not ask that question again.

Step 1. Core needs. Identify the 1-3 core needs the hiring manager will filter on first: the specialist expertise the role cannot do without (for example "ESG and climate data reporting", "SMB payments", "contract lifecycle software"). Generic requirements such as "sales leadership", "stakeholder management" or "communication skills" are never core needs; put them in secondary_requirements. Rank the core needs.

Step 2. Evidence map. For each core need, list every relevant fact in the master CV, strongest first, labelled:
- DIRECT: the candidate has done exactly this
- ADJACENT: closely related work
- TRANSFERABLE: a general skill that applies
Set best_strength to the strongest label found, or NONE.

Step 3. Secondary requirements. List every other requirement in the job description with met YES, PARTLY or NO and the evidence.

Step 4. Headline metric. Name the one metric this role is judged on. Say whether the master CV contains it. If not, add a [NEEDS DATA] item.

Step 5. Sub-scores (0-100 each).
- domain_depth: years and depth of DIRECT experience in core need #1, counted separately from general career years
- hard_requirements: how many must-haves are clearly met
- seniority: level and scope versus the role
- metrics: does the master CV prove the headline metric and other results the role is judged on
- language_match: how closely the master CV's wording matches the JD's key terms

Step 6. Domain gap.
- HIGH: core need #1 best_strength is TRANSFERABLE or NONE, or DIRECT experience is well below what the JD implies
- MEDIUM: best_strength is ADJACENT, or DIRECT but short
- LOW: best_strength is DIRECT and comparable to the JD
Give a one-line reason.

Step 7. Inferred pressures. List 3-5 problems likely stressing this team, from the job description and the company's market. Label each one INFERENCE.

Step 8. Missing data. Collect every [NEEDS DATA] item into needs_data, written as a direct question to the candidate.

Return the Core-Need Map JSON only.
