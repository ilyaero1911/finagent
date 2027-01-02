"""Private, stateless risk scoring. Never accept names, identifiers or report files."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os, secrets
from distress import rank


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path != "/ready":
            return self.send(404, {})
        self.send(200, {"version": rank([0] * 6)["version"]})

    def do_POST(self):
        self.connection.settimeout(3)
        if self.path != "/rank":
            return self.send(404, {})
        if not secrets.compare_digest(
            self.headers.get("Authorization", "").encode(),
            ("Bearer " + os.environ["RISK_KEY"]).encode(),
        ):
            return self.send(403, {})
        try:
            n = int(self.headers["Content-Length"])
            if not 0 < n <= 1024:
                raise ValueError()
            values = json.loads(self.rfile.read(n))
            if not isinstance(values, list):
                raise ValueError()
            result = rank(values)
        except (ValueError, TypeError, OverflowError, TimeoutError):
            return self.send(422, {})
        self.send(200, result)


ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
