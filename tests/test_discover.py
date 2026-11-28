import json
import urllib.error
from datetime import date

from designlead import ai
from designlead.ingest import ingest
from designlead.parsing import months_until
from designlead.scoring import score_lead
from designlead.sources import osm

TODAY = date(2026, 11, 28)

GOOD = {"developer": "Demo Developers", "project": "Demo Heights", "locality": "Dombivli East", "city": "Thane",
        "possession_date": "2026-09", "rera_number": "P51700000001", "evidence": "Page says possession Sept 2026.",
        "source_url": "https://example.com/demo-heights", "confidence": "high",
        "contact_phone": "+91 22 0000 0000", "contact_source_url": "https://example.com/contact"}


def test_month_only_dates():
    assert months_until("2026-09", TODAY) == -2
    assert months_until("Mar 2027", TODAY) == 4
    assert months_until("June 2027", TODAY) == 7


def test_validate_project_keeps_cited_and_dated():
    row = ai.validate_project(GOOD, TODAY)
    assert row["name"] == "Demo Developers: Demo Heights" and row["timeline"] == -2 and row["project_scope"] == "builder"
    assert row["phone"] == "+91 22 0000 0000" and "https://example.com/demo-heights" in row["message"]


def test_validate_project_drops_uncited_undated_and_unsourced_contacts():
    assert ai.validate_project({**GOOD, "source_url": ""}, TODAY) is None
    assert ai.validate_project({**GOOD, "source_url": "javascript:alert(1)"}, TODAY) is None
    assert ai.validate_project({**GOOD, "possession_date": "soon"}, TODAY) is None
    row = ai.validate_project({**GOOD, "contact_source_url": ""}, TODAY)
    assert row is not None and row["phone"] == ""  # a contact without its source page is not trusted


def test_discovered_project_scores_as_builder_lead(db, cfg):
    cfg["targeting"]["priority_areas"] = ["dombivli"]
    row = ai.validate_project(GOOD, TODAY)
    payload = {k: v for k, v in row.items() if k not in ("confidence", "project")}
    lead = db.get_lead(ingest(db, cfg, payload, source="ai-discover:high", origin="outbound", today=TODAY)["id"])
    assert lead["consent"] == 0 and lead["tier"] == "hot"
    assert "focus area (Dombivli)" in lead["score_reason"]


def test_priority_area_bonus(cfg):
    base = {"name": "A", "phone": "919876543210", "locality": "Kalyan West"}
    before = score_lead(base, cfg).score
    cfg["targeting"]["priority_areas"] = ["kalyan"]
    assert score_lead(base, cfg).score == before + 10


def test_osm_nearest_area_tags_unaddressed_listings():
    areas = [{"name": "Dombivli", "lat": 19.2183, "lon": 73.0867}, {"name": "Kalyan", "lat": 19.2437, "lon": 73.1355}]
    cats = [{"key": "amenity", "value": "cafe", "role": "client"}]
    res = {"elements": [
        {"lat": 19.2190, "lon": 73.0870, "tags": {"name": "Near Dombivli", "amenity": "cafe"}},
        {"center": {"lat": 19.2440, "lon": 73.1350}, "tags": {"name": "Way In Kalyan", "amenity": "cafe"}},
        {"lat": 18.90, "lon": 72.80, "tags": {"name": "Far Away", "amenity": "cafe"}},
    ]}
    rows = osm.parse(res, cats, areas)
    assert [r["locality"] for r in rows] == ["Dombivli", "Kalyan", None]


def test_osm_fetch_falls_back_to_mirror(monkeypatch, cfg):
    cfg["osm"]["fallback_endpoints"] = ["https://mirror.example/api"]
    calls = []

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self, *a): return b'{"elements": []}'

    def fake_urlopen(req, timeout=0):
        calls.append(req.full_url)
        if "mirror" not in req.full_url:
            raise urllib.error.HTTPError(req.full_url, 502, "Bad Gateway", {}, None)
        return Resp()

    monkeypatch.setattr(osm.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(osm.time, "sleep", lambda s: None)
    assert osm.fetch(cfg) == {"elements": []}
    assert calls[-1] == "https://mirror.example/api" and len(calls) == 3
