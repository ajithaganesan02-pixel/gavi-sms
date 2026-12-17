"""Tests for SMS Outbox Queue operations and Sliding-Window Rate Limiter."""

from unittest.mock import AsyncMock, patch

import httpx


def test_rate_limiter_reject_and_cooldown(test_client, auth_headers):
    client, _ = test_client

    # Force sandbox so sends complete deterministically without network
    client.put(
        "/api/v1/gateway/config",
        headers=auth_headers,
        json={"mode": "FORCE_SANDBOX"},
    )
    # Set strict 2/min limit & REJECT overflow action
    rl_upd = client.put(
        "/api/v1/rate-limit/config",
        headers=auth_headers,
        json={
            "enabled": True,
            "per_minute_limit": 2,
            "recipient_cooldown_seconds": 60,
            "overflow_action": "REJECT",
        },
    )
    assert rl_upd.status_code == 200

    r1 = client.post(
        "/api/v1/sms/send",
        headers=auth_headers,
        json={"recipient": "9876543210", "message": "First"},
    )
    assert r1.status_code == 200

    # Same recipient within cooldown -> 429
    r_cool = client.post(
        "/api/v1/sms/send",
        headers=auth_headers,
        json={"recipient": "9876543210", "message": "Too soon"},
    )
    assert r_cool.status_code == 429

    # Second distinct recipient allowed (2/2)
    r2 = client.post(
        "/api/v1/sms/send",
        headers=auth_headers,
        json={"recipient": "9876543211", "message": "Second"},
    )
    assert r2.status_code == 200

    # Third distinct recipient exceeds 2/min -> 429
    r3 = client.post(
        "/api/v1/sms/send",
        headers=auth_headers,
        json={"recipient": "9876543212", "message": "Third"},
    )
    assert r3.status_code == 429

    status_res = client.get("/api/v1/rate-limit/status", headers=auth_headers)
    assert status_res.status_code == 200
    assert status_res.json()["used_last_minute"] == 2
    assert status_res.json()["is_throttled"] is True


def test_outbox_queue_defer_cancel_and_flush(test_client, auth_headers):
    client, _ = test_client

    client.put("/api/v1/gateway/config", headers=auth_headers, json={"mode": "FORCE_SANDBOX"})

    # Queue without immediate dispatch
    q1 = client.post(
        "/api/v1/sms/send",
        headers=auth_headers,
        json={
            "recipient": "9876543220",
            "message": "Queued msg 1",
            "dispatch_immediately": False,
        },
    )
    assert q1.status_code == 200
    msg1_id = q1.json()["id"]
    assert q1.json()["status"] == "QUEUED"

    q2 = client.post(
        "/api/v1/sms/send",
        headers=auth_headers,
        json={
            "recipient": "9876543221",
            "message": "Queued msg 2",
            "dispatch_immediately": False,
        },
    )
    msg2_id = q2.json()["id"]

    # Cancel msg1
    cancel_res = client.post(f"/api/v1/sms/outbox/{msg1_id}/cancel", headers=auth_headers)
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "CANCELLED"

    # Flush remaining queued item (msg2)
    with patch(
        "app.services.smsgate_client.httpx.AsyncClient.post",
        new=AsyncMock(side_effect=httpx.ConnectError("unused")),
    ):
        flush_res = client.post("/api/v1/sms/outbox/process-now", headers=auth_headers)
    assert flush_res.status_code == 200
    assert flush_res.json()["processed"] == 1

    msg2_detail = client.get(f"/api/v1/sms/outbox/{msg2_id}", headers=auth_headers)
    assert msg2_detail.status_code == 200
    assert msg2_detail.json()["status"] == "DELIVERED"
    assert msg2_detail.json()["delivery_mode"] == "SANDBOX"
