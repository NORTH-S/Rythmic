"""Quick health check of the local ero-coach model: speed, GPU use, sample outputs."""
import json, time, urllib.request
from ero_coach import llm_client
from ero_coach.prompts import PARSE_SYSTEM, CHAT_SYSTEM

out = {}
def get(path):
    with urllib.request.urlopen(llm_client.HOST + path, timeout=10) as r:
        return json.loads(r.read())
try:
    out["tags"] = [m["name"] for m in get("/api/tags")["models"]]
except Exception as e:
    out["tags_error"] = repr(e)
for name, sys_, msg, js in [("parse", PARSE_SYSTEM, "30 mins, slept badly, legs please", True),
                            ("chat", CHAT_SYSTEM, "what does RPE mean?", False)]:
    t = time.time()
    try:
        out[name] = llm_client.generate(sys_, msg, as_json=js, timeout=120)
    except Exception as e:
        out[name] = "ERROR " + repr(e)
    out[name + "_seconds"] = round(time.time() - t, 2)
try:
    out["ps"] = get("/api/ps")
except Exception as e:
    out["ps_error"] = repr(e)
open("llm/out/probe.json", "w", encoding="utf-8").write(json.dumps(out, indent=2, ensure_ascii=False))
print(json.dumps(out, indent=2, ensure_ascii=False))
