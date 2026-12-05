# ERO coach — prototype engine

The adaptive AI coach behind the ERO app: language model → rules engine → personal effort model (minimal digital twin) → plan + explanation → rating → update.

## Run (Python 3.10+, numpy, matplotlib)

```
python -m sim.demo              # the board's first demonstration, 4 sessions with one user
python -m sim.run_experiments   # 300 synthetic users, writes out/results.json
python -m sim.null_check        # same test when users do not differ
python -m sim.charts            # out/fig_learning_curve.png, out/fig_closed_loop.png
```

Set `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` (optionally `COACH_MODEL`) to use a real language model for parsing check-ins; without a key the offline parser is used.

## Our own language model

See `llm/SETUP.md`: generate data, fine-tune Qwen2.5-1.5B with LoRA on your GPU, install it in Ollama as `ero-coach`, evaluate. The app uses it automatically when Ollama is running, and falls back to the offline parser otherwise.

## Files

- `ero_coach/schema.py` — UserProfile, DailyCheckIn, PlanCandidate, PlanDecision, SessionFeedback, ModelVersion
- `ero_coach/library.py` — exercise library (placeholder, needs trainer review)
- `ero_coach/rules.py` — safe candidate sessions + today's target effort
- `ero_coach/model.py` — shared ridge model + per-user Kalman state; baselines
- `ero_coach/planner.py` — picks the plan and writes the explanation
- `ero_coach/parser.py` — text → checked JSON (LLM or offline)
- `sim/` — synthetic users, experiments, charts, demo

Synthetic results test the software logic only. They are not evidence about real users or training benefit.

## Related

- Structure justification doc: https://claude.ai/artifact/FAd6yLuP3tHWkNEMqZ7fCb
