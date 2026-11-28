"""The single front door for every lead, whatever its source."""

from __future__ import annotations

from datetime import date

from . import followup
from .db import DB
from .parsing import parse_bhk, parse_bool, parse_budget_lakh, parse_timeline_months
from .phone import normalize_in
from .scoring import score_lead


class LeadError(ValueError):
    pass


def _clean(value: object) -> str | None:
    s = str(value).strip() if value is not None else ""
    return s or None


def build_fields(payload: dict, source: str, origin: str, consent: bool) -> dict:
    phone_raw = _clean(payload.get("phone"))
    return {
        "name": _clean(payload.get("name")),
        "phone": normalize_in(phone_raw),
        "phone_raw": phone_raw,
        "email": (_clean(payload.get("email")) or "").lower() or None,
        "city": _clean(payload.get("city")),
        "locality": _clean(payload.get("locality")),
        "property_type": (_clean(payload.get("property_type")) or "").lower() or None,
        "bhk": parse_bhk(payload.get("bhk")),
        "project_scope": (_clean(payload.get("project_scope")) or "").lower() or None,
        "budget_lakh": parse_budget_lakh(payload.get("budget")),
        "timeline_months": parse_timeline_months(payload.get("timeline")),
        "message": _clean(payload.get("message")),
        "source": source,
        "origin": origin,
        "consent": 1 if consent else 0,
        "notes": _clean(payload.get("notes")),
    }


def dedupe_key(fields: dict) -> str:
    if fields.get("phone"):
        return f"p:{fields['phone']}"
    if fields.get("email"):
        return f"e:{fields['email']}"
    name = (fields.get("name") or "").lower()
    place = (fields.get("locality") or fields.get("city") or "").lower()
    return f"n:{name}|{place}"


def ingest(
    db: DB,
    cfg: dict,
    payload: dict,
    source: str,
    origin: str = "inbound",
    consent: bool | None = None,
    today: date | None = None,
) -> dict:
    """Validate, store, score and schedule a lead.

    consent defaults to the payload's own `consent` field for inbound leads and to
    False for sourced (outbound) leads. Pass consent=True only if the people in a
    bulk file really did ask to be contacted (e.g. your own form export).
    """
    if consent is None:
        consent = origin == "inbound" and parse_bool(payload.get("consent"))
    fields = build_fields(payload, source, origin, consent)
    if not (fields["name"] or fields["phone"] or fields["email"]):
        raise LeadError("need at least a name, phone or email")
    if origin == "inbound" and consent and not (fields["phone"] or fields["email"]):
        raise LeadError("a valid Indian mobile number or an email is required")

    key = str(payload.get("dedupe_key") or "") or dedupe_key(fields)
    previous = db.find_by_key(key)
    lead_id, created = db.upsert_lead(fields, key)
    # A sourced lead who later submits our form has now opted in: switch them to the inbound sequence.
    upgraded = bool(previous and not previous["consent"] and fields["consent"])
    lead = db.get_lead(lead_id)
    result = score_lead(lead, cfg)
    db.set_score(lead_id, result.score, result.tier, result.reason_text)
    db.add_event(lead_id, "created" if created else ("opted_in" if upgraded else "merged"), source)

    tasks: list[int] = []
    if upgraded:
        db.cancel_pending(lead_id)
    if created or upgraded or not db.has_tasks(lead_id):
        tasks = followup.schedule(db, cfg, lead_id, today)
    return {"id": lead_id, "created": created, "score": result.score, "tier": result.tier, "tasks": len(tasks)}
