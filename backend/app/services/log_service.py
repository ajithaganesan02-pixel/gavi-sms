"""Structured database logging and real-time SSE broadcast service."""

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Set

from sqlalchemy.orm import Session

from app.models.sms_log import SmsLog

logger = logging.getLogger("gavisms.logs")


class LiveLogBroadcaster:
    """In-process pub/sub broadcaster for real-time SSE log streaming."""

    def __init__(self) -> None:
        self._subscribers: Set[asyncio.Queue] = set()

    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=200)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        self._subscribers.discard(queue)

    def publish(self, event_payload: Dict[str, Any]) -> None:
        stale: list[asyncio.Queue] = []
        for queue in list(self._subscribers):
            try:
                if queue.full():
                    queue.get_nowait()
                queue.put_nowait(event_payload)
            except Exception as exc:
                logger.debug("Removing stalled SSE log subscriber: %s", exc)
                stale.append(queue)
        for q in stale:
            self._subscribers.discard(q)


log_broadcaster = LiveLogBroadcaster()


def record_log(
    db: Session,
    *,
    level: str,
    event_type: str,
    message: str,
    organization_id: int = 1,
    message_id: Optional[str] = None,
    batch_id: Optional[str] = None,
    api_key_id: Optional[int] = None,
    details: Optional[Dict[str, Any]] = None,
    commit: bool = False,
) -> SmsLog:
    """Persist a tenant-scoped log record to PostgreSQL and broadcast it to SSE listeners."""
    now = datetime.now(timezone.utc)
    details_str = json.dumps(details, default=str) if details is not None else None
    entry = SmsLog(
        organization_id=organization_id,
        level=level.upper(),
        event_type=event_type,
        message=message,
        message_id=message_id,
        batch_id=batch_id,
        api_key_id=api_key_id,
        details_json=details_str,
        created_at=now,
    )
    db.add(entry)
    db.flush()
    if commit:
        db.commit()
        db.refresh(entry)

    payload = {
        "id": entry.id,
        "organization_id": entry.organization_id,
        "level": entry.level,
        "event_type": entry.event_type,
        "message": entry.message,
        "message_id": entry.message_id,
        "batch_id": entry.batch_id,
        "api_key_id": entry.api_key_id,
        "details": details,
        "created_at": entry.created_at.isoformat(),
    }
    log_broadcaster.publish(payload)

    py_level = getattr(logging, entry.level if entry.level != "SUCCESS" else "INFO", logging.INFO)
    logger.log(py_level, "[%s] %s", event_type, message)
    return entry
