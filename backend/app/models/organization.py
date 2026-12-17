"""Multi-tenant workspace (organization) model for GaviSMS Service Center."""

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

VALID_ORGANIZATION_CATEGORIES = (
    "GENERAL",
    "BUSINESS",
    "SCHOOL",
    "COLLEGE",
    "GOVERNMENT",
    "POLICE",
    "DRIVING_SCHOOL",
    "HOSPITAL",
    "NGO",
)

CATEGORY_SUGGESTED_GROUPS = {
    "GENERAL": ["Contacts", "Staff", "VIP"],
    "BUSINESS": ["Employees", "Supervisors", "Vendors", "Customers"],
    "SCHOOL": ["Parents", "Teachers", "Students", "Staff"],
    "COLLEGE": ["Students", "Faculty", "Parents", "Staff"],
    "GOVERNMENT": [
        "Govt Staffs",
        "Department Heads",
        "Field Officers",
        "Ward Members",
        "Beneficiaries",
    ],
    "POLICE": ["Officers", "Patrol", "Community Watch", "Staff"],
    "DRIVING_SCHOOL": ["Learners", "Instructors", "Staff"],
    "HOSPITAL": ["Patients", "Medical Staff", "Doctors", "Lab & Pharmacy"],
    "NGO": ["Beneficiaries", "Volunteers", "Donors", "Staff"],
}

CATEGORY_STARTER_TEMPLATES = {
    "BUSINESS": [
        {
            "key": "biz_shift",
            "title": "Staff Shift Roster",
            "recommended_group": "Employees",
            "default_priority": 5,
            "body": "Hi {{name}}, your shift starts at 8:00 AM tomorrow. Please report at the store 10 minutes early.",
        },
        {
            "key": "biz_salary",
            "title": "Salary Credit Notice",
            "recommended_group": "Employees",
            "default_priority": 5,
            "body": "Dear {{name}}, your monthly salary has been credited today. Contact store management for slip details.",
        },
        {
            "key": "biz_stock",
            "title": "Urgent Stock Arrival",
            "recommended_group": "Employees",
            "default_priority": 1,
            "body": "URGENT: {{name}}, fresh stock delivery arrives at 7:00 AM tomorrow. All floor & godown staff report on time.",
        },
    ],
    "SCHOOL": [
        {
            "key": "sch_absent",
            "title": "Student Absent Alert",
            "recommended_group": "Parents",
            "default_priority": 1,
            "body": "Dear Parent, your ward {{name}} is marked ABSENT today. Kindly inform the class teacher if on leave.",
        },
        {
            "key": "sch_fee",
            "title": "Fee Reminder",
            "recommended_group": "Parents",
            "default_priority": 8,
            "body": "Dear Parent ({{name}}), kindly remit the term school fee before Friday to avoid late charges.",
        },
        {
            "key": "sch_exam",
            "title": "Exam & PTM Circular",
            "recommended_group": "Parents",
            "default_priority": 5,
            "body": "Dear {{name}}, Term Exam timetable & PTM notice issued. Timing: 9:30 AM to 12:30 PM at School Campus.",
        },
        {
            "key": "sch_staff_mtg",
            "title": "Teachers Meeting (Urgent)",
            "recommended_group": "Teachers",
            "default_priority": 1,
            "body": "Dear {{name}}, urgent Teachers Review Meeting today at 3:45 PM in the Principal Office.",
        },
    ],
    "GOVERNMENT": [
        {
            "key": "gov_circular",
            "title": "Official Department Circular",
            "recommended_group": "Govt Staffs",
            "default_priority": 5,
            "body": "Official Notice: {{name}}, monthly review meeting tomorrow at 10:30 AM at Office Hall. Attendance mandatory.",
        },
        {
            "key": "gov_emergency",
            "title": "Emergency Field Order",
            "recommended_group": "Field Officers",
            "default_priority": 1,
            "body": "URGENT GOVT ORDER: {{name}}, report immediately for ward field inspection and submit status before 4:00 PM.",
        },
        {
            "key": "gov_camp",
            "title": "Public Welfare Camp Notice",
            "recommended_group": "Department Heads",
            "default_priority": 5,
            "body": "Notice to {{name}}: Public Grievance & Welfare Camp scheduled on Saturday 9:00 AM. Ensure all desk readiness.",
        },
    ],
    "GENERAL": [
        {
            "key": "gen_update",
            "title": "General Quick Update",
            "recommended_group": "Contacts",
            "default_priority": 5,
            "body": "Hello {{name}}, this is an update from our workspace. Kindly acknowledge receipt.",
        },
        {
            "key": "gen_urgent",
            "title": "Urgent Alert",
            "recommended_group": "Staff",
            "default_priority": 1,
            "body": "URGENT: {{name}}, please contact the office immediately regarding today's schedule.",
        },
    ],
}


class Organization(Base):
    """Isolated customer workspace / tenant within GaviSMS Service Center."""

    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    # GENERAL | BUSINESS | SCHOOL | GOVERNMENT
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="GENERAL", index=True)
    # STARTER | BUSINESS | SCHOOL_PRO | GOVT_ENTERPRISE | PLATFORM_OWNER
    plan_name: Mapped[str] = mapped_column(String(40), nullable=False, default="STARTER")
    max_daily_sms: Mapped[int] = mapped_column(Integer, nullable=False, default=500)
    max_monthly_sms: Mapped[int] = mapped_column(Integer, nullable=False, default=15000)
    allow_telecom_dlt: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
