"""End-to-end multi-tenant workspace isolation tests for GaviSMS Service Center."""


def _register_workspace(
    client,
    *,
    org_name: str,
    category: str,
    full_name: str,
    username: str,
    password: str = "secure_pass_123",
):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": org_name,
            "category": category,
            "full_name": full_name,
            "username": username,
            "password": password,
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    headers = {"Authorization": f"Bearer {body['access_token']}"}
    return body, headers


def test_three_category_workspaces_full_data_isolation_and_no_cross_locking(test_client):
    """Verify Adhitha (Supermarket), Sukanya (School), and MLA (Government) stay 100% isolated."""
    client, _ = test_client

    # 1. Register 3 independent customer workspaces
    adhitha, adhitha_hdr = _register_workspace(
        client,
        org_name="Adhitha Supermarket",
        category="BUSINESS",
        full_name="Adhitha",
        username="adhitha_mkt",
    )
    sukanya, sukanya_hdr = _register_workspace(
        client,
        org_name="Sukanya Public School",
        category="SCHOOL",
        full_name="Sukanya",
        username="sukanya_sch",
    )
    mla, mla_hdr = _register_workspace(
        client,
        org_name="MLA Office Madurai",
        category="GOVERNMENT",
        full_name="MLA Office",
        username="mla_govt",
    )

    org_ids = {
        adhitha["user"]["organization_id"],
        sukanya["user"]["organization_id"],
        mla["user"]["organization_id"],
    }
    assert len(org_ids) == 3

    # Put each workspace into Sandbox mode independently
    for hdr in (adhitha_hdr, sukanya_hdr, mla_hdr):
        upd = client.put(
            "/api/v1/gateway/config",
            headers=hdr,
            json={"mode": "FORCE_SANDBOX"},
        )
        assert upd.status_code == 200

    # 2. Seed category-specific Contacts & Groups per tenant
    c1 = client.post(
        "/api/v1/contacts",
        headers=adhitha_hdr,
        json={
            "full_name": "Karthik Cashier",
            "phone": "9876500101",
            "group_name": "Employees",
            "notes": "Morning shift",
        },
    )
    assert c1.status_code == 200

    c_bulk = client.post(
        "/api/v1/contacts/import",
        headers=sukanya_hdr,
        json={
            "group_name": "Parents",
            "raw_text": "phone,name\n9876500201,Parent Meena\n9876500202,Parent Ramesh",
        },
    )
    assert c_bulk.status_code == 200
    assert c_bulk.json()["imported"] == 2

    c3 = client.post(
        "/api/v1/contacts",
        headers=mla_hdr,
        json={
            "full_name": "VAO Selvam",
            "phone": "9876500301",
            "group_name": "Govt Staffs",
            "notes": "Revenue Dept",
        },
    )
    assert c3.status_code == 200
    mla_contact_id = c3.json()["id"]

    # Confirm strict directory isolation + suggested category groups
    adhitha_dir = client.get("/api/v1/contacts", headers=adhitha_hdr).json()
    assert adhitha_dir["total"] == 1
    assert adhitha_dir["items"][0]["group_name"] == "Employees"
    assert "Employees" in adhitha_dir["suggested_groups"]

    sukanya_dir = client.get("/api/v1/contacts", headers=sukanya_hdr).json()
    assert sukanya_dir["total"] == 2
    assert {item["group_name"] for item in sukanya_dir["items"]} == {"Parents"}
    assert "Teachers" in sukanya_dir["suggested_groups"]

    mla_dir = client.get("/api/v1/contacts", headers=mla_hdr).json()
    assert mla_dir["total"] == 1
    assert mla_dir["items"][0]["group_name"] == "Govt Staffs"

    # Cross-tenant delete MUST return 404
    cross_del = client.delete(f"/api/v1/contacts/{mla_contact_id}", headers=adhitha_hdr)
    assert cross_del.status_code == 404

    # 3. Exhaust Sukanya's strict 1/min rate limit (REJECT) and prove Adhitha + MLA are NOT locked
    rl_sukanya = client.put(
        "/api/v1/rate-limit/config",
        headers=sukanya_hdr,
        json={"enabled": True, "per_minute_limit": 2, "overflow_action": "REJECT"},
    )
    assert rl_sukanya.status_code == 200

    school_bulk = client.post(
        "/api/v1/bulk/send",
        headers=sukanya_hdr,
        json={
            "batch_name": "School Fee Notice",
            "message_template": "Dear {{name}}, School PTM tomorrow at 10 AM.",
            "group_name": "Parents",
            "process_immediately": True,
        },
    )
    assert school_bulk.status_code == 200
    assert school_bulk.json()["delivered_count"] == 2

    # Next single send by Sukanya hits Sukanya's 2/min limit -> 429
    sukanya_blocked = client.post(
        "/api/v1/sms/send",
        headers=sukanya_hdr,
        json={"recipient": "9876500209", "message": "Over quota"},
    )
    assert sukanya_blocked.status_code == 429

    # At the exact same moment, Adhitha & MLA are completely unlocked and send cleanly -> 200!
    adhitha_send = client.post(
        "/api/v1/sms/send",
        headers=adhitha_hdr,
        json={"recipient": "9876500101", "message": "Supermarket opening shift at 7 AM"},
    )
    assert adhitha_send.status_code == 200
    assert adhitha_send.json()["status"] == "DELIVERED"

    mla_send = client.post(
        "/api/v1/sms/send",
        headers=mla_hdr,
        json={"recipient": "9876500301", "message": "Urgent Govt Staff review at 4 PM"},
    )
    assert mla_send.status_code == 200
    assert mla_send.json()["status"] == "DELIVERED"

    # 4. Verify outbox, stats, inbox, logs, and API keys are strictly isolated per workspace
    assert client.get("/api/v1/sms/stats", headers=adhitha_hdr).json()["total_messages"] == 1
    assert client.get("/api/v1/sms/stats", headers=sukanya_hdr).json()["total_messages"] == 2
    assert client.get("/api/v1/sms/stats", headers=mla_hdr).json()["total_messages"] == 1

    # Cross-tenant outbox lookup by ID must return 404
    mla_msg_id = mla_send.json()["id"]
    assert client.get(f"/api/v1/sms/outbox/{mla_msg_id}", headers=sukanya_hdr).status_code == 404

    # Simulated incoming SMS on MLA inbox is invisible to Adhitha
    sim_in = client.post(
        "/api/v1/inbox/simulate",
        headers=mla_hdr,
        json={"sender_phone": "9876500301", "message_text": "Acknowledged sir"},
    )
    assert sim_in.status_code == 200
    assert client.get("/api/v1/inbox", headers=mla_hdr).json()["total"] == 1
    assert client.get("/api/v1/inbox", headers=adhitha_hdr).json()["total"] == 0

    # Drop-in Basic Auth routes to the caller's own workspace
    mla_gw = client.get("/api/v1/gateway/config", headers=mla_hdr).json()
    compat_res = client.post(
        "/3rdparty/v1/message",
        auth=(mla_gw["service_username"], mla_gw["service_password"]),
        json={"textMessage": {"text": "Govt portal OTP 4512"}, "phoneNumbers": ["9876500302"]},
    )
    assert compat_res.status_code == 200
    assert client.get("/api/v1/sms/stats", headers=mla_hdr).json()["total_messages"] == 2
    assert client.get("/api/v1/sms/stats", headers=adhitha_hdr).json()["total_messages"] == 1
