"""Tests for Android SMS Gateway connection, health check, and Sandbox fallback."""

from unittest.mock import AsyncMock, patch

import httpx


def test_live_android_gateway_send_success(test_client, auth_headers):
    client, _ = test_client

    mock_response = httpx.Response(
        status_code=202,
        json={"id": "android_msg_991", "state": "Pending"},
        request=httpx.Request("POST", "http://192.0.2.10:8080/message"),
    )

    with patch(
        "app.services.smsgate_client.httpx.AsyncClient.post",
        new=AsyncMock(return_value=mock_response),
    ) as mock_post:
        resp = client.post(
            "/api/v1/sms/send",
            headers=auth_headers,
            json={
                "recipient": "9876543210",
                "message": "Gate pass OTP 1234",
                "dispatch_immediately": True,
            },
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "SENT"
    assert body["delivery_mode"] == "LIVE_GATEWAY"
    assert body["provider_message_id"] == "android_msg_991"
    assert body["recipient_e164"] == "+919876543210"
    assert mock_post.called
    sent_json = mock_post.call_args.kwargs["json"]
    assert sent_json["textMessage"]["text"] == "Gate pass OTP 1234"
    assert sent_json["phoneNumbers"] == ["+919876543210"]


def test_auto_fallback_to_sandbox_when_phone_unreachable(test_client, auth_headers):
    client, _ = test_client

    client.put("/api/v1/gateway/config", headers=auth_headers, json={"mode": "AUTO_FALLBACK"})

    with patch(
        "app.services.smsgate_client.httpx.AsyncClient.post",
        new=AsyncMock(side_effect=httpx.ConnectError("Connection refused")),
    ):
        resp = client.post(
            "/api/v1/sms/send",
            headers=auth_headers,
            json={
                "recipient": "+919876543211",
                "message": "Fallback test",
                "dispatch_immediately": True,
            },
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["delivery_mode"] == "SANDBOX"
    assert body["status"] == "DELIVERED"
    assert body["provider_message_id"].startswith("SANDBOX-")
    assert body["gateway_response"]["sandbox"] is True


def test_live_only_mode_queues_retry_on_failure(test_client, auth_headers):
    client, _ = test_client

    upd = client.put(
        "/api/v1/gateway/config",
        headers=auth_headers,
        json={"mode": "LIVE_ONLY", "gateway_url": "192.0.2.99:8080/message"},
    )
    assert upd.status_code == 200
    assert upd.json()["gateway_url"] == "http://192.0.2.99:8080"

    with patch(
        "app.services.smsgate_client.httpx.AsyncClient.post",
        new=AsyncMock(side_effect=httpx.ConnectError("Phone offline")),
    ):
        resp = client.post(
            "/api/v1/sms/send",
            headers=auth_headers,
            json={
                "recipient": "9876543212",
                "message": "Strict live only test",
                "max_retries": 2,
                "dispatch_immediately": True,
            },
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "QUEUED"
    assert body["retry_count"] == 1
    assert body["next_retry_at"] is not None


def test_gateway_health_probe_online_and_offline(test_client, auth_headers):
    client, _ = test_client

    ok_resp = httpx.Response(
        status_code=200,
        json={"status": "pass"},
        request=httpx.Request("GET", "http://192.0.2.10:8080/health"),
    )
    with patch(
        "app.services.smsgate_client.httpx.AsyncClient.get",
        new=AsyncMock(return_value=ok_resp),
    ):
        res_ok = client.get("/api/v1/gateway/health", headers=auth_headers)
    assert res_ok.status_code == 200
    assert res_ok.json()["available"] is True
    assert res_ok.json()["status"] == "ONLINE"

    with patch(
        "app.services.smsgate_client.httpx.AsyncClient.get",
        new=AsyncMock(side_effect=httpx.ConnectError("unreachable")),
    ):
        res_off = client.get("/api/v1/gateway/health", headers=auth_headers)
    assert res_off.status_code == 200
    assert res_off.json()["available"] is False
    assert res_off.json()["status"] == "OFFLINE"
    assert res_off.json()["fallback_ready"] is False

    # Enable AUTO_FALLBACK -> fallback_ready becomes True
    client.put("/api/v1/gateway/config", headers=auth_headers, json={"mode": "AUTO_FALLBACK"})
    with patch(
        "app.services.smsgate_client.httpx.AsyncClient.get",
        new=AsyncMock(side_effect=httpx.ConnectError("unreachable")),
    ):
        res_fb = client.get("/api/v1/gateway/health", headers=auth_headers)
    assert res_fb.json()["fallback_ready"] is True


def test_drop_in_compat_message_endpoints_with_basic_auth(test_client, auth_headers):
    client, _ = test_client

    client.put("/api/v1/gateway/config", headers=auth_headers, json={"mode": "FORCE_SANDBOX"})
    rot = client.post("/api/v1/gateway/rotate-service-credentials", headers=auth_headers)
    assert rot.status_code == 200
    svc_user = rot.json()["service_username"]
    svc_pass = rot.json()["service_password"]

    # Send via drop-in /3rdparty/v1/message using HTTP Basic Auth
    res = client.post(
        "/3rdparty/v1/message",
        auth=(svc_user, svc_pass),
        json={
            "textMessage": {"text": "Drop-in Basic Auth test"},
            "phoneNumbers": ["9876543270", "+919876543271"],
            "simNumber": 1,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["state"] == "Delivered"
    assert len(body["recipients"]) == 2
    msg_id = body["recipients"][0]["messageId"]

    # Lookup status via /message/{id}
    status_res = client.get(f"/message/{msg_id}", auth=(svc_user, svc_pass))
    assert status_res.status_code == 200
    assert status_res.json()["state"] == "Delivered"

    # Disable cloud API -> /3rdparty/v1/message returns 403 while /message still works
    client.put("/api/v1/gateway/config", headers=auth_headers, json={"cloud_api_enabled": False})
    blocked = client.post(
        "/3rdparty/v1/message",
        auth=(svc_user, svc_pass),
        json={"textMessage": {"text": "Blocked"}, "phoneNumbers": ["9876543272"]},
    )
    assert blocked.status_code == 403
