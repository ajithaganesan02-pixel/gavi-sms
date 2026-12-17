"""Tests for Pillar 3: Per-Device Rate Limits, Fair Cross-Tenant Slicing, and Priority Lane."""

import asyncio


def _register_org(client, name: str, category: str, username: str):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": name,
            "category": category,
            "full_name": name,
            "username": username,
            "password": "pillar3_password_123",
        },
    )
    assert res.status_code == 200, res.text
    return res.json()["user"], {"Authorization": f"Bearer {res.json()['access_token']}"}


def _pair_phone(client, headers, label: str):
    p = client.post(
        "/api/v1/devices/pairing-code",
        headers=headers,
        json={"device_name": label},
    )
    assert p.status_code == 200
    code = p.json()["pairing_code"]
    ex = client.post(
        "/api/v1/devices/pair",
        json={"pairing_code": code, "device_name": label},
    )
    assert ex.status_code == 200
    data = ex.json()
    return data["device_id"], {"X-Device-Token": data["device_token"]}


def test_per_device_rate_limit_and_priority_lane(test_client):
    """Verify independent per-device limits and Priority 1 overtaking Priority 8 bulk."""
    client, _ = test_client

    _, sukanya_hdr = _register_org(client, "Sukanya School", "SCHOOL", "sukanya_p3")
    dev1_id, dev1_hdr = _pair_phone(client, sukanya_hdr, "School Bus Phone")
    dev2_id, dev2_hdr = _pair_phone(client, sukanya_hdr, "School Admin Phone")

    # Configure distinct per-device rate limits inside the same school workspace
    rl1 = client.put(
        "/api/v1/rate-limit/config",
        headers=sukanya_hdr,
        json={"device_id": dev1_id, "per_minute_limit": 1, "recipient_cooldown_seconds": 0},
    )
    assert rl1.status_code == 200
    assert rl1.json()["device_id"] == dev1_id
    assert rl1.json()["per_minute_limit"] == 1

    rl2 = client.put(
        "/api/v1/rate-limit/config",
        headers=sukanya_hdr,
        json={"device_id": dev2_id, "per_minute_limit": 5, "recipient_cooldown_seconds": 0},
    )
    assert rl2.status_code == 200
    assert rl2.json()["per_minute_limit"] == 5

    # Queue 2 bulk (priority=8) messages on dev1, then 1 Urgent Notice (priority=1) AFTER
    bulk_res = client.post(
        "/api/v1/bulk/send",
        headers=sukanya_hdr,
        json={
            "batch_name": "Routine Circular",
            "message_template": "Circular {{name}}",
            "raw_text": "9876510001,Parent1\n9876510002,Parent2",
            "device_id": dev1_id,
            "priority": 8,
            "process_immediately": False,
        },
    )
    assert bulk_res.status_code == 200

    urgent_res = client.post(
        "/api/v1/sms/send",
        headers=sukanya_hdr,
        json={
            "recipient": "9876510099",
            "message": "URGENT Principal Notice",
            "device_id": dev1_id,
            "priority": 1,
            "dispatch_immediately": False,
        },
    )
    assert urgent_res.status_code == 200
    urgent_id = urgent_res.json()["id"]

    # Phone 1 pulls 1 job -> MUST receive Priority=1 Urgent Notice BEFORE earlier Priority=8 bulk!
    pull_dev1 = client.post("/api/v1/devices/pull", headers=dev1_hdr, json={"limit": 5})
    assert pull_dev1.status_code == 200
    jobs1 = pull_dev1.json()["jobs"]
    assert len(jobs1) == 1
    assert jobs1[0]["id"] == urgent_id

    # Phone 1 is now throttled at 1/1 for the current minute
    s1 = client.get(
        "/api/v1/rate-limit/status", headers=sukanya_hdr, params={"device_id": dev1_id}
    ).json()
    assert s1["used_last_minute"] == 1
    assert s1["is_throttled"] is True

    # Phone 2 in the SAME organization remains 100% unthrottled (0/5) & claims immediately
    s2 = client.get(
        "/api/v1/rate-limit/status", headers=sukanya_hdr, params={"device_id": dev2_id}
    ).json()
    assert s2["used_last_minute"] == 0
    assert s2["is_throttled"] is False

    msg_dev2 = client.post(
        "/api/v1/sms/send",
        headers=sukanya_hdr,
        json={
            "recipient": "9876510050",
            "message": "Admin alert via phone 2",
            "device_id": dev2_id,
            "priority": 1,
        },
    )
    assert msg_dev2.status_code == 200
    pull_dev2 = client.post("/api/v1/devices/pull", headers=dev2_hdr, json={"limit": 5})
    assert len(pull_dev2.json()["jobs"]) == 1
    assert pull_dev2.json()["jobs"][0]["id"] == msg_dev2.json()["id"]


def test_fair_cross_tenant_queue_slicing_prevents_starvation(test_client):
    """Verify earlier bulk campaign in Org A never starves Org B or Org C in process_outbox_once."""
    from app.services.queue_worker import process_outbox_once

    client, _ = test_client

    _, sukanya_hdr = _register_org(client, "Sukanya School", "SCHOOL", "sukanya_fair")
    _, adhitha_hdr = _register_org(client, "Adhitha Mart", "BUSINESS", "adhitha_fair")
    _, mla_hdr = _register_org(client, "MLA Office", "GOVERNMENT", "mla_fair")

    for hdr in (sukanya_hdr, adhitha_hdr, mla_hdr):
        client.put("/api/v1/gateway/config", headers=hdr, json={"mode": "FORCE_SANDBOX"})
        client.put(
            "/api/v1/rate-limit/config",
            headers=hdr,
            json={"per_minute_limit": 100, "recipient_cooldown_seconds": 0},
        )

    # Sukanya queues 10 bulk SMS FIRST
    bulk = client.post(
        "/api/v1/bulk/send",
        headers=sukanya_hdr,
        json={
            "batch_name": "Large School Circular",
            "message_template": "School SMS",
            "raw_text": "\n".join(f"98765200{i:02d}" for i in range(10)),
            "priority": 8,
            "process_immediately": False,
        },
    )
    assert bulk.status_code == 200

    # Adhitha & MLA queue 1 SMS AFTER Sukanya
    r_adhitha = client.post(
        "/api/v1/sms/send",
        headers=adhitha_hdr,
        json={"recipient": "9876520101", "message": "Shift alert", "dispatch_immediately": False},
    )
    r_mla = client.post(
        "/api/v1/sms/send",
        headers=mla_hdr,
        json={"recipient": "9876520102", "message": "Staff notice", "dispatch_immediately": False},
    )
    assert r_adhitha.status_code == 200 and r_mla.status_code == 200

    # Single fair cycle with limit=6 MUST serve all 3 organizations (no starvation!)
    processed = asyncio.run(process_outbox_once(limit=6))
    assert processed == 6

    a_detail = client.get(
        f"/api/v1/sms/outbox/{r_adhitha.json()['id']}", headers=adhitha_hdr
    ).json()
    m_detail = client.get(f"/api/v1/sms/outbox/{r_mla.json()['id']}", headers=mla_hdr).json()
    assert a_detail["status"] == "DELIVERED"
    assert m_detail["status"] == "DELIVERED"
