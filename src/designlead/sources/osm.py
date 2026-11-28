"""Find local businesses from OpenStreetMap (free, open data) via the Overpass API.

Be a good citizen: the public Overpass servers are shared. Run this occasionally, not in a loop,
and set a real User-Agent in your config. Results are business listings people published
themselves; they are stored as outbound leads (call/email only, never auto-WhatsApp).
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request


def build_query(bbox: list[float], categories: list[dict]) -> str:
    south, west, north, east = bbox
    parts = "".join(
        f'nwr["{c["key"]}"="{c["value"]}"]["name"]({south},{west},{north},{east});' for c in categories
    )
    return f"[out:json][timeout:90];({parts});out center tags;"


def fetch(cfg: dict, categories: list[dict] | None = None) -> dict:
    o = cfg["osm"]
    cats = categories if categories is not None else o["category"]
    data = urllib.parse.urlencode({"data": build_query(o["bbox"], cats)}).encode()
    req = urllib.request.Request(o["endpoint"], data=data, headers={"User-Agent": o["user_agent"]})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.load(resp)


def _first_phone(tags: dict) -> str | None:
    raw = tags.get("phone") or tags.get("contact:phone") or tags.get("contact:mobile") or tags.get("mobile")
    return raw.split(";")[0].strip() if raw else None


def parse(result: dict, categories: list[dict]) -> list[dict]:
    """Turn an Overpass response into ingest-ready payloads."""
    roles = {(c["key"], c["value"]): c.get("role", "client") for c in categories}
    rows = []
    for el in result.get("elements", []):
        tags = el.get("tags", {})
        name = tags.get("name")
        if not name:
            continue
        match = next(((k, v) for (k, v) in roles if tags.get(k) == v), None)
        if match is None:
            continue
        role = roles[match]
        website = tags.get("website") or tags.get("contact:website") or ""
        rows.append({
            "name": name,
            "phone": _first_phone(tags),
            "email": tags.get("email") or tags.get("contact:email"),
            "city": tags.get("addr:city"),
            "locality": tags.get("addr:suburb") or tags.get("addr:neighbourhood") or tags.get("addr:street"),
            "property_type": "commercial",
            "project_scope": "partner" if role == "partner" else "commercial",
            "message": f"{match[0]}={match[1]}" + (f" {website}" if website else ""),
            "_source": f"osm:{match[0]}={match[1]}",
        })
    return rows
