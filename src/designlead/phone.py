"""Indian phone number helpers and WhatsApp click-to-chat links."""

from __future__ import annotations

import re
from urllib.parse import quote


def normalize_in(raw: object) -> str | None:
    """Return a WhatsApp-capable Indian mobile as '91XXXXXXXXXX', or None.

    Landlines (e.g. Mumbai 022 numbers) return None: WhatsApp needs a mobile.
    """
    if raw is None:
        return None
    digits = re.sub(r"\D", "", str(raw))
    if digits.startswith("00"):
        digits = digits[2:]
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10 and digits[0] in "6789":
        return "91" + digits
    return None


def display(phone: str | None) -> str:
    if not phone:
        return "no number"
    if len(phone) == 12 and phone.startswith("91"):
        return f"+91 {phone[2:7]} {phone[7:]}"
    return f"+{phone}"


def wa_link(phone: str, text: str = "") -> str:
    """Click-to-chat link. Opens WhatsApp with the message pre-filled; a human taps send."""
    link = f"https://wa.me/{phone}"
    return f"{link}?text={quote(text)}" if text else link


def tel_link(raw: str | None) -> str | None:
    if not raw:
        return None
    digits = re.sub(r"[^\d+]", "", str(raw))
    return f"tel:{digits}" if digits else None
