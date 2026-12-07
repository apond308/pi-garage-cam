"""Small HTTP API on the Pi that the desktop pulls from. Every /api call needs `Authorization: Bearer <token>`.

GET    /healthz                  no auth, {"ok": true|false}
GET    /api/status               queue + camera + door state
GET    /api/queue                [{"name", "size"}], oldest first
GET    /api/segments/<name>      the segment file
DELETE /api/segments/<name>      "got it": removes it from the queue
GET    /api/snapshot.jpg         latest still
"""
from __future__ import annotations

import hmac
import json
import logging
import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable

from .recorder import Recorder

log = logging.getLogger(__name__)


def serve(host: str, port: int, token: str, recorder: Recorder, status: Callable[[], dict],
          snapshot_path, healthy: Callable[[], bool]) -> ThreadingHTTPServer:
    if not token:
        log.warning("api.token is empty: the API refuses every request until one is set")

    class Handler(BaseHTTPRequestHandler):
        server_version = "garagecam"

        def log_message(self, fmt, *args):  # keep the journal quiet; errors are logged below
            pass

        def _authed(self) -> bool:
            got = self.headers.get("Authorization", "")
            ok = bool(token) and hmac.compare_digest(got.encode(), f"Bearer {token}".encode())
            if not ok:
                self._json(401, {"error": "unauthorized"})
            return ok

        def _json(self, code: int, body) -> None:
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _file(self, path, ctype: str) -> None:
            try:
                f = open(path, "rb")
            except FileNotFoundError:
                return self._json(404, {"error": "not found"})
            with f:
                size = shutil.os.fstat(f.fileno()).st_size
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(size))
                self.end_headers()
                shutil.copyfileobj(f, self.wfile, 256 * 1024)

        def do_GET(self):
            if self.path == "/healthz":
                return self._json(200, {"ok": healthy()})
            if not self._authed():
                return
            if self.path == "/api/status":
                return self._json(200, status())
            if self.path == "/api/queue":
                return self._json(200, [{"name": n, "size": s} for n, s in recorder.queued()])
            if self.path == "/api/snapshot.jpg":
                return self._file(snapshot_path, "image/jpeg")
            if self.path.startswith("/api/segments/"):
                p = recorder.path_for(self.path.rsplit("/", 1)[1])
                return self._file(p, "video/mp4") if p else self._json(404, {"error": "not found"})
            self._json(404, {"error": "not found"})

        def do_DELETE(self):
            if not self._authed():
                return
            if self.path.startswith("/api/segments/"):
                name = self.path.rsplit("/", 1)[1]
                return self._json(200, {"ok": True}) if recorder.ack(name) else self._json(404, {"error": "not found"})
            self._json(404, {"error": "not found"})

    srv = ThreadingHTTPServer((host, port), Handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, name="api", daemon=True).start()
    log.info("API on %s:%s", host, port)
    return srv
