"""Choose today's plan from the rule-approved candidates, and explain the choice."""
from __future__ import annotations

from .library import BY_ID
from .rules import generate_candidates, target_rpe
from .schema import PlanDecision


def choose(profile, checkin, predictor, history, caution: float = 0.5):
    t, reasons = target_rpe(profile, checkin)
    cands = generate_candidates(profile, checkin)
    if not cands:
        raise ValueError("No reviewed session fits these constraints; ask a clarifying question instead.")
    scored = []
    for c in cands:
        mu, sd = predictor.predict(profile, checkin, c, history)
        cautious = mu + caution * sd          # be careful when unsure (new users)
        over = max(0.0, cautious - t)          # too hard is worse than too easy
        score = abs(cautious - t) + 0.5 * over - 0.01 * c.hard_sets
        scored.append((score, c, mu, sd))
    scored.sort(key=lambda s: s[0])
    _, best, mu, sd = scored[0]
    return PlanDecision(profile.user_id, checkin.date_index, checkin, len(cands), best, t,
                        round(mu, 2), round(sd, 2), reasons, predictor.version())


def explain(decision: PlanDecision, last_feedback=None, personal=None) -> str:
    c = decision.chosen
    lines = [f"Today: {c.region} session, about {c.duration_min} min ({c.label})."]
    for it in c.items:
        lines.append(f"  - {BY_ID[it.exercise_id].name}: {it.sets} x {it.reps}")
    why = list(decision.reasons)
    if last_feedback is not None:
        pred, got = last_feedback
        if got - pred >= 1.0:
            why.append(f"last session felt harder than I expected ({got:.0f}/10 vs ~{pred:.0f}), so I've lowered my estimate of how much you can take on days like this")
        elif pred - got >= 1.0:
            why.append(f"last session felt easier than I expected ({got:.0f}/10 vs ~{pred:.0f}), so there is room to progress")
    if why:
        lines.append("Why: " + "; ".join(why) + ".")
    lines.append(f"I expect this to feel like about {decision.predicted_rpe:.1f}/10 for you "
                 f"(give or take {decision.predicted_sd:.1f}); today's target is {decision.target_rpe:.1f}.")
    if personal and personal.get("overall_offset"):
        n = personal["overall_offset"]
        lines.append(f"[model] personal offset {n[0]:+.2f} (sd {n[1]:.2f}); version {decision.model_version}")
    lines.append("After the session, rate how hard it felt from 0 to 10.")
    return "\n".join(lines)


def explain_with_model(decision, last_feedback=None):
    """Coach message from ERO's own model; falls back to the template if the model
    is unavailable or names an exercise that is not in the plan."""
    import json as _json
    from . import llm_client
    from .prompts import EXPLAIN_SYSTEM
    ctx = llm_client.plan_context(decision, last_feedback)
    try:
        reply = llm_client.generate(EXPLAIN_SYSTEM, _json.dumps(ctx, separators=(",", ":")))
        if reply.strip() and llm_client.mentions_only_given_exercises(reply, ctx):
            return reply.strip(), "ero-local-model"
    except Exception:
        pass
    return explain(decision, last_feedback), "template"
