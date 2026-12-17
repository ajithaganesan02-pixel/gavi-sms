"""Safe pre-launch database inspection and test-workspace cleanup utility.

Usage:
    python deploy/cleanup_test_data.py             # Dry-run inspection (safe, no mutations)
    python deploy/cleanup_test_data.py --execute   # Delete matching test/smoke workspaces
"""

import argparse
import re
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.session import SessionLocal  # noqa: E402
from app.models.contact import Contact  # noqa: E402
from app.models.organization import Organization  # noqa: E402
from app.models.paired_device import PairedDevice  # noqa: E402
from app.models.sms_message import SmsMessage  # noqa: E402
from sqlalchemy import func  # noqa: E402

TEST_NAME_PATTERN = re.compile(
    r"^(VerifySetup|RateUI|Test Org|Test Workspace|Sandbox Check)", re.IGNORECASE
)


def inspect_and_cleanup(execute: bool) -> int:
    """List workspace telemetry and optionally remove automated test workspaces (never org id=1)."""
    db = SessionLocal()
    try:
        orgs = db.query(Organization).order_by(Organization.id.asc()).all()
        print(f"Found {len(orgs)} organization workspace(s) in configured database:")
        candidates = []

        for org in orgs:
            msg_count = (
                db.query(func.count(SmsMessage.id))
                .filter(SmsMessage.organization_id == org.id)
                .scalar()
                or 0
            )
            contact_count = (
                db.query(func.count(Contact.id)).filter(Contact.organization_id == org.id).scalar()
                or 0
            )
            device_count = (
                db.query(func.count(PairedDevice.id))
                .filter(PairedDevice.organization_id == org.id)
                .scalar()
                or 0
            )
            is_test_candidate = org.id != 1 and bool(TEST_NAME_PATTERN.match(org.name or ""))
            tag = " [TEST_CANDIDATE]" if is_test_candidate else ""
            print(
                f"  - id={org.id} slug={org.slug!r} name={org.name!r} "
                f"(msgs={msg_count}, contacts={contact_count}, devices={device_count}){tag}"
            )
            if is_test_candidate:
                candidates.append(org)

        if not candidates:
            print("No automated test workspace candidates found.")
            return 0

        if not execute:
            print(
                f"\nDry-run only: {len(candidates)} test candidate(s) listed above. "
                "Re-run with --execute to delete them."
            )
            return 0

        for org in candidates:
            db.delete(org)
        db.commit()
        print(f"\nDeleted {len(candidates)} automated test workspace(s) cleanly.")
        return 0
    finally:
        db.close()


def main() -> int:
    """CLI entrypoint."""
    parser = argparse.ArgumentParser(description="Inspect and clean pre-launch test workspaces.")
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Actually delete detected automated test workspaces (dry-run when omitted).",
    )
    args = parser.parse_args()
    return inspect_and_cleanup(execute=args.execute)


if __name__ == "__main__":
    raise SystemExit(main())
