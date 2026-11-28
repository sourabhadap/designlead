from datetime import date

import pytest

from designlead import followup
from designlead.ingest import LeadError, ingest
from designlead.parsing import (months_until, parse_bhk, parse_budget_lakh, parse_timeline_months)
from designlead.phone import normalize_in, wa_link
from designlead.scoring import score_lead

TODAY = date(2026, 11, 28)


def test_phone_normalisation():
    assert normalize_in("+91 98765 43210") == "919876543210"
    assert normalize_in("09876543210") == "919876543210"
    assert normalize_in("9876543210") == "919876543210"
    assert normalize_in("022 2345 6789") is None  # landline
    assert normalize_in("12345") is None
    assert normalize_in(None) is None


def test_wa_link_encodes_text():
    assert wa_link("919876543210", "Hi there & welcome") == "https://wa.me/919876543210?text=Hi%20there%20%26%20welcome"


def test_parsers():
    assert parse_budget_lakh("10-15 lakh") == 12.5
    assert parse_budget_lakh("1.5 cr") == 150
    assert parse_budget_lakh("1200000") == 12.0
    assert parse_budget_lakh("") is None
    assert parse_timeline_months("immediately") == 1
    assert parse_timeline_months("1-3 months") == 3
    assert parse_timeline_months("just exploring") == 12
    assert parse_timeline_months("1 year") == 12
    assert parse_bhk("3 BHK") == 3
    assert months_until("31/12/2026", TODAY) == 1
    assert months_until("31/08/2026", TODAY) == -3
    assert months_until("garbage", TODAY) is None


def test_hot_inbound_beats_cold(cfg):
    hot = {"phone": "919876543210", "city": "Mumbai", "locality": "Dombivli", "budget_lakh": 15,
           "timeline_months": 2, "bhk": 2, "project_scope": "full", "origin": "inbound", "consent": 1,
           "message": "Possession next month, need full interiors"}
    cold = {"phone": None, "email": "a@b.com", "city": "Pune", "budget_lakh": 1, "timeline_months": 24,
            "origin": "inbound", "consent": 1}
    h, c = score_lead(hot, cfg), score_lead(cold, cfg)
    assert h.tier == "hot" and c.tier == "cold" and h.score > c.score


def test_recent_possession_builder_is_hot_but_old_project_is_not(cfg):
    base = {"name": "Acme Builders", "phone_raw": "022 2345 6789", "locality": "Thane",
            "project_scope": "builder", "origin": "outbound", "consent": 0}
    recent = score_lead({**base, "timeline_months": -2}, cfg)
    old = score_lead({**base, "timeline_months": -30}, cfg)
    assert recent.tier in ("hot", "warm") and recent.score >= cfg["targeting"]["warm_threshold"]
    assert recent.score > old.score + 30
    assert old.tier == "cold"


def test_unreachable_lead_is_capped_below_hot_then_rises_once_contact_added(db, cfg):
    row = {"name": "Great Builder", "locality": "Dombivli", "project_scope": "builder", "timeline": -2}
    res = ingest(db, cfg, row, source="maharera", origin="outbound", today=TODAY)
    assert res["tier"] == "warm" and res["tasks"] == 0
    db.set_contact(res["id"], "919876543210", "9876543210", None)
    lead = db.get_lead(res["id"])
    assert score_lead(lead, cfg).tier == "hot"
    assert followup.schedule(db, cfg, res["id"], TODAY)  # call tasks appear once reachable


def test_partner_is_not_scored_as_client(cfg):
    assert score_lead({"project_scope": "partner"}, cfg).tier == "partner"


def test_ingest_inbound_schedules_whatsapp_and_urgent_call(db, cfg):
    res = ingest(db, cfg, {"name": "Priya Shah", "phone": "98765 43210", "locality": "Dombivli East",
                           "budget": "15-20 lakh", "timeline": "1-3 months", "bhk": "2", "project_scope": "full",
                           "message": "Need full interiors for new 2BHK", "consent": "1"},
                 source="web-form", today=TODAY)
    assert res["created"] and res["tier"] == "hot"
    channels = [t["channel"] for t in db.pending_tasks(res["id"])]
    assert "call" in channels and channels.count("whatsapp") == 4
    due = followup.due(db, TODAY)
    assert any(t["step"] == "urgent_call" for t in due)
    wa = [t for t in due if t["channel"] == "whatsapp"]
    assert wa and wa[0]["link"].startswith("https://wa.me/919876543210?text=")
    assert "Priya" in wa[0]["body"] and "STOP" in wa[0]["body"]


def test_outbound_never_gets_whatsapp(db, cfg):
    res = ingest(db, cfg, {"name": "City Dental", "phone": "9876543210", "locality": "Thane", "project_scope": "commercial"},
                 source="osm", origin="outbound", today=TODAY)
    chans = {t["channel"] for t in db.pending_tasks(res["id"])}
    assert "whatsapp" not in chans and "call" in chans


def test_even_a_forged_whatsapp_task_is_blocked_at_send_time(db, cfg):
    res = ingest(db, cfg, {"name": "X", "phone": "9876543210"}, source="osm", origin="outbound", today=TODAY)
    db.add_task(res["id"], TODAY.isoformat(), "rogue", "whatsapp", "buy now")
    assert all(t["channel"] != "whatsapp" for t in followup.due(db, TODAY))


def test_inbound_requires_consent_contact(db, cfg):
    with pytest.raises(LeadError):
        ingest(db, cfg, {"name": "No Contact", "phone": "123", "consent": "1"}, source="web-form")
    with pytest.raises(LeadError):
        ingest(db, cfg, {}, source="web-form")


def test_dedupe_merges_and_upgrades_consent(db, cfg):
    first = ingest(db, cfg, {"name": "Rahul", "phone": "9876543210", "locality": "Powai"}, source="osm",
                   origin="outbound", today=TODAY)
    second = ingest(db, cfg, {"name": "Rahul", "phone": "+919876543210", "budget": "20 lakh", "consent": "1"},
                    source="web-form", today=TODAY)
    assert first["id"] == second["id"] and not second["created"]
    lead = db.get_lead(first["id"])
    assert lead["consent"] == 1 and lead["origin"] == "inbound" and lead["budget_lakh"] == 20
    assert "whatsapp" in {t["channel"] for t in db.pending_tasks(first["id"])}  # inbound sequence now queued


def test_stage_change_cancels_automation(db, cfg):
    res = ingest(db, cfg, {"name": "A", "phone": "9876543210", "consent": "1"}, source="web-form", today=TODAY)
    assert db.pending_tasks(res["id"])
    cancelled = followup.mark_stage(db, res["id"], "replied")
    assert cancelled > 0 and not db.pending_tasks(res["id"])


def test_optout_cancels_and_blocks(db, cfg):
    res = ingest(db, cfg, {"name": "A", "phone": "9876543210", "consent": "1"}, source="web-form", today=TODAY)
    db.add_optout("919876543210")
    assert not db.pending_tasks(res["id"])
    assert followup.schedule(db, cfg, res["id"], TODAY) == []


def test_stats_win_rate_inputs(db, cfg):
    a = ingest(db, cfg, {"name": "A", "phone": "9876543210", "consent": "1"}, source="web-form", today=TODAY)
    ingest(db, cfg, {"name": "B", "phone": "9876543211", "consent": "1"}, source="web-form", today=TODAY)
    followup.mark_stage(db, a["id"], "won")
    row = db.stats()["by_source"][0]
    assert row["source"] == "web-form" and row["leads"] == 2 and row["won"] == 1
