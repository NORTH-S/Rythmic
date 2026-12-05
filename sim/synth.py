"""Synthetic users for testing the software logic.

IMPORTANT: every number here is an assumption chosen to exercise the code
(individual differences in how sleep, symptoms and recent load change how hard
a session feels). Results on these users show the pipeline CAN learn such
differences if they exist. They are not evidence that real women respond this
way, and not evidence of any training benefit.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ero_coach.library import BY_ID
from ero_coach.schema import UserProfile, DailyCheckIn

GROUPS = ("regular", "pcos", "meno")


@dataclass
class HiddenUser:
    profile: UserProfile
    group: str
    offset: float
    sleep_sens: float
    symptom_sens: float
    load_sens: float
    cycle_amp: float
    adapt_rate: float            # sessions slowly feel easier as she gets fitter
    cycle_lengths: list


def make_user(i: int, group: str, rng: np.random.Generator) -> HiddenUser:
    if group == "meno":
        age, stage = int(rng.integers(45, 56)), str(rng.choice(["perimenopause", "postmenopause"]))
    else:
        age, stage = int(rng.integers(18, 41)), "regular_cycle" if group == "regular" else "irregular_cycle"
    exp = int(rng.choice([0, 1, 2], p=[0.35, 0.4, 0.25]))
    share = bool(rng.random() < (0.7 if group != "meno" else 0.3))
    prof = UserProfile(f"{group}-{i:03d}", age, stage, exp, share_cycle_data=share)
    meno = group == "meno"
    amp_p = {"regular": 0.35, "pcos": 0.15, "meno": 0.0}[group]
    cycle_amp = float(rng.uniform(0.4, 1.0)) if rng.random() < amp_p else 0.0
    if group == "regular":
        lens = list(rng.integers(26, 32, size=10))
    elif group == "pcos":
        lens = list(rng.integers(28, 60, size=10))
    else:
        lens = list(rng.integers(25, 90, size=10)) if stage == "perimenopause" else []
    return HiddenUser(
        prof, group,
        offset=float(rng.normal(0.0, 0.8)),
        sleep_sens=float(rng.normal(0.5 if meno else 0.35, 0.25 if meno else 0.2)),
        symptom_sens=float(rng.normal(0.45, 0.3)),
        load_sens=float(max(0.0, rng.normal(0.3 if meno else 0.15, 0.12))),
        cycle_amp=cycle_amp,
        adapt_rate=float(rng.uniform(0.0, 0.03)),
        cycle_lengths=lens,
    )


def cycle_position(u: HiddenUser, day: int):
    if not u.cycle_lengths:
        return None, None
    d, k = day, 0
    while d >= u.cycle_lengths[k % len(u.cycle_lengths)]:
        d -= u.cycle_lengths[k % len(u.cycle_lengths)]
        k += 1
    return d + 1, int(u.cycle_lengths[k % len(u.cycle_lengths)])


def make_checkin(u: HiddenUser, day: int, region: str, rng: np.random.Generator) -> DailyCheckIn:
    cd, cl = cycle_position(u, day)
    meno = u.group == "meno"
    symptoms = []
    if cd is not None and cd <= 2 and rng.random() < 0.5:
        symptoms.append("cramps")
    if cd is not None and cl and cd >= cl - 5 and rng.random() < 0.3:
        symptoms.append("bloating")
    if meno and rng.random() < 0.2:
        symptoms.append("joint_pain")
    hot = meno and rng.random() < 0.25
    if hot:
        symptoms.append("hot_flush")
    sleep = int(np.clip(round(rng.normal(2.6 if meno else 3.3, 0.9) - (0.8 if hot else 0)), 1, 5))
    energy = int(np.clip(round(0.6 * sleep + rng.normal(1.2, 0.7)), 1, 5))
    soreness = int(np.clip(round(rng.normal(2.2, 0.8)), 1, 5))
    known = u.profile.share_cycle_data and cd is not None
    return DailyCheckIn(day, int(rng.choice([30, 45, 60])), region, sleep, energy, soreness, tuple(symptoms),
                        cd if known else None, cl if known else None)


def cycle_effect(u: HiddenUser, day: int) -> float:
    cd, cl = cycle_position(u, day)
    if cd is None or u.cycle_amp == 0:
        return 0.0
    late_luteal = cd >= cl - 6
    menstrual = cd <= 2
    return u.cycle_amp * (1.0 if late_luteal or menstrual else 0.0)


def true_rpe(u: HiddenUser, c: DailyCheckIn, plan, load: float, days_since: float, n_done: int,
             rng: np.random.Generator) -> float:
    complexity = np.mean([BY_ID[i.exercise_id].level for i in plan.items])
    base = (1.5 + 7.5 * plan.mean_intensity ** 1.2 + 0.12 * (plan.hard_sets - 10) + 0.5 * complexity
            + 1.0 * (plan.duration_min / 60 - 0.5) - 0.3 * u.profile.experience + 0.25 * (days_since > 4))
    n_sym = len(c.symptoms)
    personal = (u.offset - u.adapt_rate * n_done + u.sleep_sens * (3 - c.sleep) + 0.2 * (3 - c.energy)
                + 0.2 * (c.soreness - 2) + u.symptom_sens * n_sym + u.load_sens * (load - 2.0)
                + cycle_effect(u, c.date_index))
    return float(np.clip(round(base + personal + rng.normal(0, 0.6)), 0, 10))


def schedule(n_sessions: int):
    days, regions = [], ("lower", "upper", "full")
    for k in range(n_sessions):
        week, slot = divmod(k, 3)
        days.append(week * 7 + (0, 2, 4)[slot])
    return [(d, regions[k % 3]) for k, d in enumerate(days)]
