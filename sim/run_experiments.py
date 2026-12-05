"""Two experiments on synthetic users (see sim/synth.py for the caveats).

A. Prediction (offline replay). Same logged sessions for every method. Whole
   users are held out (5-fold by user) so the shared model never sees the test
   user; each method predicts session t using only sessions < t of that user.
   Methods: rules heuristic | her recent average | shared model | shared+personal
   | shared+personal+cycle (cycle features only for users who opted in).

B. Plan selection (closed loop). The coach picks each plan with a given
   predictor, the simulator returns how hard it really felt. We measure how
   often the session lands near today's target and how often it is too hard.
   Same check-ins and noise for every method (common random numbers).

Run:  python -m sim.run_experiments      (from the ero-coach folder)
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from ero_coach.model import (SharedModel, EffortPredictor, History, shared_features,
                             rules_predict, recent_average)
from ero_coach.planner import choose
from ero_coach.rules import generate_candidates
from sim.synth import GROUPS, make_user, make_checkin, true_rpe, schedule

N_PER_GROUP, N_SESSIONS, FOLDS, SEED = 100, 24, 5, 7
OUT = Path(__file__).resolve().parent.parent / "out"


def logged_trajectory(u, seed):
    """Sessions chosen by a random logging policy, with true reported RPE."""
    rng = np.random.default_rng(seed)
    h, rows = History(), []
    for k, (day, region) in enumerate(schedule(N_SESSIONS)):
        c = make_checkin(u, day, region, rng)
        cands = generate_candidates(u.profile, c)
        plan = cands[int(rng.integers(len(cands)))]
        snap = History(h.last_day, h.acute_load, list(h.rpes))
        rpe = true_rpe(u, c, plan, h.load_on(day), h.days_since(day), k, rng)
        rows.append((c, plan, snap, rpe))
        h.update(day, rpe, plan.duration_min)
    return rows


class RulesPredictor:
    def version(self):
        return "rules-heuristic/v0.1"

    def predict(self, profile, c, plan, h):
        return rules_predict(c, plan), 1.0

    def observe(self, *a, **k):
        pass


def closed_loop(u, predictor, seed):
    rng_days = np.random.default_rng(seed)       # same check-ins for every method
    h, out = History(), []
    for k, (day, region) in enumerate(schedule(N_SESSIONS)):
        c = make_checkin(u, day, region, rng_days)
        d = choose(u.profile, c, predictor, h)
        noise_rng = np.random.default_rng(seed * 1000 + k)   # same noise draw for every method
        rpe = true_rpe(u, c, d.chosen, h.load_on(day), h.days_since(day), k, noise_rng)
        predictor.observe(u.profile, c, d.chosen, h, rpe)
        h.update(day, rpe, d.chosen.duration_min)
        out.append((k, d.target_rpe, rpe, d.predicted_rpe))
    return out


def main():
    rng = np.random.default_rng(SEED)
    users = [make_user(i, g, rng) for g in GROUPS for i in range(N_PER_GROUP)]
    trajs = {u.profile.user_id: logged_trajectory(u, SEED + j) for j, u in enumerate(users)}
    order = rng.permutation(len(users))
    folds = np.array_split(order, FOLDS)

    methods = ["rules", "recent_avg", "shared", "personal", "personal_cycle"]
    err = {m: np.full((len(users), N_SESSIONS), np.nan) for m in methods}
    covered, coef_log = [], None
    loop_methods = ["rules", "shared", "personal"]
    loop = {m: [] for m in loop_methods}

    for f, test_idx in enumerate(folds):
        train_idx = np.setdiff1d(order, test_idx)
        X, y = [], []
        for i in train_idx:
            u = users[i]
            for c, plan, h, rpe in trajs[u.profile.user_id]:
                X.append(shared_features(u.profile, c, plan, h)); y.append(rpe)
        shared = SharedModel(alpha=1.0).fit(np.array(X), np.array(y))
        if coef_log is None:
            coef_log = shared.coefficients()
        pop_mean = float(np.mean(y))
        p_shared = EffortPredictor(shared, use_personal=False)
        p_pers = EffortPredictor(shared, use_personal=True)
        p_cyc = EffortPredictor(shared, use_personal=True, use_cycle=True)

        for i in test_idx:
            u = users[i]
            for k, (c, plan, h, rpe) in enumerate(trajs[u.profile.user_id]):
                err["rules"][i, k] = abs(rules_predict(c, plan) - rpe)
                err["recent_avg"][i, k] = abs(recent_average(h, pop_mean) - rpe)
                err["shared"][i, k] = abs(p_shared.predict(u.profile, c, plan, h)[0] - rpe)
                mu, sd = p_pers.predict(u.profile, c, plan, h)
                err["personal"][i, k] = abs(mu - rpe)
                covered.append(abs(mu - rpe) <= 1.2816 * sd)
                p_pers.observe(u.profile, c, plan, h, rpe)
                if u.profile.share_cycle_data:
                    err["personal_cycle"][i, k] = abs(p_cyc.predict(u.profile, c, plan, h)[0] - rpe)
                    p_cyc.observe(u.profile, c, plan, h, rpe)

            for m in loop_methods:
                pred = RulesPredictor() if m == "rules" else EffortPredictor(shared, use_personal=(m == "personal"))
                loop[m].append((u.group, closed_loop(u, pred, SEED * 10 + i)))
        print(f"fold {f + 1}/{FOLDS} done")

    groups = np.array([u.group for u in users])
    cyc_users = np.array([u.profile.share_cycle_data for u in users])
    has_cycle_effect = np.array([u.cycle_amp > 0 for u in users])
    late = slice(6, N_SESSIONS)   # sessions 7-24, after a short warm-up period

    res = {"n_users": len(users), "n_sessions": N_SESSIONS, "folds": FOLDS,
           "learning_curve": {m: np.nanmean(err[m], axis=0).round(3).tolist() for m in methods if m != "personal_cycle"},
           "mae_sessions_7_24": {}, "mae_first_3": {}, "per_group_mae_7_24": {},
           "personal_80pct_interval_coverage": round(float(np.mean(covered)), 3),
           "shared_model_coefficients_per_unit": coef_log}
    for m in methods[:4]:
        res["mae_sessions_7_24"][m] = round(float(np.nanmean(err[m][:, late])), 3)
        res["mae_first_3"][m] = round(float(np.nanmean(err[m][:, :3])), 3)
        res["per_group_mae_7_24"][m] = {g: round(float(np.nanmean(err[m][groups == g][:, late])), 3) for g in GROUPS}

    # cycle ablation: only users who opted in
    sel = cyc_users
    res["cycle_ablation_opted_in"] = {
        "n_users": int(sel.sum()),
        "personal": round(float(np.nanmean(err["personal"][sel][:, late])), 3),
        "personal_cycle": round(float(np.nanmean(err["personal_cycle"][sel][:, late])), 3),
        "with_simulated_cycle_effect": {
            "n_users": int((sel & has_cycle_effect).sum()),
            "personal": round(float(np.nanmean(err["personal"][sel & has_cycle_effect][:, late])), 3),
            "personal_cycle": round(float(np.nanmean(err["personal_cycle"][sel & has_cycle_effect][:, late])), 3)},
        "without_simulated_cycle_effect": {
            "n_users": int((sel & ~has_cycle_effect).sum()),
            "personal": round(float(np.nanmean(err["personal"][sel & ~has_cycle_effect][:, late])), 3),
            "personal_cycle": round(float(np.nanmean(err["personal_cycle"][sel & ~has_cycle_effect][:, late])), 3)},
    }

    # closed loop summaries
    res["closed_loop"] = {}
    for m in loop_methods:
        rows = [(g, k, t, r) for g, traj in loop[m] for (k, t, r, _) in traj]
        late_rows = [x for x in rows if x[1] >= 6]
        dev = np.array([r - t for _, _, t, r in late_rows])
        res["closed_loop"][m] = {
            "mean_abs_gap_to_target": round(float(np.mean(np.abs(dev))), 3),
            "pct_within_1_of_target": round(float(np.mean(np.abs(dev) <= 1)) * 100, 1),
            "pct_too_hard_(>=target+2)": round(float(np.mean(dev >= 2)) * 100, 1),
            "per_group_pct_too_hard": {g: round(float(np.mean([r - t >= 2 for gg, k, t, r in late_rows if gg == g])) * 100, 1) for g in GROUPS},
        }

    OUT.mkdir(exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(res, indent=2))
    np.save(OUT / "err_personal.npy", err["personal"])
    print(json.dumps({k: v for k, v in res.items() if k != "learning_curve"}, indent=2))


if __name__ == "__main__":
    main()
