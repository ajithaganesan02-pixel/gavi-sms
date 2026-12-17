import React from 'react';

const STATUS_CLASS_MAP = {
  ONLINE: 'badge-success',
  CONNECTED: 'badge-success',
  READY: 'badge-success',
  READY_TO_SEND: 'badge-success',
  DELIVERED: 'badge-success',
  SENT: 'badge-info',
  LIVE_GATEWAY: 'badge-success',
  SANDBOX: 'badge-sandbox',
  FORCE_SANDBOX: 'badge-sandbox',
  AUTO_FALLBACK: 'badge-info',
  LIVE_ONLY: 'badge-warning',
  QUEUED: 'badge-warning',
  PROCESSING: 'badge-info',
  CONNECTING: 'badge-info',
  PENDING_PAIRING: 'badge-info',
  PENDING: 'badge-neutral',
  CONFIG_REQUIRED: 'badge-warning',
  FAILED: 'badge-danger',
  CONNECTION_FAILED: 'badge-danger',
  OFFLINE: 'badge-danger',
  TIMEOUT: 'badge-danger',
  AUTH_FAILED: 'badge-danger',
  CANCELLED: 'badge-neutral',
  ACTIVE: 'badge-success',
  REVOKED: 'badge-danger',
  COMPLETED: 'badge-success',
  PARTIAL: 'badge-warning',
  SUCCESS: 'badge-success',
  INFO: 'badge-info',
  WARN: 'badge-warning',
  WARNING: 'badge-warning',
  ERROR: 'badge-danger',
};

export function StatusBadge({ value, label }) {
  const key = String(value || 'UNKNOWN').toUpperCase();
  const cls = STATUS_CLASS_MAP[key] || 'badge-neutral';
  return <span className={`badge ${cls}`}>{label || key}</span>;
}
