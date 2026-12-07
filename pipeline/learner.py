"""Learns from YOUR clicks: a small logistic regression on the free screen's answers, trained on the jobs you applied to
(applied, interviewing, offer, accepted, rejected after applying = 1) against the jobs you skipped (0). Plain Python,
no library, trained in milliseconds at the start of each run. Nothing leaves this computer.

It only switches on with enough evidence (MIN_DECISIONS, at least MIN_EACH of each kind), and only if, on your own
decisions, it clearly ranks better than the screen alone in a repeated 5-fold check (never scoring a job it learned from):
at least MARGIN better, and at least MIN_AUC. Until then the screen is unchanged.
Measured 27 Nov 2026 on 71 real decisions (19 applied, 52 skipped): no feature, not even Jev's own answers, predicted
the applications (AUC 0.45-0.57; most came from recruiter emails, not the boards), so on that data the learner stays off.
(Leave-one-out was tried first and rejected: on small noisy sets it scores far below chance, 0.19 there.)
State "free_screen_model": weights, the feature scaling, how many decisions, and the check's result."""
import math, random
from datetime import date

from asx import db

FEATURES = ("skills_fit", "seniority_fit", "domain_fit", "fit_function")
POS = {"applied", "interviewing", "offer", "accepted", "rejected"}
NEG = {"skipped"}
MIN_DECISIONS, MIN_EACH = 20, 5
MARGIN, MIN_AUC, FOLDS, REPEATS = 0.05, 0.60, 5, 4


def _x(a):
    return [float(a.get("skills_fit", 0.5)), float(a.get("seniority_fit", 0.5)), float(a.get("domain_fit", 0.5)),
            1.0 - float(a.get("wrong_function", 0.5))]


def _fit(X, y, l2=1.0, steps=400, lr=0.3):
    n, d = len(X), len(X[0])
    mu = [sum(r[k] for r in X) / n for k in range(d)]
    sd = [math.sqrt(sum((r[k] - mu[k]) ** 2 for r in X) / n) or 1.0 for k in range(d)]
    Z = [[(r[k] - mu[k]) / sd[k] for k in range(d)] for r in X]
    pos = sum(y); wpos, wneg = n / (2 * max(pos, 1)), n / (2 * max(n - pos, 1))          # balanced: few applies, many skips
    w, b = [0.0] * d, 0.0
    for _ in range(steps):
        gw, gb = [l2 * wk / n for wk in w], 0.0
        for z, t in zip(Z, y):
            p = 1 / (1 + math.exp(-(sum(wk * zk for wk, zk in zip(w, z)) + b)))
            g = (p - t) * (wpos if t else wneg) / n
            gb += g
            for k in range(d): gw[k] += g * z[k]
        w = [wk - lr * gk for wk, gk in zip(w, gw)]; b -= lr * gb
    return {"w": w, "b": b, "mu": mu, "sd": sd}


def _p(m, a):
    z = [(v - m["mu"][k]) / m["sd"][k] for k, v in enumerate(_x(a))]
    return 1 / (1 + math.exp(-(sum(w * x for w, x in zip(m["w"], z)) + m["b"])))


def _auc(y, s):
    pos = [b for a, b in zip(y, s) if a]; neg = [b for a, b in zip(y, s) if not a]
    if not pos or not neg: return 0.5
    return sum((p > q) + 0.5 * (p == q) for p in pos for q in neg) / (len(pos) * len(neg))


def _composite(a):
    return (a["skills_fit"] + a["seniority_fit"] + a["domain_fit"] + (1 - a["wrong_function"])) / 4


def decisions():
    """-> [(answers, 1|0)] for every job you decided that has screen answers (the free screen's, else Jev's)."""
    out = []
    for _, st, j in db.list_records("job", list(POS | NEG)):
        a = j.get("free_answers") or j.get("jev_answers")
        if a and all(k in a for k in ("skills_fit", "seniority_fit", "domain_fit", "wrong_function")):
            out.append((a, 1 if st in POS else 0))
    return out


def train():
    """Retrain on all your decisions. -> the model state (also saved), with "active" saying whether it is used."""
    rows = decisions(); y = [t for _, t in rows]; npos = sum(y); nneg = len(y) - npos
    st = {"decisions": len(y), "applied": npos, "skipped": nneg, "trained_on": date.today().isoformat(), "active": False}
    if len(y) < MIN_DECISIONS or npos < MIN_EACH or nneg < MIN_EACH:
        st["why"] = f"learns after {MIN_DECISIONS} decisions with at least {MIN_EACH} applied and {MIN_EACH} skipped (now {npos} and {nneg})"
        db.set_state("free_screen_model", st); return st
    X = [_x(a) for a, _ in rows]
    st["cv_auc"] = round(cross_auc(X, y, [a for a, _ in rows]), 3)
    st["screen_auc"] = round(_auc(y, [_composite(a) for a, _ in rows]), 3)
    st.update(_fit(X, y)); st["active"] = st["cv_auc"] >= max(MIN_AUC, st["screen_auc"] + MARGIN)
    st["why"] = (f"on your {len(y)} decisions it ranks {st['cv_auc']:.2f} vs the screen alone {st['screen_auc']:.2f}"
                 + ("" if st["active"] else ": not clearly better yet, so it is not used"))
    db.set_state("free_screen_model", st)
    return st


def cross_auc(X, y, answers):
    """Repeated stratified k-fold: each job is scored by a model that never saw it; AUC averaged over the repeats."""
    pos, neg, out = [i for i, t in enumerate(y) if t], [i for i, t in enumerate(y) if not t], []
    for r in range(REPEATS):
        rnd = random.Random(r); p, n = pos[:], neg[:]; rnd.shuffle(p); rnd.shuffle(n)
        fold = {i: k % FOLDS for k, i in enumerate(p)} | {i: k % FOLDS for k, i in enumerate(n)}
        s = [0.0] * len(y)
        for f in range(FOLDS):
            tr = [i for i in range(len(y)) if fold[i] != f]
            m = _fit([X[i] for i in tr], [y[i] for i in tr])
            for i in range(len(y)):
                if fold[i] == f: s[i] = _p(m, answers[i])
        out.append(_auc(y, s))
    return sum(out) / len(out)


def score(a, model=None):
    """The screen composite, blended half-and-half with your learned preference when the model is active."""
    m = model if model is not None else db.get_state("free_screen_model")
    c = _composite(a)
    return round(0.5 * c + 0.5 * _p(m, a), 4) if m and m.get("active") else round(c, 4)
