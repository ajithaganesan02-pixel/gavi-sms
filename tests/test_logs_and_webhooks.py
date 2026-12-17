"""Tests for Live Logs queries and Android/Sandbox delivery webhooks."""

from unittest.mock import AsyncMock, patch

import httpx


def test_sandbox_and_smsgate_webhooks_and_logs(test_client, auth_headers):
    client, _ = test_client

    # Configure sandbox to remain SENT until webhook callback arrives
    client.put(
        "/api/v1/gateway/config",
        headers=auth_headers,
        json={"mode": "FORCE_SANDBOX", "sandbox_auto_deliver": False},
    )

    send_res = client.post(
        "/api/v1/sms/send",
        headers=auth_headers,
        json={"recipient": "9876543250", "message": "Webhook lifecycle test"},
    )
    assert send_res.status_code == 200
    msg_id = send_res.json()["id"]
    assert send_res.json()["status"] == "SENT"

    # Simulate sandbox delivery webhook
    wh_res = client.post(
        "/api/v1/webhooks/sandbox-simulate",
        headers=auth_headers,
        json={"message_id": msg_id, "event": "sms:delivered"},
    )
    assert wh_res.status_code == 200
    assert wh_res.json()["status"] == "DELIVERED"
    assert wh_res.json()["delivered_at"] is not None

    # Test real Android SMSGate webhook endpoint matching provider_message_id
    client.put(
        "/api/v1/gateway/config",
        headers=auth_headers,
        json={"mode": "AUTO_FALLBACK"},
    )
    mock_ok = httpx.Response(
        status_code=202,
        json={"id": "sg_live_777"},
        request=httpx.Request("POST", "http://192.0.2.10:8080/message"),
    )
    with patch(
        "app.services.smsgate_client.httpx.AsyncClient.post",
        new=AsyncMock(return_value=mock_ok),
    ):
        live_res = client.post(
            "/api/v1/sms/send",
            headers=auth_headers,
            json={"recipient": "9876543251", "message": "Live webhook match"},
        )
    assert live_res.status_code == 200
    live_id = live_res.json()["id"]

    callback_res = client.post(
        "/api/v1/webhooks/smsgate",
        json={"event": "sms:delivered", "payload": {"messageId": "sg_live_777"}},
    )
    assert callback_res.status_code == 200
    assert callback_res.json()["matched_message_id"] == live_id

    # Verify structured logs captured the events
    logs_res = client.get("/api/v1/logs", headers=auth_headers)
    assert logs_res.status_code == 200
    events = {entry["event_type"] for entry in logs_res.json()["items"]}
    assert "SANDBOX_WEBHOOK_SIMULATED" in events
    assert "WEBHOOK_RECEIVED" in events
    assert "SMS_SENT_LIVE" in events


def test_inbox_incoming_sms_sims_and_webhook_subscriptions(test_client, auth_headers):
    client, _ = test_client

    # Verify SIM slots endpoint returns empty when phone is offline (no mock SIMs)
    with patch(
        "app.services.smsgate_client.httpx.AsyncClient.get",
        new=AsyncMock(side_effect=httpx.ConnectError("Phone offline")),
    ):
        sims_off = client.get("/api/v1/gateway/sims", headers=auth_headers)
    assert sims_off.status_code == 200
    assert sims_off.json()["source"] == "OFFLINE"
    assert sims_off.json()["sims"] == []

    # Verify SIM slots endpoint parses real SIM cards from phone /device
    dev_resp = httpx.Response(
        status_code=200,
        json=[{"id": "dev-1", "simCards": [{"slot": 1, "carrierName": "Airtel 5G"}]}],
        request=httpx.Request("GET", "http://192.0.2.10:8080/device"),
    )
    with patch(
        "app.services.smsgate_client.httpx.AsyncClient.get",
        new=AsyncMock(return_value=dev_resp),
    ):
        sims_live = client.get("/api/v1/gateway/sims", headers=auth_headers)
    assert sims_live.status_code == 200
    assert sims_live.json()["source"] == "LIVE_GATEWAY"
    assert sims_live.json()["sims"][0]["carrier"] == "Airtel 5G"

    # Sync real incoming SMS from phone /inbox
    inbox_resp = httpx.Response(
        status_code=200,
        json=[
            {
                "id": "phone_in_1",
                "phoneNumber": "9876543262",
                "message": "Real phone SMS",
                "simNumber": 1,
            }
        ],
        request=httpx.Request("GET", "http://192.0.2.10:8080/inbox"),
    )
    with patch(
        "app.services.smsgate_client.httpx.AsyncClient.get",
        new=AsyncMock(return_value=inbox_resp),
    ):
        sync_res = client.post("/api/v1/inbox/sync", headers=auth_headers)
    assert sync_res.status_code == 200
    assert sync_res.json()["imported"] == 1

    # Receive incoming SMS via device webhook
    in_wh = client.post(
        "/api/v1/webhooks/smsgate",
        json={
            "event": "sms:received",
            "payload": {
                "messageId": "in_msg_001",
                "phoneNumber": "9876543260",
                "message": "Hello from mobile phone",
                "simNumber": 2,
            },
        },
    )
    assert in_wh.status_code == 200
    assert in_wh.json()["incoming_message_id"] is not None

    # Simulate incoming SMS in Sandbox
    sim_in = client.post(
        "/api/v1/inbox/simulate",
        headers=auth_headers,
        json={"sender_phone": "9876543261", "message_text": "Sandbox reply", "sim_number": 1},
    )
    assert sim_in.status_code == 200

    inbox_list = client.get("/api/v1/inbox", headers=auth_headers)
    assert inbox_list.status_code == 200
    assert inbox_list.json()["total"] == 3

    # Register and delete webhook subscription
    wh_create = client.post(
        "/api/v1/webhooks/subscriptions",
        headers=auth_headers,
        json={
            "name": "EduTrack Delivery Hook",
            "url": "https://example.invalid/webhook",
            "event_type": "sms:delivered",
            "sync_to_device": False,
        },
    )
    assert wh_create.status_code == 200
    wh_id = wh_create.json()["id"]

    wh_list = client.get("/api/v1/webhooks/subscriptions", headers=auth_headers)
    assert wh_list.status_code == 200
    assert any(item["id"] == wh_id for item in wh_list.json())

    wh_del = client.delete(f"/api/v1/webhooks/subscriptions/{wh_id}", headers=auth_headers)
    assert wh_del.status_code == 200
    assert wh_del.json()["deleted"] is True
