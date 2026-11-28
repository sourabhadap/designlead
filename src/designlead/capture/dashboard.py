"""Private local dashboard: see leads, today's tasks and stats, and act on them in a browser.

Deliberately separate from `serve` (the public enquiry page). This server:
- only ever binds to 127.0.0.1, so it is never reachable from the network;
- sends no CORS headers, so other websites can't read its data;
- rejects requests whose Host header isn't localhost (blocks DNS rebinding);
- accepts POSTs only as application/json (blocks simple cross-site form posts).
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from urllib.parse import parse_qs, urlparse

from .. import followup, playbook
from ..db import DB, STAGES
from ..phone import display, tel_link, wa_link
from .server import Server

HOST = "127.0.0.1"
MAX_BODY = 10_000


def _lead_view(lead: dict, opted_out: bool) -> dict:
    phone = lead["phone"]
    can_wa = bool(lead["consent"] and phone and not opted_out)  # WhatsApp only for people who opted in
    return {
        "call_link": None if opted_out else tel_link(lead["phone_raw"] or (f"+{phone}" if phone else None)),
        "wa_link": wa_link(phone) if can_wa else None,
        "email": lead["email"] or "",
        "id": lead["id"],
        "name": lead["name"],
        "contact": display(lead["phone"]) if lead["phone"] else (lead["phone_raw"] or lead["email"] or ""),
        "where": lead["locality"] or lead["city"] or "",
        "source": lead["source"] or "",
        "origin": lead["origin"],
        "consent": bool(lead["consent"]),
        "score": lead["score"],
        "tier": lead["tier"],
        "stage": lead["stage"],
        "reason": lead["score_reason"] or "",
        "angle": playbook.angle(lead),
        "ai_note": lead["ai_note"] or "",
        "budget_lakh": lead["budget_lakh"],
        "timeline_months": lead["timeline_months"],
        "property_type": lead["property_type"] or "",
        "bhk": lead["bhk"],
        "message": lead["message"] or "",
        "created_at": lead["created_at"],
        "discarded_at": lead.get("discarded_at"),
        "discard_reason": lead.get("discard_reason") or "",
        "opted_out": opted_out,
    }


def make_dashboard(cfg: dict, port: int | None = None) -> ThreadingHTTPServer:
    page = resources.files("designlead").joinpath("web/dashboard.html").read_text(encoding="utf-8")
    page = page.replace("{{BUSINESS_NAME}}", cfg["business"]["name"])
    db_path = cfg["business"]["db_path"]
    port = int(cfg.get("dashboard", {}).get("port", 8090) if port is None else port)
    srv = Server((HOST, port), None)  # handler set below, once we know the real port
    real_port = srv.server_address[1]
    allowed_hosts = {f"127.0.0.1:{real_port}", f"localhost:{real_port}"}

    class Handler(BaseHTTPRequestHandler):
        server_version = "designlead-dashboard"

        def log_message(self, fmt, *args):  # quiet; do not log personal data
            pass

        def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj) -> None:
            self._send(code, json.dumps(obj).encode())

        def _host_ok(self) -> bool:
            if self.headers.get("Host") not in allowed_hosts:
                self._json(403, {"error": "dashboard is only available on localhost"})
                return False
            return True

        def do_GET(self):
            if not self._host_ok():
                return
            url = urlparse(self.path)
            if url.path in ("/", "/index.html"):
                return self._send(200, page.encode(), "text/html; charset=utf-8")
            db = DB(db_path)
            try:
                if url.path == "/api/leads":
                    q = parse_qs(url.query)
                    tier = (q.get("tier") or [None])[0] or None
                    stage = (q.get("stage") or [None])[0] or None
                    discarded = (q.get("discarded") or ["0"])[0] == "1"
                    leads = [_lead_view(lead, db.is_opted_out(lead["phone"]))
                             for lead in db.list_leads(tier=tier, stage=stage, discarded=discarded)]
                    return self._json(200, {"leads": leads, "stages": list(STAGES)})
                if url.path == "/api/today":
                    tasks = [
                        {"id": t["id"], "lead_id": t["lead_id"], "name": t["name"], "channel": t["channel"],
                         "contact": display(t["phone"]) if t["phone"] else (t["phone_raw"] or ""),
                         "tier": t["tier"], "due": t["due_date"], "body": t["body"], "link": t.get("link")}
                        for t in followup.due(db)
                    ]
                    return self._json(200, {"tasks": tasks})
                if url.path == "/api/stats":
                    return self._json(200, db.stats())
                return self._json(404, {"error": "not found"})
            finally:
                db.close()

        def do_POST(self):
            if not self._host_ok():
                return
            if (self.headers.get("Content-Type") or "").split(";")[0].strip() != "application/json":
                return self._json(415, {"error": "send application/json"})
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            if length <= 0 or length > MAX_BODY:
                return self._json(400, {"error": "bad request size"})
            try:
                body = json.loads(self.rfile.read(length))
            except json.JSONDecodeError:
                return self._json(400, {"error": "invalid JSON"})
            if not isinstance(body, dict):
                return self._json(400, {"error": "invalid JSON"})

            db = DB(db_path)
            try:
                if self.path == "/api/stage":
                    lead_id, stage = body.get("lead_id"), body.get("stage")
                    if not isinstance(lead_id, int) or stage not in STAGES:
                        return self._json(400, {"error": f"need lead_id and stage in {', '.join(STAGES)}"})
                    if not db.get_lead(lead_id):
                        return self._json(404, {"error": f"no lead {lead_id}"})
                    cancelled = followup.mark_stage(db, lead_id, stage)
                    return self._json(200, {"ok": True, "cancelled": cancelled})
                if self.path in ("/api/discard", "/api/restore"):
                    lead_id = body.get("lead_id")
                    if not isinstance(lead_id, int) or not db.get_lead(lead_id):
                        return self._json(404, {"error": "no such lead"})
                    if self.path == "/api/discard":
                        cancelled = db.discard(lead_id, str(body.get("reason") or "")[:300])
                        return self._json(200, {"ok": True, "cancelled": cancelled})
                    db.restore(lead_id)
                    if not db.pending_tasks(lead_id):
                        followup.schedule(db, cfg, lead_id)
                    return self._json(200, {"ok": True})
                if self.path == "/api/done":
                    task_id = body.get("task_id")
                    if not isinstance(task_id, int):
                        return self._json(400, {"error": "need task_id"})
                    ok = db.set_task_status(task_id, "done")
                    return self._json(200 if ok else 404, {"ok": ok})
                return self._json(404, {"error": "not found"})
            finally:
                db.close()

    srv.RequestHandlerClass = Handler
    return srv


def run_dashboard(cfg: dict, port: int | None = None) -> None:
    srv = make_dashboard(cfg, port)
    print(f"Dashboard on http://localhost:{srv.server_address[1]}  (local only, Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
