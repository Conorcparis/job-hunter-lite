"""The free screen's learner (pipeline/learner.py): off until there is enough evidence AND it clearly beats the plain screen
on your own clicks; on when it does; and the free screen really uses it. No network. Run: python tests/test_learner.py"""
import os, random, shutil, sys, tempfile
from datetime import date
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp()); os.environ["ASX_ROOT"] = str(TMP)
for k in ("OPENROUTER_API_KEY", "ASX_LLM_PROVIDER"): os.environ.pop(k, None)
shutil.copytree(SRC / "skills", TMP / "skills"); os.chdir(TMP); sys.path.insert(0, str(SRC))

from asx import config, db
from pipeline import learner
from workflows import daily_jobs as wf

config.write_default_config(); db.init_db()
today = date.today().isoformat()
def answers(rnd): return {"skills_fit": rnd.random(), "seniority_fit": rnd.random(), "domain_fit": rnd.random(), "wrong_function": rnd.random()}
def decide(n, rule, seed):
    rnd = random.Random(seed)
    for i in range(n):
        a = answers(rnd)
        db.put_record("job", f"d{seed}-{i}", {"id": f"d{seed}-{i}", "title": "x", "free_answers": a}, "applied" if rule(a, rnd) else "skipped")

# ---------------------------------------------------------------- 1. too few decisions: off, and says why
decide(12, lambda a, r: a["seniority_fit"] > .5, 1)
m = learner.train()
assert not m["active"] and "learns after 20 decisions" in m["why"], m
a = {"skills_fit": .2, "seniority_fit": .9, "domain_fit": .5, "wrong_function": .4}
assert learner.score(a, m) == round((.2 + .9 + .5 + .6) / 4, 4), "off = the plain screen, unchanged"
print("ok: under 20 decisions the learner is off and says why; the screen is unchanged")

# ---------------------------------------------------------------- 2. enough decisions but no real pattern: stays off
with db.connect() as cn: cn.execute("DELETE FROM records WHERE ns='job'")
decide(70, lambda a, r: r.random() < .3, 2)
m = learner.train()
assert m["decisions"] == 70 and not m["active"] and "not clearly better" in m["why"], m
print(f"ok: random clicks: {m['cv_auc']:.2f} vs screen {m['screen_auc']:.2f}, stays off")

# ---------------------------------------------------------------- 3. a real preference the plain screen misses: switches on
with db.connect() as cn: cn.execute("DELETE FROM records WHERE ns='job'")
decide(80, lambda a, r: a["seniority_fit"] - .6 * a["skills_fit"] + r.gauss(0, .15) > .25, 3)
m = learner.train()
assert m["active"] and m["cv_auc"] > .85 and m["cv_auc"] > m["screen_auc"] + learner.MARGIN, m
hi, lo = {"skills_fit": .1, "seniority_fit": .95, "domain_fit": .5, "wrong_function": .5}, {"skills_fit": .95, "seniority_fit": .1, "domain_fit": .5, "wrong_function": .5}
assert learner.score(hi, m) > learner.score(lo, m), "the learned preference moves the score"
print(f"ok: a real preference: {m['cv_auc']:.2f} vs screen {m['screen_auc']:.2f}, switches on and moves the score")

# ---------------------------------------------------------------- 4. the free screen uses it in a run
db.set_state("profile", {"target_roles": ["Operations Director"], "seniority": "senior", "years_experience": 15, "skills": [], "languages": []})
db.set_state("cv_text", "Operations director.")
for i, t in enumerate(["Operations Director", "Head of Operations", "Operations Manager"]):
    db.put_record("job", f"c{i}", {"id": f"c{i}", "title": t, "company": f"Co{i}", "location": "Lyon", "url": f"https://x/{i}",
                                   "description": "Run operations. 10 years experience. " * 20, "first_seen": today, "direct": True, "source": "x"}, "candidate")
wf.jev_screen(config.load_config(), db.get_state("profile"))
js = [j for _, _, j in db.list_records("job") if j["id"].startswith("c")]
assert all(j["screened_by"] == "free+learned" and j["free_answers"] for j in js), [j.get("screened_by") for j in js]
assert all(j["jev"] == learner.score(j["free_answers"], m) for j in js)
print("ok: with Jev off, the run screens with the free screen blended with what it learned")
print("\nLEARNER TESTS PASSED")
