import React, { useState } from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Cpu,
  RefreshCw,
  ShieldCheck,
  Smartphone,
  Wifi,
} from 'lucide-react';
import { StatusBadge } from '../StatusBadge';
import { formatRelativeOrTime } from './phoneSetupUtils';

export function ConnectionHealthBanner({
  diagnostics,
  testing,
  testResult,
  onTestConnection,
  onReconnect,
}) {
  const [showTechDetails, setShowTechDetails] = useState(false);

  const methodNames = {
    ANDROID_SIM: 'Android SIM Gateway',
    TELECOM_API: 'Telecom API / DLT',
    SANDBOX: 'Sandbox / Test Mode',
  };

  return (
    <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '0.9rem' }}>
      <div className="card-header" style={{ marginBottom: 0 }}>
        <div>
          <h2 className="card-title">
            <Activity size={18} color="#2563eb" />
            Connection Health
          </h2>
          <p className="card-subtitle">
            Active Method: <strong>{methodNames[diagnostics.method] || 'Android SIM'}</strong>
            {diagnostics.lastCheckedAt &&
              ` · Last checked ${formatRelativeOrTime(diagnostics.lastCheckedAt)}`}
          </p>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', flexWrap: 'wrap' }}>
          <StatusBadge value={diagnostics.overallKey} label={diagnostics.overallLabel} />
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={onTestConnection}
            disabled={testing}
          >
            <RefreshCw size={14} className={testing ? 'spin' : undefined} />
            {testing ? 'Testing Connection...' : 'Test Connection'}
          </button>
        </div>
      </div>

      <div className="ps-health-grid">
        <div className="ps-health-item">
          <div className="ps-health-label">Phone Status</div>
          <div className="ps-health-value">
            <Smartphone size={15} color="#2563eb" />
            <StatusBadge value={diagnostics.phoneStatusKey} label={diagnostics.phoneLabel} />
          </div>
          <div style={{ fontSize: '0.76rem', color: 'var(--text-secondary)' }}>
            {diagnostics.phoneDetail}
          </div>
        </div>

        <div className="ps-health-item">
          <div className="ps-health-label">SIM Availability</div>
          <div className="ps-health-value">
            <Cpu size={15} color="#059669" />
            <span style={{ fontSize: '0.86rem' }}>{diagnostics.simLabel}</span>
          </div>
        </div>

        <div className="ps-health-item">
          <div className="ps-health-label">Gateway Reachability</div>
          <div className="ps-health-value">
            <Wifi size={15} color="#2563eb" />
            <span style={{ fontSize: '0.86rem' }}>{diagnostics.gatewayLabel}</span>
          </div>
        </div>

        <div className="ps-health-item">
          <div className="ps-health-label">Dispatch Readiness</div>
          <div className="ps-health-value">
            <ShieldCheck size={15} color="#059669" />
            <StatusBadge value={diagnostics.overallKey} label={diagnostics.overallLabel} />
          </div>
        </div>
      </div>

      {testResult && (
        <div className={`alert ${testResult.ok ? 'alert-success' : 'alert-error'}`}>
          {testResult.ok ? <CheckCircle2 size={16} /> : <AlertTriangle size={16} />}
          <div style={{ flex: 1 }}>
            <strong>{testResult.title}</strong>
            {testResult.detail && (
              <div style={{ fontSize: '0.8rem', marginTop: '0.15rem' }}>{testResult.detail}</div>
            )}
          </div>
        </div>
      )}

      {diagnostics.issue && (
        <div
          className={`status-banner ${
            diagnostics.overallKey === 'CONNECTION_FAILED' ? 'danger' : 'offline'
          }`}
          style={{ alignItems: 'flex-start' }}
        >
          <div style={{ display: 'flex', gap: '0.65rem', flex: '1 1 320px' }}>
            <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem' }}>
              <strong style={{ fontSize: '0.9rem' }}>{diagnostics.issue.title}</strong>
              <span style={{ fontSize: '0.82rem' }}>{diagnostics.issue.whatFailed}</span>
              <span style={{ fontSize: '0.79rem', opacity: 0.9 }}>
                <strong>Why:</strong> {diagnostics.issue.whyFailed}
              </span>
              <span style={{ fontSize: '0.79rem', opacity: 0.95 }}>
                <strong>Next step:</strong> {diagnostics.issue.nextAction}
              </span>
            </div>
          </div>

          {onReconnect && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={onReconnect}
              disabled={testing}
            >
              <RefreshCw size={13} />
              Reconnect
            </button>
          )}
        </div>
      )}

      {(diagnostics.rawError || diagnostics.gatewayUrl || diagnostics.latencyMs !== null) && (
        <div>
          <button
            type="button"
            className="ps-disclosure-btn"
            onClick={() => setShowTechDetails((prev) => !prev)}
            aria-expanded={showTechDetails}
          >
            <span>Technical Details</span>
            {showTechDetails ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
          </button>

          {showTechDetails && (
            <div className="gateway-kv-grid" style={{ marginTop: '0.5rem', fontSize: '0.8rem' }}>
              <div className="gateway-kv-label">Gateway Endpoint</div>
              <div className="gateway-kv-value mono">{diagnostics.gatewayUrl || '—'}</div>

              <div className="gateway-kv-label">Latency</div>
              <div className="gateway-kv-value mono">
                {diagnostics.latencyMs !== null && diagnostics.latencyMs !== undefined
                  ? `${diagnostics.latencyMs} ms`
                  : '—'}
              </div>

              <div className="gateway-kv-label">Raw Diagnostic</div>
              <div className="gateway-kv-value mono">
                {diagnostics.rawError || 'No error reported'}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
