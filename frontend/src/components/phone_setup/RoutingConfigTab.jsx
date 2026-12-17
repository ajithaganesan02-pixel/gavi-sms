import React, { useState } from 'react';
import { ChevronDown, ChevronUp, GitBranch, ShieldCheck } from 'lucide-react';
import { StatusBadge } from '../StatusBadge';
import { canUseTelecomDlt } from './phoneSetupUtils';

export function RoutingConfigTab({
  form,
  diagnostics,
  errors = {},
  user,
  onChangeField,
  onNavigate,
}) {
  const [showAdvancedRouting, setShowAdvancedRouting] = useState(false);
  const telecomAllowed = canUseTelecomDlt(user);

  const methodTitleMap = {
    ANDROID_SIM: 'Android SIM Gateway',
    TELECOM_API: 'Telecom API / DLT',
    SANDBOX: 'Sandbox / Test Mode',
  };

  const defaultRouteLabels = {
    ANDROID_SIM: 'Connected Android SIM',
    AUTO_OVERFLOW_DLT: 'Android SIM → Overflow to Telecom API',
    TELECOM_DLT: 'Telecom API / DLT Only',
  };

  const fallbackLabels = {
    LIVE_ONLY: 'Wait & Retry when Phone Offline',
    AUTO_FALLBACK: 'Switch to Sandbox if Phone Offline',
    FORCE_SANDBOX: 'Always Use Sandbox Test Mode',
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
        <div className="card-header" style={{ marginBottom: 0 }}>
          <div>
            <h3 className="card-title">
              <GitBranch size={18} color="#2563eb" />
              Message Routing Overview
            </h3>
            <p className="card-subtitle">
              Control the default delivery path and what happens when your primary route is busy or
              offline.
            </p>
          </div>
          <StatusBadge value={diagnostics.overallKey} label={diagnostics.overallLabel} />
        </div>

        <div className="ps-health-grid">
          <div className="ps-health-item">
            <div className="ps-health-label">Active Sending Method</div>
            <div className="ps-health-value">{methodTitleMap[diagnostics.method]}</div>
          </div>

          <div className="ps-health-item">
            <div className="ps-health-label">Default Route</div>
            <div className="ps-health-value" style={{ fontSize: '0.84rem' }}>
              {form.mode === 'FORCE_SANDBOX'
                ? 'Sandbox Simulator'
                : defaultRouteLabels[form.dispatch_channel] || form.dispatch_channel}
            </div>
          </div>

          <div className="ps-health-item">
            <div className="ps-health-label">Fallback Behavior</div>
            <div className="ps-health-value" style={{ fontSize: '0.84rem' }}>
              {fallbackLabels[form.mode] || form.mode}
            </div>
          </div>

          <div className="ps-health-item">
            <div className="ps-health-label">Route Health</div>
            <div className="ps-health-value">
              <ShieldCheck size={15} color="#059669" />
              <StatusBadge value={diagnostics.overallKey} label={diagnostics.overallLabel} />
            </div>
          </div>
        </div>

        <div className="form-grid">
          <div className="form-group">
            <label className="form-label" htmlFor="ps-route-channel">
              Default Route
            </label>
            <select
              id="ps-route-channel"
              className="select"
              value={form.dispatch_channel}
              onChange={(e) => onChangeField('dispatch_channel', e.target.value)}
            >
              <option value="ANDROID_SIM">
                Android SIM — Send directly from your connected phone
              </option>
              <option value="AUTO_OVERFLOW_DLT" disabled={!telecomAllowed}>
                Smart Overflow — Use Android SIM first, overflow extra volume to Telecom API
                {!telecomAllowed ? ' (Locked by Plan)' : ''}
              </option>
              <option value="TELECOM_DLT" disabled={!telecomAllowed}>
                Telecom API Only — Send all SMS via configured Telecom / DLT provider
                {!telecomAllowed ? ' (Locked by Plan)' : ''}
              </option>
            </select>
            <span style={{ fontSize: '0.76rem', color: 'var(--text-secondary)' }}>
              Smart Overflow sends daily messages free through your SIM and routes excess burst
              traffic to Telecom API.
            </span>
            {errors.dispatch_channel && (
              <div className="ps-field-error">{errors.dispatch_channel}</div>
            )}
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="ps-route-fallback">
              Offline Fallback Behavior
            </label>
            <select
              id="ps-route-fallback"
              className="select"
              value={form.mode}
              onChange={(e) => onChangeField('mode', e.target.value)}
            >
              <option value="LIVE_ONLY">
                Keep in Queue &amp; Wait (Recommended for real campaigns)
              </option>
              <option value="AUTO_FALLBACK">Auto-Fallback to Sandbox if phone is offline</option>
              <option value="FORCE_SANDBOX">
                Always Send to Sandbox (Never send real carrier SMS)
              </option>
            </select>
            <span style={{ fontSize: '0.76rem', color: 'var(--text-secondary)' }}>
              When set to Wait, queued SMS automatically deliver as soon as your phone reconnects.
            </span>
          </div>
        </div>

        <div>
          <button
            type="button"
            className="ps-disclosure-btn"
            onClick={() => setShowAdvancedRouting((prev) => !prev)}
            aria-expanded={showAdvancedRouting}
          >
            <span>Advanced Routing Options</span>
            {showAdvancedRouting ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
          </button>

          {showAdvancedRouting && (
            <div
              style={{
                marginTop: '0.75rem',
                padding: '0.95rem',
                borderRadius: '10px',
                background: 'var(--bg-subtle)',
                border: '1px solid var(--border-color)',
                display: 'flex',
                flexDirection: 'column',
                gap: '0.6rem',
                fontSize: '0.82rem',
                color: 'var(--text-secondary)',
              }}
            >
              <div>
                <strong>1. Cloud Sync Priority:</strong> When a paired Android phone is online,
                GaviSMS delivers jobs over Cloud Sync first before falling back to any configured
                Local Network IP Bridge.
              </div>
              <div>
                <strong>2. Smart Overflow Trigger:</strong> In Smart Overflow mode, messages defer
                to your Telecom API URL automatically whenever your per-SIM sliding-window rate
                limit is reached and your Telecom API URL is configured.
              </div>
              <div>
                <strong>3. Plan Quota Guard:</strong> Workspace daily and monthly plan limits always
                protect outbound dispatches across both Android SIM and Telecom channels.
              </div>
              {onNavigate && (
                <div>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => onNavigate('ratelimit')}
                  >
                    Open Sending Limits Policy →
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
