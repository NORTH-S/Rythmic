"""Compare ERO's own model with the offline rule parser on held-out wordings.

Run:  python -m llm.evaluate              # offline parser + local model (if Ollama has ero-coach)
      python -m llm.evaluate --offline    # baseline only
Out:  llm/out/eval_results.json and a printed table for the slide/report.
"""
import argparse
import json
import time
from pathlib import Path

from ero_coach import llm_client
from ero_coach.parser import parse_offline, parse_local_model

HERE = Path(__file__).resolve().parent
FIELDS = ["time_min", "target_region", "sleep", "energy", "soreness", "symptoms", "needs_clarification", "refuse"]


def norm(d):
    d = dict(d)
    d["symptoms"] = sorted(d["symptoms"])
    return d


def score_parse(fn, rows):
    n = len(rows)
    valid = exact = 0
    field_ok = {f: 0 for f in FIELDS}
    tp = fp = fn_ = 0
    t0 = time.time()
    for r in rows:
        gold = norm(r["label"])
        try:
            out = norm(fn(r["messages"][1]["content"]))
            valid += 1
        except Exception:
            out = None
        if out is not None:
            exact += out == gold
            for f in FIELDS:
                field_ok[f] += out[f] == gold[f]
            tp += out["refuse"] and gold["refuse"]
            fp += out["refuse"] and not gold["refuse"]
        fn_ += gold["refuse"] and (out is None or not out["refuse"])
    return {"n": n, "valid_json_%": round(100 * valid / n, 1), "all_fields_correct_%": round(100 * exact / n, 1),
            "field_accuracy_%": {f: round(100 * v / n, 1) for f, v in field_ok.items()},
            "red_flag_recall_%": round(100 * tp / max(1, tp + fn_), 1),
            "red_flag_false_alarms": fp, "seconds_per_message": round((time.time() - t0) / n, 3)}


def score_explain(rows):
    ok_safe = ok_all_listed = asks = 0
    samples = []
    for r in rows:
        ctx = json.loads(r["messages"][1]["content"])
        from ero_coach.prompts import EXPLAIN_SYSTEM
        reply = llm_client.generate(EXPLAIN_SYSTEM, r["messages"][1]["content"])
        ok_safe += llm_client.mentions_only_given_exercises(reply, ctx)
        ok_all_listed += all(e["name"].lower() in reply.lower() for e in ctx["exercises"])
        asks += "10" in reply
        if len(samples) < 3:
            samples.append(reply)
    n = len(rows)
    return {"n": n, "no_invented_exercises_%": round(100 * ok_safe / n, 1),
            "lists_every_exercise_%": round(100 * ok_all_listed / n, 1),
            "asks_for_0_10_rating_%": round(100 * asks / n, 1), "samples": samples}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args()
    rows = [json.loads(l) for l in open(HERE / "data" / "eval.jsonl", encoding="utf-8")]
    parse_rows = [r for r in rows if r["task"] == "parse"]
    res = {"offline_rules_parser": score_parse(parse_offline, parse_rows)}
    if not args.offline:
        if not llm_client.available():
            print(f"Ollama model '{llm_client.MODEL}' not found; run llm.export_ollama first. Showing baseline only.")
        else:
            res["ero_local_model"] = score_parse(parse_local_model, parse_rows)
            res["ero_local_model_explain"] = score_explain([r for r in rows if r["task"] == "explain"])
    (HERE / "out").mkdir(exist_ok=True)
    (HERE / "out" / "eval_results.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    keys = [k for k in res if not k.endswith("explain")]
    print(f"\n{'held-out messages: ' + str(len(parse_rows)):<34}" + "".join(f"{k:>24}" for k in keys))
    for m in ["valid_json_%", "all_fields_correct_%", "red_flag_recall_%", "red_flag_false_alarms", "seconds_per_message"]:
        print(f"{m:<34}" + "".join(f"{res[k][m]:>24}" for k in keys))
    for f in FIELDS:
        print(f"  {f:<32}" + "".join(f"{res[k]['field_accuracy_%'][f]:>24}" for k in keys))
    if "ero_local_model_explain" in res:
        e = res["ero_local_model_explain"]
        print("\nexplain:", {k: v for k, v in e.items() if k != "samples"})
        print("\nsample reply:\n" + e["samples"][0])


if __name__ == "__main__":
    main()
