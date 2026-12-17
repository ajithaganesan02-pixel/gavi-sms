"""Aggregate API v1 router."""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    api_keys,
    auth,
    bulk,
    contact_imports,
    contacts,
    devices,
    gateway,
    inbox,
    logs,
    rate_limit,
    sms,
    webhooks,
    workspaces,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(workspaces.router)
api_router.include_router(contact_imports.router)
api_router.include_router(contacts.router)
api_router.include_router(devices.router)
api_router.include_router(gateway.router)
api_router.include_router(sms.router)
api_router.include_router(inbox.router)
api_router.include_router(bulk.router)
api_router.include_router(rate_limit.router)
api_router.include_router(api_keys.router)
api_router.include_router(logs.router)
api_router.include_router(webhooks.router)
