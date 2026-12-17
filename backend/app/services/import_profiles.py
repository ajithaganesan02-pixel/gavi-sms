"""Organization-aware Bulk Import field profiles, column auto-mapper, validator & worker."""

import csv
import io
import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session, sessionmaker

from app.core.phone_utils import normalize_phone_number_e164
from app.models.contact import Contact
from app.models.contact_import_job import ContactImportJob
from app.models.organization import CATEGORY_SUGGESTED_GROUPS, Organization
from app.services.log_service import record_log

logger = logging.getLogger("gavisms.import_profiles")

ORG_TYPE_LABELS: Dict[str, str] = {
    "SCHOOL": "School",
    "COLLEGE": "College",
    "BUSINESS": "Private Company",
    "GOVERNMENT": "Government Office",
    "POLICE": "Police Station",
    "DRIVING_SCHOOL": "Driving School",
    "HOSPITAL": "Hospital / Clinic",
    "NGO": "NGO / Non-Profit",
    "GENERAL": "General Organization",
}

FIELD_ALIASES: Dict[str, Tuple[str, ...]] = {
    "full_name": (
        "full_name",
        "fullname",
        "name",
        "contact_name",
        "student_name",
        "parent_name_primary",
        "employee_name",
        "staff_name",
        "citizen_name",
        "beneficiary_name",
        "learner_name",
        "patient_name",
        "member_name",
        "officer_name",
        "faculty_name",
    ),
    "phone": (
        "phone",
        "mobile",
        "mobile_number",
        "phone_number",
        "contact_number",
        "whatsapp",
        "cell",
        "tel",
        "telephone",
        "number",
    ),
    "group_name": (
        "group",
        "group_name",
        "team",
        "category",
        "contact_group",
        "list_name",
    ),
    "department": ("department", "dept", "division", "unit", "faculty_dept", "stream"),
    "branch": ("branch", "location", "campus", "office", "center", "ward", "zone"),
    "class_name": ("class", "class_name", "grade", "standard", "course", "year"),
    "section": ("section", "sec", "batch", "semester"),
    "parent_name": ("parent_name", "guardian", "guardian_name", "father_name", "mother_name"),
    "role": ("role", "designation", "title", "position", "rank", "license_type"),
    "notes": ("notes", "note", "remarks", "comment", "comments", "reference"),
}

COMMON_BASE_FIELDS = [
    {
        "key": "full_name",
        "label": "Contact Name",
        "required": True,
        "description": "Full display name of the contact or recipient.",
        "sample_placeholder": "Aarthi S",
    },
    {
        "key": "phone",
        "label": "Mobile Number",
        "required": True,
        "description": "10-digit local mobile number or E.164 international format.",
        "sample_placeholder": "9876543210",
    },
    {
        "key": "group_name",
        "label": "Group",
        "required": False,
        "description": "Target SMS group/team (uses selected Import Type group if blank).",
        "sample_placeholder": "Sales",
    },
]

CATEGORY_IMPORT_TYPES: Dict[str, List[Dict[str, Any]]] = {
    "SCHOOL": [
        {
            "key": "Students & Parents",
            "label": "Students / Parents",
            "default_group": "Parents",
            "description": "Import student & parent mobile contacts with class, section and guardian details.",
            "extra_fields": [
                {
                    "key": "class_name",
                    "label": "Class",
                    "required": False,
                    "description": "Class or Grade",
                    "sample_placeholder": "10",
                },
                {
                    "key": "section",
                    "label": "Section",
                    "required": False,
                    "description": "Section or Batch",
                    "sample_placeholder": "A",
                },
                {
                    "key": "parent_name",
                    "label": "Parent Name",
                    "required": False,
                    "description": "Parent or guardian name",
                    "sample_placeholder": "Selvam",
                },
            ],
            "sample_headers": ["Student Name", "Mobile Number", "Class", "Section", "Parent Name"],
            "sample_rows": [
                ["Aarthi S", "9876543210", "10", "A", "Selvam"],
                ["Kavin M", "9876543211", "10", "B", "Murugan"],
            ],
        },
        {
            "key": "Teachers",
            "label": "Teachers / Faculty",
            "default_group": "Teachers",
            "description": "Import teaching staff contacts organized by subject or department.",
            "extra_fields": [
                {
                    "key": "department",
                    "label": "Department",
                    "required": False,
                    "description": "Subject or department",
                    "sample_placeholder": "Science",
                },
                {
                    "key": "role",
                    "label": "Designation",
                    "required": False,
                    "description": "Role or class teacher info",
                    "sample_placeholder": "Class Teacher",
                },
            ],
            "sample_headers": ["Name", "Mobile Number", "Department", "Designation"],
            "sample_rows": [
                ["Priya R", "9876543220", "Mathematics", "Senior Teacher"],
                ["Suresh K", "9876543221", "Physics", "HOD"],
            ],
        },
        {
            "key": "Contacts",
            "label": "General Contacts",
            "default_group": "Staff",
            "description": "Import general school contacts, transport drivers, or administrative staff.",
            "extra_fields": [
                {
                    "key": "department",
                    "label": "Department",
                    "required": False,
                    "description": "Department or unit",
                    "sample_placeholder": "Administration",
                },
                {
                    "key": "notes",
                    "label": "Notes",
                    "required": False,
                    "description": "Additional reference",
                    "sample_placeholder": "Bus Route 4",
                },
            ],
            "sample_headers": ["Name", "Mobile Number", "Group", "Department"],
            "sample_rows": [
                ["Ramesh B", "9876543230", "Staff", "Transport"],
                ["Lakshmi N", "9876543231", "Staff", "Accounts"],
            ],
        },
    ],
    "COLLEGE": [
        {
            "key": "Students",
            "label": "Students",
            "default_group": "Students",
            "description": "Import student contacts by department, year and section.",
            "extra_fields": [
                {
                    "key": "department",
                    "label": "Department",
                    "required": False,
                    "description": "Academic department",
                    "sample_placeholder": "Computer Science",
                },
                {
                    "key": "class_name",
                    "label": "Year / Course",
                    "required": False,
                    "description": "Degree or year",
                    "sample_placeholder": "III BSc",
                },
                {
                    "key": "section",
                    "label": "Section",
                    "required": False,
                    "description": "Class section",
                    "sample_placeholder": "A",
                },
            ],
            "sample_headers": ["Student Name", "Mobile Number", "Department", "Year", "Section"],
            "sample_rows": [
                ["Divya P", "9876543210", "Computer Science", "III Year", "A"],
                ["Arun V", "9876543211", "Commerce", "II Year", "B"],
            ],
        },
        {
            "key": "Faculty",
            "label": "Faculty & Staff",
            "default_group": "Faculty",
            "description": "Import professors, lecturers, and administrative faculty contacts.",
            "extra_fields": [
                {
                    "key": "department",
                    "label": "Department",
                    "required": False,
                    "description": "Academic department",
                    "sample_placeholder": "Mechanical",
                },
                {
                    "key": "role",
                    "label": "Designation",
                    "required": False,
                    "description": "Title or role",
                    "sample_placeholder": "Assistant Professor",
                },
            ],
            "sample_headers": ["Name", "Mobile Number", "Department", "Designation"],
            "sample_rows": [
                ["Dr. Kumaravel", "9876543240", "ECE", "Professor"],
                ["Anitha M", "9876543241", "IT", "Lecturer"],
            ],
        },
    ],
    "BUSINESS": [
        {
            "key": "Contacts",
            "label": "Contacts",
            "default_group": "Contacts",
            "description": "Import contacts across company teams, groups, departments, and branches.",
            "extra_fields": [
                {
                    "key": "department",
                    "label": "Department",
                    "required": False,
                    "description": "Team or department",
                    "sample_placeholder": "Sales",
                },
                {
                    "key": "branch",
                    "label": "Branch",
                    "required": False,
                    "description": "Branch or office city",
                    "sample_placeholder": "Chennai-1",
                },
            ],
            "sample_headers": ["Name", "Mobile Number", "Group", "Department"],
            "sample_rows": [
                ["Karthik S", "9876543210", "Sales", "Enterprise Sales"],
                ["Meena T", "9876543211", "Marketing", "Digital"],
            ],
        },
        {
            "key": "Employees",
            "label": "Employees",
            "default_group": "Employees",
            "description": "Import staff and branch employees for shift, salary, and company alerts.",
            "extra_fields": [
                {
                    "key": "department",
                    "label": "Department",
                    "required": False,
                    "description": "Team or department",
                    "sample_placeholder": "Operations",
                },
                {
                    "key": "branch",
                    "label": "Branch",
                    "required": False,
                    "description": "Branch location",
                    "sample_placeholder": "Branch-1",
                },
                {
                    "key": "role",
                    "label": "Designation",
                    "required": False,
                    "description": "Job title",
                    "sample_placeholder": "Supervisor",
                },
            ],
            "sample_headers": ["Name", "Mobile Number", "Department", "Branch", "Designation"],
            "sample_rows": [
                ["Ramesh K", "9876543210", "Sales", "Branch-1", "Executive"],
                ["Priya D", "9876543211", "Product", "Branch-2", "Manager"],
            ],
        },
        {
            "key": "Customers",
            "label": "Customers & Vendors",
            "default_group": "Customers",
            "description": "Import customer, client, or vendor contact lists for updates and notifications.",
            "extra_fields": [
                {
                    "key": "branch",
                    "label": "City / Branch",
                    "required": False,
                    "description": "Customer location",
                    "sample_placeholder": "Madurai",
                },
                {
                    "key": "notes",
                    "label": "Notes",
                    "required": False,
                    "description": "Account tag",
                    "sample_placeholder": "VIP Client",
                },
            ],
            "sample_headers": ["Name", "Mobile Number", "Group", "Branch", "Notes"],
            "sample_rows": [
                ["Bala Traders", "9876543250", "Customers", "Coimbatore", "Wholesale"],
                ["Surya Distributors", "9876543251", "Vendors", "Salem", "Supplier"],
            ],
        },
    ],
    "GOVERNMENT": [
        {
            "key": "Citizens & Beneficiaries",
            "label": "Citizens / Beneficiaries",
            "default_group": "Beneficiaries",
            "description": "Import citizen or welfare beneficiary lists grouped by ward, zone, or scheme.",
            "extra_fields": [
                {
                    "key": "branch",
                    "label": "Ward / Zone",
                    "required": False,
                    "description": "Ward, panchayat, or zone",
                    "sample_placeholder": "Ward 14",
                },
                {
                    "key": "notes",
                    "label": "Scheme / Notes",
                    "required": False,
                    "description": "Welfare scheme or tag",
                    "sample_placeholder": "Housing Scheme",
                },
            ],
            "sample_headers": ["Name", "Mobile Number", "Group", "Ward / Zone", "Scheme / Notes"],
            "sample_rows": [
                ["Murugesan K", "9876543210", "Beneficiaries", "Ward 14", "Pension Update"],
                ["Selvi R", "9876543211", "Beneficiaries", "Ward 12", "Grievance Cell"],
            ],
        },
        {
            "key": "Govt Staffs",
            "label": "Staff / Field Officers",
            "default_group": "Govt Staffs",
            "description": "Import department officers, field staff, and ward coordinators.",
            "extra_fields": [
                {
                    "key": "department",
                    "label": "Department",
                    "required": False,
                    "description": "Government department",
                    "sample_placeholder": "Revenue",
                },
                {
                    "key": "role",
                    "label": "Designation",
                    "required": False,
                    "description": "Official designation",
                    "sample_placeholder": "Field Officer",
                },
            ],
            "sample_headers": ["Name", "Mobile Number", "Group", "Department", "Designation"],
            "sample_rows": [
                ["VAO Krishnan", "9876543260", "Field Officers", "Revenue", "VAO"],
                ["Inspector Mani", "9876543261", "Department Heads", "Municipal", "Zone Head"],
            ],
        },
    ],
}

# Build clean dynamic profiles for POLICE, DRIVING_SCHOOL, HOSPITAL, NGO, GENERAL
CATEGORY_IMPORT_TYPES["POLICE"] = [
    {
        "key": "Officers & Personnel",
        "label": "Officers / Personnel",
        "default_group": "Officers",
        "description": "Import station officers, beat patrol personnel, and command staff.",
        "extra_fields": [
            {
                "key": "department",
                "label": "Station / Unit",
                "required": False,
                "description": "Station or patrol division",
                "sample_placeholder": "Traffic Wing",
            },
            {
                "key": "role",
                "label": "Rank / Designation",
                "required": False,
                "description": "Officer rank",
                "sample_placeholder": "Sub-Inspector",
            },
        ],
        "sample_headers": ["Name", "Mobile Number", "Group", "Station / Unit", "Rank"],
        "sample_rows": [
            ["SI Aravind", "9876543210", "Officers", "Central PS", "Sub-Inspector"],
            ["HC Rajesh", "9876543211", "Patrol", "North Beat", "Head Constable"],
        ],
    },
    {
        "key": "Citizens & Volunteers",
        "label": "Citizens / Volunteers",
        "default_group": "Community Watch",
        "description": "Import community watch members, verified volunteers, and emergency contacts.",
        "extra_fields": [
            {
                "key": "branch",
                "label": "Zone / Ward",
                "required": False,
                "description": "Area or beat zone",
                "sample_placeholder": "Beat 3",
            },
            {
                "key": "notes",
                "label": "Notes",
                "required": False,
                "description": "Verification notes",
                "sample_placeholder": "Citizen Volunteer",
            },
        ],
        "sample_headers": ["Name", "Mobile Number", "Group", "Zone", "Notes"],
        "sample_rows": [
            ["Karthikeyan", "9876543270", "Community Watch", "Beat 3", "Resident Rep"],
        ],
    },
]

CATEGORY_IMPORT_TYPES["DRIVING_SCHOOL"] = [
    {
        "key": "Learners",
        "label": "Learners",
        "default_group": "Learners",
        "description": "Import driving school students with batch, vehicle class, and test schedule notes.",
        "extra_fields": [
            {
                "key": "role",
                "label": "License / Course",
                "required": False,
                "description": "LMV / MCWG / Heavy",
                "sample_placeholder": "LMV",
            },
            {
                "key": "section",
                "label": "Batch Timing",
                "required": False,
                "description": "Morning / Evening batch",
                "sample_placeholder": "7 AM Batch",
            },
        ],
        "sample_headers": ["Learner Name", "Mobile Number", "License / Course", "Batch Timing"],
        "sample_rows": [
            ["Vikram S", "9876543210", "LMV", "7 AM Batch"],
            ["Nithya R", "9876543211", "MCWG + LMV", "5 PM Batch"],
        ],
    },
    {
        "key": "Instructors",
        "label": "Instructors",
        "default_group": "Instructors",
        "description": "Import driving instructors and RTO coordinators.",
        "extra_fields": [
            {
                "key": "branch",
                "label": "Branch",
                "required": False,
                "description": "Training center",
                "sample_placeholder": "Main Ground",
            },
        ],
        "sample_headers": ["Name", "Mobile Number", "Branch"],
        "sample_rows": [["Master Mani", "9876543280", "Main Ground"]],
    },
]

CATEGORY_IMPORT_TYPES["HOSPITAL"] = [
    {
        "key": "Patients",
        "label": "Patients",
        "default_group": "Patients",
        "description": "Import patient contacts for appointment reminders and lab report alerts.",
        "extra_fields": [
            {
                "key": "department",
                "label": "Department / Clinic",
                "required": False,
                "description": "Clinic or specialty",
                "sample_placeholder": "Cardiology",
            },
            {
                "key": "notes",
                "label": "Reference / Notes",
                "required": False,
                "description": "Patient ID or visit tag",
                "sample_placeholder": "OPD Follow-up",
            },
        ],
        "sample_headers": ["Patient Name", "Mobile Number", "Department", "Notes"],
        "sample_rows": [["Sundar R", "9876543210", "General OPD", "Morning Visit"]],
    },
    {
        "key": "Doctors & Staff",
        "label": "Doctors & Staff",
        "default_group": "Medical Staff",
        "description": "Import doctors, nurses, and duty coordinators.",
        "extra_fields": [
            {
                "key": "department",
                "label": "Department",
                "required": False,
                "description": "Specialty unit",
                "sample_placeholder": "ICU",
            },
            {
                "key": "role",
                "label": "Role",
                "required": False,
                "description": "Doctor / Nurse / Staff",
                "sample_placeholder": "Duty Doctor",
            },
        ],
        "sample_headers": ["Name", "Mobile Number", "Department", "Role"],
        "sample_rows": [["Dr. Kavitha", "9876543290", "Pediatrics", "Consultant"]],
    },
]

CATEGORY_IMPORT_TYPES["NGO"] = [
    {
        "key": "Beneficiaries",
        "label": "Beneficiaries & Members",
        "default_group": "Beneficiaries",
        "description": "Import community members, donors, and field volunteers.",
        "extra_fields": [
            {
                "key": "branch",
                "label": "District / Chapter",
                "required": False,
                "description": "Program chapter",
                "sample_placeholder": "Madurai",
            },
            {
                "key": "notes",
                "label": "Program / Notes",
                "required": False,
                "description": "Initiative name",
                "sample_placeholder": "Education Aid",
            },
        ],
        "sample_headers": ["Name", "Mobile Number", "Group", "Chapter", "Notes"],
        "sample_rows": [["Janaki M", "9876543210", "Volunteers", "Madurai", "Weekend Camp"]],
    },
]

CATEGORY_IMPORT_TYPES["GENERAL"] = [
    {
        "key": "Contacts",
        "label": "Contacts",
        "default_group": "Contacts",
        "description": "Import general contacts organized by team, group, and optional department.",
        "extra_fields": [
            {
                "key": "department",
                "label": "Department",
                "required": False,
                "description": "Department or unit",
                "sample_placeholder": "Operations",
            },
            {
                "key": "notes",
                "label": "Notes",
                "required": False,
                "description": "Reference details",
                "sample_placeholder": "Priority Member",
            },
        ],
        "sample_headers": ["Name", "Mobile Number", "Group", "Department"],
        "sample_rows": [
            ["Karthik", "9876543210", "Contacts", "Operations"],
            ["Priya", "9876543211", "Staff", "Support"],
        ],
    },
    {
        "key": "Staff",
        "label": "Staff / Members",
        "default_group": "Staff",
        "description": "Import staff or organization members across teams.",
        "extra_fields": [
            {
                "key": "department",
                "label": "Department",
                "required": False,
                "description": "Team name",
                "sample_placeholder": "Admin",
            },
            {
                "key": "role",
                "label": "Role",
                "required": False,
                "description": "Role or title",
                "sample_placeholder": "Coordinator",
            },
        ],
        "sample_headers": ["Name", "Mobile Number", "Department", "Role"],
        "sample_rows": [["Senthil K", "9876543212", "Admin", "Coordinator"]],
    },
]


def _normalize_header_token(header: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (header or "").strip().lower()).strip("_")


def get_organization_import_profile(org: Organization) -> Dict[str, Any]:
    """Build dynamic import configuration derived from the authenticated organization."""
    cat = (org.category or "GENERAL").upper()
    raw_types = CATEGORY_IMPORT_TYPES.get(cat) or CATEGORY_IMPORT_TYPES["GENERAL"]
    suggested_groups = CATEGORY_SUGGESTED_GROUPS.get(cat, CATEGORY_SUGGESTED_GROUPS["GENERAL"])

    import_types = []
    for item in raw_types:
        fields = [*COMMON_BASE_FIELDS, *item.get("extra_fields", [])]
        import_types.append(
            {
                "key": item["key"],
                "label": item["label"],
                "default_group": item["default_group"],
                "description": item["description"],
                "fields": fields,
                "sample_headers": item["sample_headers"],
                "sample_rows": item["sample_rows"],
            }
        )

    return {
        "organization_id": org.id,
        "organization_name": org.name,
        "organization_category": cat,
        "organization_type_label": ORG_TYPE_LABELS.get(cat, cat.title().replace("_", " ")),
        "suggested_groups": suggested_groups,
        "import_types": import_types,
    }


def resolve_import_type(profile: Dict[str, Any], import_type: Optional[str]) -> Dict[str, Any]:
    """Return matching import type definition or fallback safely to the first org profile option."""
    types = profile["import_types"]
    target = (import_type or "").strip().lower()
    for opt in types:
        if opt["key"].lower() == target or opt["label"].lower() == target:
            return opt
    return types[0]


def suggest_column_mapping(
    headers: List[str], system_fields: List[Dict[str, Any]]
) -> Dict[str, str]:
    """Automatically pair file headers to target system fields using exact & alias matching."""
    normalized_headers = [(h, _normalize_header_token(h)) for h in headers]
    mapping: Dict[str, str] = {}
    used_headers: set[str] = set()

    for field in system_fields:
        key = field["key"]
        label_norm = _normalize_header_token(field["label"])
        aliases = set(FIELD_ALIASES.get(key, ())) | {key.lower(), label_norm}

        matched_header = None
        for orig_h, norm_h in normalized_headers:
            if orig_h in used_headers:
                continue
            if norm_h in aliases:
                matched_header = orig_h
                break
        if not matched_header:
            for orig_h, norm_h in normalized_headers:
                if orig_h in used_headers:
                    continue
                if any(alias in norm_h for alias in aliases if len(alias) >= 4):
                    matched_header = orig_h
                    break
        if matched_header:
            mapping[key] = matched_header
            used_headers.add(matched_header)

    return mapping


def _build_error_report_csv(invalid_and_dup_rows: List[Dict[str, Any]]) -> str:
    """Serialize validation & duplicate issues into downloadable CSV format."""
    if not invalid_and_dup_rows:
        return ""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(["Row #", "Contact Name", "Mobile Raw", "Group", "Status", "Error Details"])
    for item in invalid_and_dup_rows:
        writer.writerow(
            [
                item["row_number"],
                item["full_name"],
                item["mobile_raw"],
                item["group_name"],
                item["status"],
                "; ".join(item["errors"]),
            ]
        )
    return buf.getvalue()


def validate_mapped_rows(
    db: Session,
    *,
    org: Organization,
    import_type: str,
    default_group: Optional[str],
    mapping: Dict[str, Optional[str]],
    rows: List[Dict[str, str]],
) -> Dict[str, Any]:
    """Validate uploaded rows server-side for the authenticated organization."""
    profile = get_organization_import_profile(org)
    type_def = resolve_import_type(profile, import_type)
    fields = type_def["fields"]
    fallback_group = (default_group or "").strip() or type_def["default_group"] or "Contacts"

    missing_required_fields: List[str] = []
    for field in fields:
        if field.get("required") and not (mapping.get(field["key"]) or "").strip():
            missing_required_fields.append(field["label"])

    existing_pairs = {
        (row[0], row[1])
        for row in db.query(Contact.phone_e164, Contact.group_name)
        .filter(Contact.organization_id == org.id)
        .all()
    }
    seen_in_file: set[Tuple[str, str]] = set()

    extra_field_defs = [f for f in fields if f["key"] not in ("full_name", "phone", "group_name")]

    preview_rows: List[Dict[str, Any]] = []
    issue_buckets: Dict[str, Dict[str, Any]] = {}
    valid_count = 0
    duplicate_count = 0
    invalid_count = 0
    error_rows: List[Dict[str, Any]] = []

    def _add_issue(code: str, label: str, example: str) -> None:
        bucket = issue_buckets.setdefault(
            code, {"code": code, "label": label, "count": 0, "examples": []}
        )
        bucket["count"] += 1
        if example and example not in bucket["examples"] and len(bucket["examples"]) < 3:
            bucket["examples"].append(example)

    name_col = (mapping.get("full_name") or "").strip()
    phone_col = (mapping.get("phone") or "").strip()
    group_col = (mapping.get("group_name") or "").strip()

    for idx, raw_row in enumerate(rows, start=1):
        full_name = str(raw_row.get(name_col, "") if name_col else "").strip()
        mobile_raw = str(raw_row.get(phone_col, "") if phone_col else "").strip()
        mapped_group = str(raw_row.get(group_col, "") if group_col else "").strip()
        target_group = (mapped_group or fallback_group)[:80]

        extra_vals: Dict[str, str] = {}
        notes_parts: List[str] = []
        for ef in extra_field_defs:
            col = (mapping.get(ef["key"]) or "").strip()
            if col:
                val = str(raw_row.get(col, "")).strip()
                if val:
                    extra_vals[ef["label"]] = val
                    notes_parts.append(val if ef["key"] == "notes" else f"{ef['label']}: {val}")

        row_errors: List[str] = []
        status = "VALID"
        e164: Optional[str] = None

        if not full_name:
            row_errors.append("Missing required field: Contact Name")
            _add_issue("MISSING_NAME", "Missing Contact Name", f"Row {idx}")

        if not mobile_raw:
            row_errors.append("Missing required field: Mobile Number")
            _add_issue("MISSING_PHONE", "Missing Mobile Number", f"Row {idx}")
        else:
            e164 = normalize_phone_number_e164(mobile_raw)
            if not e164:
                row_errors.append(f"Invalid mobile number '{mobile_raw}'")
                _add_issue("INVALID_PHONE", "Invalid Mobile Number", mobile_raw)

        if row_errors:
            status = "INVALID"
            invalid_count += 1
        else:
            assert e164 is not None
            pair = (e164, target_group)
            if pair in seen_in_file:
                status = "DUPLICATE"
                duplicate_count += 1
                row_errors.append("Duplicate contact found within uploaded file")
                _add_issue("DUPLICATE_FILE", "Duplicate entries (found in file)", mobile_raw)
            elif pair in existing_pairs:
                status = "DUPLICATE"
                duplicate_count += 1
                row_errors.append(f"Already exists in group '{target_group}'")
                _add_issue("DUPLICATE_EXISTING", "Already exists in workspace", mobile_raw)
            else:
                seen_in_file.add(pair)
                valid_count += 1

        row_record = {
            "row_number": idx,
            "full_name": full_name or mobile_raw or f"Row {idx}",
            "mobile_raw": mobile_raw,
            "mobile_e164": e164,
            "group_name": target_group,
            "extra_fields": extra_vals,
            "notes_text": " · ".join(notes_parts)[:300] if notes_parts else None,
            "status": status,
            "errors": row_errors,
        }
        preview_rows.append(row_record)
        if status != "VALID":
            error_rows.append(row_record)

    return {
        "total_rows": len(rows),
        "valid_count": valid_count,
        "duplicate_count": duplicate_count,
        "invalid_count": invalid_count,
        "can_import": valid_count > 0 and len(missing_required_fields) == 0,
        "missing_required_fields": missing_required_fields,
        "issues_summary": list(issue_buckets.values()),
        "preview_rows": preview_rows,
        "error_report_csv": _build_error_report_csv(error_rows),
        "resolved_import_type": type_def["label"],
    }


def execute_import_job_worker(
    bind_engine,
    *,
    job_id: str,
    organization_id: int,
    import_type: str,
    default_group: Optional[str],
    mapping: Dict[str, Optional[str]],
    rows: List[Dict[str, str]],
    actor_identifier: str,
) -> None:
    """Process a validated bulk contact import job in chunks so UI can track live progress."""
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=bind_engine)
    db = SessionFactory()
    try:
        job = (
            db.query(ContactImportJob)
            .filter(
                ContactImportJob.id == job_id,
                ContactImportJob.organization_id == organization_id,
            )
            .first()
        )
        org = db.query(Organization).filter(Organization.id == organization_id).first()
        if not job or not org:
            return

        validation = validate_mapped_rows(
            db,
            org=org,
            import_type=import_type,
            default_group=default_group,
            mapping=mapping,
            rows=rows,
        )
        all_rows = validation["preview_rows"]
        total = len(all_rows)
        job.total_rows = total
        job.current_stage = "Saving valid contacts..."
        db.commit()

        chunk_size = 100
        imported_count = 0
        duplicate_count = 0
        failed_count = 0
        group_counts: Dict[str, int] = {}

        for start in range(0, total, chunk_size):
            chunk = all_rows[start : start + chunk_size]
            for item in chunk:
                if item["status"] == "VALID" and item["mobile_e164"]:
                    db.add(
                        Contact(
                            organization_id=organization_id,
                            full_name=item["full_name"][:120],
                            phone_raw=(item["mobile_raw"] or item["mobile_e164"])[:40],
                            phone_e164=item["mobile_e164"],
                            group_name=item["group_name"][:80],
                            notes=item["notes_text"],
                            created_by=actor_identifier,
                        )
                    )
                    imported_count += 1
                    grp = item["group_name"]
                    group_counts[grp] = group_counts.get(grp, 0) + 1
                elif item["status"] == "DUPLICATE":
                    duplicate_count += 1
                else:
                    failed_count += 1

            processed_now = min(total, start + len(chunk))
            job.processed_rows = processed_now
            job.imported_count = imported_count
            job.duplicate_count = duplicate_count
            job.failed_count = failed_count
            if failed_count > 0 and processed_now >= total:
                job.current_stage = "Processing validation errors..."
            elif duplicate_count > 0 and start > 0:
                job.current_stage = "Skipping duplicate entries..."
            else:
                job.current_stage = "Saving valid contacts..."
            db.commit()

        affected = sorted(group_counts.keys())
        job.status = "COMPLETED"
        job.current_stage = "Import completed successfully"
        job.completed_at = datetime.now(timezone.utc)
        job.error_report_csv = validation["error_report_csv"]
        job.summary_json = json.dumps(
            {
                "groups_affected": affected,
                "group_counts": group_counts,
                "issues_summary": validation["issues_summary"],
            }
        )

        record_log(
            db,
            organization_id=organization_id,
            level="INFO",
            event_type="BULK_IMPORT_COMPLETED",
            message=(
                f"Bulk Import '{job.file_name}' ({job.import_type}) completed: "
                f"{imported_count} imported, {duplicate_count} duplicates, {failed_count} failed"
            ),
        )
        db.commit()
    except Exception as exc:
        db.rollback()
        try:
            failed_job = (
                db.query(ContactImportJob)
                .filter(
                    ContactImportJob.id == job_id,
                    ContactImportJob.organization_id == organization_id,
                )
                .first()
            )
            if failed_job:
                failed_job.status = "FAILED"
                failed_job.current_stage = f"Import failed: {str(exc)[:120]}"
                failed_job.completed_at = datetime.now(timezone.utc)
                db.commit()
        except Exception as inner_exc:
            logger.warning("Could not update failed state for import job %s: %s", job_id, inner_exc)
    finally:
        db.close()
