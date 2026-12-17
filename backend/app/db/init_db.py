"""Database table creation, multi-tenant schema upgrades, and idempotent seed initialization."""

import logging
import secrets

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.phone_utils import normalize_gateway_base_url
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import engine
from app.models.contact import Contact  # noqa: F401
from app.models.contact_import_job import ContactImportJob  # noqa: F401
from app.models.gateway_config import GatewayConfig
from app.models.incoming_message import IncomingMessage  # noqa: F401
from app.models.organization import Organization
from app.models.paired_device import PairedDevice  # noqa: F401
from app.models.rate_limit import RateLimitConfig
from app.models.sms_log import SmsLog
from app.models.sms_template import SmsTemplate  # noqa: F401
from app.models.user import OperatorUser
from app.models.webhook_config import WebhookSubscription  # noqa: F401

logger = logging.getLogger("gavisms.init_db")

TENANT_SCOPED_TABLES = (
    "operator_users",
    "gateway_configs",
    "rate_limit_configs",
    "api_keys",
    "bulk_batches",
    "sms_messages",
    "incoming_messages",
    "sms_logs",
    "webhook_subscriptions",
)


def _upgrade_existing_tables(bind_engine) -> None:
    """Safely add missing columns on pre-existing databases without redundant DDL locks."""
    inspector = inspect(bind_engine)
    existing_tables = set(inspector.get_table_names())
    stmts: list[str] = []

    if "gateway_configs" in existing_tables:
        gw_cols = {c["name"] for c in inspector.get_columns("gateway_configs")}
        gw_migrations = {
            "service_username": "ALTER TABLE gateway_configs ADD COLUMN service_username VARCHAR(80) NOT NULL DEFAULT 'gavisms'",
            "service_password": "ALTER TABLE gateway_configs ADD COLUMN service_password VARCHAR(120) NOT NULL DEFAULT ''",
            "cloud_api_enabled": "ALTER TABLE gateway_configs ADD COLUMN cloud_api_enabled BOOLEAN NOT NULL DEFAULT TRUE",
            "auto_start_worker": "ALTER TABLE gateway_configs ADD COLUMN auto_start_worker BOOLEAN NOT NULL DEFAULT TRUE",
            "dispatch_channel": "ALTER TABLE gateway_configs ADD COLUMN dispatch_channel VARCHAR(32) NOT NULL DEFAULT 'ANDROID_SIM'",
            "telecom_provider_name": "ALTER TABLE gateway_configs ADD COLUMN telecom_provider_name VARCHAR(80) NOT NULL DEFAULT 'Custom DLT HTTP'",
            "telecom_api_url": "ALTER TABLE gateway_configs ADD COLUMN telecom_api_url VARCHAR(500) NOT NULL DEFAULT ''",
            "telecom_api_key": "ALTER TABLE gateway_configs ADD COLUMN telecom_api_key VARCHAR(255) NOT NULL DEFAULT ''",
            "telecom_sender_id": "ALTER TABLE gateway_configs ADD COLUMN telecom_sender_id VARCHAR(24) NOT NULL DEFAULT ''",
            "telecom_dlt_entity_id": "ALTER TABLE gateway_configs ADD COLUMN telecom_dlt_entity_id VARCHAR(80) NOT NULL DEFAULT ''",
            "telecom_dlt_template_id": "ALTER TABLE gateway_configs ADD COLUMN telecom_dlt_template_id VARCHAR(80) NOT NULL DEFAULT ''",
        }
        stmts.extend(stmt for col, stmt in gw_migrations.items() if col not in gw_cols)

    if "sms_messages" in existing_tables:
        sms_cols = {c["name"] for c in inspector.get_columns("sms_messages")}
        if "device_id" not in sms_cols:
            stmts.append("ALTER TABLE sms_messages ADD COLUMN device_id VARCHAR(64)")
            stmts.append(
                "CREATE INDEX IF NOT EXISTS ix_sms_messages_device_id ON sms_messages (device_id)"
            )

    if "paired_devices" in existing_tables:
        dev_cols = {c["name"] for c in inspector.get_columns("paired_devices")}
        dev_migrations = {
            "per_minute_limit": "ALTER TABLE paired_devices ADD COLUMN per_minute_limit INTEGER",
            "per_hour_limit": "ALTER TABLE paired_devices ADD COLUMN per_hour_limit INTEGER",
            "per_day_limit": "ALTER TABLE paired_devices ADD COLUMN per_day_limit INTEGER",
            "recipient_cooldown_seconds": "ALTER TABLE paired_devices ADD COLUMN recipient_cooldown_seconds INTEGER",
        }
        stmts.extend(stmt for col, stmt in dev_migrations.items() if col not in dev_cols)

    if "organizations" in existing_tables:
        org_cols = {c["name"] for c in inspector.get_columns("organizations")}
        org_migrations = {
            "plan_name": "ALTER TABLE organizations ADD COLUMN plan_name VARCHAR(40) NOT NULL DEFAULT 'STARTER'",
            "max_daily_sms": "ALTER TABLE organizations ADD COLUMN max_daily_sms INTEGER NOT NULL DEFAULT 500",
            "max_monthly_sms": "ALTER TABLE organizations ADD COLUMN max_monthly_sms INTEGER NOT NULL DEFAULT 15000",
            "allow_telecom_dlt": "ALTER TABLE organizations ADD COLUMN allow_telecom_dlt BOOLEAN NOT NULL DEFAULT TRUE",
        }
        stmts.extend(stmt for col, stmt in org_migrations.items() if col not in org_cols)

    if "incoming_messages" in existing_tables:
        in_cols = {c["name"] for c in inspector.get_columns("incoming_messages")}
        ts_type = "TIMESTAMPTZ" if bind_engine.dialect.name == "postgresql" else "TIMESTAMP"
        in_migrations = {
            "is_pinned": "ALTER TABLE incoming_messages ADD COLUMN is_pinned BOOLEAN NOT NULL DEFAULT FALSE",
            "is_read": "ALTER TABLE incoming_messages ADD COLUMN is_read BOOLEAN NOT NULL DEFAULT FALSE",
            "pinned_at": f"ALTER TABLE incoming_messages ADD COLUMN pinned_at {ts_type}",
        }
        stmts.extend(stmt for col, stmt in in_migrations.items() if col not in in_cols)

    for tbl in TENANT_SCOPED_TABLES:
        if tbl not in existing_tables:
            continue
        cols = {c["name"] for c in inspector.get_columns(tbl)}
        if "organization_id" not in cols:
            stmts.append(f"ALTER TABLE {tbl} ADD COLUMN organization_id INTEGER NOT NULL DEFAULT 1")
            stmts.append(
                f"CREATE INDEX IF NOT EXISTS ix_{tbl}_organization_id ON {tbl} (organization_id)"
            )

    if stmts:
        with bind_engine.connect() as conn:
            for stmt in stmts:
                try:
                    conn.execute(text(stmt))
                except Exception as exc:
                    logger.debug("Column migration check (%s): %s", stmt, exc)
            conn.commit()

    # Keep PostgreSQL SERIAL sequences in sync after legacy explicit id=1 seeds
    if bind_engine.dialect.name == "postgresql":
        seq_tables = (
            "organizations",
            "operator_users",
            "gateway_configs",
            "rate_limit_configs",
            "api_keys",
            "sms_logs",
            "contacts",
            "paired_devices",
            "sms_templates",
        )
        with bind_engine.connect() as conn:
            for tbl in seq_tables:
                if tbl not in existing_tables:
                    continue
                try:
                    conn.execute(
                        text(
                            f"SELECT setval(pg_get_serial_sequence('{tbl}', 'id'), "
                            f"COALESCE((SELECT MAX(id) FROM {tbl}), 1), "
                            f"EXISTS(SELECT 1 FROM {tbl}))"
                        )
                    )
                except Exception as exc:
                    logger.debug("Sequence sync check (%s): %s", tbl, exc)
            conn.commit()


def init_db(db: Session, target_engine=None) -> None:
    """Create tables if missing and seed initial multi-tenant workspace & defaults."""
    bind_engine = target_engine or engine
    Base.metadata.create_all(bind=bind_engine)
    _upgrade_existing_tables(bind_engine)

    default_org = (
        db.query(Organization)
        .filter((Organization.id == 1) | (Organization.slug == "default"))
        .first()
    )
    if not default_org:
        default_org = Organization(
            slug="default",
            name="GaviSMS Default Workspace",
            category="GENERAL",
            plan_name="PLATFORM_OWNER",
            max_daily_sms=10000,
            max_monthly_sms=300000,
            allow_telecom_dlt=True,
            is_active=True,
        )
        db.add(default_org)
        db.flush()
        logger.info("Seeded default workspace organization (id=%s)", default_org.id)
    elif default_org.plan_name == "STARTER" and default_org.max_daily_sms == 500:
        default_org.plan_name = "PLATFORM_OWNER"
        default_org.max_daily_sms = 10000
        default_org.max_monthly_sms = 300000

    settings = get_settings()

    existing_admin = (
        db.query(OperatorUser)
        .filter(OperatorUser.username == settings.default_admin_username)
        .first()
    )
    if not existing_admin:
        admin_user = OperatorUser(
            organization_id=default_org.id,
            username=settings.default_admin_username,
            full_name="GaviSMS Platform Owner",
            role="SUPER_ADMIN",
            password_hash=hash_password(settings.default_admin_password),
            is_active=True,
        )
        db.add(admin_user)
        logger.info("Seeded default platform owner user '%s'", settings.default_admin_username)
    elif existing_admin.role == "ADMIN":
        existing_admin.role = "SUPER_ADMIN"

    gw_existing = (
        db.query(GatewayConfig).filter(GatewayConfig.organization_id == default_org.id).first()
    )
    if not gw_existing:
        gw = GatewayConfig(
            organization_id=default_org.id,
            gateway_name="GaviSMS Local Phone Bridge",
            gateway_url=normalize_gateway_base_url(settings.smsgate_local_url)
            or "http://192.168.1.100:8080",
            username=settings.smsgate_username,
            password=settings.smsgate_password,
            sim_number=settings.smsgate_sim_number,
            timeout_seconds=settings.smsgate_timeout,
            is_enabled=settings.smsgate_enabled,
            mode=settings.gateway_mode,
            sandbox_latency_ms=220,
            sandbox_failure_rate=0.0,
            sandbox_auto_deliver=True,
            service_username="gavisms",
            service_password=secrets.token_urlsafe(8),
            cloud_api_enabled=True,
            auto_start_worker=True,
            last_health_status="UNKNOWN",
        )
        db.add(gw)
        logger.info("Seeded default Android SMS Gateway configuration")
    elif not gw_existing.service_password:
        gw_existing.service_password = secrets.token_urlsafe(8)

    if (
        not db.query(RateLimitConfig)
        .filter(RateLimitConfig.organization_id == default_org.id)
        .first()
    ):
        rl = RateLimitConfig(
            organization_id=default_org.id,
            enabled=True,
            per_minute_limit=15,
            per_hour_limit=120,
            per_day_limit=600,
            recipient_cooldown_seconds=15,
            overflow_action="QUEUE_DEFER",
        )
        db.add(rl)
        logger.info("Seeded default SMS rate limiter policy")

    if not db.query(SmsLog).filter(SmsLog.organization_id == default_org.id).first():
        db.add(
            SmsLog(
                organization_id=default_org.id,
                level="INFO",
                event_type="SYSTEM_BOOT",
                message="GaviSMS Gateway initialized (Multi-Tenant Workspaces & PostgreSQL outbox ready).",
            )
        )

    db.commit()
