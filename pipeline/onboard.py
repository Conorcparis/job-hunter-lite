"""First run without the command line: Upload your CV -> master CV -> profile draft -> you check it -> Approve.

- upload():        the file from the browser (Word, PDF, text or markdown) is checked and kept in cv/uploads/.
- make_master():   a finished master CV (Master CV Builder format, or the multi-section format of examples/) is saved
                   as the next master version as it is. An ordinary CV goes through build-master (the AI drafts the
                   master) when an AI is on; with no AI it is saved as your master as written: matching then uses the
                   whole CV text (pipeline/cv.py), and the Master CV Builder can turn it into a full master later.
- draft_profile(): the matching profile (skills/cv_profile.schema.json). With an AI: the cv_profile skill. With no AI,
                   or if the AI fails: read from the CV by plain rules (rules_profile). Either way it is a DRAFT the
                   person checks and corrects before approve().
Nothing here sends anything anywhere except the AI call the person chose in Settings.
Copyright (c) 2026 Conor Corcoran (HI AI Design). Apache License 2.0: see LICENSE."""
import base64, json, re
from datetime import date
from pathlib import Path

from asx import call, config, db
from . import cv as cvmod
from . import docs

WF = "daily_jobs"
MAX_BYTES = 10 * 1024 * 1024
EXT = (".pdf", ".docx", ".txt", ".md")
PROFILE_DRAFT = "profile_draft.json"


def draft_path(): return config.ROOT / PROFILE_DRAFT


def cv_dir():
    from career import master as M
    d = M.master_dir(); d.mkdir(parents=True, exist_ok=True); return d


def _safe_name(name):
    name = Path(str(name or "cv")).name
    stem, ext = Path(name).stem, Path(name).suffix.lower()
    return (re.sub(r"[^A-Za-z0-9 ._()-]+", "_", stem).strip(" ._")[:80] or "cv") + ext


def upload(name, data_b64):
    """{name, base64 data} from the browser -> the saved file in cv/uploads/. Type and size are checked."""
    name = _safe_name(name)
    if Path(name).suffix.lower() not in EXT:
        raise ValueError(f"{Path(name).suffix or 'A file with no extension'} is not accepted: use Word (.docx), PDF, .txt or .md "
                         "(an old .doc file can be saved as .docx from Word).")
    try: raw = base64.b64decode(str(data_b64 or ""), validate=True)
    except ValueError: raise ValueError("The file did not arrive in one piece. Try again.")
    if not raw: raise ValueError("The file is empty.")
    if len(raw) > MAX_BYTES: raise ValueError(f"The file is {len(raw) // 1048576} MB; the limit is {MAX_BYTES // 1048576} MB.")
    up = cv_dir() / "uploads"; up.mkdir(parents=True, exist_ok=True)
    path = up / f"{date.today().isoformat()}_{name}"
    path.write_bytes(raw)
    try: docs.to_markdown(path)              # fails now, with a clear message, on a scanned or broken file
    except Exception as e:                   # noqa: BLE001
        path.unlink(missing_ok=True)
        raise ValueError(str(e) if isinstance(e, ValueError) else f"{name}: this file could not be read ({type(e).__name__}).")
    return path


MAX_FILES = 5
SEVERAL_NEED_AI = ("Merging several CVs into one master CV needs an AI. Choose one in step 4 (Choose an AI), or download the Master "
                   "CV Builder, paste it into ChatGPT, Gemini or Claude with your CVs, and upload the master CV it gives you.")


def make_master_many(paths, notes="", say=print):
    """Upload your CVs (Lite 2.0.2): one file is make_master as before; several are merged by your AI into ONE master CV."""
    paths = [Path(p) for p in paths]
    if len(paths) == 1: return make_master(paths[0], notes, say)
    if not call.ai_on(): raise ValueError(SEVERAL_NEED_AI)
    say(f"  {len(paths)} CVs: your AI is merging them into one master CV (about a minute).")
    from workflows import daily_jobs
    return daily_jobs.build_master_from_docs([str(p) for p in paths], notes, say=say), "ai"


def is_finished_master(text):
    return cvmod.is_template(text) or bool(re.search(r"^# SECTION 2\b", text or "", re.M))


def _slug(name):
    import unicodedata
    s = "".join(c for c in unicodedata.normalize("NFKD", name or "") if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:40] or "candidate"


def person_name(text):
    """The name at the top of a CV: the first short line of 2-4 words with no digits, @ or heading word."""
    for line in (l.strip(" #*\t") for l in (text or "").splitlines()[:8]):
        if (line and len(line) <= 60 and not re.search(r"[\d@|:/]", line) and 2 <= len(line.split()) <= 4
                and not re.search(r"\b(curriculum|resume|cv|profile|profil|master)\b", line, re.I)):
            return line
    return ""


def next_master_path(text):
    """The next version in cv/ (nothing is ever overwritten), or master_cv_<name>_v1_0.md for the first one."""
    from career import master as M
    d = cv_dir()
    try: cur = M.latest_path(d)
    except FileNotFoundError: cur = None
    if cur:
        major, minor = M._version(cur)
        return cur.with_name(re.sub(r"_v\d+_\d+\.md$", f"_v{major}_{minor + 1}.md", cur.name))
    m = re.match(r"\s*#\s+(.+)", text or "")
    return d / f"master_cv_{_slug(m[1] if m else person_name(text))}_v1_0.md"


def make_master(path, notes="", say=print):
    """-> (master path, how): "master" (saved as it is), "ai" (drafted by build-master) or "as_written" (no AI)."""
    text = docs.to_markdown(path)
    if is_finished_master(text):
        out = next_master_path(text); out.write_text(text.rstrip() + "\n", encoding="utf-8")
        say(f"  This is a finished master CV: saved as {out.name}."); return out, "master"
    if call.ai_on():
        say("  An ordinary CV: your AI is drafting your master CV from it (about a minute).")
        from workflows import daily_jobs
        try: return daily_jobs.build_master_from_docs([str(path)], notes, say=say), "ai"
        except call.BudgetExceeded: raise                  # a spending halt stops here, it is not "the AI failed"
        except Exception as e:                    # noqa: BLE001  (CallError, budget, a reply not in the builder format)
            say(f"  The AI could not draft the master ({str(e)[:160]}). Your CV is saved as written instead.")
    try:
        from career import master as M
        if cvmod.is_template(M.latest_path(cv_dir()).read_text(encoding="utf-8")):
            say("  Note: your current master CV is a full master (rules, blocks). This CV is saved as the newer version and is used "
                "from now on; the full master is kept in the cv folder. To keep using it, upload it again.")
    except FileNotFoundError: pass
    name = person_name(text)
    body = text if re.match(r"\s*#\s", text) else (f"# {name}\n\n" + text if name else text)
    out = next_master_path(body); out.write_text(body.rstrip() + "\n", encoding="utf-8")
    say(f"  Saved your CV as your master CV ({out.name}), as written. Matching uses all of it. "
        "To make it a full master (your rules, every [ASK] answered), use the Master CV Builder later.")
    return out, "as_written"


# ---------- the matching profile by plain rules (no AI): every value is read from the CV text
ROLE = re.compile(r"\b(manager|director|head|lead|leader|consultant|engineer|founder|co-?founder|officer|analyst|specialist|developer|"
                  r"designer|executive|coordinator|chief|president|vp|owner|associate|assistant|advisor|adviser|architect|scientist|"
                  r"administrator|accountant|controller|buyer|planner|strategist|partner|recruiter|teacher|nurse|technician|"
                  r"directeur|directrice|responsable|chef|ing[ée]nieur|charg[ée]e?|d[ée]veloppeur|commercial|gestionnaire|assistante?)\b", re.I)
HEADING = re.compile(r"^(?:#{1,4}\s*)?([A-ZÀ-Ý&/ ,'-]{4,60})\s*:?\s*$")
SKILL_HEAD = re.compile(r"COMPETENC|SKILL|COMP[EÉ]TENCE|EXPERTISE|TECHNICAL|STACK|TOOLS|OUTILS|SAVOIR", re.I)
SUMMARY_HEAD = re.compile(r"PROFILE|PROFIL|SUMMARY|R[EÉ]SUM[EÉ]|ABOUT|OBJECTIVE|OBJECTIF", re.I)
LANGS = ("English|French|German|Spanish|Italian|Dutch|Portuguese|Arabic|Mandarin|Chinese|Japanese|Russian|Polish|Swedish|Danish|"
         "Norwegian|Finnish|Greek|Turkish|Hindi|Korean|Irish|Romanian|Czech|Hungarian|Hebrew|Ukrainian|"
         "Anglais|Fran[çc]ais|Allemand|Espagnol|Italien|N[ée]erlandais|Portugais|Arabe|Chinois|Japonais|Russe")
LANG = re.compile(rf"\b({LANGS})\b\s*(?:\(([^)]{{2,30}})\)|[:\-–]\s*([A-Za-zÀ-ÿ0-9 ]{{2,30}}))?", re.I)
YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:years|yrs|ans|ann[ée]es)", re.I)


def _headings(lines):
    return [i for i, l in enumerate(lines) if HEADING.match(l) and l.strip().upper() == l.strip() and len(l.split()) <= 6]


def _section(lines, heads, pattern):
    for n, i in enumerate(heads):
        if pattern.search(lines[i]):
            end = heads[n + 1] if n + 1 < len(heads) else len(lines)
            return [l for l in lines[i + 1:end] if l.strip()]
    return []


def _title(s):
    s = s.strip(" -–—•*:|#")
    if not s.isupper(): return s
    return " ".join(w if len(w) <= 3 and w.isalpha() and w not in ("AND", "OF", "THE") else w.capitalize() if w not in ("AND", "OF", "THE") else w.lower()
                    for w in s.split())


def _roles(lines, heads, summary):
    out = []
    if summary:          # "Data-driven Operations Manager & Project Lead with 10+ years..."
        lead = re.split(r"\s+(?:with|who|avec|qui)\s+|[,.;]", summary[0], maxsplit=1)[0]
        for part in re.split(r"\s+(?:&|and|et)\s+|/", lead):
            words = part.split()
            while words and (("-" in words[0] and not ROLE.search(words[0])) or words[0].islower() or words[0].lower() in ("a", "an", "un", "une")):
                words = words[1:]
            p = " ".join(words)
            if ROLE.search(p) and len(p) <= 60: out.append(p)
    skip = set(heads[:1])
    for i, l in enumerate(lines):   # "SALES DIRECTOR — Acme Ltd", "Head of Sales | Acme", "Operations Manager at Acme"
        if i in skip: continue
        m = re.match(r"^\s*(?:#{1,4}\s*)?(?:\*\*)?([^|—–@\n]{3,70}?)(?:\*\*)?\s*(?:—|–| - | \| | at | chez )\s*\S", l)
        cand = m[1] if m else (l if l.strip().isupper() and len(l) <= 60 else "")
        if cand and ROLE.search(cand) and not re.search(r"\d{4}|@|http|:", cand) and len(cand.split()) <= 7:
            out.append(_title(cand))
    seen, uniq = set(), []
    for r in out:
        k = re.sub(r"[^a-z]", "", r.lower())
        if k and k not in seen: seen.add(k); uniq.append(r.strip())
    return uniq[:6]


def _skills(lines, heads):
    items, joined = [], []
    for l in _section(lines, heads, SKILL_HEAD):                      # a PDF wraps long lines: "Multi-site" / "operations •"
        if joined and (l.lstrip()[:1].islower() or l.lstrip().startswith("(")): joined[-1] += " " + l.strip()
        else: joined.append(l)
    for l in joined:
        l = re.sub(r"^[^:]{2,45}:\s*", "", l.strip(" -*•"))           # "Project Management: Agile • Risk..."
        for x in re.split(r"\s*[•|,;·]\s*", l):
            x = x.strip(" .")
            items.append(x + ")" if x.count("(") > x.count(")") else x)
    seen, out = set(), []
    for x in items:
        if 2 <= len(x) <= 40 and len(x.split()) <= 5 and x.lower() not in seen and not re.search(r"\d{4}", x):
            seen.add(x.lower()); out.append({"name": x, "years": None})
    return out[:30]


def _years(text):
    stated = [int(m) for m in YEARS.findall(text) if 0 < int(m) < 50]
    if stated: return float(max(stated))
    ys = [int(y) for y in re.findall(r"\b(19[6-9]\d|20[0-4]\d)\b", text) if int(y) <= date.today().year]
    return float(date.today().year - min(ys)) if ys else 0.0


def _languages(text):
    head = next((l for l in text.splitlines() if re.match(r"\s*(languages|langues)\b", l, re.I)), "")
    out, seen = [], set()
    for m in LANG.finditer(head or text):
        lang = m[1].capitalize()
        if lang.lower() in seen: continue
        seen.add(lang.lower()); out.append({"language": lang, "level": (m[2] or m[3] or "stated in your CV").strip()})
    return out[:8]


def _locations(lines):
    for l in lines[:8]:
        first = re.split(r"\s+\|\s+|\s{2,}", l.strip())[0]
        if re.fullmatch(r"[A-Za-zÀ-ÿ' .-]{2,40},\s*[A-Za-zÀ-ÿ' .-]{2,40}", first) and "@" not in first: return [first.strip()]
    return []


def rules_profile(text):
    """A profile draft read from the CV by plain rules (no AI). The person checks and corrects it before approving."""
    lines = [l.rstrip() for l in (text or "").splitlines()]
    heads = _headings(lines)
    summary = _section(lines, heads, SUMMARY_HEAD)
    years, roles = _years(text), _roles(lines, heads, summary)
    senior = "director" if any(re.search(r"director|head|chief|vp|founder|directeur|directrice", r, re.I) for r in roles) else \
             "senior" if years >= 8 else "mid" if years >= 3 else "junior"
    return {"target_roles": roles, "seniority": senior, "years_experience": years, "skills": _skills(lines, heads),
            "languages": _languages(text), "locations": _locations(lines),
            "summary": " ".join(summary[:3])[:600] if summary else " ".join(l for l in lines[:12] if len(l) > 60)[:600]}


def draft_profile(master_path, say=print):
    """The master -> cv_text (what every score is checked against) and profile_draft.json, not approved yet."""
    from asx import inject
    from asx.skill import run_skill
    full = docs.to_markdown(master_path); cv = cvmod.matching_text(full)
    db.set_state("cv_text", cv)
    db.set_state("cv_source", {"path": str(Path(master_path).resolve()), "chars": len(full), "matching_chars": len(cv), "rule": cvmod.MATCHING_RULE})
    prof, how = None, "rules"
    if call.ai_on():
        try:
            prof = run_skill("cv_profile", inject.build_context(WF, extra_state=cvmod.profile_state(full, cv), recent_decisions=0),
                             workflow=WF, step="build_profile", force=True); how = "ai"
        except call.BudgetExceeded: raise
        except Exception as e:                                    # noqa: BLE001  the rules draft still lets them carry on
            say(f"  The AI could not read the profile ({str(e)[:160]}): read by plain rules instead.")
    prof = prof or rules_profile(cv)
    draft_path().write_text(json.dumps(prof, indent=2, ensure_ascii=False), encoding="utf-8")
    db.set_state("profile_approved", False); db.set_state("profile_draft_by", how)
    say(f"  Profile draft ready ({'read by your AI' if how == 'ai' else 'read from your CV by plain rules, no AI'}): "
        f"{len(prof['target_roles'])} target roles, {len(prof['skills'])} skills. Check it and approve it in the app.")
    return prof, how


def draft():
    p = draft_path()
    try: prof = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    except ValueError: prof = None                         # a damaged draft: upload the CV again to make a new one
    return {"profile": prof, "by": db.get_state("profile_draft_by"),
            "approved": bool(db.get_state("profile_approved")), "cv_source": db.get_state("cv_source")}


def approve(prof):
    """The person's checked profile -> the approved profile every run uses (and profile_draft.json, kept in step)."""
    from asx.validate import validate_output
    prof = dict(prof or {})
    prof["target_roles"] = [str(r).strip()[:80] for r in prof.get("target_roles") or [] if str(r).strip()][:12]
    if not prof["target_roles"]: raise ValueError("Add at least one target role: the search looks for these job titles.")
    try: prof["years_experience"] = float(prof.get("years_experience") or 0)
    except (TypeError, ValueError): raise ValueError("Years of experience: a number, for example 8.")
    prof["skills"] = [s if isinstance(s, dict) else {"name": str(s), "years": None} for s in prof.get("skills") or []][:60]
    prof["locations"] = [str(x).strip() for x in prof.get("locations") or [] if str(x).strip()][:10]
    prof.setdefault("languages", []); prof["summary"] = str(prof.get("summary") or "")[:2000]
    ok, errs = validate_output(prof, json.loads((config.ROOT / "skills/cv_profile.schema.json").read_text(encoding="utf-8")))
    if not ok: raise ValueError(f"The profile is not complete: {errs}")
    if not db.get_state("cv_text"): raise ValueError("Upload your CV first: the profile is checked against it.")
    draft_path().write_text(json.dumps(prof, indent=2, ensure_ascii=False), encoding="utf-8")
    db.set_state("profile", prof); db.set_state("profile_approved", True); db.set_state("titles", None)
    db.log_decision(WF, "profile approved by human", {"roles": prof["target_roles"]})
    return {"approved": True, "profile": prof}
