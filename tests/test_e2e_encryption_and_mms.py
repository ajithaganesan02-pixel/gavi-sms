"""Tests for opt-in End-to-End Payload Encryption and MMS attachments."""


def test_default_sms_unchanged_and_e2e_mms_opt_in(test_client, auth_headers):
    client, _ = test_client

    # 1. Default plain SMS
    r_plain = client.post(
        "/api/v1/sms/send",
        headers=auth_headers,
        json={
            "recipient": "9876543210",
            "message": "Plain OTP 4321",
            "force_sandbox": True,
        },
    )
    assert r_plain.status_code == 200
    plain = r_plain.json()
    assert plain["message_type"] == "SMS"
    assert plain["media_urls"] == []
    assert plain["is_encrypted"] is False
    assert plain["encryption_algo"] is None

    # 2. E2E Encrypted SMS
    r_e2e = client.post(
        "/api/v1/sms/send",
        headers=auth_headers,
        json={
            "recipient": "9876543210",
            "message": "E2E:c2FsdA==:Y2lwaGVydGV4dA==",
            "force_sandbox": True,
            "is_encrypted": True,
            "encryption_algo": "AES-256-GCM",
            "encryption_iv": "aXYxMjM0NTY3ODkw",
        },
    )
    assert r_e2e.status_code == 200
    e2e = r_e2e.json()
    assert e2e["message_type"] == "SMS"
    assert e2e["is_encrypted"] is True
    assert e2e["encryption_algo"] == "AES-256-GCM"
    assert e2e["encryption_iv"] == "aXYxMjM0NTY3ODkw"

    # 3. Opt-in MMS (auto-promoted by media_urls)
    r_mms = client.post(
        "/api/v1/sms/send",
        headers=auth_headers,
        json={
            "recipient": "9876543210",
            "message": "Invoice PDF attached",
            "force_sandbox": True,
            "media_urls": ["https://example.com/invoice.png"],
        },
    )
    assert r_mms.status_code == 200
    mms = r_mms.json()
    assert mms["message_type"] == "MMS"
    assert mms["media_urls"] == ["https://example.com/invoice.png"]
    assert mms["is_encrypted"] is False
