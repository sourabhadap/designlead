"""Turns a scored lead into a concrete 'what do I do and say' suggestion."""

from __future__ import annotations


def angle(lead: dict) -> str:
    scope = (lead.get("project_scope") or "").lower()
    months = lead.get("timeline_months")
    if scope == "builder":
        return ("Call the builder's sales/marketing head. Offer a sample-flat or show-flat design at cost-plus "
                "and a ready 'interior package' they can offer buyers at handover.")
    if scope == "partner":
        return "Propose a referral tie-up: you handle their clients' interiors, they get a referral fee."
    if scope == "commercial":
        return "Offer a free layout and cost estimate for the space; ask about their opening or renovation date."
    if lead.get("origin") == "inbound" and lead.get("tier") == "hot":
        return "Call within the hour. Fast replies win these. Ask budget and move-in date, then book a site visit."
    if months is not None and months <= 3:
        return "Possession or start is close: offer a site visit this week and a 3D layout before they commit elsewhere."
    return "Send the portfolio and ask two questions: budget range and target move-in date."
