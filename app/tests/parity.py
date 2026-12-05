"""Check the phone (JS) engine gives the same plans, predictions and twin updates as the Python engine."""
import json, random, subprocess, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from ero_coach.model import SharedModel, EffortPredictor, History
from ero_coach.planner import choose
from ero_coach.parser import parse_offline
from ero_coach.schema import UserProfile, DailyCheckIn

d = json.loads((ROOT / "out" / "shared_model.json").read_text())
sm = SharedModel(); sm.b0, sm.w, sm.mu, sm.sd, sm.resid_var = d["b0"], np.array(d["w"]), np.array(d["mu"]), np.array(d["sd"]), d["resid_var"]
rng = random.Random(7); scen = []; expected = []
SY = ["cramps", "joint_pain", "hot_flush", "bloating", "headache"]
for u in range(40):
    prof = dict(user_id=f"u{u}", age=30, life_stage="prefer_not_to_say", experience=rng.randint(0, 2),
                goal=rng.choice(["strength", "hypertrophy", "general"]),
                equipment=rng.choice([["bodyweight", "dumbbell", "barbell", "machine", "cable"], ["bodyweight", "dumbbell"]]))
    P = UserProfile(**{**prof, "equipment": tuple(prof["equipment"])}); pred = EffortPredictor(sm); h = History()
    steps = []; out = []; day = 0
    for s in range(12):
        day += rng.randint(0, 3)
        c = dict(date_index=day, time_min=rng.choice([15, 20, 25, 30, 40, 45, 60, 90]), target_region=rng.choice(["lower", "upper", "full"]),
                 sleep=rng.randint(1, 5), energy=rng.randint(1, 5), soreness=rng.randint(1, 5), symptoms=rng.sample(SY, rng.randint(0, 2)))
        rpe = rng.randint(2, 10)
        C = DailyCheckIn(**{**c, "symptoms": tuple(c["symptoms"])})
        try:
            dec = choose(P, C, pred, h)
        except ValueError:
            steps.append({"c": c, "rpe": rpe}); out.append(None); continue
        out.append({"cid": dec.chosen.candidate_id, "dur": dec.chosen.duration_min, "n": dec.candidates_considered,
                    "t": dec.target_rpe, "mu": dec.predicted_rpe, "sd": dec.predicted_sd})
        pred.observe(P, C, dec.chosen, h, rpe); h.update(day, rpe, dec.chosen.duration_min)
        steps.append({"c": c, "rpe": rpe})
    st = pred.states[P.user_id]
    scen.append({"p": prof, "steps": steps}); expected.append({"out": out, "m": st.m.tolist()})
texts = ["I have 30 minutes. I slept poorly but want to train legs.", "45 mins upper, knees hurt", "an hour full body, feeling great",
         "on my period, cramps, 20 min", "what is RPE?", "I nearly fainted last session", "1.5 hours legs, really sore, bloated", "tired, headache"]
pexp = [{k: (list(v) if isinstance(v, tuple) else v) for k, v in parse_offline(t).items()} for t in texts]
js = subprocess.run(["node", str(Path(__file__).with_name("parity_run.js"))], input=json.dumps({"scen": scen, "texts": texts}),
                    capture_output=True, text=True, check=True)
got = json.loads(js.stdout)
bad = 0; n = 0
for e, g in zip(expected, got["scen"]):
    for a, b in zip(e["out"], g["out"]):
        n += 1
        if (a is None) != (b is None) or (a and (a["cid"] != b["cid"] or a["dur"] != b["dur"] or a["n"] != b["n"] or abs(a["mu"] - b["mu"]) > 0.011 or abs(a["sd"] - b["sd"]) > 0.011 or abs(a["t"]-b["t"])>1e-9)):
            bad += 1; print("MISMATCH", a, b)
    if max(abs(x - y) for x, y in zip(e["m"], g["m"])) > 1e-6: bad += 1; print("TWIN MISMATCH", e["m"], g["m"])
for t, a, b in zip(texts, pexp, got["parse"]):
    if a != b: bad += 1; print("PARSE MISMATCH", t, a, b)
print(f"{n} plan decisions + {len(scen)} twin states + {len(texts)} parses compared; mismatches: {bad}")
sys.exit(1 if bad else 0)
