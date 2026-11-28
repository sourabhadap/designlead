"""Forgiving parsers for the messy text people type into forms and spreadsheets."""

from __future__ import annotations

import re
from datetime import date, datetime

_NUM = re.compile(r"\d+(?:\.\d+)?")


def parse_budget_lakh(value: object) -> float | None:
    """'10-15 lakh' -> 12.5, '1.5 cr' -> 150, '1200000' -> 12.0, 8 -> 8.0."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).lower().replace(",", "")
    nums = [float(n) for n in _NUM.findall(s)]
    if not nums:
        return None
    nums = nums[:2]
    mid = sum(nums) / len(nums)
    if re.search(r"\bcr\b|crore", s):
        return mid * 100
    if re.search(r"lakh|lac|\bl\b", s):
        return mid
    if mid >= 10000:  # bare rupees
        return mid / 100000
    return mid


def parse_timeline_months(value: object) -> int | None:
    """'immediately' -> 1, '1-3 months' -> 3, 'just exploring' -> 12, 2 -> 2."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return int(value)
    s = str(value).lower()
    if any(w in s for w in ("immediate", "asap", "right away", "right now", "this month")):
        return 1
    if any(w in s for w in ("explor", "not sure", "no rush", "just looking", "someday")):
        return 12
    nums = [float(n) for n in _NUM.findall(s)]
    if not nums:
        return None
    n = max(nums[:2])
    if "year" in s:
        n *= 12
    elif "week" in s:
        n = max(1, round(n / 4))
    return int(n)


def parse_bhk(value: object) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return int(value)
    s = str(value).lower()
    if "studio" in s:
        return 1
    m = _NUM.search(s)
    return int(float(m.group())) if m else None


def parse_bool(value: object) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "on", "y"}


def months_until(date_text: str, today: date | None = None) -> int | None:
    """Signed months from today to a date such as '31/12/2027' or '2027-12-31'.

    Negative means the date is already past (e.g. -3 = handed over three months ago).
    """
    today = today or date.today()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d %b %Y", "%d %B %Y", "%d.%m.%Y",
                "%Y-%m", "%m/%Y", "%b %Y", "%B %Y"):
        try:
            d = datetime.strptime(str(date_text).strip(), fmt).date()
        except ValueError:
            continue
        return (d.year - today.year) * 12 + (d.month - today.month)
    return None
