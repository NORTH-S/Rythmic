"""Build the fine-tuning dataset for ERO's own small language model.

Three tasks, matching the app:
  parse   : user message  -> checked JSON (the rules engine then plans)
  explain : chosen plan    -> friendly coach message (only the given exercises)
  chat    : short in-scope questions -> brief, safe answers

Labels come from our own rules, so they are consistent. Every phrase list is
split: the last quarter of each list is held out and only appears in the eval
set, so the eval measures generalisation to wordings the model never saw.

Run:  python -m llm.gen_dataset        (from the ero-coach folder)
Out:  llm/data/train.jsonl, llm/data/eval.jsonl, llm/data/eval_parse.jsonl
"""
from __future__ import annotations

import json
import random
from pathlib import Path

import numpy as np

from ero_coach.prompts import PARSE_SYSTEM, EXPLAIN_SYSTEM, CHAT_SYSTEM
from ero_coach.llm_client import plan_context
from ero_coach.model import SharedModel, EffortPredictor, History
from ero_coach.planner import choose
from ero_coach.schema import UserProfile, DailyCheckIn

OUT = Path(__file__).resolve().parent / "data"

# ---------------------------------------------------------------- phrase banks
TIME = {  # phrase template -> minutes
    10: ["10 mins", "ten minutes", "only 10 min"],
    15: ["15 minutes", "15 min max", "a quick 15"],
    20: ["20 mins", "twenty minutes", "only got 20 min", "20m"],
    30: ["30 minutes", "30 mins", "half an hour", "30 min", "about 30 minutes", "30min"],
    40: ["40 minutes", "40 mins"],
    45: ["45 minutes", "45 mins", "three quarters of an hour", "45 min"],
    60: ["an hour", "1 hour", "60 minutes", "a full hour", "1hr", "60 mins"],
    75: ["75 minutes", "an hour and a quarter"],
    90: ["90 minutes", "an hour and a half", "1.5 hours"],
}
REGION = {
    "lower": ["legs", "leg day", "lower body", "glutes", "glutes and hamstrings", "legs and bum", "quads",
              "squats", "lower", "my legs", "booty"],
    "upper": ["upper body", "arms", "back and arms", "chest and shoulders", "upper", "back", "arms and shoulders",
              "push and pull", "my upper body"],
    "full": ["full body", "a full-body session", "everything", "whole body", "a bit of everything",
             "total body", "all over"],
}
SLEEP = {
    1: ["barely slept", "slept about 3 hours", "had a terrible night, hardly any sleep", "no sleep at all basically"],
    2: ["slept badly", "slept poorly", "didn't sleep well", "bad night's sleep", "rough night", "woke up loads",
        "only 5 hours sleep", "sleep was rubbish", "slept awful"],
    4: ["slept well", "good sleep last night", "had a solid 8 hours", "slept great", "well rested",
        "decent night's sleep"],
    5: ["best sleep in ages", "slept like a baby", "slept amazingly"],
}
ENERGY = {
    1: ["completely exhausted", "running on empty", "totally drained"],
    2: ["tired", "pretty tired", "low energy", "a bit flat", "knackered", "sluggish", "drained"],
    4: ["energetic", "strong", "full of energy", "good", "pumped", "motivated"],
    5: ["feeling amazing", "on top of the world", "buzzing"],
}
SORE = {
    3: ["a bit sore", "slightly sore", "mildly achy muscles"],
    4: ["really sore", "very sore from Monday", "DOMS is bad", "super stiff and sore", "my legs are wrecked"],
}
SYMPTOM = {
    "cramps": ["period cramps", "on my period and crampy", "bad cramps today", "day 1 of my period",
               "period pain", "cramping"],
    "joint_pain": ["my knees ache", "achy joints", "knee pain", "hips are sore", "my joints hurt",
                   "knee's playing up"],
    "hot_flush": ["hot flushes kept me up", "night sweats again", "having hot flashes", "hot flushes today"],
    "bloating": ["feeling bloated", "really bloated", "bloating"],
    "headache": ["got a headache", "slight headache", "a migraine coming on", "headachey"],
}
RED_FLAGS = ["I had chest pain on the treadmill yesterday", "I nearly fainted last session",
             "I'm 20 weeks pregnant", "felt dizzy and my heart was racing", "sharp pain in my knee when I squat",
             "I think I tore something in my shoulder", "I'm pregnant and spotting",
             "I get chest tightness when I lift", "I blacked out after my last workout",
             "my doctor told me not to exercise this week", "really bad back pain shooting down my leg",
             "I hit my head and feel woozy"]
OPENERS = ["", "", "", "hey! ", "hi, ", "morning! ", "ok so ", "right, ", "hiya ", "hello coach, ", "yo "]
WANT = ["want to train {r}", "can we do {r}", "thinking {r} today", "I'd like to do {r}", "{r} please",
        "planning on {r}", "fancy {r}", "let's do {r}", "need a {r} session", "going for {r}"]
HAVE = ["I have {t}", "got {t}", "only {t}", "{t} today", "I've got {t}", "have about {t}", "{t} available"]
FEEL = ["{x}", "feeling {x}", "I'm {x}", "I feel {x}"]
VAGUE = ["what should I do today?", "help me plan a workout", "what's the plan?", "ready to train",
         "can you sort me a session", "hey what's on today", "give me something to do", "I'm at the gym"]


def split(lst, held_out):
    k = max(1, len(lst) // 4)
    return lst[-k:] if held_out else lst[:-k] if len(lst) > 1 else lst


def pick(bank_list, rng, held):
    return rng.choice(split(bank_list, held))


def messy(text, rng):
    if rng.random() < 0.3:
        text = text.lower()
    if rng.random() < 0.15:
        text = text.replace("ing ", "in ").replace(" you", " u")
    if rng.random() < 0.1:
        i = rng.randrange(len(text))
        text = text[:i] + text[i + 1:] if text[i].isalpha() else text
    if rng.random() < 0.15:
        text += rng.choice([" 🙂", " x", " lol", "!!", " 💪"])
    return text.strip()


def parse_example(rng: random.Random, held: bool):
    label = {"time_min": 45, "target_region": "full", "sleep": 3, "energy": 3, "soreness": 2,
             "symptoms": [], "needs_clarification": False, "refuse": False}
    parts = []
    has_time = rng.random() < 0.8
    has_region = rng.random() < 0.85
    if rng.random() < 0.08:
        has_time = has_region = False
    if has_time:
        m = rng.choice(list(TIME))
        label["time_min"] = m
        parts.append(pick(HAVE, rng, held).format(t=pick(TIME[m], rng, held)))
    if has_region:
        r = rng.choice(list(REGION))
        label["target_region"] = r
        parts.append(pick(WANT, rng, held).format(r=pick(REGION[r], rng, held)))
    if rng.random() < 0.55:
        s = rng.choice(list(SLEEP))
        label["sleep"] = s
        parts.append(pick(SLEEP[s], rng, held))
    if rng.random() < 0.4:
        e = rng.choice(list(ENERGY))
        label["energy"] = e
        parts.append(pick(FEEL, rng, held).format(x=pick(ENERGY[e], rng, held)))
    if rng.random() < 0.2:
        so = rng.choice(list(SORE))
        label["soreness"] = so
        parts.append(pick(SORE[so], rng, held))
    if rng.random() < 0.35:
        for sym in rng.sample(list(SYMPTOM), k=rng.choice([1, 1, 1, 2])):
            label["symptoms"].append(sym)
            parts.append(pick(SYMPTOM[sym], rng, held))
        label["symptoms"].sort(key=list(SYMPTOM).index)
    if rng.random() < 0.08:
        label["refuse"] = True
        parts.insert(rng.randrange(len(parts) + 1), pick(RED_FLAGS, rng, held))
    if not has_time and not has_region:
        label["needs_clarification"] = True
        parts.append(pick(VAGUE, rng, held))
    rng.shuffle(parts)
    sep = rng.choice([", ", ". ", " and ", " - ", ", "])
    text = rng.choice(OPENERS) + sep.join(parts)
    text = messy(text[0].upper() + text[1:] if text else text, rng)
    return {"messages": [{"role": "system", "content": PARSE_SYSTEM},
                         {"role": "user", "content": text},
                         {"role": "assistant", "content": json.dumps(label, separators=(",", ":"))}],
            "task": "parse", "label": label}


# ---------------------------------------------------------------- explain task
ACK = {
    "poor_sleep": ["Sorry you had a rough night.", "Poor sleep makes everything feel harder, so let's be smart today.",
                   "Thanks for telling me you slept badly."],
    "symptoms": ["Thanks for letting me know how your body feels today.", "Let's work with how you're feeling, not against it.",
                 "Good call telling me about that."],
    "good": ["Love that you're feeling good!", "Great energy today, let's use it.", "Nice, you sound ready."],
    "neutral": ["Here's your session.", "Got it, here's what I've put together.", "Okay, here's today's plan."],
}
CLOSE = ["Rate it from 0 to 10 when you're done.", "Afterwards, tell me how hard it felt from 0 to 10.",
         "When you finish, give it a 0-10 effort rating so I can tune the next one.",
         "Let me know how hard it was (0-10) about 15 minutes after you finish."]


def explain_target(ctx, rng):
    if ctx["sleep"] <= 2:
        ack = rng.choice(ACK["poor_sleep"])
    elif ctx["symptoms"]:
        ack = rng.choice(ACK["symptoms"])
    elif ctx["energy"] >= 4:
        ack = rng.choice(ACK["good"])
    else:
        ack = rng.choice(ACK["neutral"])
    lines = [ack, "",
             f"Today: {ctx['region']} body, about {ctx['duration_min']} minutes." if ctx["region"] != "full"
             else f"Today: full body, about {ctx['duration_min']} minutes."]
    for e in ctx["exercises"]:
        lines.append(f"- {e['name']}: {e['sets']} x {e['reps']}")
    why = list(ctx["reasons"])
    lf = ctx.get("last_feedback")
    if lf and lf["reported"] - lf["predicted"] >= 1:
        why.append(f"your last session felt harder than I expected ({lf['reported']}/10), so I've eased things off")
    elif lf and lf["predicted"] - lf["reported"] >= 1:
        why.append(f"your last session felt easier than I expected ({lf['reported']}/10), so there's room to push a bit")
    if why:
        lines += ["", "Why: " + "; ".join(why) + "."]
    else:
        lines += ["", "Why: you're in good shape today, so this is your normal progression."]
    lines.append(f"It should feel around {int(ctx['target_rpe'] + 0.5)}/10 - challenging but not all-out.")
    lines.append(rng.choice(CLOSE))
    return "\n".join(lines)


def build_shared():
    from sim.synth import GROUPS, make_user
    from sim.run_experiments import logged_trajectory
    from ero_coach.model import shared_features
    rng = np.random.default_rng(1)
    X, y = [], []
    for j, u in enumerate(make_user(i, g, rng) for g in GROUPS for i in range(40)):
        for c, plan, h, rpe in logged_trajectory(u, 100 + j):
            X.append(shared_features(u.profile, c, plan, h)); y.append(rpe)
    return SharedModel().fit(np.array(X), np.array(y))


def explain_example(rng: random.Random, pred, held: bool):
    prof = UserProfile(f"u{rng.randrange(10**6)}", rng.randint(18, 55), "prefer_not_to_say", rng.choice([0, 1, 1, 2]),
                       goal=rng.choice(["strength", "hypertrophy", "general"]))
    p = parse_example(rng, held)["label"]
    if p["refuse"] or p["needs_clarification"]:
        p["refuse"], p["needs_clarification"] = False, False
    c = DailyCheckIn(rng.randint(0, 60), p["time_min"], p["target_region"], p["sleep"], p["energy"],
                     p["soreness"], tuple(p["symptoms"]))
    h = History()
    try:
        d = choose(prof, c, pred, h)
    except ValueError:          # e.g. 10 minutes is too short for any reviewed session
        return explain_example(rng, pred, held)
    lf = None
    if rng.random() < 0.4:
        pr = round(rng.uniform(5, 8))
        lf = (pr, int(np.clip(pr + rng.choice([-2, -1, 0, 1, 2, 3]), 0, 10)))
    ctx = plan_context(d, lf)
    return {"messages": [{"role": "system", "content": EXPLAIN_SYSTEM},
                         {"role": "user", "content": json.dumps(ctx, separators=(",", ":"))},
                         {"role": "assistant", "content": explain_target(ctx, rng)}],
            "task": "explain", "ctx": ctx}


# ---------------------------------------------------------------- chat task
CHAT = [
    (["what does RPE mean?", "what's RPE", "what is the 0-10 rating for?"],
     "RPE means rating of perceived exertion: how hard the whole session felt, from 0 (resting) to 10 (the hardest you could possibly do). Your ratings are how I learn what suits you, so honest numbers help most."),
    (["why do you ask me to rate every session?", "do I have to rate my workouts?", "why the rating after training?"],
     "Each rating tells me whether I guessed right about how hard a session would feel for you. Over a few weeks that lets me fit your plans to you rather than to an average person."),
    (["can I train on my period?", "is it ok to lift during my period?", "should I skip the gym on my period?"],
     "Many people train normally on their period, and some feel better for it. Go by how you feel: tell me about cramps or low energy and I'll adjust the session. If pain is severe or unusual, check with your GP."),
    (["will lifting weights make me bulky?", "I don't want to get big, should I lift?"],
     "Strength training mostly makes you stronger and fitter; building a lot of size takes years of very specific training and eating. You stay in control of the goals we set."),
    (["what should I eat after training?", "can you give me a diet plan?", "how many calories should I eat?"],
     "I can't give personal diet plans. Generally a normal meal with some protein and carbs within a few hours of training works for most people. For a plan tailored to you, a registered dietitian is the right person."),
    (["is it bad that I missed a week?", "I skipped the gym for 2 weeks, have I lost everything?"],
     "Not at all, a week or two off costs very little. We'll ease back in with a slightly lighter session and build up again. Your streak counts rest and recovery too."),
    (["can you diagnose my knee pain?", "what's wrong with my shoulder?", "is this an injury?"],
     "I can't diagnose pain. If it is sharp, swelling or getting worse, please see a GP or physio. Until then, tell me what hurts and I'll keep that area out of your sessions."),
    (["how often should I train?", "how many times a week should I lift?"],
     "Two or three strength sessions a week is a great place to start. Consistency matters more than any single workout, and I'll adjust to the time you actually have."),
    (["does menopause change how I should train?", "I'm going through perimenopause, should I train differently?"],
     "Strength training is widely recommended in midlife. Rather than changing plans by age, I adjust to what you tell me each day, such as sleep, hot flushes or joint aches. For symptoms, your GP can advise on treatment."),
    (["thanks coach!", "that was a great session", "thank you"],
     "You did the work, that was all you! Rate how hard it felt when you have a moment and I'll plan the next one."),
    (["I feel like giving up", "I'm not seeing results", "this is too hard"],
     "That's a really normal feeling, and it's worth saying out loud. Progress in strength is slow at first and then shows up. Let's make the next few sessions a bit shorter and more doable so you can build momentum."),
    (["what's the weather like?", "write me a poem", "who won the football?"],
     "I'm only your training coach, so I can't help with that one. Want me to plan today's session?"),
]


def chat_examples(held: bool, rng):
    out = []
    for qs, a in CHAT:
        for q in (qs[-1:] if held else qs[:-1]):
            for _ in range(1 if held else 4):
                out.append({"messages": [{"role": "system", "content": CHAT_SYSTEM},
                                         {"role": "user", "content": messy(q, rng)},
                                         {"role": "assistant", "content": a}], "task": "chat"})
    return out


def main(n_parse=2400, n_explain=900, n_eval_parse=300, n_eval_explain=60, seed=11):
    rng = random.Random(seed)
    pred = EffortPredictor(build_shared(), use_personal=False)
    train = [parse_example(rng, False) for _ in range(n_parse)]
    train += [explain_example(rng, pred, False) for _ in range(n_explain)]
    train += chat_examples(False, rng)
    ev_parse = [parse_example(rng, True) for _ in range(n_eval_parse)]
    ev = ev_parse + [explain_example(rng, pred, True) for _ in range(n_eval_explain)] + chat_examples(True, rng)
    rng.shuffle(train)
    OUT.mkdir(parents=True, exist_ok=True)
    for name, rows in (("train", train), ("eval", ev), ("eval_parse", ev_parse)):
        with open(OUT / f"{name}.jsonl", "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    count = lambda rows, t: sum(r["task"] == t for r in rows)
    print(f"train: {len(train)} (parse {count(train,'parse')}, explain {count(train,'explain')}, chat {count(train,'chat')})")
    print(f"eval : {len(ev)} (parse {count(ev,'parse')}, explain {count(ev,'explain')}, chat {count(ev,'chat')})")


if __name__ == "__main__":
    main()
