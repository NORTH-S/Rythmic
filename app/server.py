"""Rythmic prototype server: serves the phone app on the local Wi-Fi and connects it to ERO's own
fine-tuned language model (ero-coach, running in Ollama on this laptop). Standard library only.

The planner and the personal model (digital twin) run inside the app on the phone; this server only does the
language parts: understanding a check-in, explaining a plan, answering questions. Every model output is checked
here before it reaches the app (schema validation, no invented exercises, no false 'eased off' claims).

Run:  START_APP.bat   (or  python app/server.py [port])
"""
from __future__ import annotations

import json
import re
import socket
import sys
import threading
import time
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ero_coach import llm_client                                   # noqa: E402
from ero_coach.parser import parse_offline, parse_local_model      # noqa: E402
from ero_coach.prompts import EXPLAIN_SYSTEM, CHAT_SYSTEM          # noqa: E402

WEB = Path(__file__).resolve().parent / "web"
EASED = re.compile(r"\b(eas(ed|ing|e) (it |things )?(off|back|down)|lighter|gentler|dial(l?ed)? (it|things) (back|down)|toned? (it )?down|scaled? back|took it easy)\b", re.I)
LOG = Path(__file__).resolve().parent / "server_log.txt"

_llm_cache = {"t": 0.0, "ok": False}


def llm_ok() -> bool:
    if time.time() - _llm_cache["t"] > 10:
        _llm_cache.update(t=time.time(), ok=llm_client.available())
    return _llm_cache["ok"]


def lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))          # no packet is sent; just picks the outgoing interface
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def log(event: str, **kw):
    try:
        with LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.strftime("%H:%M:%S"), "event": event, **kw}, ensure_ascii=False) + "\n")
    except Exception:
        pass


def jsonable(fields: dict) -> dict:
    return {k: list(v) if isinstance(v, tuple) else v for k, v in fields.items()}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(WEB), **kw)

    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/api/health"):
            return self._json({"ok": True, "llm": llm_ok(), "model": llm_client.MODEL, "lan": f"http://{lan_ip()}:{PORT}/"})
        return super().do_GET()

    def do_POST(self):
        try:
            n = int(self.headers.get("content-length", 0))
            body = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return self._json({"error": "bad json"}, 400)
        t0 = time.time()
        try:
            if self.path == "/api/parse":
                text = str(body.get("text", ""))[:500]
                fields, src = None, "offline"
                if llm_ok():
                    try:
                        fields, src = parse_local_model(text), "ero-local-model"
                    except Exception as e:                 # invalid JSON / out-of-schema -> rules parser
                        log("parse_fallback", error=str(e)[:120])
                if fields is None:
                    fields = parse_offline(text)
                out = {"fields": jsonable(fields), "source": src}
            elif self.path == "/api/explain":
                ctx = body["ctx"]
                if not llm_ok():
                    return self._json({"text": None, "source": "template"})
                reply = llm_client.generate(EXPLAIN_SYSTEM, json.dumps(ctx, separators=(",", ":"))).strip()
                ok = bool(reply) and llm_client.mentions_only_given_exercises(reply, ctx)
                lighter = bool(body.get("lighter")) or bool(ctx.get("reasons"))
                if ok and not lighter and EASED.search(reply):
                    ok = False                              # model claimed it eased things off when it did not
                    log("explain_rejected_eased", reply=reply[:160])
                out = {"text": reply if ok else None, "source": "ero-local-model" if ok else "template"}
            elif self.path == "/api/chat":
                text = str(body.get("text", ""))[:500]
                if not llm_ok():
                    return self._json({"text": None, "source": "offline"})
                out = {"text": llm_client.generate(CHAT_SYSTEM, text).strip(), "source": "ero-local-model"}
            else:
                return self._json({"error": "not found"}, 404)
        except Exception as e:
            log("error", path=self.path, error=str(e)[:200])
            return self._json({"error": str(e)[:200]}, 500)
        log(self.path, ms=int((time.time() - t0) * 1000), source=out.get("source"))
        return self._json(out)


def free_port(start=8000):
    for p in range(start, start + 20):
        with socket.socket() as s:
            try:
                s.bind(("0.0.0.0", p))
                return p
            except OSError:
                continue
    raise SystemExit("no free port")


PORT = int(sys.argv[1]) if len(sys.argv) > 1 else free_port()

if __name__ == "__main__":
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    url = f"http://{lan_ip()}:{PORT}/"
    print("=" * 64)
    print("  Rythmic prototype is running")
    print(f"  On your phone (same Wi-Fi):  {url}")
    print(f"  On this laptop:              http://localhost:{PORT}/")
    print(f"  ERO language model:          {'ero-coach connected' if llm_ok() else 'NOT running - start Ollama (offline mode)'}")
    print("  Keep this window open. Close it to stop the app.")
    print("=" * 64)
    (Path(__file__).resolve().parent / "status.txt").write_text(f"running {url} llm={llm_ok()}\n")
    threading.Timer(1.0, lambda: webbrowser.open(f"http://localhost:{PORT}/")).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
