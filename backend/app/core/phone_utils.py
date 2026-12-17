"""Phone number E.164 normalization and privacy masking utilities.

Reuses GaviTech's proven normalization doctrine from RidgeWatch
(`survivor-detection-system-main/backend/notification_dispatch.py`).
"""

import re
from typing import Optional


def normalize_phone_number_e164(phone_raw: Optional[str]) -> Optional[str]:
    """Normalize phone numbers to strict E.164 format (+<country><subscriber>).

    Rules:
    - Indian 10-digit mobile starting with 6-9 -> +91<10-digits>
    - Indian 11-digit with leading 0 + [6-9] -> +91<10-digits>
    - Indian 12-digit starting with 91 + [6-9] -> +91<10-digits>
    - International numbers starting with + -> preserved if 7-15 digits
    - Rejects malformed or ambiguous numbers (returns None)
    """
    if not phone_raw or not isinstance(phone_raw, str):
        return None

    raw = phone_raw.strip()
    if not raw:
        return None

    has_plus = raw.startswith("+")
    digits = re.sub(r"\D", "", raw)
    if not digits:
        return None

    if not has_plus and len(digits) == 11 and digits.startswith("0"):
        sub = digits[1:]
        if sub[0] in "6789":
            return f"+91{sub}"
        return None

    if not has_plus and len(digits) == 10:
        if digits[0] in "6789":
            return f"+91{digits}"
        return None

    if not has_plus and len(digits) == 12 and digits.startswith("91"):
        sub = digits[2:]
        if sub[0] in "6789":
            return f"+91{sub}"
        return None

    if has_plus:
        if 7 <= len(digits) <= 15 and digits[0] != "0":
            if digits.startswith("91") and len(digits) == 12:
                if digits[2] in "6789":
                    return f"+{digits}"
                return None
            return f"+{digits}"
        return None

    return None


def mask_phone_number(phone: str) -> str:
    """Mask middle digits for safe log display while preserving prefix/suffix."""
    if not phone:
        return "****"
    if len(phone) <= 6:
        return phone[:2] + "****"
    return f"{phone[:6]}****{phone[-2:]}"


def normalize_gateway_base_url(raw_url: str) -> str:
    """Normalize Android SMS Gateway base URL (e.g. '192.168.1.50:8080' -> 'http://192.168.1.50:8080')."""
    cleaned = (raw_url or "").strip().rstrip("/")
    if not cleaned:
        return ""
    if cleaned.endswith("/message"):
        cleaned = cleaned[: -len("/message")].rstrip("/")
    if not cleaned.startswith("http://") and not cleaned.startswith("https://"):
        cleaned = f"http://{cleaned}"
    return cleaned
