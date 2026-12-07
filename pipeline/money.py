"""Money in the person's own currency (owner 30 Nov 2026: "local currency so euros for eurozone, dollars for the States").
OpenRouter bills in US dollars and Lite counts in dollars; the screens show ABOUT-amounts in the currency of the country you
search in (Where you search). Rates: the European Central Bank's daily reference rates, fetched at most once a day (no data
about you is sent); if that fails, the last rates fetched, else a bundled table marked approximate. State "fx" via asx.db."""
import re
from datetime import date

import requests

from asx import config, db

ECB = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
EURO = ("fr", "de", "be", "nl", "ie", "es", "it", "at", "pt", "lu", "fi", "gr", "sk", "si", "ee", "lv", "lt", "mt", "cy", "hr")
CURRENCY = {**{c: "EUR" for c in EURO}, "us": "USD", "gb": "GBP", "ch": "CHF", "ca": "CAD", "au": "AUD", "nz": "NZD",
            "in": "INR", "sg": "SGD", "za": "ZAR", "br": "BRL", "mx": "MXN", "pl": "PLN", "se": "SEK", "no": "NOK", "dk": "DKK", "jp": "JPY"}
SYMBOL = {"EUR": "€", "USD": "$", "GBP": "£", "CHF": "CHF ", "CAD": "CA$", "AUD": "A$", "NZD": "NZ$", "INR": "₹", "SGD": "S$",
          "ZAR": "R ", "BRL": "R$", "MXN": "MX$", "PLN": "PLN ", "SEK": "SEK ", "NOK": "NOK ", "DKK": "DKK ", "JPY": "¥"}
NAME = {"EUR": "euros", "USD": "US dollars", "GBP": "pounds", "CHF": "Swiss francs", "CAD": "Canadian dollars", "AUD": "Australian dollars",
        "NZD": "New Zealand dollars", "INR": "rupees", "SGD": "Singapore dollars", "ZAR": "rand", "BRL": "reais", "MXN": "Mexican pesos",
        "PLN": "zloty", "SEK": "Swedish kronor", "NOK": "Norwegian kroner", "DKK": "Danish kroner", "JPY": "yen"}
# Units of each currency for 1 euro. Used only when the ECB cannot be reached and nothing was fetched before: approximate.
FALLBACK = {"USD": 1.16, "GBP": 0.87, "CHF": 0.93, "CAD": 1.62, "AUD": 1.78, "NZD": 2.02, "INR": 102.0, "SGD": 1.51, "ZAR": 20.4,
            "BRL": 6.2, "MXN": 21.4, "PLN": 4.24, "SEK": 10.9, "NOK": 11.7, "DKK": 7.46, "JPY": 178.0}


def _fetch():                                           # network seam (patched in tests)
    return requests.get(ECB, timeout=3, headers={"User-Agent": "JobHunterLite (exchange rates, once a day)"}).text


def rates():
    """-> {"date", "rates": {code: units per euro}, "source": "ecb" | "cached" | "approximate"}"""
    fx = db.get_state("fx") or {}
    today = date.today().isoformat()
    if fx.get("fetched") == today: return fx
    if fx.get("tried") == today:                          # already failed today: no new wait on every page
        return dict(fx, source="cached") if fx.get("rates") else {"date": None, "rates": FALLBACK, "source": "approximate"}
    try:
        xml = _fetch()
        r = {m.group(1): float(m.group(2)) for m in re.finditer(r"currency=['\"]([A-Z]{3})['\"]\s+rate=['\"]([0-9.]+)['\"]", xml)}
        day = (re.search(r"time=['\"](\d{4}-\d{2}-\d{2})['\"]", xml) or [None, None])[1]
        if "USD" not in r: raise ValueError("no USD rate")
        fx = {"date": day, "rates": r, "source": "ecb", "fetched": date.today().isoformat()}
        db.set_state("fx", fx)
        return fx
    except (requests.RequestException, ValueError):
        db.set_state("fx", dict(fx, tried=today))
        if fx.get("rates"): return dict(fx, source="cached")
        return {"date": None, "rates": FALLBACK, "source": "approximate"}


def currency(cfg=None):
    cc = ((cfg or config.load_config())["pipeline"].get("place") or {}).get("country")
    return CURRENCY.get(cc or "", "USD")


def view():
    """For the page: how to turn US dollars into the person's currency. rate = units of that currency for 1 US dollar."""
    code = currency()
    if code == "USD": return {"code": "USD", "symbol": "$", "name": NAME["USD"], "rate": 1.0, "date": None, "source": "none"}
    fx = rates(); r = fx["rates"]
    per_usd = (1.0 if code == "EUR" else r.get(code, FALLBACK.get(code, 1.0))) / r.get("USD", FALLBACK["USD"])
    return {"code": code, "symbol": SYMBOL.get(code, code + " "), "name": NAME.get(code, code), "rate": round(per_usd, 6),
            "date": fx.get("date"), "source": fx["source"]}


def about(usd, m=None):
    """'€0.10' for 0.12 US dollars when you search in France: two decimals, the person's currency."""
    m = m or view()
    v = usd * m["rate"]
    return f"{m['symbol']}{v:,.2f}" if m["code"] != "JPY" else f"{m['symbol']}{v:,.0f}"
