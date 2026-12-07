# v2_hm_note (hiring-manager route)
{{include:_v2_shared}}

The CV for this role is approved. Help the candidate reach the likely line manager directly. Inputs: `state.core_need_map`, `state.company`, `state.language`, the master CV, the approved CV headline and profile (`state.cv_headline`, `state.cv_profile`).
1. `manager_search`: the most likely title of the line manager and 2-3 search hints (LinkedIn title, team name, location). Label each as INFERENCE. Never invent a person's name.
2. `note`: a short direct note of at most 90 words from the candidate to that manager with the pitch: the one problem the candidate has already solved in core need #1 and its result, with a facts-only proof from the master CV, and a low-pressure ask. No fluff, no flattery. Write it in `state.language`. It is a DRAFT: the candidate sends it, never the tool.
3. `needs_data`: questions to the candidate for anything missing.
Return JSON only.
