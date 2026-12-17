"""Async HTTP client for Android SMS Gateway Local Server (http://<ip>:8080/message)."""

import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import httpx

from app.core.phone_utils import mask_phone_number, normalize_gateway_base_url
from app.models.gateway_config import GatewayConfig

logger = logging.getLogger("gavisms.smsgate_client")


def _sanitize_error(err_text: str, password: str) -> str:
    if password and password in err_text:
        return err_text.replace(password, "******")
    return err_text


async def check_gateway_health(config: GatewayConfig) -> Dict[str, Any]:
    """Probe GET {gateway_url}/health on the Android SMS Gateway phone."""
    base_url = normalize_gateway_base_url(config.gateway_url)
    checked_at = datetime.now(timezone.utc)

    if not config.is_enabled:
        return {
            "available": False,
            "status": "DISABLED",
            "gateway_url": base_url,
            "message_endpoint": f"{base_url}/message" if base_url else "",
            "status_code": None,
            "latency_ms": None,
            "error": "Android SMS Gateway is disabled in configuration",
            "checked_at": checked_at,
        }

    if not base_url:
        return {
            "available": False,
            "status": "UNCONFIGURED",
            "gateway_url": "",
            "message_endpoint": "",
            "status_code": None,
            "latency_ms": None,
            "error": "Gateway URL is not configured",
            "checked_at": checked_at,
        }

    health_url = f"{base_url}/health"
    auth = (config.username, config.password) if (config.username or config.password) else None
    start = time.perf_counter()

    try:
        async with httpx.AsyncClient(timeout=min(config.timeout_seconds, 5.0)) as client:
            resp = await client.get(health_url, auth=auth)
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)

        if resp.status_code in (200, 204):
            return {
                "available": True,
                "status": "ONLINE",
                "gateway_url": base_url,
                "message_endpoint": f"{base_url}/message",
                "status_code": resp.status_code,
                "latency_ms": latency_ms,
                "error": None,
                "checked_at": checked_at,
            }
        if resp.status_code in (401, 403):
            return {
                "available": False,
                "status": "AUTH_FAILED",
                "gateway_url": base_url,
                "message_endpoint": f"{base_url}/message",
                "status_code": resp.status_code,
                "latency_ms": latency_ms,
                "error": f"Android SMS Gateway authentication failed (HTTP {resp.status_code})",
                "checked_at": checked_at,
            }
        return {
            "available": False,
            "status": "DEGRADED",
            "gateway_url": base_url,
            "message_endpoint": f"{base_url}/message",
            "status_code": resp.status_code,
            "latency_ms": latency_ms,
            "error": f"Unexpected health status HTTP {resp.status_code}",
            "checked_at": checked_at,
        }
    except (httpx.ConnectError, ConnectionRefusedError):
        return {
            "available": False,
            "status": "OFFLINE",
            "gateway_url": base_url,
            "message_endpoint": f"{base_url}/message",
            "status_code": None,
            "latency_ms": None,
            "error": f"Android phone unreachable at {base_url} (connection refused/unreachable)",
            "checked_at": checked_at,
        }
    except httpx.TimeoutException:
        return {
            "available": False,
            "status": "TIMEOUT",
            "gateway_url": base_url,
            "message_endpoint": f"{base_url}/message",
            "status_code": None,
            "latency_ms": None,
            "error": f"Android phone timed out at {base_url}",
            "checked_at": checked_at,
        }
    except Exception as exc:
        return {
            "available": False,
            "status": "OFFLINE",
            "gateway_url": base_url,
            "message_endpoint": f"{base_url}/message",
            "status_code": None,
            "latency_ms": None,
            "error": _sanitize_error(str(exc), config.password),
            "checked_at": checked_at,
        }


async def send_via_android_gateway(
    config: GatewayConfig,
    recipient_e164: str,
    message_text: str,
    sim_number: Optional[int] = None,
) -> Dict[str, Any]:
    """Dispatch a single SMS via POST http://<ip>:8080/message."""
    base_url = normalize_gateway_base_url(config.gateway_url)
    if not config.is_enabled:
        return {
            "success": False,
            "unreachable": True,
            "provider_message_id": None,
            "response_data": None,
            "error": "Android SMS Gateway is disabled",
        }

    if not base_url:
        return {
            "success": False,
            "unreachable": True,
            "provider_message_id": None,
            "response_data": None,
            "error": "Android SMS Gateway URL is missing",
        }

    endpoint = f"{base_url}/message"
    auth = (config.username, config.password) if (config.username or config.password) else None
    effective_sim = sim_number or config.sim_number or 1
    payload = {
        "textMessage": {"text": message_text},
        "phoneNumbers": [recipient_e164],
        "simNumber": effective_sim,
    }

    try:
        async with httpx.AsyncClient(timeout=config.timeout_seconds) as client:
            resp = await client.post(endpoint, auth=auth, json=payload)

        parsed: Optional[Any] = None
        try:
            parsed = resp.json()
        except ValueError:
            parsed = {"raw_text": resp.text[:300]}

        if resp.status_code in (200, 201, 202):
            provider_id = None
            if isinstance(parsed, dict):
                provider_id = (
                    parsed.get("id") or parsed.get("messageId") or parsed.get("message_id")
                )
            elif isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
                provider_id = parsed[0].get("id") or parsed[0].get("messageId")
            return {
                "success": True,
                "unreachable": False,
                "provider_message_id": provider_id,
                "response_data": {
                    "status_code": resp.status_code,
                    "endpoint": endpoint,
                    "recipient": mask_phone_number(recipient_e164),
                    "body": parsed,
                },
                "error": None,
            }

        return {
            "success": False,
            "unreachable": resp.status_code >= 500,
            "provider_message_id": None,
            "response_data": {"status_code": resp.status_code, "body": parsed},
            "error": f"Android SMS Gateway rejected request (HTTP {resp.status_code})",
        }
    except (httpx.ConnectError, httpx.TimeoutException, ConnectionRefusedError, OSError) as exc:
        return {
            "success": False,
            "unreachable": True,
            "provider_message_id": None,
            "response_data": None,
            "error": _sanitize_error(f"Gateway unreachable at {endpoint}: {exc}", config.password),
        }
    except Exception as exc:
        return {
            "success": False,
            "unreachable": True,
            "provider_message_id": None,
            "response_data": None,
            "error": _sanitize_error(f"Gateway dispatch error: {exc}", config.password),
        }


async def fetch_device_sims(config: GatewayConfig) -> Dict[str, Any]:
    """Query GET {gateway_url}/device on the Android phone for real SIM cards."""
    base_url = normalize_gateway_base_url(config.gateway_url)
    if not config.is_enabled:
        return {"source": "DISABLED", "error": "Local phone gateway is disabled", "sims": []}
    if not base_url:
        return {"source": "UNCONFIGURED", "error": "Phone gateway URL not configured", "sims": []}
    if config.mode == "FORCE_SANDBOX":
        return {"source": "SANDBOX_MODE", "error": None, "sims": []}

    auth = (config.username, config.password) if (config.username or config.password) else None
    try:
        async with httpx.AsyncClient(timeout=min(config.timeout_seconds, 4.0)) as client:
            resp = await client.get(f"{base_url}/device", auth=auth)
        if resp.status_code == 200:
            data = resp.json()
            sims = []
            devices = data if isinstance(data, list) else ([data] if isinstance(data, dict) else [])
            for dev in devices:
                raw_sims = dev.get("simCards") or dev.get("sims") or []
                for idx, item in enumerate(raw_sims, start=1):
                    if isinstance(item, dict):
                        sims.append(
                            {
                                "slot": item.get("slot") or item.get("simNumber") or idx,
                                "carrier": item.get("carrierName")
                                or item.get("carrier")
                                or "Physical SIM",
                                "display_name": item.get("displayName") or f"SIM {idx}",
                                "active": True,
                            }
                        )
            return {"source": "LIVE_GATEWAY", "error": None, "sims": sims}
        return {
            "source": "OFFLINE",
            "error": f"Phone returned HTTP {resp.status_code}",
            "sims": [],
        }
    except Exception as exc:
        return {
            "source": "OFFLINE",
            "error": _sanitize_error(str(exc), config.password),
            "sims": [],
        }


async def fetch_device_inbox(config: GatewayConfig, limit: int = 50) -> Dict[str, Any]:
    """Fetch real incoming SMS messages from GET {gateway_url}/inbox on the Android phone."""
    base_url = normalize_gateway_base_url(config.gateway_url)
    if not config.is_enabled or not base_url:
        return {
            "success": False,
            "error": "Phone gateway not enabled or configured",
            "messages": [],
        }

    auth = (config.username, config.password) if (config.username or config.password) else None
    try:
        async with httpx.AsyncClient(timeout=min(config.timeout_seconds, 6.0)) as client:
            resp = await client.get(f"{base_url}/inbox", auth=auth, params={"limit": limit})
        if resp.status_code == 200:
            data = resp.json()
            items = (
                data
                if isinstance(data, list)
                else data.get("items", [])
                if isinstance(data, dict)
                else []
            )
            return {"success": True, "error": None, "messages": items}
        return {
            "success": False,
            "error": f"Phone /inbox returned HTTP {resp.status_code}",
            "messages": [],
        }
    except Exception as exc:
        return {
            "success": False,
            "error": _sanitize_error(str(exc), config.password),
            "messages": [],
        }


async def fetch_device_message_status(
    config: GatewayConfig, provider_message_id: str
) -> Dict[str, Any]:
    """Fetch real delivery state from GET {gateway_url}/message/{id} on the Android phone."""
    base_url = normalize_gateway_base_url(config.gateway_url)
    if not config.is_enabled or not base_url or not provider_message_id:
        return {
            "success": False,
            "error": "Gateway unavailable or missing provider_message_id",
            "data": None,
        }

    auth = (config.username, config.password) if (config.username or config.password) else None
    try:
        async with httpx.AsyncClient(timeout=min(config.timeout_seconds, 5.0)) as client:
            resp = await client.get(f"{base_url}/message/{provider_message_id}", auth=auth)
        if resp.status_code == 200:
            return {"success": True, "error": None, "data": resp.json()}
        return {"success": False, "error": f"HTTP {resp.status_code}", "data": None}
    except Exception as exc:
        return {"success": False, "error": _sanitize_error(str(exc), config.password), "data": None}


async def sync_webhook_to_device(
    config: GatewayConfig,
    webhook_id: str,
    target_url: str,
    event_type: str,
) -> bool:
    """Optionally register webhook on the Android phone local server (POST /webhooks)."""
    base_url = normalize_gateway_base_url(config.gateway_url)
    if not config.is_enabled or not base_url or config.mode == "FORCE_SANDBOX":
        return False
    auth = (config.username, config.password) if (config.username or config.password) else None
    try:
        async with httpx.AsyncClient(timeout=min(config.timeout_seconds, 4.0)) as client:
            resp = await client.post(
                f"{base_url}/webhooks",
                auth=auth,
                json={"id": webhook_id, "url": target_url, "event": event_type},
            )
            return resp.status_code in (200, 201, 202)
    except Exception as exc:
        logger.warning(
            "Failed to sync webhook to device: %s", _sanitize_error(str(exc), config.password)
        )
        return False


async def delete_webhook_on_device(config: GatewayConfig, webhook_id: str) -> bool:
    """Remove webhook registration from the Android phone local server (DELETE /webhooks/{id})."""
    base_url = normalize_gateway_base_url(config.gateway_url)
    if not config.is_enabled or not base_url:
        return False
    auth = (config.username, config.password) if (config.username or config.password) else None
    try:
        async with httpx.AsyncClient(timeout=min(config.timeout_seconds, 4.0)) as client:
            resp = await client.delete(f"{base_url}/webhooks/{webhook_id}", auth=auth)
            return resp.status_code in (200, 204)
    except Exception as exc:
        logger.warning(
            "Failed to delete webhook on device: %s", _sanitize_error(str(exc), config.password)
        )
        return False
