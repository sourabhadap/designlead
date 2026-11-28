"""Deterministic lead scoring. Free, instant, explainable. The AI scorer builds on this."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Score:
    score: int
    tier: str
    reasons: list[str] = field(default_factory=list)

    @property
    def reason_text(self) -> str:
        return "; ".join(self.reasons)


def tier_for(score: int, cfg: dict) -> str:
    t = cfg["targeting"]
    if score >= t["hot_threshold"]:
        return "hot"
    if score >= t["warm_threshold"]:
        return "warm"
    return "cold"


def score_lead(lead: dict, cfg: dict) -> Score:
    t = cfg["targeting"]
    reasons: list[str] = []

    if lead.get("project_scope") == "partner":
        return Score(50, "partner", ["referral partner, not a client lead"])

    pts = 0
    if lead.get("phone"):
        pts += 10
        reasons.append("+10 valid mobile")
    elif lead.get("phone_raw") or lead.get("email"):
        pts += 3
        reasons.append("+3 reachable but no WhatsApp mobile")
    else:
        reasons.append("no way to contact")

    place = f"{lead.get('city') or ''} {lead.get('locality') or ''}".lower()
    if place.strip() and any(a in place for a in t["service_areas"]):
        pts += 15
        reasons.append("+15 inside service area")
    elif place.strip():
        reasons.append("outside service area")
    focus = next((a for a in t.get("priority_areas", []) if a and a.lower() in place), None)
    if focus:
        pts += 10
        reasons.append(f"+10 in your focus area ({focus.title()})")

    budget = lead.get("budget_lakh")
    min_budget = t["min_budget_lakh"]
    if budget is None:
        pts += 5
        reasons.append("+5 budget unknown")
    elif budget >= min_budget:
        pts += 25
        reasons.append(f"+25 budget {budget:g}L meets minimum {min_budget:g}L")
    elif budget >= min_budget / 2:
        pts += 10
        reasons.append(f"+10 budget {budget:g}L is below minimum {min_budget:g}L")
    else:
        reasons.append(f"budget {budget:g}L is well below minimum")

    months = lead.get("timeline_months")
    if months is None:
        reasons.append("timeline unknown")
    elif months < 0:
        # Negative = date already passed (e.g. a RERA possession date). Owners who took
        # possession in the last ~9 months are fitting out right now: the best signal there is.
        if months >= -9:
            pts += 25
            reasons.append(f"+25 handed over {-months} month(s) ago: owners are fitting out now")
        else:
            pts -= 20
            reasons.append("-20 handed over long ago: most flats are already done")
    elif months <= 3:
        pts += 25
        reasons.append("+25 starting within 3 months")
    elif months <= 6:
        pts += 15
        reasons.append("+15 starting within 6 months")
    elif months <= 12:
        pts += 5
        reasons.append("+5 starting within a year")
    else:
        reasons.append("timeline is far out")

    if lead.get("bhk") or lead.get("property_type"):
        pts += 10
        reasons.append("+10 property details given")

    scope = (lead.get("project_scope") or "").lower()
    if scope in {"full", "commercial", "builder"}:
        pts += 10
        reasons.append(f"+10 {scope} project")
    if scope == "builder" and months is not None and -9 <= months <= 6:
        pts += 15
        reasons.append("+15 builder with a possession window open now (one deal can mean many flats)")
    elif scope in {"partial", "room"}:
        pts += 3
        reasons.append("+3 small scope")

    if len((lead.get("message") or "").strip()) >= 20:
        pts += 5
        reasons.append("+5 wrote a real message")

    if lead.get("origin") == "inbound" and lead.get("consent"):
        pts += 5
        reasons.append("+5 asked to be contacted")

    pts = max(0, min(100, pts))
    if not (lead.get("phone") or lead.get("phone_raw") or lead.get("email")):
        # A lead you cannot reach is not 'hot' yet. Keep it visible, but flag the missing step.
        cap = t["hot_threshold"] - 1
        if pts > cap:
            pts = cap
            reasons.append("capped below hot: no contact details yet (run `designlead research <id>`)")
    return Score(pts, tier_for(pts, cfg), reasons)
