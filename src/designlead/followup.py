"""Follow-up scheduling and the daily task queue.

Design rule: WhatsApp is only ever used for people who opted in. Everyone else
(sourced outbound leads) gets call/email tasks. WhatsApp messages are never sent
automatically: the queue gives the owner a pre-filled wa.me link and a human taps
send. That is free, avoids number bans, and keeps a person in the loop.
"""

from __future__ import annotations

from datetime import date, timedelta

from .db import DB
from .phone import display, tel_link, wa_link

# Once a lead reaches one of these stages a human has taken over; stop automation.
HUMAN_STAGES = {"replied", "site_visit", "quote", "won", "lost"}


class _Safe(dict):
    def __missing__(self, key: str) -> str:
        return ""


def first_name(name: str | None) -> str:
    return (name or "").strip().split(" ")[0] or "there"


def render(template_name: str, lead: dict, cfg: dict) -> str:
    b = cfg["business"]
    text = cfg["templates"].get(template_name, template_name)
    return text.format_map(
        _Safe(
            name=first_name(lead.get("name")),
            business=b["name"],
            owner=b["owner"],
            city=b["city"],
            portfolio_url=b["portfolio_url"],
            phone=display(lead.get("phone")) if lead.get("phone") else (lead.get("phone_raw") or ""),
            locality=lead.get("locality") or lead.get("city") or "your area",
            message=(lead.get("message") or "").strip()[:200],
        )
    )


def sequence_key(lead: dict) -> str:
    if lead.get("project_scope") == "partner":
        return "partner"
    return "inbound" if lead.get("consent") else "outbound"


def schedule(db: DB, cfg: dict, lead_id: int, today: date | None = None) -> list[int]:
    """Create follow-up tasks for a lead. Returns the new task ids."""
    today = today or date.today()
    lead = db.get_lead(lead_id)
    if lead is None or db.is_opted_out(lead.get("phone")):
        return []
    ids: list[int] = []

    if lead.get("tier") == "hot" and lead.get("consent"):
        ids.append(db.add_task(lead_id, today.isoformat(), "urgent_call", "call", render("urgent_call", lead, cfg)))

    for step in cfg["followup"].get(sequence_key(lead), []):
        channel = step["channel"]
        if channel == "whatsapp" and not (lead.get("consent") and lead.get("phone")):
            continue  # no consent or no mobile: never queue WhatsApp
        if channel == "call" and not (lead.get("phone") or lead.get("phone_raw")):
            continue
        if channel == "email" and not lead.get("email"):
            continue
        due = today + timedelta(days=int(step["day"]))
        ids.append(db.add_task(lead_id, due.isoformat(), step["template"], channel, render(step["template"], lead, cfg)))
    return ids


def due(db: DB, today: date | None = None) -> list[dict]:
    """Tasks due now, with click-to-send links. Filters out opt-outs and handed-over leads."""
    today = today or date.today()
    out = []
    for t in db.due_tasks(today.isoformat()):
        if t["stage"] in HUMAN_STAGES and t["step"] != "urgent_call":
            continue
        if t["channel"] == "whatsapp":
            if not (t["consent"] and t["phone"]) or db.is_opted_out(t["phone"]):
                continue
            t["link"] = wa_link(t["phone"], t["body"])
        elif t["channel"] == "call":
            t["link"] = tel_link(t["phone_raw"] or (f"+{t['phone']}" if t["phone"] else None))
        else:
            t["link"] = None
        out.append(t)
    return out


def mark_stage(db: DB, lead_id: int, stage: str) -> int:
    """Move a lead to a stage; hand-over stages cancel pending automation. Returns cancelled count."""
    db.set_stage(lead_id, stage)
    return db.cancel_pending(lead_id) if stage in HUMAN_STAGES else 0
