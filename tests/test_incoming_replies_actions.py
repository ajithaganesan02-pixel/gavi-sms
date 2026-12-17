"""Tests for Incoming Replies summary KPIs, search, pin/unpin, read/unread, delete & isolation."""


def _register_workspace(client, org_name: str, category: str, username: str):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": org_name,
            "category": category,
            "full_name": f"{username} Admin",
            "username": username,
            "password": "secure_password_123",
        },
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_incoming_replies_summary_pin_read_bulk_delete_reply_and_isolation(test_client):
    """Verify summary KPIs, contact name lookup, pin order, read toggle, bulk delete, reply & tenant isolation."""
    client, _ = test_client

    hdr_a = _register_workspace(client, "ABC Private Limited", "BUSINESS", "corp_a_admin")
    hdr_b = _register_workspace(client, "XYZ College", "COLLEGE", "college_b_admin")

    client.put("/api/v1/gateway/config", headers=hdr_a, json={"mode": "FORCE_SANDBOX"})

    # Seed a known contact in Workspace A so sender_name resolves automatically
    c_res = client.post(
        "/api/v1/contacts",
        headers=hdr_a,
        json={
            "full_name": "Enterprise Portal",
            "phone": "9876543210",
            "group_name": "Employees",
        },
    )
    assert c_res.status_code == 200

    # Simulate 3 incoming messages (2 from same sender + 1 from another)
    m1 = client.post(
        "/api/v1/inbox/simulate",
        headers=hdr_a,
        json={
            "sender_phone": "9876543210",
            "message_text": "Dear Customer,\nWelcome to our organization.\nRegards, Portal Team",
            "sim_number": 1,
        },
    ).json()
    m2 = client.post(
        "/api/v1/inbox/simulate",
        headers=hdr_a,
        json={
            "sender_phone": "9123456789",
            "message_text": "Please check the schedule update.",
            "sim_number": 2,
        },
    ).json()
    m3 = client.post(
        "/api/v1/inbox/simulate",
        headers=hdr_a,
        json={
            "sender_phone": "9876543210",
            "message_text": "Follow-up from Enterprise Portal.",
            "sim_number": 1,
        },
    ).json()

    # 1. Verify summary counts & resolved sender_name
    inbox_res = client.get("/api/v1/inbox?date_range=7d", headers=hdr_a).json()
    assert inbox_res["total"] == 3
    assert inbox_res["summary"]["total_messages"] == 3
    assert inbox_res["summary"]["recent_7d"] == 3
    assert inbox_res["summary"]["unique_senders"] == 2
    assert inbox_res["summary"]["unread_count"] == 3
    m1_row = next(r for r in inbox_res["items"] if r["id"] == m1["id"])
    assert m1_row["sender_name"] == "Enterprise Portal"

    # Search by mobile substring filters cleanly
    search_res = client.get("/api/v1/inbox?date_range=7d&search=912345", headers=hdr_a).json()
    assert search_res["total"] == 1
    assert search_res["items"][0]["id"] == m2["id"]

    # 2. Pin oldest message (m1) -> must move to index 0!
    pin_res = client.patch(f"/api/v1/inbox/{m1['id']}", headers=hdr_a, json={"is_pinned": True})
    assert pin_res.status_code == 200
    assert pin_res.json()["is_pinned"] is True
    pinned_first = client.get("/api/v1/inbox?date_range=7d", headers=hdr_a).json()["items"][0]
    assert pinned_first["id"] == m1["id"]

    # Unpin works cleanly
    unpin_res = client.patch(f"/api/v1/inbox/{m1['id']}", headers=hdr_a, json={"is_pinned": False})
    assert unpin_res.status_code == 200
    assert unpin_res.json()["is_pinned"] is False

    # 3. Single & Bulk Read/Unread updates
    client.patch(f"/api/v1/inbox/{m1['id']}", headers=hdr_a, json={"is_read": True})
    bulk_read = client.post(
        "/api/v1/inbox/bulk-action",
        headers=hdr_a,
        json={"ids": [m2["id"], m3["id"]], "action": "mark_read"},
    )
    assert bulk_read.status_code == 200
    assert bulk_read.json()["affected"] == 2
    after_read = client.get("/api/v1/inbox", headers=hdr_a).json()
    assert after_read["summary"]["unread_count"] == 0

    # 4. Real reply sends via existing /api/v1/sms/send using sender phone & SIM
    reply_res = client.post(
        "/api/v1/sms/send",
        headers=hdr_a,
        json={
            "recipient": m1_row["sender_phone"],
            "message": "Received, thank you!",
            "sim_number": m1_row["sim_number"],
            "dispatch_immediately": True,
        },
    )
    assert reply_res.status_code == 200
    assert reply_res.json()["recipient_e164"] == "+919876543210"

    # 5. Tenant Isolation: Organization B cannot read, patch, bulk-act, or delete Org A messages
    assert client.get("/api/v1/inbox", headers=hdr_b).json()["total"] == 0
    assert (
        client.patch(
            f"/api/v1/inbox/{m1['id']}", headers=hdr_b, json={"is_pinned": True}
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/inbox/{m1['id']}", headers=hdr_b).status_code == 404
    cross_bulk = client.post(
        "/api/v1/inbox/bulk-action",
        headers=hdr_b,
        json={"ids": [m1["id"], m2["id"]], "action": "delete"},
    )
    assert cross_bulk.json()["affected"] == 0

    # 6. Single & Bulk Delete inside Org A
    assert client.delete(f"/api/v1/inbox/{m1['id']}", headers=hdr_a).status_code == 200
    bulk_del = client.post(
        "/api/v1/inbox/bulk-action",
        headers=hdr_a,
        json={"ids": [m2["id"], m3["id"]], "action": "delete"},
    )
    assert bulk_del.json()["affected"] == 2
    assert client.get("/api/v1/inbox", headers=hdr_a).json()["total"] == 0
