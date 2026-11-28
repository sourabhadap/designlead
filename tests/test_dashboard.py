import json
import threading
import urllib.error
import urllib.request

import pytest

from designlead.capture.dashboard import make_dashboard
from designlead.db import DB
from designlead.ingest import ingest


@pytest.fixture
def dash(cfg):
    db = DB(cfg["business"]["db_path"])
    lead_id = ingest(db, cfg, {"name": "<b>Asha</b>", "phone": "9876543210", "locality": "Thane",
                               "budget": "10-15 lakh", "timeline": "1-3 months"},
                     source="test", origin="inbound", consent=True)["id"]
    db.close()
    srv = make_dashboard(cfg, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", lead_id
    srv.shutdown()


def call(url, body=None, ctype="application/json", host=None):
    headers = {"Content-Type": ctype} if body is not None else {}
    if host:
        headers["Host"] = host
    req = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_page_and_leads(dash):
    url, lead_id = dash
    code, html = call(url + "/")
    assert code == 200 and b"Your Studio" in html and b"{{" not in html
    code, body = call(url + "/api/leads")
    data = json.loads(body)
    assert code == 200 and data["leads"][0]["id"] == lead_id
    assert data["leads"][0]["name"] == "<b>Asha</b>"  # raw data; the page renders it as text
    assert json.loads(call(url + "/api/stats")[1])["total"] == 1
    assert isinstance(json.loads(call(url + "/api/today")[1])["tasks"], list)


def test_stage_change_cancels_followups(dash, cfg):
    url, lead_id = dash
    code, body = call(url + "/api/stage", json.dumps({"lead_id": lead_id, "stage": "site_visit"}).encode())
    assert code == 200 and json.loads(body)["ok"]
    db = DB(cfg["business"]["db_path"])
    assert db.get_lead(lead_id)["stage"] == "site_visit" and db.pending_tasks(lead_id) == []
    db.close()


def test_rejects_non_json_post(dash):
    url, lead_id = dash
    code, _ = call(url + "/api/stage", f"lead_id={lead_id}&stage=won".encode(), ctype="text/plain")
    assert code == 415


def test_rejects_foreign_host(dash):
    url, _ = dash
    code, _ = call(url + "/api/leads", host="evil.example.com")
    assert code == 403


def test_discard_and_restore(dash, cfg):
    url, lead_id = dash
    code, body = call(url + "/api/discard", json.dumps({"lead_id": lead_id, "reason": "not a fit"}).encode())
    assert code == 200 and json.loads(body)["cancelled"] > 0
    assert json.loads(call(url + "/api/leads")[1])["leads"] == []
    gone = json.loads(call(url + "/api/leads?discarded=1")[1])["leads"]
    assert gone[0]["id"] == lead_id and gone[0]["discard_reason"] == "not a fit"
    assert json.loads(call(url + "/api/today")[1])["tasks"] == []
    assert json.loads(call(url + "/api/stats")[1])["discarded"] == 1
    assert call(url + "/api/restore", json.dumps({"lead_id": lead_id}).encode())[0] == 200
    assert json.loads(call(url + "/api/leads")[1])["leads"][0]["id"] == lead_id
    assert json.loads(call(url + "/api/today")[1])["tasks"]  # follow-ups rescheduled
