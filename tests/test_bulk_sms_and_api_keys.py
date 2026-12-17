"""Tests for API Keys lifecycle, X-API-Key auth, and Bulk SMS campaigns."""


def test_api_key_lifecycle_and_scope_auth(test_client, auth_headers):
    client, _ = test_client

    client.put("/api/v1/gateway/config", headers=auth_headers, json={"mode": "FORCE_SANDBOX"})

    # Create API key with sms:send only (no sms:bulk)
    create_res = client.post(
        "/api/v1/api-keys",
        headers=auth_headers,
        json={
            "name": "Watchman Gate Service",
            "scopes": ["sms:send", "sms:read"],
            "rate_limit_per_min": 5,
        },
    )
    assert create_res.status_code == 200
    key_data = create_res.json()
    raw_key = key_data["raw_key"]
    key_id = key_data["id"]
    assert raw_key.startswith("gavi_sms_live_")

    # List keys should NOT expose raw_key
    list_res = client.get("/api/v1/api-keys", headers=auth_headers)
    assert list_res.status_code == 200
    assert "raw_key" not in list_res.json()[0]

    # Send SMS authenticated solely via X-API-Key
    send_res = client.post(
        "/api/v1/sms/send",
        headers={"X-API-Key": raw_key},
        json={"recipient": "9876543230", "message": "Watchman alert"},
    )
    assert send_res.status_code == 200
    assert send_res.json()["api_key_id"] == key_id

    # Attempt bulk send without sms:bulk scope -> 403 Forbidden
    bulk_forbidden = client.post(
        "/api/v1/bulk/send",
        headers={"X-API-Key": raw_key},
        json={
            "batch_name": "Unauthorized Bulk",
            "message_template": "Hi",
            "raw_text": "9876543231",
        },
    )
    assert bulk_forbidden.status_code == 403

    # Revoke key -> subsequent send returns 403
    revoke_res = client.post(f"/api/v1/api-keys/{key_id}/revoke", headers=auth_headers)
    assert revoke_res.status_code == 200
    assert revoke_res.json()["is_active"] is False

    send_revoked = client.post(
        "/api/v1/sms/send",
        headers={"X-API-Key": raw_key},
        json={"recipient": "9876543232", "message": "Should fail"},
    )
    assert send_revoked.status_code == 403


def test_bulk_sms_preview_and_campaign_send(test_client, auth_headers):
    client, _ = test_client

    client.put("/api/v1/gateway/config", headers=auth_headers, json={"mode": "FORCE_SANDBOX"})
    client.put(
        "/api/v1/rate-limit/config",
        headers=auth_headers,
        json={"per_minute_limit": 50, "recipient_cooldown_seconds": 0},
    )

    csv_input = (
        "phone,name\n9876543240,Ananya\n+919876543240,Duplicate\n123,Invalid\n9876543241,Vikram"
    )
    preview_res = client.post(
        "/api/v1/bulk/preview",
        headers=auth_headers,
        json={
            "message_template": "Hi {{name}}, welcome to GaviTech!",
            "raw_text": csv_input,
            "deduplicate": True,
        },
    )
    assert preview_res.status_code == 200
    pv = preview_res.json()
    assert pv["total_input"] == 4
    assert pv["valid_count"] == 2
    assert pv["duplicate_count"] == 1
    assert pv["invalid_count"] == 1
    assert pv["items"][0]["rendered_message"] == "Hi Ananya, welcome to GaviTech!"

    send_res = client.post(
        "/api/v1/bulk/send",
        headers=auth_headers,
        json={
            "batch_name": "Orientation Batch",
            "message_template": "Hi {{name}}, welcome!",
            "raw_text": csv_input,
            "deduplicate": True,
            "process_immediately": True,
        },
    )
    assert send_res.status_code == 200
    batch = send_res.json()
    assert batch["total_count"] == 2
    assert batch["invalid_count"] == 2
    assert batch["delivered_count"] == 2
    assert batch["sandbox_count"] == 2
    assert batch["status"] == "COMPLETED"


def test_multi_team_csv_import_group_target_bulk_send_and_group_delete(test_client, auth_headers):
    """Master CSV with team/branch auto-splits into teams, supports multi-team bulk send & group delete."""
    client, _ = test_client
    client.put("/api/v1/gateway/config", headers=auth_headers, json={"mode": "FORCE_SANDBOX"})

    # 1. Download CSV template
    tpl_res = client.get("/api/v1/contacts/template", headers=auth_headers)
    assert tpl_res.status_code == 200
    assert "name,phone,team,branch" in tpl_res.text

    # 2. Import master CSV covering 4 teams (Sales, Marketing, Product, HR)
    master_csv = "\n".join(
        [
            "name,phone,team,branch",
            "Ramesh,9876501001,Sales,Branch-1",
            "Divya,9876501002,Marketing,Branch-2",
            "Surya,9876501003,Product,Branch-3",
            "Kavya,9876501004,HR,Branch-4",
        ]
    )
    imp_res = client.post(
        "/api/v1/contacts/import",
        headers=auth_headers,
        json={"group_name": "Contacts", "raw_text": master_csv},
    )
    assert imp_res.status_code == 200
    imp_data = imp_res.json()
    assert imp_data["imported"] == 4
    assert sorted(imp_data["groups_affected"]) == ["HR", "Marketing", "Product", "Sales"]

    # 3. Preview & send ONLY to Sales + Marketing + Product (exclude HR)
    preview_res = client.post(
        "/api/v1/bulk/preview",
        headers=auth_headers,
        json={
            "message_template": "Hi {{name}}, meeting at 4 PM ({{team}}).",
            "group_names": ["Sales", "Marketing", "Product"],
            "deduplicate": True,
        },
    )
    assert preview_res.status_code == 200
    assert preview_res.json()["valid_count"] == 3

    send_res = client.post(
        "/api/v1/bulk/send",
        headers=auth_headers,
        json={
            "batch_name": "Three Teams Update",
            "message_template": "Hi {{name}}, meeting at 4 PM.",
            "group_names": ["Sales", "Marketing", "Product"],
            "deduplicate": True,
            "process_immediately": True,
        },
    )
    assert send_res.status_code == 200
    assert send_res.json()["total_count"] == 3

    # 4. Delete HR group cleanly without touching other teams
    del_res = client.delete("/api/v1/contacts/groups/HR", headers=auth_headers)
    assert del_res.status_code == 200
    assert del_res.json()["deleted_count"] == 1

    listed = client.get("/api/v1/contacts", headers=auth_headers).json()
    remaining_groups = {g["group_name"] for g in listed["groups"]}
    assert "HR" not in remaining_groups
    assert {"Sales", "Marketing", "Product"}.issubset(remaining_groups)
