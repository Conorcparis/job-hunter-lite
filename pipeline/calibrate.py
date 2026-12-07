"""Calibration report: how well do the stored scores (Jev composite, judge, final) agree with YOUR decisions?
Labels: positive = you applied (applied / interviewing / offer / accepted / declined / rejected / withdrawn), negative = skipped.
Read-only on the job records; writes only .as/calibration_report.md. `rescore_model` re-asks Jev (another version) about the
same labelled jobs, about $0.00003 a job, to compare versions before switching.
Caveat printed in the report: every labelled job already PASSED the current jev_floor, so this cannot show how many good
jobs the floor drops; it shows how well each score orders the jobs you saw."""
import json, random
from datetime import date
from asx import call, config, db
from . import rank

POS = ("applied", "interviewing", "offer", "accepted", "declined", "rejected", "withdrawn")
NEG = ("skipped",)
QUESTIONS = config.ROOT / "skills" / "jev_screen.questions.json"


def auc(pos: list, neg: list) -> float | None:
    """P(a random applied job scores above a random skipped one); ties count half."""
    if not pos or not neg: return None
    return sum((p > n) + 0.5 * (p == n) for p in pos for n in neg) / (len(pos) * len(neg))


def boot_ci(pos: list, neg: list, n: int = 1000, seed: int = 7) -> tuple | None:
    if not pos or not neg: return None
    rng, vals = random.Random(seed), []
    for _ in range(n):
        vals.append(auc([rng.choice(pos) for _ in pos], [rng.choice(neg) for _ in neg]))
    vals.sort(); return vals[int(0.025 * n)], vals[int(0.975 * n) - 1]


def labelled() -> list[tuple[int, dict]]:
    out = []
    for _, st, j in db.list_records("job", list(POS + NEG)):
        if j.get("jev") is None or not j.get("description"): continue        # minimal track marks have no scores
        out.append((1 if st in POS else 0, j))
    return out


def _row(name: str, rows: list, key) -> dict:
    pos = [key(j) for y, j in rows if y and key(j) is not None]
    neg = [key(j) for y, j in rows if not y and key(j) is not None]
    a, ci = auc(pos, neg), boot_ci(pos, neg)
    mean = lambda xs: round(sum(xs) / len(xs), 3) if xs else None
    return {"score": name, "n_pos": len(pos), "n_neg": len(neg), "auc": None if a is None else round(a, 3),
            "ci": None if ci is None else (round(ci[0], 3), round(ci[1], 3)), "mean_applied": mean(pos), "mean_skipped": mean(neg)}


def rescore(rows: list, model: str, profile: dict, jev_state) -> int:
    """Jev composite from another model version on the same labelled jobs (history excludes the job itself)."""
    qs, n = json.loads(QUESTIONS.read_text(encoding="utf-8")), 0
    decided = [j for _, j in rows]
    for _, j in rows:
        hist = [d for d in decided if d["id"] != j["id"]]
        a = call.jev_call(jev_state(profile, j, hist), qs, "calibrate", "rescore", skill="jev_screen", model=model)
        j["_rescored"] = rank.jev_composite(a); n += 1
    return n


def report(rescore_model: str | None = None, jev_state=None) -> str:
    cfg = config.load_config(); p = cfg["pipeline"]
    rows = labelled()
    stats = [_row("final (ranking score)", rows, lambda j: j.get("final")),
             _row("judge_adj (CV-evidenced fit, 0-10)", rows, lambda j: j.get("judge_adj")),
             _row(f"jev composite ({cfg['jev_model']})", rows, lambda j: j.get("jev"))]
    for q in ("skills_fit", "seniority_fit", "domain_fit", "wrong_function"):
        flip = q == "wrong_function"
        stats.append(_row(f"  jev {q}{' (inverted)' if flip else ''}", rows,
                          lambda j, q=q, flip=flip: None if not j.get("jev_answers") else (1 - j["jev_answers"][q] if flip else j["jev_answers"][q])))
    if rescore_model:
        rescore(rows, rescore_model, db.get_state("profile"), jev_state)
        stats.append(_row(f"jev composite ({rescore_model}, re-scored now)", rows, lambda j: j.get("_rescored")))
    pos_jev = sorted(round(j["jev"], 3) for y, j in rows if y)
    floor = p["jev_floor"]
    keep_all = max(0.0, (int(min(pos_jev) * 20) / 20)) if pos_jev else None      # highest 0.05 step that keeps every applied job
    L = [f"# Calibration report ({date.today().isoformat()})", "",
         f"Labelled jobs: **{sum(y for y, _ in rows)} applied** (incl. later rejected) vs **{sum(1 - y for y, _ in rows)} skipped**.",
         "AUC = chance that a random job you applied to scores above a random job you skipped (0.5 = no better than chance, "
         "1.0 = perfect). 95% interval from a bootstrap; with this few labels, intervals are wide.", "",
         "| score | applied | skipped | AUC [95% CI] | mean applied | mean skipped |", "|---|---|---|---|---|---|"]
    for s in stats:
        ci = f" [{s['ci'][0]}, {s['ci'][1]}]" if s["ci"] else ""
        L.append(f"| {s['score']} | {s['n_pos']} | {s['n_neg']} | {s['auc']}{ci} | {s['mean_applied']} | {s['mean_skipped']} |")
    L += ["", "## Jev floor", "",
          f"- Current `jev_floor`: **{floor}**. Lowest Jev composite among jobs you applied to: **{min(pos_jev) if pos_jev else 'n/a'}**.",
          f"- Highest floor (0.05 steps) that would still have kept every job you applied to: **{keep_all}**.",
          *([f"- With {rescore_model}: lowest composite among jobs you applied to: **{min(round(j['_rescored'], 3) for y, j in rows if y)}** "
             f"(would {'keep' if min(j['_rescored'] for y, j in rows if y) >= floor else 'DROP some of'} them at floor {floor})."]
            if rescore_model else []),
          "- Caveat: every labelled job already passed the current floor, so this data cannot show how many good jobs the floor "
          "drops. Raising the floor is only safe up to the value above; lowering it is a cost/coverage choice, not something these "
          "labels can measure.", "",
          "Nothing was changed. The floor changes only when you decide."]
    out = "\n".join(L)
    (config.AS_DIR / "calibration_report.md").write_text(out, encoding="utf-8")
    db.log_decision("daily_jobs", "calibration report", {"labelled": len(rows), "rescore_model": rescore_model})
    return out
