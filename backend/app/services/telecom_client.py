"""Async HTTP plug-in client for High-Volume TRAI DLT & Telecom SMS Aggregator APIs."""

import logging
import time
import uuid
from typing import Any, Dict, Optional

import httpx

from app.core.phone_utils import mask_phone_number
from app.models.gateway_config import GatewayConfig

logger = logging.getLogger("gavisms.telecom_client")


def _redact_secret(text: str, secret: str) -> str:
    if secret and secret in text:
        return text.replace(secret, "******")
    return text


async def send_via_telecom_dlt(
    config: GatewayConfig,
    recipient_e164: str,
    message_text: str,
    *,
    dlt_template_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Dispatch SMS via configured TRAI DLT / Telecom Aggregator HTTP API plug-in."""
    api_url = (config.telecom_api_url or "").strip()
    api_key = (config.telecom_api_key or "").strip()

    if not api_url:
        return {
            "success": False,
            "error": "Telecom DLT API URL is not configured",
            "response_data": None,
        }

    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
        headers["X-API-Key"] = api_key

    payload = {
        "provider": config.telecom_provider_name or "Custom DLT HTTP",
        "sender": (config.telecom_sender_id or "").strip(),
        "recipient": recipient_e164,
        "message": message_text,
        "dlt_entity_id": (config.telecom_dlt_entity_id or "").strip(),
        "dlt_template_id": (dlt_template_id or config.telecom_dlt_template_id or "").strip(),
    }

    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(
            timeout=max(float(config.timeout_seconds or 8.0), 8.0)
        ) as client:
            resp = await client.post(api_url, json=payload, headers=headers)
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)

        try:
            data = resp.json()
        except ValueError:
            data = {"raw": resp.text[:400]}

        if 200 <= resp.status_code < 300:
            provider_msg_id = (
                str(
                    data.get("request_id")
                    or data.get("message_id")
                    or data.get("id")
                    or f"DLT-{uuid.uuid4().hex[:10].upper()}"
                )
                if isinstance(data, dict)
                else f"DLT-{uuid.uuid4().hex[:10].upper()}"
            )
            logger.info(
                "Dispatched SMS via Telecom DLT (%s) to %s -> id=%s (%.1fms)",
                config.telecom_provider_name,
                mask_phone_number(recipient_e164),
                provider_msg_id,
                latency_ms,
            )
            return {
                "success": True,
                "status_code": resp.status_code,
                "latency_ms": latency_ms,
                "provider_message_id": provider_msg_id,
                "response_data": data,
                "error": None,
            }

        err_msg = _redact_secret(
            f"Telecom DLT HTTP {resp.status_code}: {resp.text[:250]}",
            api_key,
        )
        return {
            "success": False,
            "status_code": resp.status_code,
            "latency_ms": latency_ms,
            "provider_message_id": None,
            "response_data": data,
            "error": err_msg,
        }
    except httpx.TimeoutException as exc:
        return {
            "success": False,
            "provider_message_id": None,
            "response_data": None,
            "error": _redact_secret(f"Telecom DLT request timed out: {exc}", api_key),
        }
    except Exception as exc:
        return {
            "success": False,
            "provider_message_id": None,
            "response_data": None,
            "error": _redact_secret(f"Telecom DLT dispatch failed: {exc}", api_key),
        }
