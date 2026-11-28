import json
import threading
import urllib.error
import urllib.request

import pytest

from designlead.capture.server import make_server
from designlead.db import DB


@pytest.fixture
def base_url(cfg):
    cfg["server"]["port"] = 0  # pick a free port
    cfg["server"]["rate_limit_per_hour"] = 3
    srv = make_server(cfg)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def post(url, payload):
    req = urllib.request.Request(url + "/lead", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def test_page_and_health(base_url):
    html = urllib.request.urlopen(base_url + "/").read().decode()
    assert "Your Studio" in html and "{{" not in html
    assert json.load(urllib.request.urlopen(base_url + "/health")) == {"ok": True}


def test_valid_lead_is_stored(base_url, cfg):
    code, body = post(base_url, {"name": "Asha", "phone": "9876543210", "locality": "Thane", "consent": "1",
                                 "budget": "10-15 lakh", "timeline": "1-3 months"})
    assert code == 200 and body["ok"] and body["whatsapp"].startswith("https://wa.me/919800000000")
    db = DB(cfg["business"]["db_path"])
    assert db.stats()["total"] == 1
    db.close()


def test_consent_required(base_url):
    code, body = post(base_url, {"name": "Asha", "phone": "9876543210"})
    assert code == 400 and "consent" in body["error"]


def test_honeypot_stores_nothing(base_url, cfg):
    code, _ = post(base_url, {"name": "Bot", "phone": "9876543210", "consent": "1", "website": "spam.com"})
    assert code == 200
    db = DB(cfg["business"]["db_path"])
    assert db.stats()["total"] == 0
    db.close()


def test_rate_limit(base_url):
    codes = [post(base_url, {"name": f"n{i}", "phone": f"98765432{i:02d}", "consent": "1"})[0] for i in range(5)]
    assert codes[:3] == [200, 200, 200] and 429 in codes[3:]
