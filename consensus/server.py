"""Local human/external agent UI. Intentionally has no remote model endpoint."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import sessions
from .demo import demo, example
from .report import diagnostics, markdown

ACTIONS = {
    "list": sessions.recent,
    "example": example,
    "demo": demo,
    "new": sessions.create,
    "get": sessions.get,
    "task": sessions.pending_task,
    "submit": sessions.respond,
    "decide": sessions.decide,
    "report": lambda id: markdown(sessions.get(id)),
}
ASSETS = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/app.css": ("app.css", "text/css"),
}


class Handler(BaseHTTPRequestHandler):
    def send_data(self, data, mime="application/json", status=200):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path not in ASSETS:
            return self.send_error(404)
        name, mime = ASSETS[self.path]
        self.send_data((Path(__file__).parent / "web" / name).read_bytes(), mime)

    def do_POST(self):
        host = f"127.0.0.1:{self.server.server_port}"
        if (
            self.headers.get("Host") != host
            or self.headers.get("Origin") != "http://" + host
            or self.headers.get_content_type() != "application/json"
        ):
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 2000000 or self.path not in {"/" + x for x in ACTIONS}:
                return self.send_error(400)
            args = json.loads(self.rfile.read(size))
            result = ACTIONS[self.path[1:]](**args)
        except (ValueError, KeyError, TypeError) as exc:
            return self.send_data({"error": str(exc)}, status=400)
        if isinstance(result, dict) and "history" in result:
            for rnd in result["history"]:
                rnd["notes"] = list(diagnostics(rnd))
        self.send_data(result)


def serve(port, open_browser=False):
    if not 0 <= port <= 65535:
        raise ValueError("端口应在 0 到 65535 之间")
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"打开 {url}   Ctrl+C 退出", flush=True)
        if open_browser:
            import threading
            import webbrowser

            threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
