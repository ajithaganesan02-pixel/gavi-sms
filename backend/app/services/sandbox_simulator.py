"""Sandbox Simulator fallback engine when Android SMS Gateway phone is offline or bypassed."""

import asyncio
import random
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from app.core.phone_utils import mask_phone_number
from app.models.gateway_config import GatewayConfig


async def dispatch_via_sandbox(
    config: GatewayConfig,
    recipient_e164: str,
    message_text: str,
    sim_number: int,
    fallback_reason: Optional[str] = None,
) -> Dict[str, Any]:
    """Simulate realistic GSM SMS gateway transmission in Sandbox mode."""
    latency_ms = max(0, min(int(config.sandbox_latency_ms or 0), 5000))
    if latency_ms > 0:
        await asyncio.sleep(latency_ms / 1000.0)

    failure_rate = max(0.0, min(float(config.sandbox_failure_rate or 0.0), 1.0))
    if failure_rate > 0.0 and random.random() < failure_rate:
        return {
            "success": False,
            "status": "FAILED",
            "provider_message_id": None,
            "error": "Simulated Sandbox carrier rejection (configured failure_rate test)",
            "response_data": {
                "sandbox": True,
                "carrier": "GaviSim Virtual GSM",
                "simNumber": sim_number,
                "simulated_latency_ms": latency_ms,
                "fallback_reason": fallback_reason,
                "recipient": mask_phone_number(recipient_e164),
            },
        }

    provider_id = f"SANDBOX-{uuid.uuid4().hex[:12].upper()}"
    now_iso = datetime.now(timezone.utc).isoformat()
    final_status = "DELIVERED" if config.sandbox_auto_deliver else "SENT"
    segments = max(1, (len(message_text) + 159) // 160)

    return {
        "success": True,
        "status": final_status,
        "provider_message_id": provider_id,
        "error": None,
        "response_data": {
            "sandbox": True,
            "id": provider_id,
            "state": final_status,
            "carrier": "GaviSim Virtual GSM",
            "simNumber": sim_number,
            "segments": segments,
            "simulated_latency_ms": latency_ms,
            "fallback_reason": fallback_reason,
            "recipient": mask_phone_number(recipient_e164),
            "timestamp": now_iso,
        },
    }
