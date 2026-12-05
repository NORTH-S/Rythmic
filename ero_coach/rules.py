"""Adaptive rules engine: builds safe candidate sessions and sets today's target effort.

These rules are the working baseline. They are written to be reviewed by a
qualified trainer; the numbers here are placeholders for that review.
Key design choice (board panel 04): age is never used to cut volume. Ability and
history set difficulty; today's check-in sets today's target; life stage only
changes which questions we ask and which reviewed content we show.
"""
from __future__ import annotations

import itertools

from .library import LIBRARY, SLOTS, DIFFICULTY_ORDER, BY_ID
from .schema import UserProfile, DailyCheckIn, PlanCandidate, ExerciseSet

WARMUP_MIN = 5
TODAY_JOINT_TAGS = {"joint_pain": ("knee_load", "back_load")}


def allowed_exercises(profile: UserProfile, checkin: DailyCheckIn) -> set:
    blocked = set(profile.restrictions)
    for sym, tags in TODAY_JOINT_TAGS.items():
        if sym in checkin.symptoms:
            blocked.update(tags)
    out = set()
    for e in LIBRARY:
        if not e.reviewed or e.level > profile.experience:
            continue
        if e.equipment not in profile.equipment:
            continue
        if blocked.intersection(e.load_tags):
            continue
        out.add(e.id)
    return out


def _pick(pattern_options, allowed, gentle: bool, used=()):
    for pattern in pattern_options:
        order = [x for x in DIFFICULTY_ORDER[pattern] if x in allowed and x not in used] or \
                [x for x in DIFFICULTY_ORDER[pattern] if x in allowed]
        if order:
            return order[0] if gentle else order[-1]
    return None


def target_rpe(profile: UserProfile, checkin: DailyCheckIn):
    """Today's target session effort (CR-10) and the reasons for it."""
    base = {"strength": 7.0, "hypertrophy": 7.5, "general": 6.5}.get(profile.goal, 7.0)
    t, reasons = base, []
    if checkin.sleep <= 2:
        t -= 0.5; reasons.append("you slept poorly, so today's target effort is a little lower")
    if checkin.energy <= 2:
        t -= 0.5; reasons.append("your energy is low today")
    if checkin.soreness >= 4:
        t -= 0.5; reasons.append("you are still sore from recent training")
    sym = [s for s in checkin.symptoms if s in ("cramps", "joint_pain", "hot_flush", "headache")]
    if sym:
        t -= min(1.0, 0.5 * len(sym)); reasons.append("you reported " + ", ".join(s.replace("_", " ") for s in sym))
    return max(5.0, t), reasons


def generate_candidates(profile: UserProfile, checkin: DailyCheckIn) -> list:
    allowed = allowed_exercises(profile, checkin)
    slots = SLOTS[checkin.target_region]
    max_int = 0.7 if profile.experience == 0 else 0.85
    cands = []
    for gentle, sets, inten in itertools.product((False, True), (2, 3, 4), (0.6, 0.7, 0.8)):
        inten = min(inten, max_int)
        chosen = []
        for s in slots:
            x = _pick(s, allowed, gentle, chosen)
            if x and x not in chosen:
                chosen.append(x)
        # drop the last slots until the session fits the available time
        while len(chosen) > 2:
            dur = WARMUP_MIN + sum(sets * BY_ID[x].minutes_per_set for x in chosen)
            if dur <= checkin.time_min:
                break
            chosen = chosen[:-1]
        dur = WARMUP_MIN + sum(sets * BY_ID[x].minutes_per_set for x in chosen)
        if dur > checkin.time_min or len(chosen) < 2:
            continue
        items = [ExerciseSet(x, sets, 10 if inten < 0.7 else 8 if inten < 0.8 else 6, inten) for x in chosen]
        load = {0.6: "light", 0.7: "moderate"}.get(inten, "heavy")
        label = f"{'gentler exercise options' if gentle else 'standard exercise options'}, {sets} sets, {load} load"
        cid = f"{checkin.target_region}-{'g' if gentle else 's'}{sets}-{int(inten*100)}"
        if any(c.candidate_id == cid for c in cands):
            continue
        cands.append(PlanCandidate(cid, checkin.target_region, items, int(round(dur)), label))
    return cands
