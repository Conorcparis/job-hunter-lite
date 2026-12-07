"""Quote arithmetic, in code only (the model proposes phases and days, never prices or totals).
Day rate: the rate stated in the gig when there is one (parsed here from brief_extract.stated_rate_text), else the default
(config career.day_rate_eur = 600). Always editable; totals are recomputed on every edit."""
from __future__ import annotations

import re
from datetime import date, timedelta

from asx import config

RATE = re.compile(r"(\d{2,4}(?:[   .,]\d{3})?)\s*(?:€|eur|euros?)?\s*(?:HT|H\.T\.)?\s*(?:/|par|per|a|an|un)?\s*(?:j\b|jour|day|d\b)", re.I)
TJM = re.compile(r"(?:TJM|day rate|daily rate|taux journalier)\D{0,15}(\d{2,4}(?:[   .,]\d{3})?)", re.I)


def parse_rate(text: str | None) -> float | None:
    """'TJM 650 € HT' / '€700/day' / '600 euros par jour' -> 650 / 700 / 600. Ranges ('600-700 €/j') -> the low end."""
    if not text: return None
    for rx in (TJM, RATE):
        m = rx.search(text)
        if m:
            v = float(re.sub(r"[   .,]", "", m.group(1)))
            if 100 <= v <= 5000: return v
    return None


def build(phases: list[dict], stated_rate_text: str | None = None, rate: float | None = None, discount_pct: float = 0.0,
          vat_rate: float | None = None) -> dict:
    cfg = config.load_config()["career"]
    stated = parse_rate(stated_rate_text)
    day_rate = float(rate if rate is not None else (stated or cfg["day_rate_eur"]))
    lines = [{"name": p["name"], "deliverable": p.get("deliverable", ""), "days": float(p["days"]),
              "amount": round(float(p["days"]) * day_rate, 2)} for p in phases]
    days = round(sum(l["days"] for l in lines), 2)
    subtotal = round(sum(l["amount"] for l in lines), 2)
    discount = round(subtotal * discount_pct / 100, 2)
    total_ht = round(subtotal - discount, 2)
    vat = vat_rate if vat_rate is not None else cfg.get("vat_rate")
    vat_amount = round(total_ht * vat / 100, 2) if vat else None
    return {"day_rate": day_rate, "rate_source": "your edit" if rate is not None else ("stated in the gig" if stated else "default"),
            "stated_rate_text": stated_rate_text, "lines": lines, "days": days, "subtotal": subtotal, "discount_pct": discount_pct,
            "discount": discount, "total_ht": total_ht, "vat_rate": vat, "vat_amount": vat_amount,
            "total_ttc": round(total_ht + vat_amount, 2) if vat_amount is not None else None, "currency": "EUR",
            "valid_until": (date.today() + timedelta(days=cfg["quote_validity_days"])).isoformat()}
