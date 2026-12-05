"""Talk to ERO in a terminal: the full coaching loop with our own local model.

Type a check-in (e.g. "30 mins, slept badly, legs") or a question ("what is RPE?").
After a plan, rate the session 0-10 and watch the personal model update.

Commands:  /debug  show/hide what the model parsed   /reset  new user   /quit  exit
Run:       CHAT.bat   (or  python -m llm.chat)
"""
import json
import re
import time
from pathlib import Path

import numpy as np

from ero_coach import llm_client
from ero_coach.model import SharedModel, EffortPredictor, History
from ero_coach.parser import parse
from ero_coach.planner import choose, explain_with_model
from ero_coach.prompts import CHAT_SYSTEM, SAFETY_REPLY
from ero_coach.schema import UserProfile, DailyCheckIn

ROOT = Path(__file__).resolve().parent.parent
QUESTION = re.compile(r"\?\s*$|^(what|why|how|can|is|should|do|does|will|when|who|are)\b", re.I)


def load_shared():
    d = json.loads((ROOT / "out" / "shared_model.json").read_text())
    m = SharedModel()
    m.b0, m.w, m.mu, m.sd, m.resid_var = d["b0"], np.array(d["w"]), np.array(d["mu"]), np.array(d["sd"]), d["resid_var"]
    return m


def new_user():
    return UserProfile("tester", 30, "prefer_not_to_say", experience=1), History(), EffortPredictor(load_shared())


def ask_rating():
    while True:
        s = input("\n  How hard did it feel, 0-10? (Enter to skip) > ").strip()
        if not s:
            return None
        try:
            v = float(s)
            if 0 <= v <= 10:
                return v
        except ValueError:
            pass
        print("  Please type a number from 0 to 10.")


def main():
    if not llm_client.available():
        print("ero-coach is not running in Ollama. Open the Ollama app (or run RUN_TRAINING.bat) and try again.")
        input("Press Enter to close.")
        return
    debug, day, last = True, 0, None
    prof, hist, pred = new_user()
    print("=" * 70)
    print(" ERO coach (local model: ero-coach). Type a check-in or a question.")
    print(" Try: '30 mins, slept badly, legs'   'what is RPE?'   'I nearly fainted last session'")
    print(" Commands: /debug  /reset  /quit")
    print("=" * 70)
    while True:
        try:
            text = input("\nYou > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text:
            continue
        if text == "/quit":
            break
        if text == "/debug":
            debug = not debug
            print(f"  (debug {'on' if debug else 'off'})")
            continue
        if text == "/reset":
            prof, hist, pred = new_user()
            day, last = 0, None
            print("  (new user; personal model reset)")
            continue

        t0 = time.time()
        fields, src = parse(text)
        if debug:
            print(f"  [understood by {src} in {time.time() - t0:.1f}s] {json.dumps({k: list(v) if isinstance(v, tuple) else v for k, v in fields.items()})}")
        if fields["refuse"]:
            print("\nERO > " + SAFETY_REPLY)
            continue
        if fields["needs_clarification"]:
            if QUESTION.search(text):
                t0 = time.time()
                reply = llm_client.generate(CHAT_SYSTEM, text)
                print("\nERO > " + reply.strip())
                if debug:
                    print(f"  [chat reply in {time.time() - t0:.1f}s]")
            else:
                print("\nERO > How much time do you have today, and what would you like to train (legs, upper body or full body)?")
            continue

        c = DailyCheckIn(day, fields["time_min"], fields["target_region"], fields["sleep"], fields["energy"],
                         fields["soreness"], tuple(fields["symptoms"]))
        try:
            d = choose(prof, c, pred, hist)
        except ValueError:
            print("\nERO > That's not quite enough time for a full session. Could you do 20 minutes or more?")
            continue
        t0 = time.time()
        msg, how = explain_with_model(d, last)
        print("\nERO > " + msg.replace("\n", "\n      "))
        if debug:
            ps = pred.personal_summary(prof.user_id).get("overall_offset", (0.0, 0.89))
            print(f"  [coach message by {how} in {time.time() - t0:.1f}s | predicted effort {d.predicted_rpe:.1f} "
                  f"+/- {d.predicted_sd:.1f}, target {d.target_rpe:.1f} | personal offset {ps[0]:+.2f} (sd {ps[1]:.2f})]")
        rpe = ask_rating()
        if rpe is not None:
            pred.observe(prof, c, d.chosen, hist, rpe)
            hist.update(day, rpe, d.chosen.duration_min)
            last = (d.predicted_rpe, rpe)
            ps = pred.personal_summary(prof.user_id)["overall_offset"]
            gap = rpe - d.predicted_rpe
            print(f"  Thanks! You rated {rpe:.0f}, I predicted {d.predicted_rpe:.1f} "
                  f"({'harder' if gap > 0.5 else 'easier' if gap < -0.5 else 'about as'} {'than expected' if abs(gap) > 0.5 else 'expected'}).")
            print(f"  Personal model updated: offset now {ps[0]:+.2f} (sd {ps[1]:.2f}). Next session adapts to this.")
            day += 2
    print("Bye!")


if __name__ == "__main__":
    main()
