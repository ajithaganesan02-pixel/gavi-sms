"""Tests for Pillar 4 (Category Packs, Templates, Audit Proof) & Pillar 5 (Load Balancing & DLT Plug-in)."""

from unittest.mock import AsyncMock, patch

import httpx


def _register_org(client, name: str, category: str, username: str):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": name,
            "category": category,
            "full_name": name,
            "username": username,
            "password": "p4_p5_password_123",
        },
    )
    assert res.status_code == 200, res.text
    return res.json()["user"], {"Authorization": f"Bearer {res.json()['access_token']}"}


def _pair_phone(client, headers, label: str, sims=None):
    p = client.post(
        "/api/v1/devices/pairing-code",
        headers=headers,
        json={"device_name": label},
    )
    assert p.status_code == 200
    ex = client.post(
        "/api/v1/devices/pair",
        json={
            "pairing_code": p.json()["pairing_code"],
            "device_name": label,
            "sim_cards": sims
            or [{"slot": 1, "carrier": "Vodafone"}, {"slot": 2, "carrier": "Jio"}],
        },
    )
    assert ex.status_code == 200
    data = ex.json()
    return data["device_id"], {"X-Device-Token": data["device_token"]}


def test_category_packs_templates_and_audit_proof_csv(test_client):
    """Verify Business/School/Govt template packs, custom templates, and Audit CSV isolation."""
    client, _ = test_client

    _, adhitha_hdr = _register_org(client, "Adhitha Mart", "BUSINESS", "adhitha_p4")
    _, sukanya_hdr = _register_org(client, "Sukanya School", "SCHOOL", "sukanya_p4")
    _, mla_hdr = _register_org(client, "MLA Govt Office", "GOVERNMENT", "mla_p4")

    tpl_a = client.get("/api/v1/workspaces/templates", headers=adhitha_hdr).json()
    assert tpl_a["category"] == "BUSINESS"
    assert "Employees" in tpl_a["suggested_groups"]
    assert any("Shift" in t["title"] for t in tpl_a["starter_templates"])

    tpl_s = client.get("/api/v1/workspaces/templates", headers=sukanya_hdr).json()
    assert tpl_s["category"] == "SCHOOL"
    assert {"Parents", "Teachers", "Students"}.issubset(set(tpl_s["suggested_groups"]))
    assert any("Absent" in t["title"] for t in tpl_s["starter_templates"])

    tpl_m = client.get("/api/v1/workspaces/templates", headers=mla_hdr).json()
    assert tpl_m["category"] == "GOVERNMENT"
    assert "Govt Staffs" in tpl_m["suggested_groups"]
    assert any("Official" in t["title"] for t in tpl_m["starter_templates"])

    # Create custom template inside MLA workspace -> invisible & undeletable by Sukanya
    custom = client.post(
        "/api/v1/workspaces/templates",
        headers=mla_hdr,
        json={
            "title": "Monsoon Flood Alert",
            "body": "URGENT: {{name}}, inspect drainage ward status by 5 PM.",
            "recommended_group": "Field Officers",
            "default_priority": 1,
        },
    )
    assert custom.status_code == 200
    custom_id = custom.json()["id"]
    assert (
        client.delete(f"/api/v1/workspaces/templates/{custom_id}", headers=sukanya_hdr).status_code
        == 404
    )

    # Send 1 sandbox message in MLA & 1 in Adhitha -> verify CSV Audit Proof isolation
    client.put("/api/v1/gateway/config", headers=mla_hdr, json={"mode": "FORCE_SANDBOX"})
    client.put("/api/v1/gateway/config", headers=adhitha_hdr, json={"mode": "FORCE_SANDBOX"})

    client.post(
        "/api/v1/sms/send",
        headers=mla_hdr,
        json={"recipient": "9876530001", "message": "Govt Notice Proof 1", "priority": 1},
    )
    client.post(
        "/api/v1/sms/send",
        headers=adhitha_hdr,
        json={"recipient": "9876530002", "message": "Supermarket Shift Proof"},
    )

    audit_json = client.get("/api/v1/sms/audit-report", headers=mla_hdr).json()
    assert audit_json["total_records"] == 1
    assert audit_json["delivered_or_sent_count"] == 1
    assert audit_json["items"][0]["message_text"] == "Govt Notice Proof 1"

    audit_csv = client.get("/api/v1/sms/audit-report?format=csv", headers=mla_hdr)
    assert audit_csv.status_code == 200
    assert "text/csv" in audit_csv.headers["content-type"]
    assert "Govt Notice Proof 1" in audit_csv.text
    assert "Supermarket Shift Proof" not in audit_csv.text


def test_multi_phone_sim_load_balancing_and_telecom_dlt_plugin(test_client):
    """Verify multi-phone/SIM load balancing + TELECOM_DLT & AUTO_OVERFLOW_DLT channels."""
    client, _ = test_client

    _, sukanya_hdr = _register_org(client, "Sukanya Mega School", "SCHOOL", "sukanya_p5")
    dev1_id, dev1_hdr = _pair_phone(client, sukanya_hdr, "School Phone 1")
    dev2_id, dev2_hdr = _pair_phone(client, sukanya_hdr, "School Phone 2")

    client.put(
        "/api/v1/rate-limit/config",
        headers=sukanya_hdr,
        json={"per_minute_limit": 50, "recipient_cooldown_seconds": 0},
    )

    # 1. Launch bulk 4 SMS with load_balance_devices=True & load_balance_sims=True
    bulk = client.post(
        "/api/v1/bulk/send",
        headers=sukanya_hdr,
        json={
            "batch_name": "Parent Fee Blast",
            "message_template": "Fee due for {{name}}",
            "raw_text": "phone,name\n9876540001,ParentA\n9876540002,ParentB\n9876540003,ParentC\n9876540004,ParentD",
            "load_balance_devices": True,
            "load_balance_sims": True,
            "process_immediately": False,
        },
    )
    assert bulk.status_code == 200

    p1 = client.post("/api/v1/devices/pull", headers=dev1_hdr, json={"limit": 10}).json()["jobs"]
    p2 = client.post("/api/v1/devices/pull", headers=dev2_hdr, json={"limit": 10}).json()["jobs"]
    assert len(p1) == 2
    assert len(p2) == 2
    assert {j["sim_number"] for j in p1} == {1, 2}
    assert {j["sim_number"] for j in p2} == {1, 2}

    # 2. Configure High-Volume TRAI DLT Telecom API Plug-in (TELECOM_DLT mode)
    cfg_res = client.put(
        "/api/v1/gateway/config",
        headers=sukanya_hdr,
        json={
            "dispatch_channel": "TELECOM_DLT",
            "telecom_provider_name": "MSG91 DLT",
            "telecom_api_url": "https://api.example-dlt.local/send",
            "telecom_api_key": "dlt_secret_key_789",
            "telecom_sender_id": "SUKSCH",
            "telecom_dlt_entity_id": "110100001",
            "telecom_dlt_template_id": "120700001",
        },
    )
    assert cfg_res.status_code == 200
    assert cfg_res.json()["dispatch_channel"] == "TELECOM_DLT"
    assert cfg_res.json()["has_telecom_api_key"] is True
    assert "dlt_secret_key_789" not in cfg_res.text

    dlt_ok_resp = httpx.Response(
        status_code=202,
        json={"request_id": "DLT-MSG-8899"},
        request=httpx.Request("POST", "https://api.example-dlt.local/send"),
    )
    with patch(
        "app.services.telecom_client.httpx.AsyncClient.post",
        new=AsyncMock(return_value=dlt_ok_resp),
    ) as mock_dlt:
        dlt_send = client.post(
            "/api/v1/sms/send",
            headers=sukanya_hdr,
            json={"recipient": "9876540099", "message": "5000 Parent DLT Broadcast"},
        )
    assert dlt_send.status_code == 200
    assert dlt_send.json()["status"] == "SENT"
    assert dlt_send.json()["delivery_mode"] == "TELECOM_DLT"
    assert dlt_send.json()["provider_message_id"] == "DLT-MSG-8899"
    sent_payload = mock_dlt.call_args.kwargs["json"]
    assert sent_payload["sender"] == "SUKSCH"
    assert sent_payload["dlt_entity_id"] == "110100001"
    assert sent_payload["dlt_template_id"] == "120700001"

    # 3. Verify AUTO_OVERFLOW_DLT overflows when SIM per-minute limit is reached
    _, mla_hdr = _register_org(client, "MLA Overflow", "GOVERNMENT", "mla_p5")
    client.put(
        "/api/v1/rate-limit/config",
        headers=mla_hdr,
        json={
            "per_minute_limit": 1,
            "recipient_cooldown_seconds": 0,
            "overflow_action": "QUEUE_DEFER",
        },
    )
    client.put(
        "/api/v1/gateway/config",
        headers=mla_hdr,
        json={
            "mode": "AUTO_FALLBACK",
            "dispatch_channel": "AUTO_OVERFLOW_DLT",
            "telecom_api_url": "https://api.example-dlt.local/send",
            "telecom_api_key": "mla_dlt_secret",
            "telecom_sender_id": "GOVTMD",
        },
    )

    # First SMS uses normal phone/fallback (1/1 SIM quota)
    with patch(
        "app.services.smsgate_client.httpx.AsyncClient.post",
        new=AsyncMock(side_effect=httpx.ConnectError("use fallback")),
    ):
        first = client.post(
            "/api/v1/sms/send",
            headers=mla_hdr,
            json={"recipient": "9876540201", "message": "First via SIM/Fallback"},
        )
    assert first.status_code == 200
    assert first.json()["delivery_mode"] == "SANDBOX"

    # Second SMS exceeds 1/1 SIM quota -> automatically overflows to TELECOM_DLT!
    with patch(
        "app.services.telecom_client.httpx.AsyncClient.post",
        new=AsyncMock(return_value=dlt_ok_resp),
    ):
        overflow = client.post(
            "/api/v1/sms/send",
            headers=mla_hdr,
            json={"recipient": "9876540202", "message": "Overflow via DLT Telecom"},
        )
    assert overflow.status_code == 200
    assert overflow.json()["status"] == "SENT"
    assert overflow.json()["delivery_mode"] == "TELECOM_DLT"
