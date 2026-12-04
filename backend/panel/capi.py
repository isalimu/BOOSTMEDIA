import hashlib
import json
import logging
import os
import re
import time
import urllib.request

logger = logging.getLogger(__name__)


def _sha256_lower(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = value.strip().lower()
    if not cleaned:
        return None
    return hashlib.sha256(cleaned.encode("utf-8")).hexdigest()


def _normalize_tz_phone_hash(phone: str | None) -> str | None:
    if not phone:
        return None
    digits = re.sub(r"\D+", "", str(phone))
    if not digits:
        return None
    if digits.startswith("0") and len(digits) == 10:
        digits = "255" + digits[1:]
    elif len(digits) == 9:
        digits = "255" + digits
    return _sha256_lower(digits)


def extract_phone_from_note(note: str | None) -> str | None:
    if not note:
        return None
    match = re.search(r"\(([^()]+)\)\s*$", str(note).strip())
    return match.group(1).strip() if match else None


def send_meta_capi_event(
    *,
    event_name: str,
    event_id: str,
    email: str | None = None,
    phone: str | None = None,
    client_ip: str | None = None,
    user_agent: str | None = None,
    fbp: str | None = None,
    fbc: str | None = None,
    value: float | int | str | None = None,
    currency: str = "TZS",
) -> dict | None:
    pixel_id = os.getenv("META_PIXEL_ID", "").strip()
    access_token = os.getenv("META_CAPI_ACCESS_TOKEN", "").strip()
    if not pixel_id or not access_token:
        return None

    user_data = {
        k: v
        for k, v in {
            "em": _sha256_lower(email),
            "ph": _normalize_tz_phone_hash(phone),
            "client_ip_address": (client_ip or "").strip() or None,
            "client_user_agent": (user_agent or "").strip() or None,
            "fbp": (fbp or "").strip() or None,
            "fbc": (fbc or "").strip() or None,
        }.items()
        if v
    }

    event_item = {
        "event_name": event_name,
        "event_time": int(time.time()),
        "event_id": event_id,
        "event_source_url": "https://boostmediatz.online/",
        "action_source": "website",
        "user_data": user_data,
    }

    if event_name == "Purchase" and value is not None:
        event_item["custom_data"] = {
            "currency": currency,
            "value": float(value),
        }

    url = f"https://graph.facebook.com/v21.0/{pixel_id}/events"
    payload = json.dumps(
        {
            "data": [event_item],
            "access_token": access_token,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        logger.warning("Meta CAPI failed for %s (%s): %s", event_name, event_id, exc)
        return None