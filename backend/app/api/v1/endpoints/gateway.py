"""Android SMS Gateway configuration and health check endpoints."""

import secrets
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_operator
from app.core.exceptions import ForbiddenException, NotFoundException
from app.core.phone_utils import normalize_gateway_base_url
from app.db.session import get_db
from app.models.gateway_config import GatewayConfig
from app.models.organization import Organization
from app.models.user import OperatorUser
from app.schemas.gateway import GatewayConfigResponse, GatewayConfigUpdate, GatewayHealthResponse
from app.services.device_relay import get_online_paired_devices, parse_device_sims
from app.services.log_service import record_log
from app.services.queue_worker import get_or_create_gateway_config
from app.services.smsgate_client import check_gateway_health, fetch_device_sims

router = APIRouter(prefix="/gateway", tags=["Android SMS Gateway"])


def _serialize_config(cfg: GatewayConfig) -> GatewayConfigResponse:
    base_url = normalize_gateway_base_url(cfg.gateway_url)
    return GatewayConfigResponse(
        gateway_name=cfg.gateway_name,
        gateway_url=base_url,
        message_endpoint=f"{base_url}/message" if base_url else "",
        username=cfg.username,
        has_password=bool(cfg.password),
        sim_number=cfg.sim_number,
        timeout_seconds=cfg.timeout_seconds,
        is_enabled=cfg.is_enabled,
        mode=cfg.mode,
        sandbox_latency_ms=cfg.sandbox_latency_ms,
        sandbox_failure_rate=cfg.sandbox_failure_rate,
        sandbox_auto_deliver=cfg.sandbox_auto_deliver,
        service_username=cfg.service_username or "gavisms",
        service_password=cfg.service_password or "",
        cloud_api_enabled=cfg.cloud_api_enabled,
        auto_start_worker=cfg.auto_start_worker,
        dispatch_channel=cfg.dispatch_channel or "ANDROID_SIM",
        telecom_provider_name=cfg.telecom_provider_name or "Custom DLT HTTP",
        telecom_api_url=cfg.telecom_api_url or "",
        has_telecom_api_key=bool(cfg.telecom_api_key),
        telecom_sender_id=cfg.telecom_sender_id or "",
        telecom_dlt_entity_id=cfg.telecom_dlt_entity_id or "",
        telecom_dlt_template_id=cfg.telecom_dlt_template_id or "",
        last_health_status=cfg.last_health_status,
        last_health_error=cfg.last_health_error,
        last_health_latency_ms=cfg.last_health_latency_ms,
        last_health_checked_at=cfg.last_health_checked_at,
        updated_at=cfg.updated_at,
    )


@router.get("/config", response_model=GatewayConfigResponse)
def get_gateway_config(
    actor: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> GatewayConfigResponse:
    """Return current Android SMS Gateway and Sandbox configuration for this workspace."""
    cfg = get_or_create_gateway_config(db, organization_id=actor.organization_id)
    db.commit()
    return _serialize_config(cfg)


@router.put("/config", response_model=GatewayConfigResponse)
def update_gateway_config(
    payload: GatewayConfigUpdate,
    actor: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> GatewayConfigResponse:
    """Update workspace Android SMS Gateway IP/URL, credentials, SIM slot, or Sandbox mode."""
    cfg = get_or_create_gateway_config(db, organization_id=actor.organization_id)

    if payload.gateway_name is not None:
        cfg.gateway_name = payload.gateway_name.strip()
    if payload.gateway_url is not None:
        cfg.gateway_url = normalize_gateway_base_url(payload.gateway_url)
    if payload.username is not None:
        cfg.username = payload.username.strip()
    if payload.password is not None and payload.password != "":
        cfg.password = payload.password
    if payload.sim_number is not None:
        cfg.sim_number = payload.sim_number
    if payload.timeout_seconds is not None:
        cfg.timeout_seconds = payload.timeout_seconds
    if payload.is_enabled is not None:
        cfg.is_enabled = payload.is_enabled
    if payload.mode is not None:
        cfg.mode = payload.mode
    if payload.sandbox_latency_ms is not None:
        cfg.sandbox_latency_ms = payload.sandbox_latency_ms
    if payload.sandbox_failure_rate is not None:
        cfg.sandbox_failure_rate = payload.sandbox_failure_rate
    if payload.sandbox_auto_deliver is not None:
        cfg.sandbox_auto_deliver = payload.sandbox_auto_deliver
    if payload.service_username is not None:
        cfg.service_username = payload.service_username.strip()
    if payload.service_password is not None:
        cfg.service_password = payload.service_password.strip()
    if payload.cloud_api_enabled is not None:
        cfg.cloud_api_enabled = payload.cloud_api_enabled
    if payload.auto_start_worker is not None:
        cfg.auto_start_worker = payload.auto_start_worker
    if payload.dispatch_channel is not None:
        if (
            payload.dispatch_channel in ("TELECOM_DLT", "AUTO_OVERFLOW_DLT")
            and actor.role != "SUPER_ADMIN"
        ):
            org = db.query(Organization).filter(Organization.id == actor.organization_id).first()
            if org and not org.allow_telecom_dlt:
                raise ForbiddenException(
                    "High-Volume DLT Telecom API access is locked by Product Owner plan settings"
                )
        cfg.dispatch_channel = payload.dispatch_channel
    if payload.telecom_provider_name is not None:
        cfg.telecom_provider_name = payload.telecom_provider_name.strip()
    if payload.telecom_api_url is not None:
        cfg.telecom_api_url = payload.telecom_api_url.strip()
    if payload.telecom_api_key is not None and payload.telecom_api_key != "":
        cfg.telecom_api_key = payload.telecom_api_key.strip()
    if payload.telecom_sender_id is not None:
        cfg.telecom_sender_id = payload.telecom_sender_id.strip()
    if payload.telecom_dlt_entity_id is not None:
        cfg.telecom_dlt_entity_id = payload.telecom_dlt_entity_id.strip()
    if payload.telecom_dlt_template_id is not None:
        cfg.telecom_dlt_template_id = payload.telecom_dlt_template_id.strip()

    cfg.updated_at = datetime.now(timezone.utc)
    record_log(
        db,
        organization_id=actor.organization_id,
        level="INFO",
        event_type="GATEWAY_CONFIG_UPDATED",
        message=f"Operator '{actor.username}' updated gateway settings (mode={cfg.mode}, url={cfg.gateway_url})",
        details={"mode": cfg.mode, "sim_number": cfg.sim_number, "is_enabled": cfg.is_enabled},
    )
    db.commit()
    db.refresh(cfg)
    return _serialize_config(cfg)


@router.get("/health", response_model=GatewayHealthResponse)
async def probe_gateway_health(
    actor: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> GatewayHealthResponse:
    """Actively probe workspace Android phone via Cloud-Pull heartbeat or Local Bridge (/health)."""
    cfg = get_or_create_gateway_config(db, organization_id=actor.organization_id)
    online_devices = get_online_paired_devices(db, actor.organization_id)
    if online_devices:
        lead = online_devices[0]
        now = datetime.now(timezone.utc)
        cfg.last_health_status = "ONLINE"
        cfg.last_health_error = None
        cfg.last_health_latency_ms = 0.0
        cfg.last_health_checked_at = now
        record_log(
            db,
            organization_id=actor.organization_id,
            level="SUCCESS",
            event_type="GATEWAY_HEALTH_CHECK",
            message=f"Paired phone '{lead.device_name}' ({lead.device_id}) is ONLINE via Cloud Sync",
        )
        db.commit()
        return GatewayHealthResponse(
            available=True,
            status="ONLINE",
            gateway_url=f"cloud-sync://{lead.device_id}",
            message_endpoint=f"cloud-sync://{lead.device_id}/pull",
            status_code=200,
            latency_ms=0.0,
            error=None,
            active_mode=cfg.mode,
            fallback_ready=cfg.mode in ("AUTO_FALLBACK", "FORCE_SANDBOX"),
            checked_at=now,
        )

    probe = await check_gateway_health(cfg)

    cfg.last_health_status = probe["status"]
    cfg.last_health_error = probe["error"]
    cfg.last_health_latency_ms = probe["latency_ms"]
    cfg.last_health_checked_at = probe["checked_at"]

    record_log(
        db,
        organization_id=actor.organization_id,
        level="SUCCESS" if probe["available"] else "WARN",
        event_type="GATEWAY_HEALTH_CHECK",
        message=(
            f"Gateway health probe: {probe['status']}"
            + (f" ({probe['latency_ms']}ms)" if probe["latency_ms"] is not None else "")
            + (f" - {probe['error']}" if probe["error"] else "")
        ),
        details={"available": probe["available"], "status": probe["status"]},
    )
    db.commit()

    return GatewayHealthResponse(
        available=probe["available"],
        status=probe["status"],
        gateway_url=probe["gateway_url"],
        message_endpoint=probe["message_endpoint"],
        status_code=probe["status_code"],
        latency_ms=probe["latency_ms"],
        error=probe["error"],
        active_mode=cfg.mode,
        fallback_ready=cfg.mode in ("AUTO_FALLBACK", "FORCE_SANDBOX"),
        checked_at=probe["checked_at"],
    )


@router.get("/apk")
def download_gateway_apk() -> FileResponse:
    """Serve the compiled GaviSMS Android APK for direct phone installation."""
    root_dir = Path(__file__).resolve().parents[5]
    candidates = [
        root_dir / "frontend" / "public" / "gavisms-gateway.apk",
        root_dir / "android_app" / "gavisms-gateway.apk",
    ]
    apk_path = next((p for p in candidates if p.exists()), None)
    if apk_path is None:
        raise NotFoundException("GaviSMS Android APK binary not found on server")
    return FileResponse(
        path=apk_path,
        media_type="application/vnd.android.package-archive",
        filename="gavisms-gateway.apk",
    )


@router.get("/sims")
async def get_device_sims(
    actor: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> dict:
    """Fetch SIM slots from paired Cloud-Pull phone or local Android gateway bridge."""
    online_devices = get_online_paired_devices(db, actor.organization_id)
    if online_devices:
        sims = parse_device_sims(online_devices[0])
        if sims:
            return {"source": "PAIRED_PHONE", "sims": sims}
    cfg = get_or_create_gateway_config(db, organization_id=actor.organization_id)
    return await fetch_device_sims(cfg)


@router.post("/rotate-service-credentials", response_model=GatewayConfigResponse)
def rotate_service_credentials(
    actor: OperatorUser = Depends(get_current_operator),
    db: Session = Depends(get_db),
) -> GatewayConfigResponse:
    """Regenerate this workspace's GaviSMS Service API Basic Auth password."""
    cfg = get_or_create_gateway_config(db, organization_id=actor.organization_id)
    cfg.service_password = secrets.token_urlsafe(8)
    cfg.updated_at = datetime.now(timezone.utc)
    record_log(
        db,
        organization_id=actor.organization_id,
        level="WARN",
        event_type="SERVICE_CREDENTIALS_ROTATED",
        message=f"Operator '{actor.username}' rotated GaviSMS service API password",
    )
    db.commit()
    db.refresh(cfg)
    return _serialize_config(cfg)
