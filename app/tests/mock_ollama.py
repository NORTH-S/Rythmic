# stands in for Ollama in the cloud sandbox so the server's LLM path can be exercised
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        b=json.dumps({"models":[{"name":"ero-coach:latest"}]}).encode(); self.send_response(200); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        req=json.loads(self.rfile.read(int(self.headers['content-length'])))
        s=req["system"]
        if s.startswith("TASK: parse"):
            r=json.dumps({"time_min":30,"target_region":"lower","sleep":2,"energy":3,"soreness":2,"symptoms":[],"needs_clarification":False,"refuse":False}) if "30" in req["prompt"] else json.dumps({"time_min":45,"target_region":"full","sleep":3,"energy":3,"soreness":2,"symptoms":[],"needs_clarification":True,"refuse":False})
        elif s.startswith("TASK: explain"):
            ctx=json.loads(req["prompt"]); r="Sorry you slept badly! Today: "+", ".join(e["name"] for e in ctx["exercises"])+". I've eased things off a little. It should feel about 6/10. Rate it 0-10 afterwards!"
        else: r="RPE is how hard a session feels from 0 to 10."
        b=json.dumps({"response":r}).encode(); self.send_response(200); self.end_headers(); self.wfile.write(b)
HTTPServer(("127.0.0.1",11999),H).serve_forever()
