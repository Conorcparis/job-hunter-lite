"""The candidate's facts, whole: what every job is judged against (Job Hunter Lite 2.1, owner 9 Dec 2026: "no skimming, we have to
have a great matching engine").

Until 2.0.10 the judge read pipeline.cv.matching_text: for a multi-section master it kept only the part before "# SECTION 2". On
the owner's 281 KB master that was 17% of the file: the French section and every addendum (his AI practice, the newest missions)
were never seen. Now:

  - FACT-CARD masters (the Master CV v2.0 layout: "### F-HI-04 | title" cards with `status:`, `en:` and `fr:` lines) give one
    passage per claimable card, its en/fr sentences being the quotable text. Standing rules, the track index, CONFIRM FIRST, the tag
    list, voice lines, notes and interview details are never evidence. Cards whose status is not claimable are skipped.
  - Other masters are cut by heading into passages (the full product's pipeline/wiki.py method); tailoring rules, change logs,
    notes about other companies and open questions are kept out.
  - Everything that is evidence goes to the judge when it fits in MAX_PACK characters (the owner's v2.0 master: about 45 KB, so the
    judge reads every fact for every job). Only a larger file is searched per requirement (BM25), and quotes are always checked
    against ALL the evidence.
Pure Python, no AI call. Copyright (c) 2026 Conor Corcoran (HI AI Design). Apache License 2.0: see LICENSE."""
from __future__ import annotations

import math, re, unicodedata

MAX_PACK = 60000                      # characters of evidence the judge reads for one job
PER_REQ = 6                           # passages found per requirement when the file is too big to send whole
MAX_CARD = 1200                       # characters per passage (heading-cut masters)

CARD = re.compile(r"^###\s+([A-Z]{1,4}(?:-[A-Z0-9]+)+[a-z]?)\s*\|\s*(.+?)\s*$")
FIELD = re.compile(r"^(?:-\s*)?([a-z_]+(?: \([^)]*\))?):\s*(.*)$")
HEAD = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
# sections of a fact-card master that are not facts about the person
NOT_FACTS = re.compile(r"standing rules?|track index|confirm first|not claimable|tag list|voice lines|how this file works|interests|"
                       r"changelog|open questions?", re.I)
# any heading (path) in a heading-cut master that marks notes, rules or other companies: never evidence
RULE_ANY = re.compile(r"\bpart [ac]\b|standing rule|instructions? to the ai|role[- ]intel|target[- ]role|discrepancy|changelog|"
                      r"resolve before|confirm first|not claimable|track index|tag list|open questions?|outstanding questions|"
                      r"salary intelligence|hypothes|company snapshot|company intelligence|interview defen[cs]e|documents produced|"
                      r"working agreement|keyword bank|ats[- ]keywords|cv[- ]format|layout|recruiter[- ]feedback|vocabulary note", re.I)
RULE_LAST = re.compile(r"tailoring|builder|usage note|date usage|\brules?\b|notes? for the ai", re.I)
PRIVATE = re.compile(r"(\+\d[\d ]{7,}\d)|([\w.+-]+@[\w-]+\.[\w.]+)|linkedin\.com/\S+")     # contact details: never needed to judge a fit

STOP = set("""the a an and or of to in for with on at by from as is are be this that you your we our their it its will can who which more than
into about across within using use have has had not but if per via de la le les des du un une et ou en pour avec dans sur par au aux est sont
que qui vous votre nous notre ses son sa leurs plus d l à ce cette ces se ne pas ainsi également tout tous toute toutes""".split())
EXPAND = {"lead": ["manag", "head", "direct", "coach", "team"], "manag": ["lead", "head", "direct", "team"], "team": ["lead", "manag", "report"],
          "degree": ["bsc", "bachelor", "master", "diploma", "university", "college", "honour", "mba"], "bachelor": ["bsc", "degree", "honour"],
          "master": ["msc", "mba", "degree"], "ai": ["llm", "agent", "machine", "learning", "genai", "generative", "prompt", "automation"],
          "sale": ["revenue", "quota", "pipeline", "deal", "account", "commercial", "business"], "enterprise": ["large", "corporate", "key"],
          "cloud": ["aws", "gcp", "azure", "ovhcloud", "scaleway", "hetzner", "hosting", "docker"], "coach": ["train", "mentor", "develop"],
          "french": ["français", "france", "langue"], "market": ["marketing", "brand"], "negotiat": ["contract", "deal", "close"]}

_cache: dict = {}


def _plain(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").lower())
    return "".join(ch for ch in s if not unicodedata.combining(ch))


def toks(s):
    out = []
    for w in re.findall(r"[a-z0-9]+", _plain(s)):
        if w in STOP or len(w) < 2: continue
        for suf in ("ing", "ed", "es", "s"):
            if len(w) > 4 and w.endswith(suf): w = w[: -len(suf)]; break
        out.append(w)
    return out


def is_cards(raw: str) -> bool:
    """A Master CV v2.0-style file: at least 10 fact cards with quotable en: lines."""
    return sum(1 for l in raw.splitlines() if CARD.match(l)) >= 10 and len(re.findall(r"^en:\s", raw, re.M)) >= 10


# ---------------------------------------------------------------- fact-card masters
def _card_passages(raw: str) -> list[dict]:
    out, section, cur, block = [], "", None, None
    lines = raw.splitlines()

    def close():
        nonlocal cur, block
        if cur:
            f = cur["fields"]
            status = (f.get("status") or "claimable").lower()
            says = [f"{k}: {f[k]}" for k in ("en", "fr") if f.get(k)]
            body = [l for l in cur["body"] if l.strip() and not l.lstrip().startswith(">")]
            if status.startswith("claimable") and (says or body):
                label = f"{cur['id']} | {cur['title']}" + (" (the person's own statement)" if "stated" in status else "")
                text = "\n".join(says or body)
                ctx = "; ".join(x for x in (f.get("tags") and "tags: " + f["tags"], f.get("mission") and "mission: " + f["mission"],
                                             f.get("phase") and "phase: " + f["phase"]) if x)
                out.append({"label": label + (f" [{ctx}]" if ctx else ""), "text": text, "kind": _kind_tags(f.get("tags", ""), cur["title"], section),
                            "section": section})
        if block and block["lines"]:
            text = PRIVATE.sub("", "\n".join(block["lines"])).strip()
            text = "\n".join(re.sub(r"(\s*\|\s*)+$", "", l) for l in text.splitlines()
                             if l.strip(" |-:") and not re.search(r":\s*$", l.strip()) and not re.search(r"only when the user asks", l, re.I))
            if len(text) >= 20:
                out.append({"label": block["label"], "text": text, "kind": _kind_tags("", block["label"], section), "section": section})
        cur, block = None, None

    for line in lines:
        m = CARD.match(line)
        h = HEAD.match(line)
        if h and not m:
            close()
            lvl, title = len(h.group(1)), h.group(2).strip()
            if lvl <= 2: section = title
            if not NOT_FACTS.search(section) and lvl >= 2:
                block = {"label": title if lvl == 2 else f"{section} > {title}", "lines": []}
            continue
        if m:
            close()
            if NOT_FACTS.search(section): continue
            cur = {"id": m.group(1), "title": m.group(2), "fields": {}, "body": []}
            continue
        if cur is not None:
            fm = FIELD.match(line.strip())
            if "|" in line and re.match(r"^\s*-?\s*(status|tags|mission|phase|source):", line):   # "mission: M1 | status: claimable | tags: ..."
                for part in line.split("|"):
                    pm = FIELD.match(part.strip())
                    if pm: cur["fields"][pm.group(1)] = pm.group(2).strip()
            elif fm and fm.group(1) in ("en", "fr", "status", "tags", "mission", "phase", "numbers", "source", "exclusive_with"):
                cur["fields"][fm.group(1)] = fm.group(2).strip()
            elif not re.match(r"^\s*(note|detail)\b", line, re.I):          # notes and interview details are guidance, not facts
                cur["body"].append(line)
        elif block is not None and not line.lstrip().startswith(">"):
            if re.match(r"^\s*-?\s*(note|detail)\b", line, re.I): continue
            block["lines"].append(line)
    close()
    return out


def _kind_tags(tags: str, title: str, section: str) -> str:
    t = f"{tags} {title} {section}".lower()
    if "education" in t or "certif" in t or "degree" in t or "diploma" in t: return "education"
    if re.search(r"\bheader\b|languages?", t): return "language"
    if "role register" in t: return "roles"
    return "experience"


# ---------------------------------------------------------------- heading-cut masters (any other layout)
def _wiki_passages(raw: str) -> list[dict]:
    from career import master as M                                   # its NOT_EVIDENCE list: notes about other companies etc.
    stack, out, body = [], [], []

    def flush():
        path = " > ".join(t for _, t in stack)
        titles = [t for _, t in stack]
        if RULE_ANY.search(path) or M.NOT_EVIDENCE.search(path) or (titles and RULE_LAST.search(titles[-1])): body.clear(); return
        prose = "\n".join(body).strip(); body.clear()
        cur, pieces = "", []
        for para in re.split(r"\n\s*\n", prose):
            para = para.strip()
            if not para or re.fullmatch(r"[-=_* ]{3,}", para): continue
            if len(cur) + len(para) + 2 <= MAX_CARD: cur = (cur + "\n\n" + para).strip(); continue
            if cur: pieces.append(cur)
            while len(para) > MAX_CARD:
                cut = para.rfind("\n", 0, MAX_CARD); cut = cut if cut > MAX_CARD // 3 else MAX_CARD
                pieces.append(para[:cut].strip()); para = para[cut:].strip()
            cur = para
        if cur: pieces.append(cur)
        for p in pieces:
            p = PRIVATE.sub("", p).strip()
            if len(p) >= 20: out.append({"label": path, "text": p, "kind": _kind_tags("", titles[-1] if titles else "", path), "section": titles[0] if titles else ""})

    for line in raw.splitlines():
        m = HEAD.match(line)
        if m:
            flush(); lvl = len(m.group(1))
            while stack and stack[-1][0] >= lvl: stack.pop()
            stack.append((lvl, m.group(2).strip())); continue
        if line.lstrip().startswith(">"): continue                     # usage and tailoring notes
        body.append(line)
    flush()
    return out


# ---------------------------------------------------------------- the fact base
def passages(raw: str) -> list[dict]:
    """Every evidence passage of a master, in file order, each {id, label, text, kind}. Same text twice (EN copy and original): once."""
    key = hash(raw)
    if _cache.get("key") == key: return _cache["passages"]
    ps = _card_passages(raw) if is_cards(raw) else _wiki_passages(raw)
    from pipeline import verify
    seen, out = set(), []
    for p in ps:
        k = verify.norm(p["text"])[:160]
        if k in seen: continue
        seen.add(k); p["id"] = len(out); out.append(p)
    _cache.update(key=key, passages=out, index=None)
    return out


def _piece(p): return f"[{p['label']}]\n{p['text']}"


def evidence_text(raw: str) -> str:
    """All the evidence as one text: what the judge reads (when it fits) and what every quote is checked against."""
    return "\n\n".join(_piece(p) for p in passages(raw))


def stats(raw: str) -> dict:
    ps = passages(raw)
    return {"layout": "fact cards" if is_cards(raw) else "headings", "passages": len(ps), "chars": len(evidence_text(raw)),
            "whole": len(evidence_text(raw)) <= MAX_PACK}


def _index(ps):
    if _cache.get("index") is not None: return _cache["index"]
    df, docs = {}, []
    for p in ps:
        t = toks(p["label"] + " " + p["text"]); docs.append(t)
        for w in set(t): df[w] = df.get(w, 0) + 1
    _cache["index"] = (docs, df, sum(len(d) for d in docs) / max(1, len(docs)))
    return _cache["index"]


def _bm25(q, ps, k=PER_REQ):
    docs, df, avg = _index(ps)
    terms = {}
    for t in toks(q):
        terms[t] = max(terms.get(t, 0), 1.0)
        for e in EXPAND.get(t, []): terms[e] = max(terms.get(e, 0), 0.5)
    n, scored = len(ps), []
    for p, d in zip(ps, docs):
        tf, s = {}, 0.0
        for t in d: tf[t] = tf.get(t, 0) + 1
        for t, wt in terms.items():
            f = tf.get(t)
            if not f: continue
            idf = math.log(1 + (n - df.get(t, 0) + 0.5) / (df.get(t, 0) + 0.5))
            s += wt * idf * f * 2.4 / (f + 1.4 * (0.25 + 0.75 * len(d) / avg))
        if s > 0: scored.append((s, p))
    scored.sort(key=lambda x: -x[0])
    return [p for _, p in scored[:k]]


def judge_text(cv_text: str, requirements: list[str]) -> str:
    """What the judge reads for one job. `cv_text` is the stored evidence text (evidence_text of the master). When it fits in MAX_PACK
    it is returned WHOLE: the judge sees every fact. Otherwise the best passages for each requirement, plus the header, languages,
    education and dated roles, in file order."""
    if len(cv_text or "") <= MAX_PACK: return cv_text or ""
    ps = [{"label": m.group(1), "text": m.group(2).strip(), "kind": "experience"} for m in re.finditer(r"^\[(.+?)\]\n(.*?)(?=^\[.+?\]\n|\Z)", cv_text, re.M | re.S)]
    if not ps: return cv_text[:MAX_PACK]
    for i, p in enumerate(ps): p["id"] = i; p["kind"] = _kind_tags("", p["label"], p["label"])
    _cache["index"] = None if _cache.get("index_for") != hash(cv_text) else _cache.get("index")
    _cache["index_for"] = hash(cv_text)
    chosen = {p["id"]: p for p in ps if p["kind"] in ("language", "roles")}
    if any(re.search(r"degree|bachelor|master|diplom|bac\s*\+|universit|certif|école|ecole", r, re.I) for r in requirements):
        chosen.update({p["id"]: p for p in ps if p["kind"] == "education"})
    for r in requirements:
        for p in _bm25(r, ps): chosen.setdefault(p["id"], p)
    parts, size = [], 0
    for p in sorted(chosen.values(), key=lambda p: p["id"]):
        piece = _piece(p)
        if size + len(piece) > MAX_PACK: break
        parts.append(piece); size += len(piece) + 2
    return "\n\n".join(parts)


def target_tracks(raw: str) -> list[str]:
    """The person's own target tracks (the TRACK INDEX table's first column): the best hint for the job titles to search."""
    out, on = [], False
    for l in raw.splitlines():
        if re.match(r"^#{1,3}\s+TRACK INDEX", l, re.I): on = True; continue
        if on and HEAD.match(l): break
        if on and l.startswith("|") and not re.match(r"\|\s*-", l):
            c = [x.strip() for x in l.strip().strip("|").split("|")]
            if c and c[0] and c[0].lower() != "track": out.append(c[0])
    return out
