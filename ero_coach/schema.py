"""Data schema for the coaching loop.

Every decision is stored with its inputs, the candidates considered, the model
version and the outcome, so a session can be replayed and debugged later.
Names follow the Steven-TechResearch panel 05 on the ERO board.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional


# --- who she is (changes slowly) -------------------------------------------
@dataclass
class UserProfile:
    user_id: str
    age: int
    life_stage: str                 # self-reported: "regular_cycle" | "irregular_cycle" | "perimenopause" | "postmenopause" | "prefer_not_to_say"
    experience: int                 # 0 = new (<6 months), 1 = 6m-2y, 2 = 2y+
    goal: str = "strength"          # "strength" | "hypertrophy" | "general"
    equipment: tuple = ("bodyweight", "dumbbell", "barbell", "machine", "cable")
    restrictions: tuple = ()        # reviewed tags, e.g. ("knee_load",)
    share_cycle_data: bool = False  # separate, explicit opt-in (special category data)


# --- how she is today (changes daily) --------------------------------------
@dataclass
class DailyCheckIn:
    date_index: int                 # day number since joining
    time_min: int = 45
    target_region: str = "full"     # "lower" | "upper" | "full"
    sleep: int = 3                  # 1 (very poor) .. 5 (very good)
    energy: int = 3                 # 1 .. 5
    soreness: int = 2               # 1 .. 5
    symptoms: tuple = ()            # e.g. ("cramps", "joint_pain", "hot_flush", "bloating")
    cycle_day: Optional[int] = None # only used when share_cycle_data is True
    cycle_length: Optional[int] = None
    note: str = ""


# --- what the coach could do -----------------------------------------------
@dataclass
class ExerciseSet:
    exercise_id: str
    sets: int
    reps: int
    rel_intensity: float            # 0..1 share of her estimated capacity for this lift


@dataclass
class PlanCandidate:
    candidate_id: str
    region: str
    items: list                     # list[ExerciseSet]
    duration_min: int
    label: str = ""                 # human-readable variant, e.g. "joint-friendly, lighter"

    @property
    def hard_sets(self) -> int:
        return sum(i.sets for i in self.items)

    @property
    def mean_intensity(self) -> float:
        tot = sum(i.sets for i in self.items) or 1
        return sum(i.sets * i.rel_intensity for i in self.items) / tot


# --- what the coach did, and what happened ---------------------------------
@dataclass
class PlanDecision:
    user_id: str
    date_index: int
    checkin: DailyCheckIn
    candidates_considered: int
    chosen: PlanCandidate
    target_rpe: float
    predicted_rpe: float
    predicted_sd: float
    reasons: list
    model_version: str


@dataclass
class SessionFeedback:
    user_id: str
    date_index: int
    reported_rpe: float             # session RPE, CR-10 scale, asked ~15-30 min after the session
    completed: bool = True
    edits: str = ""


@dataclass
class ModelVersion:
    name: str
    shared_model: str
    personal_model: str
    notes: str = ""


def to_dict(obj) -> dict:
    return asdict(obj)
