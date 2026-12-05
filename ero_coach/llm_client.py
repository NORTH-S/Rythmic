"""Talk to ERO's own fine-tuned model running in Ollama on this computer.

Nothing leaves the machine. If Ollama is not running, or the model is not
installed, callers fall back to the offline parser / template explanation.

Env vars: ERO_OLLAMA_MODEL (default "ero-coach"), OLLAMA_HOST (default http://localhost:11434)
"""
from __future__ import annotations

import json
import os
import urllib.request

from .library import BY_ID

MODEL = os.getenv("ERO_OLLAMA_MODEL", "ero-coach")
HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434").rstrip("/")


def generate(system: str, prompt: str, as_json: bool = False, timeout: float = 60) -> str:
    body = {"model": MODEL, "system": system, "prompt": prompt, "stream": False,
            "options": {"temperature": 0.1 if as_json else 0.4, "num_predict": 400}}
    if as_json:
        body["format"] = "json"
    req = urllib.request.Request(HOST + "/api/generate", data=json.dumps(body).encode(),
                                 headers={"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())["response"]


def available() -> bool:
    try:
        with urllib.request.urlopen(HOST + "/api/tags", timeout=2) as r:
            names = [m["name"] for m in json.loads(r.read()).get("models", [])]
        return any(n.split(":")[0] == MODEL.split(":")[0] for n in names)
    except Exception:
        return False


def plan_context(decision, last_feedback=None) -> dict:
    """The exact JSON the model was trained to explain."""
    c = decision.checkin
    ctx = {"region": decision.chosen.region, "duration_min": decision.chosen.duration_min,
           "exercises": [{"name": BY_ID[i.exercise_id].name, "sets": i.sets, "reps": i.reps}
                         for i in decision.chosen.items],
           "target_rpe": decision.target_rpe, "reasons": decision.reasons, "sleep": c.sleep,
           "energy": c.energy, "symptoms": list(c.symptoms), "last_feedback": None}
    if last_feedback is not None:
        ctx["last_feedback"] = {"predicted": int(round(last_feedback[0])), "reported": int(round(last_feedback[1]))}
    return ctx


def mentions_only_given_exercises(reply: str, ctx: dict) -> bool:
    """Safety check: the reply may not name an exercise that is not in today's plan."""
    given = {e["name"].lower() for e in ctx["exercises"]}
    for ex in BY_ID.values():
        n = ex.name.lower()
        if n in reply.lower() and n not in given and not any(n in g for g in given):
            return False
    return True
