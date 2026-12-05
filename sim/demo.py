"""The board's first demonstration, end to end.

"I have 30 minutes. I slept poorly but want to train legs."
-> structured check-in -> rule-approved candidates -> personal prediction -> plan + explanation
-> she reports it felt harder than predicted -> personal state updates -> next sessions change.

Run:  python -m sim.demo
"""
import json

import numpy as np

from ero_coach.model import SharedModel, EffortPredictor, History, shared_features
from ero_coach.parser import parse
from ero_coach.planner import choose, explain, explain_with_model
from ero_coach.schema import UserProfile, DailyCheckIn
from sim.run_experiments import logged_trajectory, OUT
from sim.synth import GROUPS, make_user


def train_shared():
    rng = np.random.default_rng(1)
    X, y = [], []
    for j, u in enumerate(make_user(i, g, rng) for g in GROUPS for i in range(80)):
        for c, plan, h, rpe in logged_trajectory(u, 100 + j):
            X.append(shared_features(u.profile, c, plan, h)); y.append(rpe)
    m = SharedModel().fit(np.array(X), np.array(y))
    OUT.mkdir(exist_ok=True)
    (OUT / "shared_model.json").write_text(json.dumps(
        {"b0": m.b0, "w": m.w.tolist(), "mu": m.mu.tolist(), "sd": m.sd.tolist(), "resid_var": m.resid_var}))
    return m


def run():
    pred = EffortPredictor(train_shared())
    maya = UserProfile("maya", 24, "regular_cycle", experience=1)
    h, last = History(), None
    script = [
        (0, "I have 30 minutes. I slept poorly but want to train legs.", 9),
        (2, "45 mins today, upper body please. Slept ok.", 8),
        (4, "Got an hour, full body. Slept well, feeling strong.", 7),
        (7, "30 min legs again, slept badly", 7),
    ]
    for day, text, reported in script:
        fields, src = parse(text)
        print("=" * 78)
        print(f"Day {day} | user: {text}")
        print(f"parsed ({src}): {fields}")
        if fields["refuse"]:
            from ero_coach.prompts import SAFETY_REPLY
            print(SAFETY_REPLY); continue
        if fields["needs_clarification"]:
            print("How much time do you have, and what would you like to train?"); continue
        c = DailyCheckIn(day, fields["time_min"], fields["target_region"], fields["sleep"],
                         fields["energy"], fields["soreness"], fields["symptoms"])
        d = choose(maya, c, pred, h)
        msg, how = explain_with_model(d, last)
        print(f"[coach message from {how}]")
        print(msg)
        print(f"[model] predicted {d.predicted_rpe:.1f} +/- {d.predicted_sd:.1f}; personal state {pred.personal_summary('maya').get('overall_offset')}")
        print(f"--> she reports RPE {reported}")
        pred.observe(maya, c, d.chosen, h, reported)
        h.update(day, reported, d.chosen.duration_min)
        last = (d.predicted_rpe, reported)
    print("=" * 78)
    print("personal state (mean, sd):", pred.personal_summary("maya"))


if __name__ == "__main__":
    run()
