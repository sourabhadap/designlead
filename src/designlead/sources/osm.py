"""Find local businesses from OpenStreetMap (free, open data) via the Overpass API.

Be a good citizen: the public Overpass servers are shared. Run this occasionally, not in a loop,
and set a real User-Agent in your config. Results are business listings people published
themselves; they are stored as outbound leads (call/email only, never auto-WhatsApp).
"""

from __future__ import annotations

import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request

RETRY_CODES = {429, 502, 503, 504}


def build_query(bbox: list[float], categories: list[dict]) -> str:
    south, west, north, east = bbox
    parts = "".join(
        f'nwr["{c["key"]}"="{c["value"]}"]["name"]({south},{west},{north},{east});' for c in categories
    )
    return f"[out:json][timeout:90];({parts});out center tags;"


def fetch(cfg: dict, categories: list[dict] | None = None, attempts: int = 2, wait: float = 10.0) -> dict:
    """Query Overpass. The public servers are often busy, so retry politely, then try the mirrors."""
    o = cfg["osm"]
    cats = categories if categories is not None else o["category"]
    data = urllib.parse.urlencode({"data": build_query(o["bbox"], cats)}).encode()
    endpoints = [o["endpoint"], *o.get("fallback_endpoints", [])]
    last: Exception | None = None
    for endpoint in endpoints:
        for attempt in range(attempts):
            req = urllib.request.Request(endpoint, data=data, headers={"User-Agent": o["user_agent"]})
            try:
                with urllib.request.urlopen(req, timeout=180) as resp:
                    return json.load(resp)
            except urllib.error.HTTPError as e:
                last = e
                if e.code not in RETRY_CODES:
                    break
            except (urllib.error.URLError, TimeoutError) as e:
                last = e
            if attempt + 1 < attempts:
                time.sleep(wait * (attempt + 1))
    raise RuntimeError(f"OpenStreetMap servers are busy or unreachable ({last}); try again in a few minutes")


def _km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    dlat, dlon = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


def nearest_area(lat: float | None, lon: float | None, areas: list[dict], max_km: float = 6.0) -> str | None:
    """Name of the closest configured area centre, if one is within max_km. Most OSM shops have no address tags."""
    if lat is None or lon is None or not areas:
        return None
    dist, name = min((_km(lat, lon, a["lat"], a["lon"]), a["name"]) for a in areas)
    return name if dist <= max_km else None


def _first_phone(tags: dict) -> str | None:
    raw = tags.get("phone") or tags.get("contact:phone") or tags.get("contact:mobile") or tags.get("mobile")
    return raw.split(";")[0].strip() if raw else None


def parse(result: dict, categories: list[dict], areas: list[dict] | None = None) -> list[dict]:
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
            "locality": tags.get("addr:suburb") or tags.get("addr:neighbourhood") or tags.get("addr:street")
                        or nearest_area(el.get("lat", el.get("center", {}).get("lat")),
                                        el.get("lon", el.get("center", {}).get("lon")), areas or []),
            "property_type": "commercial",
            "project_scope": "partner" if role == "partner" else "commercial",
            "message": f"{match[0]}={match[1]}" + (f" {website}" if website else ""),
            "_source": f"osm:{match[0]}={match[1]}",
        })
    return rows
