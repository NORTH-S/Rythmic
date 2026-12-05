"""Effort prediction: a shared model plus a small personal state per user.

    predicted RPE = shared(x)  +  z . theta_user

shared(x)   : ridge regression trained on many users (session + today's state).
theta_user  : her personal offsets (how much harder sessions feel for her
              overall, and how strongly sleep, symptoms and recent load affect
              her). It is the 'personal state' of a minimal digital twin.
Update      : after every session we observe her reported RPE and run one
              Kalman-filter step. The gain is small when we are already sure and
              when one session is noisy, so the update is conservative. A small
              process noise lets the state drift (e.g. through perimenopause).
Output      : a prediction AND an uncertainty, so the planner can be cautious
              with new users.

This is an engineering hypothesis to be tested against simple baselines
(board panel 03), not a physiological law.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .library import BY_ID
from .schema import UserProfile, DailyCheckIn, PlanCandidate

SYMPTOMS = ("cramps", "joint_pain", "hot_flush", "bloating", "headache")


# --- history needed for features -------------------------------------------
@dataclass
class History:
    last_day: int | None = None
    acute_load: float = 0.0      # EWMA of session load (sRPE x minutes / 100)
    rpes: list = field(default_factory=list)

    def update(self, day: int, rpe: float, duration_min: float, decay_per_day: float = 0.25):
        if self.last_day is not None:
            self.acute_load *= np.exp(-decay_per_day * (day - self.last_day))
        self.acute_load += rpe * duration_min / 100.0
        self.last_day = day
        self.rpes.append(rpe)

    def load_on(self, day: int, decay_per_day: float = 0.25) -> float:
        if self.last_day is None:
            return 0.0
        return self.acute_load * np.exp(-decay_per_day * (day - self.last_day))

    def days_since(self, day: int) -> float:
        return 7.0 if self.last_day is None else float(min(7, day - self.last_day))


SHARED_NAMES = ["intensity", "hard_sets", "duration_h", "complexity", "sleep_deficit", "low_energy",
                "soreness", "n_symptoms", "days_since", "acute_load", "experience", "is_lower", "is_upper"]


def shared_features(profile: UserProfile, c: DailyCheckIn, plan: PlanCandidate, h: History) -> np.ndarray:
    complexity = np.mean([BY_ID[i.exercise_id].level for i in plan.items])
    n_sym = sum(1 for s in c.symptoms if s in SYMPTOMS)
    return np.array([
        plan.mean_intensity, plan.hard_sets, plan.duration_min / 60.0, complexity,
        3 - c.sleep, 3 - c.energy, c.soreness - 2, n_sym,
        h.days_since(c.date_index), h.load_on(c.date_index), profile.experience,
        plan.region == "lower", plan.region == "upper",
    ], dtype=float)


def personal_features(profile: UserProfile, c: DailyCheckIn, h: History, use_cycle: bool) -> np.ndarray:
    n_sym = sum(1 for s in c.symptoms if s in SYMPTOMS)
    z = [1.0, 3 - c.sleep, n_sym, h.load_on(c.date_index) - 2.0]
    if use_cycle:
        if profile.share_cycle_data and c.cycle_day is not None and c.cycle_length:
            a = 2 * np.pi * (c.cycle_day - 1) / c.cycle_length
            z += [np.sin(a), np.cos(a)]
        else:
            z += [0.0, 0.0]
    return np.array(z, dtype=float)


# --- shared model ------------------------------------------------------------
class SharedModel:
    def __init__(self, alpha: float = 1.0):
        self.alpha = alpha

    def fit(self, X: np.ndarray, y: np.ndarray):
        self.mu, self.sd = X.mean(0), X.std(0) + 1e-9
        Z = (X - self.mu) / self.sd
        n, p = Z.shape
        self.b0 = y.mean()
        self.w = np.linalg.solve(Z.T @ Z + self.alpha * np.eye(p), Z.T @ (y - self.b0))
        self.resid_var = float(np.var(y - self.predict(X)))
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        return self.b0 + ((np.atleast_2d(X) - self.mu) / self.sd) @ self.w

    def coefficients(self) -> dict:
        return dict(zip(SHARED_NAMES, np.round(self.w / self.sd, 3)))


# --- personal state (Kalman filter on residuals) -----------------------------
class PersonalState:
    def __init__(self, dim: int, obs_var: float, prior_var=(0.8, 0.15, 0.15, 0.05, 0.15, 0.15),
                 drift_var=(0.01, 0.001, 0.001, 0.0005, 0.001, 0.001)):
        self.m = np.zeros(dim)
        self.P = np.diag(prior_var[:dim])
        self.Q = np.diag(drift_var[:dim])
        self.R = obs_var
        self.n_updates = 0

    def predict(self, z: np.ndarray):
        P = self.P + self.Q
        return float(z @ self.m), float(z @ P @ z + self.R)

    def update(self, z: np.ndarray, residual: float):
        P = self.P + self.Q
        s = z @ P @ z + self.R
        k = P @ z / s
        self.m = self.m + k * (residual - z @ self.m)
        self.P = P - np.outer(k, z) @ P
        self.n_updates += 1


class EffortPredictor:
    """shared + personal. use_personal=False gives the shared-only baseline."""

    def __init__(self, shared: SharedModel, use_personal: bool = True, use_cycle: bool = False):
        self.shared, self.use_personal, self.use_cycle = shared, use_personal, use_cycle
        self.states: dict = {}

    def version(self) -> str:
        return f"shared-ridge+{'kalman' if self.use_personal else 'none'}{'+cycle' if self.use_cycle else ''}/v0.1"

    def _state(self, uid: str) -> PersonalState:
        if uid not in self.states:
            self.states[uid] = PersonalState(6 if self.use_cycle else 4, self.shared.resid_var)
        return self.states[uid]

    def predict(self, profile, checkin, plan, history):
        base = float(self.shared.predict(shared_features(profile, checkin, plan, history))[0])
        if not self.use_personal:
            return base, float(np.sqrt(self.shared.resid_var + 0.6))
        z = personal_features(profile, checkin, history, self.use_cycle)
        adj, var = self._state(profile.user_id).predict(z)
        return base + adj, float(np.sqrt(var))

    def observe(self, profile, checkin, plan, history, reported_rpe: float):
        if not self.use_personal:
            return
        base = float(self.shared.predict(shared_features(profile, checkin, plan, history))[0])
        z = personal_features(profile, checkin, history, self.use_cycle)
        self._state(profile.user_id).update(z, reported_rpe - base)

    def personal_summary(self, uid: str) -> dict:
        st = self.states.get(uid)
        if st is None:
            return {}
        names = ["overall_offset", "sleep_sensitivity", "symptom_sensitivity", "load_sensitivity", "cycle_sin", "cycle_cos"]
        return {n: (round(float(m), 2), round(float(np.sqrt(v)), 2)) for n, m, v in zip(names, st.m, np.diag(st.P))}


# --- simple baselines ---------------------------------------------------------
def rules_predict(checkin: DailyCheckIn, plan: PlanCandidate) -> float:
    """A fixed trainer-style heuristic, no learning."""
    rpe = 10 * plan.mean_intensity - 0.5 + 0.15 * (plan.hard_sets - 10)
    rpe += 0.5 * (checkin.sleep <= 2) + 0.5 * (len(checkin.symptoms) > 0)
    return float(np.clip(rpe, 1, 10))


def recent_average(history: History, fallback: float, k: int = 3) -> float:
    return float(np.mean(history.rpes[-k:])) if history.rpes else fallback
