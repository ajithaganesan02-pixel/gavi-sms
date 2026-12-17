"""End-to-end tests for Per-Customer 6-digit Device Pairing & Cloud-Pull SMS Relay."""


def _create_workspace(client, org_name: str, category: str, username: str):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": org_name,
            "category": category,
            "full_name": org_name,
            "username": username,
            "password": "pair_test_password_123",
        },
    )
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return res.json()["user"], {"Authorization": f"Bearer {token}"}


def test_six_digit_pairing_cloud_pull_dispatch_and_isolation(test_client):
    """Verify 6-digit phone pairing, Cloud-Pull dispatch, report, and inbound isolation."""
    client, _ = test_client

    adhitha_user, adhitha_hdr = _create_workspace(
        client, "Adhitha Mart", "BUSINESS", "adhitha_pair"
    )
    sukanya_user, sukanya_hdr = _create_workspace(
        client, "Sukanya School", "SCHOOL", "sukanya_pair"
    )

    # 1. Both customers generate 6-digit pairing codes
    p_adhitha = client.post(
        "/api/v1/devices/pairing-code",
        headers=adhitha_hdr,
        json={"device_name": "Adhitha Store Phone"},
    )
    assert p_adhitha.status_code == 200
    code_a = p_adhitha.json()["pairing_code"]
    assert len(code_a) == 6 and code_a.isdigit()

    p_sukanya = client.post(
        "/api/v1/devices/pairing-code",
        headers=sukanya_hdr,
        json={"device_name": "Sukanya Office Phone"},
    )
    assert p_sukanya.status_code == 200
    code_s = p_sukanya.json()["pairing_code"]

    # 2. Phones exchange 6-digit codes without needing PC IP/Port
    pair_a = client.post(
        "/api/v1/devices/pair",
        json={
            "pairing_code": code_a,
            "device_name": "TECNO LC8",
            "sim_cards": [{"slot": 1, "carrier": "Vodafone"}],
            "app_version": "1.1.0",
        },
    )
    assert pair_a.status_code == 200, pair_a.text
    dev_a = pair_a.json()
    assert dev_a["organization_id"] == adhitha_user["organization_id"]
    assert dev_a["device_token"].startswith("gavi_dev_")
    dev_a_hdr = {"X-Device-Token": dev_a["device_token"]}

    pair_s = client.post(
        "/api/v1/devices/pair",
        json={
            "pairing_code": code_s,
            "device_name": "Redmi Note",
            "sim_cards": [{"slot": 1, "carrier": "Airtel"}],
        },
    )
    assert pair_s.status_code == 200
    dev_s_hdr = {"X-Device-Token": pair_s.json()["device_token"]}

    # Same 6-digit code cannot be reused
    assert client.post("/api/v1/devices/pair", json={"pairing_code": code_a}).status_code == 400

    # 3. Paired phone reflects ONLINE + real SIM cards in health & sims endpoints
    health_a = client.get("/api/v1/gateway/health", headers=adhitha_hdr).json()
    assert health_a["available"] is True
    assert health_a["status"] == "ONLINE"
    sims_a = client.get("/api/v1/gateway/sims", headers=adhitha_hdr).json()
    assert sims_a["source"] == "PAIRED_PHONE"
    assert sims_a["sims"][0]["carrier"] == "Vodafone"

    # 4. Adhitha sends SMS -> stays QUEUED for Cloud-Pull pickup instead of dialing local LAN
    send_a = client.post(
        "/api/v1/sms/send",
        headers=adhitha_hdr,
        json={"recipient": "9876501111", "message": "Employee shift starts 8 AM"},
    )
    assert send_a.status_code == 200
    msg_a_id = send_a.json()["id"]
    assert send_a.json()["status"] == "QUEUED"

    # Sukanya's paired phone MUST see 0 jobs when pulling
    pull_s = client.post("/api/v1/devices/pull", headers=dev_s_hdr, json={})
    assert pull_s.status_code == 200
    assert pull_s.json()["jobs"] == []

    # Adhitha's phone pulls and claims ONLY Adhitha's job
    pull_a = client.post("/api/v1/devices/pull", headers=dev_a_hdr, json={})
    assert pull_a.status_code == 200
    jobs = pull_a.json()["jobs"]
    assert len(jobs) == 1
    assert jobs[0]["id"] == msg_a_id
    assert jobs[0]["recipient_e164"] == "+919876501111"

    # Subsequent pull must NOT double-deliver already claimed job
    pull_a_again = client.post("/api/v1/devices/pull", headers=dev_a_hdr, json={})
    assert pull_a_again.json()["jobs"] == []

    # 5. Phone reports SIM delivery -> status updates to SENT (LIVE_GATEWAY)
    rep_a = client.post(
        "/api/v1/devices/report",
        headers=dev_a_hdr,
        json={"message_id": msg_a_id, "status": "SENT", "sim_number": 1},
    )
    assert rep_a.status_code == 200
    assert rep_a.json()["status"] == "SENT"

    detail_a = client.get(f"/api/v1/sms/outbox/{msg_a_id}", headers=adhitha_hdr).json()
    assert detail_a["status"] == "SENT"
    assert detail_a["delivery_mode"] == "LIVE_GATEWAY"

    # 6. Incoming SMS forwarded by Adhitha's paired phone goes strictly to Adhitha's Inbox
    inc_a = client.post(
        "/api/v1/devices/incoming",
        headers=dev_a_hdr,
        json={
            "sender_phone": "9876501111",
            "message_text": "On my way ma'am",
            "sim_number": 1,
        },
    )
    assert inc_a.status_code == 200
    assert client.get("/api/v1/inbox", headers=adhitha_hdr).json()["total"] == 1
    assert client.get("/api/v1/inbox", headers=sukanya_hdr).json()["total"] == 0

    # 6b. Pausing gateway config (is_enabled=False) holds queued SMS cleanly until resumed
    pause_res = client.put(
        "/api/v1/gateway/config", headers=adhitha_hdr, json={"is_enabled": False}
    )
    assert pause_res.status_code == 200
    assert pause_res.json()["is_enabled"] is False

    paused_send = client.post(
        "/api/v1/sms/send",
        headers=adhitha_hdr,
        json={"recipient": "9876502222", "message": "Held while sending paused"},
    )
    assert paused_send.status_code == 200
    paused_msg_id = paused_send.json()["id"]
    assert paused_send.json()["status"] == "QUEUED"

    pull_while_paused = client.post("/api/v1/devices/pull", headers=dev_a_hdr, json={})
    assert pull_while_paused.status_code == 200
    assert pull_while_paused.json()["jobs"] == []

    resume_res = client.put(
        "/api/v1/gateway/config", headers=adhitha_hdr, json={"is_enabled": True}
    )
    assert resume_res.status_code == 200
    assert resume_res.json()["is_enabled"] is True

    pull_after_resume = client.post("/api/v1/devices/pull", headers=dev_a_hdr, json={})
    assert pull_after_resume.status_code == 200
    resumed_jobs = pull_after_resume.json()["jobs"]
    assert len(resumed_jobs) == 1
    assert resumed_jobs[0]["id"] == paused_msg_id

    # 6c. Offline Cloud-Pull phone with default placeholder gateway URL keeps SMS QUEUED cleanly (no 192.168.1.100 error)
    _, SessionMaker = test_client
    db = SessionMaker()
    try:
        from datetime import datetime, timedelta, timezone

        from app.models.gateway_config import GatewayConfig
        from app.models.paired_device import PairedDevice

        pd = db.query(PairedDevice).filter(PairedDevice.device_id == dev_a["device_id"]).first()
        pd.last_seen_at = datetime.now(timezone.utc) - timedelta(minutes=10)
        cfg = (
            db.query(GatewayConfig)
            .filter(GatewayConfig.organization_id == pd.organization_id)
            .first()
        )
        cfg.gateway_url = "http://192.168.1.100:8080"
        cfg.mode = "LIVE_ONLY"
        db.commit()
    finally:
        db.close()

    off_send = client.post(
        "/api/v1/sms/send",
        headers=adhitha_hdr,
        json={"recipient": "9876503333", "message": "Waiting for offline phone"},
    )
    assert off_send.status_code == 200
    off_data = off_send.json()
    assert off_data["status"] == "QUEUED"
    assert "is offline" in (off_data["error_message"] or "")
    assert "192.168.1.100" not in (off_data["error_message"] or "")

    # Phone comes back online -> immediately claims queued message & clears error_message
    pull_reconnect = client.post("/api/v1/devices/pull", headers=dev_a_hdr, json={})
    assert pull_reconnect.status_code == 200
    assert [j["id"] for j in pull_reconnect.json()["jobs"]] == [off_data["id"]]

    # 7. Unpair revokes device token cleanly
    unpair = client.delete(f"/api/v1/devices/{dev_a['device_id']}", headers=adhitha_hdr)
    assert unpair.status_code == 200
    assert client.post("/api/v1/devices/pull", headers=dev_a_hdr, json={}).status_code == 401
