# cv_profile
Turn the candidate's master CV into a structured profile. Input: `state.cv_text`.
Use ONLY facts stated in the CV. Never infer skills or years that are not supported by the text.
`years` per skill = years of hands-on use evidenced by dated roles; if unclear, use null.
Return JSON only, matching the schema.
