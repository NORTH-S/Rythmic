"""A small exercise library.

PLACEHOLDER CONTENT: in the product every entry is reviewed by a qualified
trainer before it can be recommended. The planner can only pick from here;
the language model never invents exercises.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Exercise:
    id: str
    name: str
    region: str          # lower | upper | core
    pattern: str         # squat | hinge | lunge | push | pull | carry | core
    equipment: str
    level: int           # 0 beginner .. 2 advanced (minimum experience to recommend)
    load_tags: tuple = ()  # joints it loads heavily: knee_load, back_load, shoulder_load
    minutes_per_set: float = 2.5  # work + rest
    reviewed: bool = True


LIBRARY = [
    # lower body
    Exercise("bw_squat", "Bodyweight squat", "lower", "squat", "bodyweight", 0, (), 1.5),
    Exercise("goblet_squat", "Goblet squat", "lower", "squat", "dumbbell", 0, ("knee_load",), 2.0),
    Exercise("back_squat", "Barbell back squat", "lower", "squat", "barbell", 1, ("knee_load", "back_load"), 3.0),
    Exercise("leg_press", "Leg press", "lower", "squat", "machine", 0, ("knee_load",), 2.5),
    Exercise("box_squat", "Box squat to bench", "lower", "squat", "dumbbell", 0, (), 2.0),
    Exercise("glute_bridge", "Glute bridge", "lower", "hinge", "bodyweight", 0, (), 1.5),
    Exercise("hip_thrust", "Barbell hip thrust", "lower", "hinge", "barbell", 1, (), 2.5),
    Exercise("db_rdl", "Dumbbell Romanian deadlift", "lower", "hinge", "dumbbell", 0, ("back_load",), 2.0),
    Exercise("deadlift", "Barbell deadlift", "lower", "hinge", "barbell", 2, ("back_load",), 3.0),
    Exercise("split_squat", "Split squat", "lower", "lunge", "dumbbell", 0, ("knee_load",), 2.0),
    Exercise("step_up", "Low step-up", "lower", "lunge", "dumbbell", 0, (), 2.0),
    Exercise("hamstring_curl", "Seated hamstring curl", "lower", "hinge", "machine", 0, (), 1.5),
    # upper body
    Exercise("incline_pushup", "Incline push-up", "upper", "push", "bodyweight", 0, (), 1.5),
    Exercise("db_bench", "Dumbbell bench press", "upper", "push", "dumbbell", 0, ("shoulder_load",), 2.0),
    Exercise("bench_press", "Barbell bench press", "upper", "push", "barbell", 1, ("shoulder_load",), 3.0),
    Exercise("db_ohp", "Seated dumbbell shoulder press", "upper", "push", "dumbbell", 0, ("shoulder_load",), 2.0),
    Exercise("lat_pulldown", "Lat pulldown", "upper", "pull", "cable", 0, (), 2.0),
    Exercise("cable_row", "Seated cable row", "upper", "pull", "cable", 0, (), 2.0),
    Exercise("db_row", "One-arm dumbbell row", "upper", "pull", "dumbbell", 0, ("back_load",), 2.0),
    Exercise("band_pullapart", "Band pull-apart", "upper", "pull", "bodyweight", 0, (), 1.0),
    # core / carry
    Exercise("dead_bug", "Dead bug", "core", "core", "bodyweight", 0, (), 1.0),
    Exercise("plank", "Front plank", "core", "core", "bodyweight", 0, (), 1.0),
    Exercise("farmer_carry", "Farmer carry", "core", "carry", "dumbbell", 0, ("back_load",), 1.5),
]

BY_ID = {e.id: e for e in LIBRARY}

# Movement slots per session focus. The planner fills each slot with the
# hardest allowed option or a gentler alternative.
SLOTS = {
    "lower": [("squat",), ("hinge",), ("lunge",), ("hinge",), ("core", "carry")],
    "upper": [("push",), ("pull",), ("push",), ("pull",), ("core", "carry")],
    "full":  [("squat",), ("push",), ("hinge",), ("pull",), ("core", "carry")],
}

# Easiest-first ordering inside each pattern, used for "gentler" swaps.
DIFFICULTY_ORDER = {
    "squat": ["bw_squat", "box_squat", "goblet_squat", "leg_press", "back_squat"],
    "hinge": ["glute_bridge", "hamstring_curl", "db_rdl", "hip_thrust", "deadlift"],
    "lunge": ["step_up", "split_squat"],
    "push": ["incline_pushup", "db_ohp", "db_bench", "bench_press"],
    "pull": ["band_pullapart", "lat_pulldown", "cable_row", "db_row"],
    "core": ["dead_bug", "plank"],
    "carry": ["farmer_carry"],
}
