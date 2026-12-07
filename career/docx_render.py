"""DOCX output (the main, editable file) implementing the master's [CV-FORMAT-STANDARD]:
A4; margins top 620 / bottom 600 / left-right 850 DXA; Arial; name 18pt bold; headline 11.5pt bold; section headings 11pt bold
caps (built-in Heading 1, for ATS) with a thin bottom rule; body 10pt justified; contact 9.5pt; job line 10.5pt bold with dates
right-aligned by a right tab; sub-lines 10pt italic; real bullets; black only; no tables, text boxes, images or header/footer
content; pipes and commas as separators; Education and Certifications as separate headings; tech stack one category per line."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor, Twips

BLACK = RGBColor(0, 0, 0)
# STANDING RULE 23/10/2026: the CV opens with the role fit
TITLES = {"en": {"profile": "PROFILE | ROLE FIT", "comp": "CORE COMPETENCIES", "exp": "PROFESSIONAL EXPERIENCE", "earlier": "EARLIER CAREER",
                 "tech": "TECH STACK", "edu": "EDUCATION", "cert": "CERTIFICATIONS", "lang": "LANGUAGES", "int": "INTERESTS"},
          "fr": {"profile": "PROFIL | ADÉQUATION AU POSTE", "comp": "COMPÉTENCES CLÉS", "exp": "EXPÉRIENCE PROFESSIONNELLE", "earlier": "EXPÉRIENCES ANTÉRIEURES",
                 "tech": "OUTILS", "edu": "FORMATION", "cert": "CERTIFICATIONS", "lang": "LANGUES", "int": "CENTRES D'INTÉRÊT"}}
MONTHS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


def _font(run, size: float, bold: bool = False, italic: bool = False) -> None:
    run.font.name = "Arial"; run.font.size = Pt(size); run.font.bold = bold; run.font.italic = italic
    run.font.color.rgb = BLACK
    rpr = run._element.get_or_add_rPr(); rf = rpr.find(qn("w:rFonts"))
    if rf is None: rf = OxmlElement("w:rFonts"); rpr.append(rf)
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"): rf.set(qn(a), "Arial")


def _doc() -> tuple[Document, float]:
    d = Document()
    s = d.sections[0]
    s.orientation = WD_ORIENT.PORTRAIT; s.page_width, s.page_height = Twips(11906), Twips(16838)          # A4
    s.top_margin, s.bottom_margin, s.left_margin, s.right_margin = Twips(620), Twips(600), Twips(850), Twips(850)
    s.header.is_linked_to_previous = True; s.footer.is_linked_to_previous = True
    for name in ("Normal", "List Bullet", "Heading 1"):
        st = d.styles[name]; st.font.name = "Arial"; st.font.color.rgb = BLACK
        rf = st.element.get_or_add_rPr().find(qn("w:rFonts"))
        if rf is not None:                                   # theme fonts (Calibri) would override Arial: remove them
            for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"): rf.attrib.pop(qn(a), None)
            for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"): rf.set(qn(a), "Arial")
    d.styles["Normal"].font.size = Pt(10)
    pf = d.styles["Normal"].paragraph_format; pf.space_after = Pt(0); pf.space_before = Pt(0)
    usable = (11906 - 2 * 850)
    return d, usable


def _p(d, text: str = "", size: float = 10, bold=False, italic=False, align=None, after: float = 0, before: float = 0, style=None):
    p = d.add_paragraph(style=style)
    if text:
        for i, part in enumerate(re.split(r"(\*\*[^*]+\*\*)", text)):          # **bold** spans from the model
            if not part: continue
            b = part.startswith("**") and part.endswith("**")
            _font(p.add_run(part[2:-2] if b else part), size, bold or b, italic)
    p.paragraph_format.space_after, p.paragraph_format.space_before = Pt(after), Pt(before)
    if align: p.alignment = align
    return p


def _heading(d, text: str) -> None:
    _p(d, "", 4)                                                                   # blank spacer before major sections
    p = d.add_paragraph(style="Heading 1"); p.paragraph_format.space_before = Pt(0); p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    _font(p.add_run(text.upper()), 11, bold=True)
    ppr = p._p.get_or_add_pPr(); bdr = OxmlElement("w:pBdr"); bot = OxmlElement("w:bottom")
    for k, v in (("w:val", "single"), ("w:sz", "4"), ("w:space", "1"), ("w:color", "000000")): bot.set(qn(k), v)
    bdr.append(bot); ppr.append(bdr)


def _bullet(d, text: str, size: float = 10) -> None:
    p = _p(d, text, size, style="List Bullet", align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    p.paragraph_format.keep_together = True


def _job_line(d, usable: int, left: str, right: str) -> None:
    p = d.add_paragraph(); p.paragraph_format.tab_stops.add_tab_stop(Twips(usable), WD_TAB_ALIGNMENT.RIGHT)
    p.paragraph_format.space_before = Pt(5); p.paragraph_format.keep_with_next = True
    _font(p.add_run(left), 10.5, bold=True); _font(p.add_run("\t" + right), 10.5, bold=True)


def _contact(master, lang: str) -> tuple[str, list[str]]:
    raw = (master.contact.get(lang) or master.contact.get("en") or "").splitlines()
    lines = [re.sub(r"\*\*", "", l).strip() for l in raw if l.strip() and l.strip() != "---"]
    name = lines[0].title() if lines and lines[0].isupper() else (lines[0] if lines else "")
    return name, lines[1:]


def cv(content: dict, master, lang: str, out: Path) -> Path:
    T = TITLES[lang]; d, usable = _doc()
    name, contact = _contact(master, lang)
    _p(d, name.upper(), 18, bold=True)
    _p(d, content["headline"], 11.5, bold=True, after=2)
    for line in contact: _p(d, line, 9.5)
    _heading(d, T["profile"])
    for para in content["profile"]: _p(d, para, 10, align=WD_ALIGN_PARAGRAPH.JUSTIFY, after=3)
    if content["competencies"]:
        _heading(d, T["comp"])
        for c in content["competencies"]: _bullet(d, f"**{c['label']}:** {c['details']}")
    _heading(d, T["exp"])
    for e in content["experience"]:
        _job_line(d, usable, f"{e['position']} | {e['company']}", e["dates"])
        sub = " | ".join(x for x in (e.get("location", ""), e.get("summary", "")) if x)
        if sub: _p(d, sub, 10, italic=True)
        for b in e.get("bullets") or []: _bullet(d, b["text"])
        for g in e.get("groups") or []:
            _p(d, g["title"], 10, bold=True, before=2)
            for b in g["bullets"]: _bullet(d, b["text"])
    if content["earlier_career"]:
        _heading(d, T["earlier"])
        for b in content["earlier_career"]: _bullet(d, b["text"])
    if content["tech_stack"]:
        _heading(d, T["tech"])
        for t in content["tech_stack"]: _p(d, f"**{t['label']}:** {t['details']}", 10)
    if content["education"]:
        _heading(d, T["edu"])
        for x in content["education"]: _bullet(d, x)
    if content["certifications"]:
        _heading(d, T["cert"])
        for x in content["certifications"]: _bullet(d, x)
    if content.get("languages"): _heading(d, T["lang"]); _p(d, content["languages"], 10)
    if content.get("interests"): _heading(d, T["int"]); _p(d, content["interests"], 10, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    out.parent.mkdir(parents=True, exist_ok=True); d.save(out); return out


DATES = re.compile(r"(19|20)\d\d|present|today|aujourd|depuis|since", re.I)


def markdown(text: str, out: Path) -> Path:
    """A document written elsewhere (Claude Desktop through daily_jobs_mcp.py) as Markdown, in the same format standard:
    '# ' name line (18pt), '## ' section heading (caps + rule), '### a | b | dates' job line with the last part right-aligned
    when it holds a date, '- ' / '* ' bullets, '**bold**' spans, anything else a justified paragraph."""
    d, usable = _doc()
    for raw in (text or "").splitlines():
        line = raw.rstrip()
        if not line.strip() or line.strip() in ("---", "***"): continue
        if line.startswith("# "): _p(d, line[2:].strip(), 18, bold=True)
        elif line.startswith("## "): _heading(d, line[3:].strip().strip("*"))
        elif line.startswith("### "):
            parts = [x.strip() for x in line[4:].strip().strip("*").split("|")]
            if len(parts) > 1 and DATES.search(parts[-1]): _job_line(d, usable, " | ".join(parts[:-1]), parts[-1])
            else: _p(d, " | ".join(parts), 10.5, bold=True, before=5)
        elif re.match(r"^\s*[-*•]\s+", line): _bullet(d, re.sub(r"^\s*[-*•]\s+", "", line))
        else: _p(d, line.strip(), 10, align=WD_ALIGN_PARAGRAPH.JUSTIFY, after=3)
    out.parent.mkdir(parents=True, exist_ok=True); d.save(out); return out


def _today(lang: str) -> str:
    from asx import config
    t, city = date.today(), (config.load_config().get("career") or {}).get("city") or ""      # Setup page; empty = date only
    if lang == "fr": return f"{city + ', le ' if city else 'Le '}{t.day} {MONTHS_FR[t.month - 1]} {t.year}"
    return f"{city + ', ' if city else ''}{t.day} {t.strftime('%B %Y')}"


def letter(content: dict, master, lang: str, out: Path) -> Path:
    d, _ = _doc(); name, contact = _contact(master, lang)
    _p(d, name.upper(), 14, bold=True)
    for line in contact[:2]: _p(d, line, 9.5)
    _p(d, "", 10); _p(d, _today(lang), 10, align=WD_ALIGN_PARAGRAPH.RIGHT, after=10)
    _p(d, content["subject"], 10.5, bold=True, after=10)
    _p(d, content["salutation"], 10, after=6)
    for para in content["paragraphs"]: _p(d, para, 10.5, align=WD_ALIGN_PARAGRAPH.JUSTIFY, after=8)
    _p(d, content["closing"], 10.5, after=14); _p(d, name, 10.5, bold=True)
    out.parent.mkdir(parents=True, exist_ok=True); d.save(out); return out


def _money(v: float, lang: str) -> str:
    s = f"{v:,.2f}".replace(",", " ")
    return (s.replace(".", ",") + " €") if lang == "fr" else ("€" + s.replace(" ", ","))


def pitch(content: dict, master, lang: str, client: str, out: Path) -> Path:
    fr = lang == "fr"; q = content["quote"]; d, usable = _doc(); name, contact = _contact(master, lang)
    L = (lambda f, e: f if fr else e)
    _p(d, name.upper(), 14, bold=True)
    for line in contact[:2]: _p(d, line, 9.5)
    _p(d, "", 10); _p(d, content["title"], 14, bold=True)
    _p(d, f"{L('Pour', 'For')} : {client}" if fr else f"For: {client}", 10.5)
    _p(d, _today(lang), 10, after=4)
    _heading(d, L("VOTRE BESOIN", "YOUR NEED")); _p(d, content["understanding"], 10.5, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    _heading(d, L("DIAGNOSTIC", "DIAGNOSTIC"))
    for r in content["diagnostic"]:
        tag = L("constaté", "stated") if r["basis"] == "stated" else L("hypothèse à valider", "hypothesis to confirm")
        _bullet(d, f"**{r['pain']}** ({tag}) | {L('Impact', 'Impact')} : {r['impact']} | {L('Approche', 'Approach')} : {r['approach']}")
    _heading(d, L("RÉFÉRENCES", "PROOF POINTS"))
    for pp in content["proof_points"]: _bullet(d, pp["text"])
    _heading(d, L("PROPOSITION ET DEVIS", "PROPOSAL AND QUOTE"))
    _p(d, f"{L('Taux journalier', 'Day rate')} : {_money(q['day_rate'], lang)} {L('HT', 'excl. VAT')}", 10, after=4)
    for ln in q["lines"]:
        p = d.add_paragraph(); p.paragraph_format.tab_stops.add_tab_stop(Twips(usable), WD_TAB_ALIGNMENT.RIGHT)
        _font(p.add_run(f"{ln['name']} ({ln['days']:g} {L('j', 'days')})"), 10, bold=True); _font(p.add_run("\t" + _money(ln["amount"], lang)), 10)
        if ln.get("deliverable"): _p(d, ln["deliverable"], 9.5, italic=True)
    for label, v, bold in ((L("Sous-total", "Subtotal"), q["subtotal"], False),
                           *(((L(f"Remise {q['discount_pct']:g} %", f"Discount {q['discount_pct']:g}%"), -q["discount"], False),) if q["discount"] else ()),
                           (L("Total HT", "Total excl. VAT"), q["total_ht"], True),
                           *(((L(f"TVA {q['vat_rate']:g} %", f"VAT {q['vat_rate']:g}%"), q["vat_amount"], False),
                              (L("Total TTC", "Total incl. VAT"), q["total_ttc"], True)) if q.get("vat_amount") is not None else ())):
        p = d.add_paragraph(); p.paragraph_format.tab_stops.add_tab_stop(Twips(usable), WD_TAB_ALIGNMENT.RIGHT)
        p.paragraph_format.space_before = Pt(2); _font(p.add_run(label), 10, bold); _font(p.add_run("\t" + _money(v, lang)), 10, bold)
    _p(d, f"{L('Validité du devis', 'Quote valid until')} : {q['valid_until']}", 9.5, italic=True, before=4)
    if content["assumptions"]:
        _heading(d, L("HYPOTHÈSES", "ASSUMPTIONS"))
        for a in content["assumptions"]: _bullet(d, a)
    _heading(d, L("PROCHAINE ÉTAPE", "NEXT STEP")); _p(d, content["next_step"], 10.5)
    out.parent.mkdir(parents=True, exist_ok=True); d.save(out); return out
