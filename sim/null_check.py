"""Robustness check: what if users do NOT differ from each other?

Same experiment, but every synthetic user gets the group-average response
(no personal offset, no personal sensitivities, no cycle effect). A sensible
personal model should then do no worse than the shared model; if it did, the
'keep the personal model only if it beats the baseline' rule would drop it.
"""
import json
from dataclasses import replace

import sim.run_experiments as rx
import sim.synth as synth

_orig = synth.make_user


def flat_user(i, group, rng):
    u = _orig(i, group, rng)
    meno = group == "meno"
    return replace(u, offset=0.0, sleep_sens=0.5 if meno else 0.35, symptom_sens=0.45,
                   load_sens=0.3 if meno else 0.15, cycle_amp=0.0, adapt_rate=0.0)


rx.make_user = flat_user
rx.OUT = rx.OUT / "null_check"
if __name__ == "__main__":
    rx.main()
    r = json.loads((rx.OUT / "results.json").read_text())
    print("NULL CHECK mae 7-24:", r["mae_sessions_7_24"])
