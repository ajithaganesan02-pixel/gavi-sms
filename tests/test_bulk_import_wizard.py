"""End-to-end tests for Organization-Based 4-Step Bulk Import Wizard & Tenant Isolation."""

from app.services.spreadsheet_utils import build_xlsx_bytes


def _register_org(client, *, org_name: str, category: str, username: str):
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
    token = res.json()["access_token"]
    return res.json()["user"], {"Authorization": f"Bearer {token}"}


def test_organization_based_wizard_xlsx_csv_mapping_validation_execution_and_isolation(test_client):
    """Verify Upload/Parse -> Map Columns -> Validate -> Execute -> Success -> History & Isolation."""
    client, _ = test_client

    school_user, school_hdr = _register_org(
        client,
        org_name="ABC Higher Secondary School",
        category="SCHOOL",
        username="abc_school_admin",
    )
    biz_user, biz_hdr = _register_org(
        client,
        org_name="ABC Private Limited",
        category="BUSINESS",
        username="abc_corp_admin",
    )
    assert school_user["organization_id"] != biz_user["organization_id"]

    # Put School in Sandbox for Campaign test later
    client.put("/api/v1/gateway/config", headers=school_hdr, json={"mode": "FORCE_SANDBOX"})

    # 1. Organization-aware config & sample templates (CSV + XLSX)
    cfg_school = client.get("/api/v1/contacts/imports/config", headers=school_hdr).json()
    assert cfg_school["organization_name"] == "ABC Higher Secondary School"
    assert cfg_school["organization_type_label"] == "School"
    assert any(t["key"] == "Students & Parents" for t in cfg_school["import_types"])

    cfg_biz = client.get("/api/v1/contacts/imports/config", headers=biz_hdr).json()
    assert cfg_biz["organization_name"] == "ABC Private Limited"
    assert cfg_biz["organization_type_label"] == "Private Company"
    assert any(t["key"] == "Employees" for t in cfg_biz["import_types"])

    tpl_csv = client.get(
        "/api/v1/contacts/imports/template?import_type=Students%20%26%20Parents&format=csv",
        headers=school_hdr,
    )
    assert tpl_csv.status_code == 200
    assert "Student Name,Mobile Number,Class,Section,Parent Name" in tpl_csv.text

    tpl_xlsx = client.get(
        "/api/v1/contacts/imports/template?import_type=Students%20%26%20Parents&format=xlsx",
        headers=school_hdr,
    )
    assert tpl_xlsx.status_code == 200
    assert tpl_xlsx.content[:4] == b"PK\x03\x04"

    # Both downloaded CSV and XLSX templates must re-upload & parse cleanly in Step 1
    csv_roundtrip = client.post(
        "/api/v1/contacts/imports/parse?import_type=Students%20%26%20Parents",
        headers=school_hdr,
        files={"file": ("template.csv", tpl_csv.content, "text/csv")},
    )
    assert csv_roundtrip.status_code == 200
    assert csv_roundtrip.json()["total_rows"] >= 2
    assert csv_roundtrip.json()["suggested_mapping"]["phone"] == "Mobile Number"

    xlsx_roundtrip = client.post(
        "/api/v1/contacts/imports/parse?import_type=Students%20%26%20Parents",
        headers=school_hdr,
        files={
            "file": (
                "template.xlsx",
                tpl_xlsx.content,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert xlsx_roundtrip.status_code == 200
    assert xlsx_roundtrip.json()["total_rows"] >= 2
    assert xlsx_roundtrip.json()["suggested_mapping"]["full_name"] == "Student Name"

    # 2. Build realistic School XLSX upload with valid, duplicate & invalid rows
    xlsx_bytes = build_xlsx_bytes(
        ["Student Name", "Mobile Number", "Class", "Section", "Parent Name"],
        [
            ["Aarthi S", "9876543210", "10", "A", "Selvam"],
            ["Divya R", "9876543211", "10", "A", "Ramesh"],
            ["Meena T (Dup)", "9876543210", "10", "B", "Bala"],
            ["Suresh K (Bad)", "98765", "11", "A", "Kumar"],
            ["", "9876543215", "9", "C", "NoName"],
        ],
    )

    parse_res = client.post(
        "/api/v1/contacts/imports/parse?import_type=Students%20%26%20Parents",
        headers=school_hdr,
        files={
            "file": (
                "abc_students.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert parse_res.status_code == 200, parse_res.text
    parsed = parse_res.json()
    assert parsed["file_name"] == "abc_students.xlsx"
    assert parsed["total_rows"] == 5
    assert parsed["suggested_mapping"]["full_name"] == "Student Name"
    assert parsed["suggested_mapping"]["phone"] == "Mobile Number"
    assert parsed["suggested_mapping"]["class_name"] == "Class"
    assert parsed["suggested_mapping"]["section"] == "Section"
    assert parsed["suggested_mapping"]["parent_name"] == "Parent Name"

    # 3. Missing required mapping -> validation rejects execute capability
    bad_val = client.post(
        "/api/v1/contacts/imports/validate",
        headers=school_hdr,
        json={
            "import_type": "Students & Parents",
            "mapping": {"full_name": "Student Name", "phone": ""},
            "rows": parsed["rows"],
        },
    )
    assert bad_val.status_code == 200
    assert bad_val.json()["can_import"] is False
    assert "Mobile Number" in bad_val.json()["missing_required_fields"]

    # 4. Valid mapping -> verify exact row breakdown & error report
    val_res = client.post(
        "/api/v1/contacts/imports/validate",
        headers=school_hdr,
        json={
            "import_type": "Students & Parents",
            "default_group": "Parents",
            "mapping": parsed["suggested_mapping"],
            "rows": parsed["rows"],
        },
    )
    assert val_res.status_code == 200, val_res.text
    val = val_res.json()
    assert val["total_rows"] == 5
    assert val["valid_count"] == 2
    assert val["duplicate_count"] == 1
    assert val["invalid_count"] == 2
    assert val["can_import"] is True
    assert "98765" in val["error_report_csv"]

    # 5. Execute async background import job -> verify completion & progress fields
    exec_res = client.post(
        "/api/v1/contacts/imports/execute",
        headers=school_hdr,
        json={
            "import_type": "Students & Parents",
            "file_name": parsed["file_name"],
            "file_size_bytes": parsed["file_size_bytes"],
            "default_group": "Parents",
            "mapping": parsed["suggested_mapping"],
            "rows": parsed["rows"],
        },
    )
    assert exec_res.status_code == 200, exec_res.text
    job_id = exec_res.json()["id"]

    job_status = client.get(f"/api/v1/contacts/imports/jobs/{job_id}", headers=school_hdr).json()
    assert job_status["status"] == "COMPLETED"
    assert job_status["progress_pct"] == 100
    assert job_status["imported_count"] == 2
    assert job_status["duplicate_count"] == 1
    assert job_status["failed_count"] == 2
    assert job_status["groups_affected"] == ["Parents"]
    assert job_status["has_error_report"] is True

    # Download job error report CSV
    err_csv = client.get(f"/api/v1/contacts/imports/jobs/{job_id}/error-report", headers=school_hdr)
    assert err_csv.status_code == 200
    assert "Row #,Contact Name,Mobile Raw" in err_csv.text

    # 6. Verify imported contacts live under School's Contacts & work in Bulk Campaign
    contacts_res = client.get("/api/v1/contacts?group_name=Parents", headers=school_hdr).json()
    assert contacts_res["total"] == 2
    assert any("Class: 10" in (c["notes"] or "") for c in contacts_res["items"])

    camp_res = client.post(
        "/api/v1/bulk/send",
        headers=school_hdr,
        json={
            "batch_name": "PTM Circular",
            "message_template": "Dear {{name}}, School PTM tomorrow at 9:30 AM.",
            "group_names": ["Parents"],
            "deduplicate": True,
            "process_immediately": True,
        },
    )
    assert camp_res.status_code == 200
    assert camp_res.json()["total_count"] == 2

    # 7. Strict Multi-Organization Data Isolation: Private Company CANNOT see School jobs or contacts
    biz_jobs = client.get("/api/v1/contacts/imports/jobs", headers=biz_hdr).json()
    assert biz_jobs["total"] == 0
    assert client.get(f"/api/v1/contacts/imports/jobs/{job_id}", headers=biz_hdr).status_code == 404
    assert (
        client.get(
            f"/api/v1/contacts/imports/jobs/{job_id}/error-report", headers=biz_hdr
        ).status_code
        == 404
    )
    assert client.get("/api/v1/contacts", headers=biz_hdr).json()["total"] == 0
