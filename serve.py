#!/usr/bin/env python3
"""Runs the app on this computer: python3 serve.py, then open http://127.0.0.1:8000/

Like python3 -m http.server, but browsers check for changed files on every reload.
"""
import http.server
from pathlib import Path

PORT = 8000


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args):
        super().__init__(*args, directory=str(Path(__file__).resolve().parent))

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()


if __name__ == "__main__":
    print(f"Notes is at http://127.0.0.1:{PORT}/ (Ctrl+C stops it)", flush=True)
    try:
        http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
