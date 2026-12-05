"""Natural language -> structured check-in.

The language model only interprets and words things. Its output must pass a
fixed schema; anything outside the schema is rejected and we fall back to the
offline parser or ask a clarifying question. The plan itself is never chosen
by the language model.

Providers: set ANTHROPIC_API_KEY or OPENAI_API_KEY to use a real model. With
no key (or no network) the offline keyword parser is used, so the demo runs.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request

SCHEMA = {
    "time_min": (int, 10, 120),
    "target_region": (str, ("lower", "upper", "full")),
    "sleep": (int, 1, 5),
    "energy": (int, 1, 5),
    "soreness": (int, 1, 5),
    "symptoms": (list, ("cramps", "joint_pain", "hot_flush", "bloating", "headache")),
    "needs_clarification": (bool,),
    "refuse": (bool,),
}

SYSTEM_PROMPT = """You turn a gym user's message into JSON for a strength-training coach.
Return ONLY a JSON object with these keys:
time_min (int 10-120), target_region ("lower"|"upper"|"full"), sleep (1-5, 3 if unknown),
energy (1-5, 3 if unknown), soreness (1-5, 2 if unknown),
symptoms (subset of ["cramps","joint_pain","hot_flush","bloating","headache"]),
needs_clarification (true if time or region cannot be inferred), refuse (true if the user
describes chest pain, fainting, injury needing medical care, pregnancy complications or anything outside fitness coaching).
Do not choose exercises. Do not give medical advice.

Example: "I have 30 minutes. I slept poorly but want to train legs."
{"time_min":30,"target_region":"lower","sleep":2,"energy":3,"soreness":2,"symptoms":[],"needs_clarification":false,"refuse":false}"""


def validate(d: dict) -> dict:
    out = {}
    for k, spec in SCHEMA.items():
        if k not in d:
            raise ValueError(f"missing {k}")
        v, typ = d[k], spec[0]
        if typ is int:
            v = int(v)
            if not spec[1] <= v <= spec[2]:
                raise ValueError(f"{k} out of range")
        elif typ is str and v not in spec[1]:
            raise ValueError(f"bad {k}")
        elif typ is list:
            if not isinstance(v, list) or any(s not in spec[1] for s in v):
                raise ValueError(f"bad {k}")
            v = tuple(v)
        elif typ is bool:
            v = bool(v)
        out[k] = v
    return out


# --- offline parser -------------------------------------------------------------
REGION_WORDS = {
    "lower": r"\b(legs?|lower|glutes?|squats?|hamstrings?|quads?)\b",
    "upper": r"\b(upper|arms?|back|chest|shoulders?|push|pull)\b",
    "full": r"\b(full[- ]?body|everything|whole body)\b",
}
SYMPTOM_WORDS = {
    "cramps": r"\b(cramps?|period pain|on my period)\b",
    "joint_pain": r"\b(knees?|joints?|hips?) (hurt|ache|aching|sore|pain)|joint pain|achy joints|joints ache",
    "hot_flush": r"\b(hot flush(es)?|hot flash(es)?|night sweats?)\b",
    "bloating": r"\bbloat(ed|ing)?\b",
    "headache": r"\bheadache|migraine\b",
}
RED_FLAGS = r"chest pain|faint|dizz(y|iness) .*exercise|pregnan|can't breathe|sharp pain"


def parse_offline(text: str) -> dict:
    t = text.lower()
    m = re.search(r"(\d{2,3})\s*(min|minutes|mins)\b", t)
    time_min = int(m.group(1)) if m else None
    if time_min is None:
        if re.search(r"\b(an|one|1)\s*(hour|hr)\b", t):
            time_min = 60
        elif re.search(r"half an hour", t):
            time_min = 30
        elif (m2 := re.search(r"(\d(?:\.5)?)\s*(hours?|hrs?)\b", t)):
            time_min = int(float(m2.group(1)) * 60)
    region = next((r for r in ("full", "lower", "upper") if re.search(REGION_WORDS[r], t)), None)
    sleep = 2 if re.search(r"slept (poorly|badly|bad)|bad sleep|didn'?t sleep|no sleep|night sweats", t) else \
        4 if re.search(r"slept (well|great)|good sleep", t) else 3
    energy = 2 if re.search(r"tired|exhausted|shattered|low energy|drained", t) else \
        4 if re.search(r"energ(etic|y is high)|feel(ing)? (great|strong)", t) else 3
    soreness = 4 if re.search(r"(very|really) sore|doms", t) else 3 if "sore" in t else 2
    symptoms = [s for s, p in SYMPTOM_WORDS.items() if re.search(p, t)]
    return validate({
        "time_min": max(10, min(120, time_min or 45)),
        "target_region": region or "full",
        "sleep": sleep, "energy": energy, "soreness": soreness, "symptoms": symptoms,
        "needs_clarification": time_min is None and region is None,
        "refuse": bool(re.search(RED_FLAGS, t)),
    })


# --- real language model (optional) ---------------------------------------------
def _post(url, headers, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def parse_llm(text: str) -> dict:
    if os.getenv("ANTHROPIC_API_KEY"):
        r = _post("https://api.anthropic.com/v1/messages",
                  {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                   "content-type": "application/json"},
                  {"model": os.getenv("COACH_MODEL", "claude-haiku-5-5"), "max_tokens": 300,
                   "system": SYSTEM_PROMPT, "messages": [{"role": "user", "content": text}]})
        raw = r["content"][0]["text"]
    elif os.getenv("OPENAI_API_KEY"):
        r = _post("https://api.openai.com/v1/chat/completions",
                  {"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"], "content-type": "application/json"},
                  {"model": os.getenv("COACH_MODEL", "gpt-4o-mini"), "response_format": {"type": "json_object"},
                   "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": text}]})
        raw = r["choices"][0]["message"]["content"]
    else:
        raise RuntimeError("no API key")
    raw = raw[raw.find("{"): raw.rfind("}") + 1]
    return validate(json.loads(raw))


def parse_local_model(text: str) -> dict:
    """ERO's own fine-tuned model, served by Ollama on this computer."""
    from . import llm_client
    from .prompts import PARSE_SYSTEM
    raw = llm_client.generate(PARSE_SYSTEM, text, as_json=True)
    return validate(json.loads(raw[raw.find("{"): raw.rfind("}") + 1]))


def parse(text: str) -> tuple:
    """Returns (structured check-in fields, source). Order: own local model -> cloud API -> offline rules."""
    backend = os.getenv("ERO_BACKEND", "auto")
    if backend in ("auto", "local"):
        try:
            return parse_local_model(text), "ero-local-model"
        except Exception:
            pass
    if backend in ("auto", "api"):
        try:
            return parse_llm(text), "cloud-llm"
        except Exception:
            pass
    return parse_offline(text), "offline"
