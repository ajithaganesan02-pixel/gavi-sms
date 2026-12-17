"""Multi-Phone and Multi-SIM Round-Robin Load Balancer for high-volume SMS campaigns."""

from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from app.services.device_relay import get_online_paired_devices, parse_device_sims
from app.services.rate_limiter import get_rate_limit_status


def select_balanced_targets(
    db: Session,
    organization_id: int,
    count: int,
    *,
    explicit_device_id: Optional[str] = None,
    explicit_sim: Optional[int] = None,
    default_sim: int = 1,
    balance_devices: bool = True,
    balance_sims: bool = False,
) -> List[Tuple[Optional[str], int]]:
    """Return a list of (device_id, sim_number) assignments distributed across online phones/SIMs."""
    if count <= 0:
        return []

    online_devices = get_online_paired_devices(db, organization_id)

    if explicit_device_id:
        matching = [d for d in online_devices if d.device_id == explicit_device_id]
        if matching and balance_sims and explicit_sim is None:
            sims = [
                int(s.get("slot") or 1) for s in parse_device_sims(matching[0]) if s.get("slot")
            ]
            slots = sims or [1, 2]
            return [(explicit_device_id, slots[i % len(slots)]) for i in range(count)]
        return [(explicit_device_id, explicit_sim or default_sim) for _ in range(count)]

    if balance_devices and online_devices:
        # Prefer devices whose per-device sliding-window quota is not throttled
        available = []
        for dev in online_devices:
            st = get_rate_limit_status(db, organization_id=organization_id, device_id=dev.device_id)
            if not st["is_throttled"]:
                available.append(dev)
        pool = available or online_devices

        pool_slots: List[Tuple[str, int]] = []
        for dev in pool:
            if balance_sims and explicit_sim is None:
                sims = [int(s.get("slot") or 1) for s in parse_device_sims(dev) if s.get("slot")]
                slots = list(dict.fromkeys(sims)) if sims else [default_sim]
                for sl in slots:
                    pool_slots.append((dev.device_id, sl))
            else:
                pool_slots.append((dev.device_id, explicit_sim or default_sim))

        if pool_slots:
            return [pool_slots[i % len(pool_slots)] for i in range(count)]

    if balance_sims and explicit_sim is None:
        return [(None, 1 if (i % 2 == 0) else 2) for i in range(count)]

    return [(None, explicit_sim or default_sim) for _ in range(count)]
