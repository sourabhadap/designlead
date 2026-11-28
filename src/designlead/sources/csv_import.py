"""Import leads from any CSV: Google Forms exports, Meta lead exports, MahaRERA tables, your own sheet."""

from __future__ import annotations

import csv
from collections.abc import Iterator
from datetime import date
from pathlib import Path

from ..parsing import months_until

# Canonical field -> column names we accept (compared lowercase, spaces/underscores ignored).
SYNONYMS = {
    "name": ["name", "fullname", "customername", "contactname", "businessname", "company"],
    "phone": ["phone", "phonenumber", "mobile", "mobilenumber", "contact", "contactnumber", "whatsapp"],
    "email": ["email", "emailaddress", "workemail"],
    "city": ["city", "district"],
    "locality": ["locality", "area", "location", "suburb", "address"],
    "property_type": ["propertytype", "type"],
    "bhk": ["bhk", "configuration"],
    "project_scope": ["projectscope", "scope"],
    "budget": ["budget", "budgetlakh", "budgetrange"],
    "timeline": ["timeline", "whenstart", "startdate", "timeframe"],
    "message": ["message", "notes", "requirement", "comments"],
    "consent": ["consent", "agree", "optin"],
}

RERA_SYNONYMS = {
    "name": ["promotername", "promoter", "developer", "developername"],
    "project": ["projectname", "project"],
    "reg": ["registrationnumber", "regno", "certificateno", "mahareranumber"],
    "completion": ["proposedcompletiondate", "proposeddateofcompletion", "completiondate", "possessiondate"],
    "locality": ["locality", "location", "taluka", "village"],
    "city": ["district", "city"],
    "phone": ["phone", "mobile", "contact"],
    "email": ["email"],
}


def _norm(h: str) -> str:
    return "".join(c for c in h.lower() if c.isalnum())


def _map(headers: list[str], synonyms: dict[str, list[str]]) -> dict[str, str]:
    by_norm = {_norm(h): h for h in headers}
    mapping = {}
    for canon, names in synonyms.items():
        for n in names:
            if n in by_norm:
                mapping[canon] = by_norm[n]
                break
    return mapping


def read_rows(path: str | Path, preset: str | None = None, today: date | None = None) -> Iterator[dict]:
    """Yield ingest-ready payloads from a CSV file."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames or []
        if preset == "rera":
            mapping = _map(headers, RERA_SYNONYMS)
            if "name" not in mapping:
                raise ValueError("RERA CSV needs a promoter/developer column")
            for row in reader:
                get = lambda k: (row.get(mapping[k]) or "").strip() if k in mapping else ""  # noqa: E731
                project, reg = get("project"), get("reg")
                months = months_until(get("completion"), today) if get("completion") else None
                msg = f"MahaRERA project: {project}" + (f" ({reg})" if reg else "")
                if get("completion"):
                    msg += f", completion {get('completion')}"
                yield {
                    "name": get("name"), "phone": get("phone"), "email": get("email"),
                    "city": get("city"), "locality": get("locality"),
                    "property_type": "residential project", "project_scope": "builder",
                    "timeline": months, "message": msg,
                }
            return
        mapping = _map(headers, SYNONYMS)
        if not mapping:
            raise ValueError(f"no recognised columns in {path}; found {headers}")
        for row in reader:
            yield {canon: (row.get(col) or "").strip() for canon, col in mapping.items()}
