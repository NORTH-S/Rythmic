# Rythmic

Rythmic is an adaptive strength coach for women aged 18–55. It plans each session around how she feels that day: her sleep, energy, pain and symptoms, and her cycle if she chooses to share it. It is gamified, and it adapts to the day rather than prescribing training by cycle phase.

Imperial College London · DE4-ERO · team **The Coalition**. The tech side (models, AI coach and app) was built by Steven (Yifei Shi).

<p align="center"><img src="docs/screens/12_Coach_2_Plan_card.png" width="230"> <img src="docs/screens/26_Celebration_1_XP_streak_badge.png" width="230"> <img src="docs/screens/34_Calendar_3_Month_view_period_shading.png" width="230"></p>

All 43 app screens are in [`docs/screens/`](docs/screens).

---

## How the AI coach works

```
check-in (her words, or watch + chips)
   │
   ▼
① our fine-tuned LLM turns text into a checked JSON check-in        llm/, ero_coach/parser.py
   │
   ▼
② rules engine builds only safe sessions (trainer-reviewed moves,    ero_coach/rules.py
   level, equipment, joint-friendly swaps) and sets today's target
   │
   ▼
③ digital twin predicts how hard each option will feel FOR HER       ero_coach/model.py
   shared ridge model  +  her own Kalman filter (Bayesian)
   │
   ▼
④ planner picks the cautious option closest to target                ero_coach/planner.py
   │
   ▼
⑤ our LLM explains the plan in plain words (checked: no invented exercises)
   │
   ▼
she trains, rates effort 0–10  ──►  Kalman update  ──►  tomorrow's plan fits her better
```

**Digital twin.** A shared ridge regression learns the population; each user has a 4-parameter Kalman filter on the residual: overall offset, sensitivity to sleep, sensitivity to symptoms, and sensitivity to recent load. The filter starts from a prior and updates to a posterior after every rating, with a random-walk drift so it can follow change. The planner uses the posterior uncertainty to choose more cautious sessions when it knows her less, and the app shows the same uncertainty as "xx% confident".

**Safety first.** The language model never decides what she does. It only reads her check-in and explains the plan. Red flags such as chest pain or pregnancy stop planning and point her to a GP.

## Results (simulation, not real users)

| | Fixed rules | With digital twin |
|---|---|---|
| Effort prediction error (MAE, 0–10) | 1.10 | **0.61** (−45%) |
| Sessions on target effort | 56% | **79%** |

These come from 300 synthetic users with 24 sessions each, evaluated with grouped 5-fold cross-validation (`sim/run_experiments.py`, results in `out/results.json`). A null check with no individual differences shows no gain (`sim/null_check.py`). This tests the software logic only. Next steps are validation on real data (PMData) and a pilot.

**Our LLM (Qwen2.5-1.5B-Instruct + LoRA r=16, 2 epochs, ~47 min on an RTX 5060 laptop GPU)**, scored on 300 held-out check-ins (`llm/results/eval_results.json`):

| | Offline regex parser | ERO model |
|---|---|---|
| Valid JSON | 100% | 99.3% |
| All fields correct | 11.3% | **50.3%** |
| Red-flag recall | 0% | **90%** (0 false alarms) |
| Explanations with no invented exercises | – | **100%** |

## Repo map

| Path | What it is |
|---|---|
| `ero_coach/` | Python engine: schema, exercise library, rules, ridge + Kalman model, planner, parser, LLM client |
| `sim/` | synthetic users, experiments, null check, charts, 4-session demo |
| `llm/` | dataset generator, LoRA training, export to Ollama (GGUF), evaluation, chat/probe tools, training data |
| `llm/results/` | training log, loss curve, evaluation results |
| `model/adapter/` | **our trained LoRA adapter** (74 MB) + `Modelfile` for Ollama |
| `app/` | phone app (PWA): `src/` sources, `web/` built app, `dist/rhythmic.html` single-file version, `server.py` LAN server that connects the app to the model, `tests/` (JS↔Python parity, end-to-end) |
| `out/` | experiment results and charts |
| `docs/screens/` | screenshots of every app screen |

## Run the app

The app runs as a phone web app. The planner and the digital twin run **on the phone**, as a JavaScript port of `ero_coach/`. `app/tests/parity.py` checks the port against the Python engine (480 decisions, 0 mismatches). The language model runs on a laptop.

```bash
# quickest: no model, opens straight in a browser
open app/dist/rhythmic.html

# full version with our LLM (Windows: double-click START_APP.bat)
pip install numpy
#   (first install the model in Ollama, see below)
python app/server.py                            # prints a URL / QR for phones on the same Wi-Fi
```

Rebuild after editing `app/src/`: `python app/build.py`.

### Getting the model into Ollama

The 1.6 GB GGUF file is too big for GitHub. Rebuild it from the adapter:

```bash
pip install -r llm/requirements.txt
mkdir -p llm/out && cp -r model/adapter llm/out/adapter
python llm/export_ollama.py      # merges with Qwen2.5-1.5B-Instruct → llm/out/ero-coach-q8_0.gguf → installs in Ollama as "ero-coach"
```

To retrain from scratch, see `llm/SETUP.md` (`python llm/gen_dataset.py`, then `python llm/train_lora.py`).

## Run the engine experiments

```bash
python -m sim.demo              # one user, 4 sessions
python -m sim.run_experiments   # 300 synthetic users → out/results.json
python -m sim.null_check
python -m sim.charts
```

---

This is a student prototype and not medical advice. The exercise library is a placeholder that still needs trainer review.
