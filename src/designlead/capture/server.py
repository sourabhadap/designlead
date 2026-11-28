"""Tiny stdlib web server: serves the enquiry page and accepts POST /lead. No dependencies."""

from __future__ import annotations

import json
import sys
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from urllib.parse import parse_qs

from ..db import DB
from ..ingest import LeadError, ingest
from ..parsing import parse_bool
from ..phone import wa_link

MAX_BODY = 20_000


def render_enquiry_page(cfg: dict, mode: str = "server") -> str:
    """The enquiry page. mode="whatsapp" needs no server: submissions open WhatsApp to the studio."""
    b = cfg["business"]
    page = resources.files("designlead").joinpath("web/index.html").read_text(encoding="utf-8")
    html_safe = lambda v: str(v).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")  # noqa: E731
    for key, value in {"BUSINESS_NAME": html_safe(b["name"]), "OWNER": html_safe(b["owner"]), "CITY": html_safe(b["city"]),
                       "MODE": mode, "WHATSAPP": "".join(c for c in str(b["whatsapp"]) if c.isdigit())}.items():
        page = page.replace("{{" + key + "}}", value)
    return page


class Server(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR lets a second program silently bind the same port; keep it POSIX-only.
    allow_reuse_address = sys.platform != "win32"
    daemon_threads = True


def make_server(cfg: dict) -> ThreadingHTTPServer:
    hits: dict[str, deque] = defaultdict(deque)
    limit = int(cfg["server"]["rate_limit_per_hour"])
    origin = cfg["server"]["allowed_origin"]
    trust_proxy = bool(cfg["server"]["trust_proxy"])
    page = render_enquiry_page(cfg, mode="server")

    class Handler(BaseHTTPRequestHandler):
        server_version = "designlead"

        def log_message(self, fmt, *args):  # quiet; do not log personal data
            pass

        def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj: dict) -> None:
            self._send(code, json.dumps(obj).encode())

        def _client(self) -> str:
            if trust_proxy and self.headers.get("X-Forwarded-For"):
                return self.headers["X-Forwarded-For"].split(",")[0].strip()
            return self.client_address[0]

        def do_OPTIONS(self):
            self._send(204, b"")

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self._send(200, page.encode(), "text/html; charset=utf-8")
            elif self.path == "/health":
                self._json(200, {"ok": True})
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/lead":
                return self._json(404, {"error": "not found"})
            ip, now = self._client(), time.time()
            window = hits[ip]
            while window and now - window[0] > 3600:
                window.popleft()
            if len(window) >= limit:
                return self._json(429, {"error": "too many requests, try later"})
            window.append(now)

            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            if length <= 0 or length > MAX_BODY:
                return self._json(400, {"error": "bad request size"})
            raw = self.rfile.read(length).decode("utf-8", errors="replace")
            if "json" in (self.headers.get("Content-Type") or ""):
                try:
                    payload = json.loads(raw)
                except json.JSONDecodeError:
                    return self._json(400, {"error": "invalid JSON"})
                if not isinstance(payload, dict):
                    return self._json(400, {"error": "invalid JSON"})
            else:
                payload = {k: v[0] for k, v in parse_qs(raw).items()}

            if payload.get("website"):  # honeypot: real people leave this empty
                return self._json(200, {"ok": True})
            if not parse_bool(payload.get("consent")):
                return self._json(400, {"error": "please tick the consent box so we can contact you"})

            db = DB(cfg["business"]["db_path"])
            try:
                res = ingest(db, cfg, payload, source=str(payload.get("source") or "web-form")[:60])
            except LeadError as e:
                return self._json(400, {"error": str(e)})
            finally:
                db.close()

            reply: dict = {"ok": True}
            biz = "".join(c for c in str(cfg["business"]["whatsapp"]) if c.isdigit())
            if biz:
                reply["whatsapp"] = wa_link(biz, f"Hi, I just sent an enquiry on your website (ref #{res['id']}).")
            self._json(200, reply)

    return Server((cfg["server"]["host"], int(cfg["server"]["port"])), Handler)


def serve(cfg: dict) -> None:
    srv = make_server(cfg)
    host, port = srv.server_address[:2]
    print(f"Listening on http://{host}:{port}  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
