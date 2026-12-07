"""Job description creation: turn pasted mail / raw text into a clean job description (code only, no model call).
Strips quoted replies, forwarded headers beyond the first, signatures and mobile footers; reads Subject / From for a company and
title GUESS the candidate can edit. The result goes through the normal start -> screen -> score -> V2 scan chain."""
from __future__ import annotations

import re

FREE = {"gmail", "outlook", "hotmail", "yahoo", "icloud", "live", "orange", "free", "wanadoo", "sfr", "laposte", "proton", "protonmail", "me", "msn"}
CUT = re.compile(r"^\s*(-{2,}\s*(original message|message d'origine|forwarded message)|_{5,}|on .{5,120} wrote:|le .{5,120} a [ée]crit\s*:|from:.*sent:|de\s*:.*envoy[ée]\s*:)", re.I)
SIG = re.compile(r"^\s*(--\s*$|sent from my |envoy[ée] de mon |get outlook for |cordialement|best regards|kind regards|regards,|bien cordialement)", re.I)
HDR = re.compile(r"^\s*(from|de|to|à|a|cc|date|subject|sujet|objet|envoy[ée]|sent)\s*:\s*(.*)$", re.I)
PREFIX = re.compile(r"^\s*((re|fwd?|tr|ref)\s*:\s*)+", re.I)


def clean(raw: str) -> dict:
    lines = (raw or "").replace("\r\n", "\n").split("\n")
    subject = sender = ""
    body, started = [], False
    for ln in lines:
        m = HDR.match(ln)
        if m and not started and len(ln) < 400:                      # leading mail headers (first block only)
            k = m.group(1).lower()
            if k in ("subject", "sujet", "objet") and not subject: subject = m.group(2).strip()
            if k in ("from", "de") and not sender: sender = m.group(2).strip()
            continue
        if not started and not ln.strip(): continue
        started = True
        if CUT.match(ln): break                                      # everything after is a quoted thread
        if SIG.match(ln) and len([x for x in body if x.strip()]) > 5: break
        if ln.lstrip().startswith(">"): continue
        body.append(ln.rstrip())
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(body)).strip()
    text = re.sub(r"https?://\S*(unsubscribe|tracking|click|safelinks)\S*", "", text, flags=re.I)
    subj = PREFIX.sub("", subject).strip()
    company = ""
    m = re.search(r"<?[\w.+-]+@([\w-]+)\.[\w.-]+>?", sender)
    if m and m.group(1).lower() not in FREE: company = m.group(1).replace("-", " ").title()
    m = re.search(r"\b(?:at|chez|@)\s+([A-Z][\w&.\- ]{1,40})$", subj)
    if m: company = m.group(1).strip()
    title = re.sub(r"\s+(?:at|chez|@)\s+[A-Z][\w&.\- ]{1,40}$", "", subj).strip() if subj else ""
    return {"text": text, "subject": subject, "sender": sender, "company_guess": company, "title_guess": title[:120],
            "removed_chars": max(0, len(raw or "") - len(text)), "short": len(text) < 200}
