"""In-memory WebSocket push registry and live Cloud-Pull device lookup helpers."""

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set

from sqlalchemy.orm import Session

from app.models.paired_device import PairedDevice

logger = logging.getLogger("gavisms.device_relay")

ONLINE_HEARTBEAT_TTL_SECONDS = 45


def as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """Ensure datetimes read from SQLite or PostgreSQL are timezone-aware UTC."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def is_device_live_online(device: PairedDevice, now: Optional[datetime] = None) -> bool:
    """Return True if the paired phone sent a heartbeat/pull within TTL."""
    if device.status == "PENDING_PAIRING" or not device.device_token_hash:
        return False
    seen = as_utc(device.last_seen_at)
    if seen is None:
        return False
    ref = now or datetime.now(timezone.utc)
    return (ref - seen) <= timedelta(seconds=ONLINE_HEARTBEAT_TTL_SECONDS)


def get_online_paired_devices(db: Session, organization_id: int) -> List[PairedDevice]:
    """Return currently active paired phones for a workspace."""
    now = datetime.now(timezone.utc)
    rows = (
        db.query(PairedDevice)
        .filter(
            PairedDevice.organization_id == organization_id,
            PairedDevice.device_token_hash.isnot(None),
        )
        .order_by(PairedDevice.last_seen_at.desc())
        .all()
    )
    return [d for d in rows if is_device_live_online(d, now=now)]


def has_online_paired_device(db: Session, organization_id: int) -> bool:
    """Return True if this organization has an active Cloud-Pull paired Android phone."""
    return len(get_online_paired_devices(db, organization_id)) > 0


def get_any_paired_cloud_device(db: Session, organization_id: int) -> Optional[PairedDevice]:
    """Return the latest Cloud-Pull paired phone for this org (online or offline)."""
    return (
        db.query(PairedDevice)
        .filter(
            PairedDevice.organization_id == organization_id,
            PairedDevice.status != "PENDING_PAIRING",
            PairedDevice.device_token_hash.isnot(None),
        )
        .order_by(PairedDevice.last_seen_at.desc())
        .first()
    )


def parse_device_sims(device: PairedDevice) -> List[Dict[str, Any]]:
    """Deserialize SIM card inventory JSON stored on a paired device."""
    if not device.sim_cards_json:
        return []
    try:
        parsed = json.loads(device.sim_cards_json)
        return parsed if isinstance(parsed, list) else []
    except ValueError:
        return []


class DevicePushHub:
    """Broadcasts instant wakeups to WebSocket-connected paired phones per organization."""

    def __init__(self) -> None:
        self._org_queues: Dict[int, Set[asyncio.Queue]] = {}

    def subscribe(self, organization_id: int) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=50)
        self._org_queues.setdefault(organization_id, set()).add(q)
        return q

    def unsubscribe(self, organization_id: int, queue: asyncio.Queue) -> None:
        bucket = self._org_queues.get(organization_id)
        if bucket:
            bucket.discard(queue)
            if not bucket:
                self._org_queues.pop(organization_id, None)

    def notify_org(self, organization_id: int, event_type: str = "SMS_QUEUED") -> None:
        bucket = self._org_queues.get(organization_id)
        if not bucket:
            return
        payload = {"event": event_type, "organization_id": organization_id}
        for q in list(bucket):
            try:
                if q.full():
                    q.get_nowait()
                q.put_nowait(payload)
            except Exception as exc:
                logger.debug("Device push notify skip: %s", exc)


device_push_hub = DevicePushHub()
