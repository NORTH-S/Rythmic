# Rythmic - mobile app prototype

Phone web app (installable to the home screen) built on the teammates' Rythmic UI.

**What runs where**
- **On the phone:** the rules engine, the shared effort model and the personal Kalman model (the digital twin), in `src/engine.js`. This is a JavaScript port of `ero_coach/`. `tests/parity.py` checks it against the Python engine: 480 plan decisions, 40 twin states and 8 parses, with 0 mismatches. Her data stays in the phone's storage.
- **On the laptop:** `server.py` connects the app to our fine-tuned `ero-coach` model in Ollama. The model does three jobs: understanding check-ins, explaining plans and answering questions. Every output is validated before the app sees it:
  - the parsed check-in must pass the schema;
  - an explanation may not name an exercise that isn't in the plan;
  - an explanation may not claim the plan was eased when it wasn't.
- **Without the laptop:** the app still works. It uses the offline parser and template explanations.

**Run:** double-click `START_APP.bat`. Then scan the QR code shown on the laptop, or open the printed address on a phone that is on the same Wi-Fi.
- If eduroam blocks it, turn on the phone's hotspot and connect the laptop to it.
- The first time it runs, Windows asks for firewall access: tick Private networks and allow it.
- On iPhone, use Share → Add to Home Screen. On Android, use ⋮ → Install app.

**Rebuild after editing `src/`:** `python app/build.py`

**Screens:**
- Onboarding (goals)
- Today
- Daily check-in (watch sync, flare day)
- AI Coach chat (floating "Ask coach" button: plan card, make it shorter, swap)
- Workout player (sets, rest timer, cues)
- Rate effort (CR-10)
- Celebration (XP, streak, badges, what the coach learned, partner rewards)
- Progress (quests, weekly goal, badges, digital-twin chart and learned sensitivities)
- League (public tiers, private leagues with friend invites, buddy match)
- Workout (Apple-style day/month calendar: gym green, other plans red; .ics export)
- Nutrition (kcal ring, water/protein/iron, meal logging)
- Settings (demo: skip to tomorrow, reset)
