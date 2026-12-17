"""Tests for Two-Layer SMS Quota Governance (Product Owner Hard Ceiling vs Customer Throttle)."""


def _register_customer(client, org_name: str, category: str, username: str):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": org_name,
            "category": category,
            "full_name": org_name,
            "username": username,
            "password": "gov_password_123",
        },
    )
    assert res.status_code == 200, res.text
    return res.json()["user"], {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_product_owner_hard_quota_ceiling_and_lock(test_client, auth_headers):
    """Verify Product Owner (SUPER_ADMIN) allocates & locks customer SMS caps cleanly."""
    client, _ = test_client

    # Product Owner profile check
    me_owner = client.get("/api/v1/auth/me", headers=auth_headers).json()
    assert me_owner["role"] == "SUPER_ADMIN"

    # Register MLA Customer Workspace (normal ADMIN, cannot escalate or exceed Owner cap)
    mla_user, mla_hdr = _register_customer(client, "MLA Madurai Office", "GOVERNMENT", "mla_gov")
    assert mla_user["role"] == "ADMIN"
    mla_org_id = mla_user["organization_id"]

    # MLA CANNOT view or edit Product Owner Master Console endpoints -> 403 Forbidden
    assert client.get("/api/v1/workspaces/admin/overview", headers=mla_hdr).status_code == 403
    assert (
        client.put(
            f"/api/v1/workspaces/admin/{mla_org_id}/plan",
            headers=mla_hdr,
            json={"max_daily_sms": 100000},
        ).status_code
        == 403
    )

    # Product Owner inspects overview and sets MLA hard ceiling to 2 SMS/day & locks DLT
    overview = client.get("/api/v1/workspaces/admin/overview", headers=auth_headers)
    assert overview.status_code == 200
    assert any(o["id"] == mla_org_id for o in overview.json())

    set_cap = client.put(
        f"/api/v1/workspaces/admin/{mla_org_id}/plan",
        headers=auth_headers,
        json={
            "plan_name": "GOVT_TRIAL",
            "max_daily_sms": 2,
            "max_monthly_sms": 50,
            "allow_telecom_dlt": False,
        },
    )
    assert set_cap.status_code == 200
    assert set_cap.json()["max_daily_sms"] == 2
    assert set_cap.json()["allow_telecom_dlt"] is False

    # MLA tries to raise per_day_limit above Product Owner's 2/day ceiling -> 403 Forbidden
    bump_attempt = client.put(
        "/api/v1/rate-limit/config",
        headers=mla_hdr,
        json={"per_day_limit": 500},
    )
    assert bump_attempt.status_code == 403

    # MLA tries to enable locked TELECOM_DLT channel -> 403 Forbidden
    dlt_attempt = client.put(
        "/api/v1/gateway/config",
        headers=mla_hdr,
        json={"dispatch_channel": "TELECOM_DLT"},
    )
    assert dlt_attempt.status_code == 403

    # MLA self-configures safe speed within ceiling (per_day_limit=2) -> Allowed
    client.put("/api/v1/gateway/config", headers=mla_hdr, json={"mode": "FORCE_SANDBOX"})
    self_cfg = client.put(
        "/api/v1/rate-limit/config",
        headers=mla_hdr,
        json={
            "per_minute_limit": 2,
            "per_hour_limit": 2,
            "per_day_limit": 2,
            "recipient_cooldown_seconds": 0,
            "overflow_action": "REJECT",
        },
    )
    assert self_cfg.status_code == 200
    assert self_cfg.json()["plan_max_daily_sms"] == 2

    # Send 2 SMS (hits Product Owner's 2/day cap); 3rd SMS blocked with 429
    for idx in range(2):
        ok = client.post(
            "/api/v1/sms/send",
            headers=mla_hdr,
            json={"recipient": f"987659000{idx}", "message": f"Notice {idx}"},
        )
        assert ok.status_code == 200

    blocked = client.post(
        "/api/v1/sms/send",
        headers=mla_hdr,
        json={"recipient": "9876590099", "message": "Over owner cap"},
    )
    assert blocked.status_code == 429
    assert "Plan daily limit reached" in blocked.json()["detail"]

    # Product Owner upgrades MLA to GOVT_ENTERPRISE (25,000/day, DLT allowed) -> immediately unblocked
    upgrade = client.put(
        f"/api/v1/workspaces/admin/{mla_org_id}/plan",
        headers=auth_headers,
        json={
            "plan_name": "GOVT_ENTERPRISE",
            "max_daily_sms": 25000,
            "max_monthly_sms": 500000,
            "allow_telecom_dlt": True,
        },
    )
    assert upgrade.status_code == 200
    client.put(
        "/api/v1/rate-limit/config",
        headers=mla_hdr,
        json={"per_minute_limit": 20, "per_hour_limit": 500, "per_day_limit": 25000},
    )
    after_upgrade = client.post(
        "/api/v1/sms/send",
        headers=mla_hdr,
        json={"recipient": "9876590098", "message": "After Owner Upgrade"},
    )
    assert after_upgrade.status_code == 200

    # Product Owner suspends MLA workspace -> blocked cleanly
    suspend = client.put(
        f"/api/v1/workspaces/admin/{mla_org_id}/plan",
        headers=auth_headers,
        json={"is_active": False},
    )
    assert suspend.status_code == 200
    suspended_send = client.post(
        "/api/v1/sms/send",
        headers=mla_hdr,
        json={"recipient": "9876590097", "message": "While suspended"},
    )
    assert suspended_send.status_code == 429
    assert "suspended" in suspended_send.json()["detail"].lower()
