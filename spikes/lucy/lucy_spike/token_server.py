"""Local test client server: http://127.0.0.1:8765 (localhost only).

Serves the test page and mints short-lived LiveKit join tokens that dispatch the
locally running ``lucy-spike`` worker into a fresh room. Binds to 127.0.0.1 only and
rejects requests whose Host/Origin is not localhost. Credentials come from
lucy_spike.config and never reach the browser (only a 10-minute room token does).

    .venv/bin/python -m lucy_spike.token_server
"""

from __future__ import annotations

import contextlib
import json
import secrets
import sys
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import budget, config
from .metrics_log import MetricsLog

HOST, PORT = "127.0.0.1", 8765
CLIENT = Path(__file__).resolve().parents[1] / "client"
ALLOWED_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/vendor/livekit-client.umd.js": (
        "vendor/livekit-client.umd.js",
        "text/javascript; charset=utf-8",
    ),
}
TOKEN_TTL = timedelta(minutes=10)
# Browser-side timings accepted from the local page (numbers only).
BROWSER_EVENTS = {
    "browser_turn": "first_audio_s",
    "browser_interruption": "stop_s",
    # waits of 15 s or more, which browser_turn has always discarded (Run 3 could not show
    # a long browser-side wait at all); recorded separately so they are never pooled
    "browser_turn_long": "first_audio_s",
}
BROWSER_MAX_S = {"browser_turn_long": 600}
_browser_log: MetricsLog | None = None


def record_browser_metric(payload: dict) -> bool:
    global _browser_log
    event = payload.get("event")
    field = BROWSER_EVENTS.get(event)
    value = payload.get(field) if field else None
    if (
        not field
        or not isinstance(value, (int, float))
        or not 0 <= value < BROWSER_MAX_S.get(event, 60)
    ):
        return False
    extra = {}
    if payload.get("label") in ("cold", "warm"):
        extra["label"] = payload["label"]
    if payload.get("mode") in ("speakers", "headset"):
        extra["mode"] = payload["mode"]
    _browser_log = _browser_log or MetricsLog("browser")
    _browser_log.write(event, **{field: float(value)}, **extra)
    return True


def make_token(creds: config.Credentials, mode: str, keyterms: bool) -> dict:
    from livekit import api

    room = f"lucy-{mode}-{secrets.token_hex(4)}"
    meta = json.dumps({"mode": mode, "keyterms": keyterms})
    token = (
        api.AccessToken(creds.get("LIVEKIT_API_KEY"), creds.get("LIVEKIT_API_SECRET"))
        .with_identity("owner")
        .with_name("Owner")
        .with_ttl(TOKEN_TTL)
        .with_grants(
            api.VideoGrants(
                room_join=True,
                room=room,
                can_publish=True,
                can_subscribe=True,
                can_publish_data=True,
            )
        )
        .with_room_config(
            api.RoomConfiguration(
                agents=[api.RoomAgentDispatch(agent_name="lucy-spike", metadata=meta)]
            )
        )
        .to_jwt()
    )
    return {"url": creds.get("LIVEKIT_URL"), "token": token, "room": room}


class Handler(BaseHTTPRequestHandler):
    creds: config.Credentials | None = None

    def log_message(self, fmt, *args):  # no request logging (tokens are in responses)
        pass

    def _local(self) -> bool:
        if self.headers.get("Host") not in ALLOWED_HOSTS:
            return False
        origin = self.headers.get("Origin")
        return origin is None or origin.split("//", 1)[-1] in ALLOWED_HOSTS

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; connect-src 'self' wss: https:; "
            "media-src 'self' blob:; style-src 'self' 'unsafe-inline'",
        )
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self._local():
            return self._send(403, b"forbidden", "text/plain")
        path = urlparse(self.path).path
        if path in STATIC:
            name, ctype = STATIC[path]
            return self._send(200, (CLIENT / name).read_bytes(), ctype)
        if path == "/usage":
            return self._send(
                200, json.dumps(budget.Ledger().summary()).encode(), "application/json"
            )
        return self._send(404, b"not found", "text/plain")

    def do_POST(self):
        if not self._local():
            return self._send(403, b"forbidden", "text/plain")
        u = urlparse(self.path)
        if u.path == "/metrics":
            n = min(int(self.headers.get("Content-Length") or 0), 1024)
            try:
                ok = record_browser_metric(json.loads(self.rfile.read(n) or b"{}"))
            except (ValueError, TypeError):
                ok = False
            return self._send(204 if ok else 400, b"", "text/plain")
        if u.path != "/token":
            return self._send(404, b"not found", "text/plain")
        q = parse_qs(u.query)
        mode = q.get("mode", ["lucy"])[0]
        if mode not in ("lucy", "terms"):
            return self._send(400, b"bad mode", "text/plain")
        try:
            budget.Ledger().check_open()
        except budget.BudgetExceeded as e:
            return self._send(402, json.dumps({"error": str(e)}).encode(), "application/json")
        body = make_token(self.creds, mode, q.get("keyterms", ["1"])[0] == "1")
        return self._send(200, json.dumps(body).encode(), "application/json")


def main() -> int:
    try:
        Handler.creds = config.load()
    except config.ConfigError as e:
        print(f"NOT READY: {e}")
        return 1
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Lucy spike client: http://localhost:{PORT}  (Ctrl+C to stop)")
    with contextlib.suppress(KeyboardInterrupt):
        srv.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
