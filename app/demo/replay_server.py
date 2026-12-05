"""Serves the app for recording. /api/* answers come from REAL responses captured from the laptop's
ero-coach server (answers.json). Unknown requests are logged to missing.json so they can be fetched."""
import json, sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
H = Path(__file__).resolve().parent; sys.path.insert(0, str(H.parent.parent))
from ero_coach.parser import parse_offline
ANS = json.loads((H / "answers.json").read_text()) if (H / "answers.json").exists() else {}
MISSING = {}
key = lambda path, body: path + "|" + json.dumps(body, sort_keys=True, separators=(",", ":"))
class Hd(SimpleHTTPRequestHandler):
    def __init__(s, *a, **k): super().__init__(*a, directory=str(H.parent / "web"), **k)
    def log_message(s, *a): pass
    def _j(s, o):
        b = json.dumps(o).encode(); s.send_response(200); s.send_header("content-type", "application/json"); s.end_headers(); s.wfile.write(b)
    def do_GET(s):
        if s.path.startswith("/api/health"): return s._j({"ok": True, "llm": True, "model": "ero-coach", "lan": "http://192.168.1.120:8000/"})
        return super().do_GET()
    def do_POST(s):
        body = json.loads(s.rfile.read(int(s.headers["content-length"])))
        k = key(s.path, body)
        if k in ANS: return s._j(ANS[k])
        MISSING[k] = {"path": s.path, "body": body}; (H / "missing.json").write_text(json.dumps(list(MISSING.values())))
        if s.path == "/api/parse": return s._j({"fields": {a: list(b) if isinstance(b, tuple) else b for a, b in parse_offline(body["text"]).items()}, "source": "stub"})
        return s._j({"text": None, "source": "template"})
ThreadingHTTPServer(("127.0.0.1", 8770), Hd).serve_forever()
