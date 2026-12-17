import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  Clock,
  Info,
  Pencil,
  RefreshCw,
  RotateCcw,
  Save,
  Send,
  Shield,
  Zap,
} from 'lucide-react';
import { extractApiError, rateLimitApi } from '../services/api';
import { ErrorState, LoadingState } from './EmptyState';
import { StatusBadge } from './StatusBadge';

function buildPolicyForm(data) {
  return {
    enabled: Boolean(data?.enabled ?? true),
    per_minute_limit: data?.per_minute_limit ?? 15,
    per_hour_limit: data?.per_hour_limit ?? 120,
    per_day_limit: data?.per_day_limit ?? 600,
    recipient_cooldown_seconds: data?.recipient_cooldown_seconds ?? 15,
    overflow_action: data?.overflow_action || 'QUEUE_DEFER',
  };
}

function isPolicyDirty(form, status) {
  if (!status) return false;
  const base = buildPolicyForm(status);
  return (
    Boolean(form.enabled) !== Boolean(base.enabled) ||
    Number(form.per_minute_limit) !== Number(base.per_minute_limit) ||
    Number(form.per_hour_limit) !== Number(base.per_hour_limit) ||
    Number(form.per_day_limit) !== Number(base.per_day_limit) ||
    Number(form.recipient_cooldown_seconds) !== Number(base.recipient_cooldown_seconds) ||
    String(form.overflow_action) !== String(base.overflow_action)
  );
}

function validatePolicyForm(form) {
  const errors = {};
  const perMin = Number(form.per_minute_limit);
  if (!Number.isInteger(perMin) || perMin < 1 || perMin > 5000) {
    errors.per_minute_limit = 'Enter a whole number between 1 and 5,000.';
  }
  const perHr = Number(form.per_hour_limit);
  if (!Number.isInteger(perHr) || perHr < 1 || perHr > 50000) {
    errors.per_hour_limit = 'Enter a whole number between 1 and 50,000.';
  }
  const perDay = Number(form.per_day_limit);
  if (!Number.isInteger(perDay) || perDay < 1 || perDay > 200000) {
    errors.per_day_limit = 'Enter a whole number between 1 and 200,000.';
  }
  const cooldown = Number(form.recipient_cooldown_seconds);
  if (!Number.isInteger(cooldown) || cooldown < 0 || cooldown > 86400) {
    errors.recipient_cooldown_seconds = 'Enter seconds between 0 and 86,400.';
  }
  return { errors, isValid: Object.keys(errors).length === 0 };
}

export function RateLimiterPanel({ pairedDevices = [], onUpdated }) {
  const [selectedDeviceId, setSelectedDeviceId] = useState('');
  const [status, setStatus] = useState(null);
  const [form, setForm] = useState(() => buildPolicyForm(null));
  const [fieldErrors, setFieldErrors] = useState({});
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const policyRef = useRef(null);
  const firstInputRef = useRef(null);

  const loadStatus = useCallback(
    async (silent = false) => {
      if (silent) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }
      setError('');
      try {
        const data = await rateLimitApi.getStatus(selectedDeviceId || null);
        setStatus(data);
        setForm(buildPolicyForm(data));
        setFieldErrors({});
      } catch (err) {
        console.error(err);
        setError(extractApiError(err, 'Failed to fetch sending limits'));
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [selectedDeviceId]
  );

  useEffect(() => {
    loadStatus(false);
  }, [loadStatus]);

  const dirty = useMemo(() => isPolicyDirty(form, status), [form, status]);

  const handleFieldChange = (key, value) => {
    setForm((prev) => ({ ...prev, [key]: value }));
    setSuccess('');
    setError('');
    setFieldErrors((prev) => {
      if (!prev[key]) return prev;
      const next = { ...prev };
      delete next[key];
      return next;
    });
  };

  const handleReset = () => {
    if (!status) return;
    setForm(buildPolicyForm(status));
    setFieldErrors({});
    setError('');
    setSuccess('');
  };

  const handleFocusSettings = () => {
    policyRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    setTimeout(() => {
      firstInputRef.current?.focus();
    }, 220);
  };

  const handleSave = async (e) => {
    e.preventDefault();
    if (saving || !dirty) return;

    const { errors, isValid } = validatePolicyForm(form);
    setFieldErrors(errors);
    if (!isValid) {
      setError('Please fix the highlighted sending limit values.');
      return;
    }

    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const updated = await rateLimitApi.updateConfig({
        device_id: selectedDeviceId || null,
        enabled: Boolean(form.enabled),
        per_minute_limit: Number(form.per_minute_limit),
        per_hour_limit: Number(form.per_hour_limit),
        per_day_limit: Number(form.per_day_limit),
        recipient_cooldown_seconds: Number(form.recipient_cooldown_seconds),
        overflow_action: form.overflow_action,
      });
      setStatus(updated);
      setForm(buildPolicyForm(updated));
      if (!selectedDeviceId) {
        onUpdated?.(updated);
      }
      setSuccess('Sending limits saved.');
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to save sending limits'));
    } finally {
      setSaving(false);
    }
  };

  if (loading && !status) {
    return <LoadingState message="Loading Sending Limits..." />;
  }

  const effectiveDailyDisplay = status
    ? Math.min(Number(status.per_day_limit || 0), Number(status.plan_max_daily_sms || 0)) ||
      Number(status.per_day_limit || 0)
    : Number(form.per_day_limit || 0);

  const summaryCards = [
    {
      label: 'Daily Limit',
      value: `${effectiveDailyDisplay.toLocaleString()} / Day`,
      used: status?.used_last_day ?? 0,
      cap: effectiveDailyDisplay,
      foot: `${status?.used_last_day ?? 0} used today · ${(
        status?.remaining_plan_daily ?? effectiveDailyDisplay
      ).toLocaleString()} left`,
      icon: Send,
    },
    {
      label: 'Per Minute',
      value: `${Number(status?.per_minute_limit ?? form.per_minute_limit).toLocaleString()} / Min`,
      used: status?.used_last_minute ?? 0,
      cap: Number(status?.per_minute_limit ?? form.per_minute_limit),
      foot: `${status?.used_last_minute ?? 0} used in last minute`,
      icon: Clock,
    },
    {
      label: 'Monthly Limit',
      value: `${Number(status?.plan_max_monthly_sms ?? 0).toLocaleString()} / Month`,
      used: status?.used_last_month ?? 0,
      cap: Number(status?.plan_max_monthly_sms ?? 0),
      foot: `${(status?.used_last_month ?? 0).toLocaleString()} used · ${(
        status?.remaining_plan_monthly ?? 0
      ).toLocaleString()} left (${status?.plan_name || 'PLAN'})`,
      icon: Calendar,
    },
  ];

  const isThrottled = Boolean(status?.is_throttled);
  const isProtectionOn = Boolean(form.enabled);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.1rem' }}>
      {/* Clean Page Header */}
      <div
        className="card"
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: '1rem',
          flexWrap: 'wrap',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.85rem' }}>
          <div className="sl-hero-icon">
            <Zap size={20} />
          </div>
          <div>
            <h2 className="card-title" style={{ fontSize: '1.15rem' }}>
              Sending Limits
            </h2>
            <p className="card-subtitle">
              Control SMS speed and prevent carrier blocking or overuse
            </p>
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem', flexWrap: 'wrap' }}>
          <StatusBadge
            value={!isProtectionOn ? 'WARNING' : isThrottled ? 'WARN' : 'ACTIVE'}
            label={!isProtectionOn ? 'Paused' : isThrottled ? 'Limit Reached' : 'Within Quota'}
          />
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => loadStatus(true)}
            disabled={refreshing}
          >
            <RefreshCw size={14} className={refreshing ? 'spin' : undefined} />
            {refreshing ? 'Refreshing...' : 'Refresh'}
          </button>
        </div>
      </div>

      {/* Protection Status Banner */}
      <div className={`status-banner ${!isProtectionOn || isThrottled ? 'offline' : 'online'}`}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.7rem' }}>
          {!isProtectionOn || isThrottled ? (
            <AlertTriangle size={20} />
          ) : (
            <CheckCircle2 size={20} />
          )}
          <div>
            <div style={{ fontWeight: 700, fontSize: '0.94rem' }}>
              {!isProtectionOn
                ? 'Rate Limiting Paused'
                : isThrottled
                  ? 'Sending Speed Limit Reached'
                  : 'Rate Limiting Active'}
            </div>
            <div style={{ fontSize: '0.82rem', opacity: 0.92 }}>
              {!isProtectionOn
                ? 'Turn on protection below to avoid carrier spam blocks.'
                : isThrottled
                  ? `Temporarily throttled — next window opens in ${status?.retry_after_seconds || 1}s.`
                  : 'Your SMS sending is protected with smart limits.'}
            </div>
          </div>
        </div>

        <button type="button" className="btn btn-secondary btn-sm" onClick={handleFocusSettings}>
          <Pencil size={13} />
          Edit Settings
        </button>
      </div>

      {error && <ErrorState error={error} onRetry={() => loadStatus(true)} />}
      {success && (
        <div className="alert alert-success" role="status">
          <CheckCircle2 size={16} />
          <span>{success}</span>
        </div>
      )}

      {/* 3 Clean Summary Metric Cards */}
      <div className="sl-summary-grid">
        {summaryCards.map((card) => {
          const Icon = card.icon;
          const pct = card.cap > 0 ? Math.min(100, Math.round((card.used / card.cap) * 100)) : 0;
          return (
            <div key={card.label} className="sl-summary-card">
              <div className="sl-summary-icon">
                <Icon size={17} />
              </div>
              <div className="sl-summary-value">{card.value}</div>
              <div className="sl-summary-label">{card.label}</div>
              <div className="progress-track" style={{ width: '100%', marginTop: '0.2rem' }}>
                <div
                  className={`progress-fill ${pct >= 85 ? 'warn' : ''}`}
                  style={{ width: `${pct}%` }}
                />
              </div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{card.foot}</div>
            </div>
          );
        })}
      </div>

      {/* Sliding-Window Policy Card */}
      <div ref={policyRef} className="card">
        <div className="card-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
            <div
              className="inbox-avatar"
              style={{ background: '#eff6ff', color: '#2563eb', width: '36px', height: '36px' }}
            >
              <Shield size={18} />
            </div>
            <div>
              <h3 className="card-title">Sliding-Window Policy</h3>
              <p className="card-subtitle">
                Uses smart quota control to prevent spam and ensure fair usage.
              </p>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
            {pairedDevices.length > 0 && (
              <select
                className="select"
                style={{ width: '210px' }}
                value={selectedDeviceId}
                onChange={(e) => setSelectedDeviceId(e.target.value)}
                aria-label="Rate limit scope"
              >
                <option value="">Workspace Default</option>
                {pairedDevices.map((d) => (
                  <option key={d.device_id} value={d.device_id}>
                    Phone: {d.device_name}
                  </option>
                ))}
              </select>
            )}

            <label className="checkbox-row" style={{ margin: 0, fontWeight: 600 }}>
              <input
                type="checkbox"
                checked={form.enabled}
                onChange={(e) => handleFieldChange('enabled', e.target.checked)}
              />
              <span>Enable Protection</span>
            </label>
          </div>
        </div>

        <form onSubmit={handleSave} className="form-grid" noValidate>
          <div className="form-group">
            <label className="form-label" htmlFor="rl-min">
              Max SMS / Minute
            </label>
            <input
              ref={firstInputRef}
              id="rl-min"
              className="input"
              type="number"
              min={1}
              max={5000}
              value={form.per_minute_limit}
              onChange={(e) => handleFieldChange('per_minute_limit', e.target.value)}
            />
            {fieldErrors.per_minute_limit && (
              <div className="ps-field-error">{fieldErrors.per_minute_limit}</div>
            )}
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="rl-hr">
              Max SMS / Hour
            </label>
            <input
              id="rl-hr"
              className="input"
              type="number"
              min={1}
              max={50000}
              value={form.per_hour_limit}
              onChange={(e) => handleFieldChange('per_hour_limit', e.target.value)}
            />
            {fieldErrors.per_hour_limit && (
              <div className="ps-field-error">{fieldErrors.per_hour_limit}</div>
            )}
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="rl-day">
              Max SMS / Day
            </label>
            <input
              id="rl-day"
              className="input"
              type="number"
              min={1}
              max={200000}
              value={form.per_day_limit}
              onChange={(e) => handleFieldChange('per_day_limit', e.target.value)}
            />
            {status?.plan_max_daily_sms ? (
              <span style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>
                Workspace plan ceiling: {status.plan_max_daily_sms.toLocaleString()} SMS/day
              </span>
            ) : null}
            {fieldErrors.per_day_limit && (
              <div className="ps-field-error">{fieldErrors.per_day_limit}</div>
            )}
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="rl-cool">
              Per-Recipient Cooldown
            </label>
            <div className="sl-input-unit-wrap">
              <input
                id="rl-cool"
                className="input"
                type="number"
                min={0}
                max={86400}
                value={form.recipient_cooldown_seconds}
                onChange={(e) => handleFieldChange('recipient_cooldown_seconds', e.target.value)}
              />
              <span className="sl-input-unit">sec</span>
            </div>
            {fieldErrors.recipient_cooldown_seconds && (
              <div className="ps-field-error">{fieldErrors.recipient_cooldown_seconds}</div>
            )}
          </div>

          <div className="form-group full">
            <label className="form-label" htmlFor="rl-action">
              Action When Quota Exceeded
            </label>
            <select
              id="rl-action"
              className="select"
              value={form.overflow_action}
              onChange={(e) => handleFieldChange('overflow_action', e.target.value)}
            >
              <option value="QUEUE_DEFER">Queue and dispatch later</option>
              <option value="REJECT">Reject new requests immediately</option>
            </select>
          </div>

          <div className="form-group full">
            <div className={`sl-info-box ${form.overflow_action === 'REJECT' ? 'warn' : ''}`}>
              <Info size={16} style={{ flexShrink: 0, marginTop: '2px' }} />
              <span>
                {form.overflow_action === 'REJECT'
                  ? 'Requests above the limit will be rejected right away (HTTP 429) until the quota window resets.'
                  : 'Your requests will be queued if the limit is reached and sent automatically when the quota resets.'}
              </span>
            </div>
          </div>

          <div
            className="form-group full"
            style={{
              flexDirection: 'row',
              justifyContent: 'space-between',
              alignItems: 'center',
              gap: '0.75rem',
              flexWrap: 'wrap',
              paddingTop: '0.35rem',
              borderTop: '1px solid var(--border-color)',
            }}
          >
            <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
              {dirty ? 'You have unsaved policy changes.' : 'Policy is up to date.'}
            </span>
            <div style={{ display: 'flex', gap: '0.5rem' }}>
              {dirty && (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={handleReset}
                  disabled={saving}
                >
                  <RotateCcw size={14} />
                  Discard
                </button>
              )}
              <button type="submit" className="btn btn-primary" disabled={!dirty || saving}>
                <Save size={15} />
                {saving ? 'Saving...' : 'Save Changes'}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
