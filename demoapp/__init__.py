"""Demo web app: login and service requests. It contains two deliberate defects. Local use only.

State is in memory and resets on restart. Not a model for real authentication.
"""
from __future__ import annotations
import json
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

EMAIL, PASSWORD = "customer@example.com", "Demo-Pass-1"  # demo account, not a secret
TYPES = ("complaint", "query", "incident", "service_request")

PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Demo customer portal</title>
<style>body{font-family:system-ui,sans-serif;max-width:32rem;margin:2rem auto;padding:0 1rem}
input,select,textarea,button{display:block;width:100%;margin:.4rem 0;padding:.5rem;box-sizing:border-box}</style></head><body>
<h1>Demo customer portal</h1><p>Test account: customer@example.com / Demo-Pass-1</p>
<form id="login"><h2>Sign in</h2><input name="email" placeholder="Email"><input name="password" type="password" placeholder="Password"><button>Sign in</button></form>
<form id="requests"><h2>Raise a service request</h2><select name="type"><option value="">Choose a type</option>
<option value="complaint">Complaint</option><option value="query">Query</option><option value="incident">Incident</option>
<option value="service_request">Service request</option></select><textarea name="description" placeholder="Description"></textarea><button>Submit</button></form>
<p id="out" role="status"></p>
<script>
let token = "";
for (const form of document.forms) form.onsubmit = async e => {
  e.preventDefault();
  const r = await fetch("/api/" + form.id, {method: "POST", headers: {Authorization: token}, body: JSON.stringify(Object.fromEntries(new FormData(form)))});
  const data = await r.json();
  token = data.token || token;
  document.getElementById("out").textContent = r.status + ": " + (data.message || data.ticket);
};
</script></body></html>"""


class App:
    def __init__(self):
        self.failures, self.tokens, self.tickets = 0, set(), 0

    def login(self, body: dict) -> tuple[int, dict]:
        if body.get("email") != EMAIL:
            return 401, {"message": "Wrong email or password"}
        if self.failures > 5:  # deliberate defect: the account must lock after 5 failures
            return 423, {"message": "Account locked"}
        if body.get("password") != PASSWORD:
            self.failures += 1
            return 401, {"message": "Wrong email or password"}
        self.failures = 0
        token = secrets.token_hex(16)
        self.tokens.add(token)
        return 200, {"token": token, "message": "Signed in"}

    def requests(self, body: dict, token: str) -> tuple[int, dict]:
        if token not in self.tokens:
            return 401, {"message": "Sign in first"}
        kind, text = body.get("type"), str(body.get("description") or "").strip()
        if kind not in TYPES:
            return 400, {"message": "Choose a request type"}
        if not text and kind != "incident":  # deliberate defect: incidents also need a description
            return 400, {"message": "Enter a description"}
        self.tickets += 1
        return 201, {"ticket": f"SR-{self.tickets:05}"}


def server(port: int = 0) -> ThreadingHTTPServer:
    """A fresh app on 127.0.0.1 only. Port 0 picks a free one."""
    app = App()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status: int, data: bytes, kind: str):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self.reply(200, PAGE.encode(), "text/html; charset=utf-8")

        def do_POST(self):
            try:
                length = max(0, min(int(self.headers.get("Content-Length") or 0), 10000))
                body = json.loads(self.rfile.read(length))
            except ValueError:
                body = None
            if not isinstance(body, dict):
                status, data = 400, {"message": "Bad request"}
            elif self.path == "/api/login":
                status, data = app.login(body)
            elif self.path == "/api/requests":
                status, data = app.requests(body, self.headers.get("Authorization", ""))
            else:
                status, data = 404, {"message": "Not found"}
            self.reply(status, json.dumps(data).encode(), "application/json")

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
