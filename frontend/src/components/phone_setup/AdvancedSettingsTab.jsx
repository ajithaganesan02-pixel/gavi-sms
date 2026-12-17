import React, { useState } from 'react';
import {
  Cpu,
  Eye,
  EyeOff,
  FlaskConical,
  KeyRound,
  Network,
  RefreshCw,
  Sliders,
} from 'lucide-react';
import { extractApiError, gatewayApi } from '../../services/api';

export function AdvancedSettingsTab({
  form,
  config,
  errors = {},
  pairedDevicesCount = 0,
  onChangeField,
  onRotatedConfig,
  onNavigate,
}) {
  const [showBridgePass, setShowBridgePass] = useState(false);
  const [showServicePass, setShowServicePass] = useState(false);
  const [rotating, setRotating] = useState(false);
  const [rotateError, setRotateError] = useState('');
  const [rotateSuccess, setRotateSuccess] = useState('');

  const handleRotateServiceCreds = async () => {
    setRotating(true);
    setRotateError('');
    setRotateSuccess('');
    try {
      const updated = await gatewayApi.rotateServiceCredentials();
      onRotatedConfig?.(updated);
      setRotateSuccess('Service API password rotated and saved.');
    } catch (err) {
      console.error(err);
      setRotateError(extractApiError(err, 'Failed to rotate service password'));
    } finally {
      setRotating(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.1rem' }}>
      {/* Group 1: Local Network Bridge & Gateway Auth */}
      <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
        <div>
          <h3 className="card-title">
            <Network size={18} color="#2563eb" />
            Local Network Gateway &amp; HTTP Timeout
          </h3>
          <p className="card-subtitle">
            Optional settings for connecting to an Android phone over local Wi-Fi IP instead of
            Cloud Sync.
          </p>
        </div>

        <div className="form-grid">
          <div className="form-group">
            <label className="form-label" htmlFor="adv-gw-name">
              Gateway Label
            </label>
            <input
              id="adv-gw-name"
              className="input"
              value={form.gateway_name}
              onChange={(e) => onChangeField('gateway_name', e.target.value)}
            />
            {errors.gateway_name && <div className="ps-field-error">{errors.gateway_name}</div>}
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="adv-gw-url">
              Android Phone Base URL (http://ip:8080)
            </label>
            <input
              id="adv-gw-url"
              className="input mono"
              placeholder="http://192.168.1.100:8080"
              value={form.gateway_url}
              onChange={(e) => onChangeField('gateway_url', e.target.value)}
            />
            {errors.gateway_url && <div className="ps-field-error">{errors.gateway_url}</div>}
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="adv-gw-user">
              Gateway Basic Auth Username
            </label>
            <input
              id="adv-gw-user"
              className="input mono"
              value={form.username}
              onChange={(e) => onChangeField('username', e.target.value)}
            />
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="adv-gw-pass">
              Gateway Basic Auth Password{' '}
              {config?.has_password && !form.password ? '(Saved — leave blank to keep)' : ''}
            </label>
            <div className="ps-input-secret-wrap">
              <input
                id="adv-gw-pass"
                className="input mono"
                type={showBridgePass ? 'text' : 'password'}
                placeholder={config?.has_password ? '••••••••' : 'Enter phone app password'}
                value={form.password}
                onChange={(e) => onChangeField('password', e.target.value)}
                autoComplete="new-password"
              />
              <button
                type="button"
                className="ps-secret-toggle"
                onClick={() => setShowBridgePass((prev) => !prev)}
                aria-label={showBridgePass ? 'Hide password' : 'Show password'}
              >
                {showBridgePass ? <EyeOff size={15} /> : <Eye size={15} />}
              </button>
            </div>
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="adv-gw-timeout">
              HTTP Timeout (seconds)
            </label>
            <input
              id="adv-gw-timeout"
              className="input"
              type="number"
              min={1}
              max={60}
              step="0.5"
              value={form.timeout_seconds}
              onChange={(e) => onChangeField('timeout_seconds', e.target.value)}
            />
            {errors.timeout_seconds && (
              <div className="ps-field-error">{errors.timeout_seconds}</div>
            )}
          </div>
        </div>
      </div>

      {/* Group 2: Dispatch Engine & Service API Authentication */}
      <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
        <div>
          <h3 className="card-title">
            <Sliders size={18} color="#2563eb" />
            Dispatch Mode &amp; Background Worker
          </h3>
          <p className="card-subtitle">
            Control low-level dispatch behavior, Cloud API compatibility, and workspace service
            credentials.
          </p>
        </div>

        {rotateError && (
          <div className="alert alert-error">
            <span>{rotateError}</span>
          </div>
        )}
        {rotateSuccess && (
          <div className="alert alert-success">
            <span>{rotateSuccess}</span>
          </div>
        )}

        <div className="form-grid">
          <div className="form-group">
            <label className="form-label" htmlFor="adv-mode">
              Dispatch Mode
            </label>
            <select
              id="adv-mode"
              className="select"
              value={form.mode}
              onChange={(e) => onChangeField('mode', e.target.value)}
            >
              <option value="LIVE_ONLY">LIVE_ONLY — Real gateway only (queue if offline)</option>
              <option value="AUTO_FALLBACK">
                AUTO_FALLBACK — Try real gateway, fall back to Sandbox
              </option>
              <option value="FORCE_SANDBOX">FORCE_SANDBOX — Sandbox Simulator only</option>
            </select>
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="adv-svc-user">
              Service API Username
            </label>
            <input
              id="adv-svc-user"
              className="input mono"
              value={form.service_username}
              onChange={(e) => onChangeField('service_username', e.target.value)}
            />
            {errors.service_username && (
              <div className="ps-field-error">{errors.service_username}</div>
            )}
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="adv-svc-pass">
              Service API Password
            </label>
            <div style={{ display: 'flex', gap: '0.5rem' }}>
              <div className="ps-input-secret-wrap" style={{ flex: 1 }}>
                <input
                  id="adv-svc-pass"
                  className="input mono"
                  type={showServicePass ? 'text' : 'password'}
                  value={form.service_password}
                  onChange={(e) => onChangeField('service_password', e.target.value)}
                  autoComplete="new-password"
                />
                <button
                  type="button"
                  className="ps-secret-toggle"
                  onClick={() => setShowServicePass((prev) => !prev)}
                  aria-label={showServicePass ? 'Hide service password' : 'Show service password'}
                >
                  {showServicePass ? <EyeOff size={15} /> : <Eye size={15} />}
                </button>
              </div>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={handleRotateServiceCreds}
                disabled={rotating}
              >
                <KeyRound size={13} />
                {rotating ? 'Rotating...' : 'Rotate'}
              </button>
            </div>
            {errors.service_password && (
              <div className="ps-field-error">{errors.service_password}</div>
            )}
          </div>

          <div className="form-group" style={{ justifyContent: 'center', gap: '0.5rem' }}>
            <label className="checkbox-row">
              <input
                type="checkbox"
                checked={form.cloud_api_enabled}
                onChange={(e) => onChangeField('cloud_api_enabled', e.target.checked)}
              />
              <span>Enable External Cloud / 3rd-Party Drop-in API</span>
            </label>
            <label className="checkbox-row">
              <input
                type="checkbox"
                checked={form.auto_start_worker}
                onChange={(e) => onChangeField('auto_start_worker', e.target.checked)}
              />
              <span>Auto-process queued SMS with background worker</span>
            </label>
          </div>
        </div>
      </div>

      {/* Group 3: Sandbox Latency & Failure Simulation */}
      <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
        <div>
          <h3 className="card-title">
            <FlaskConical size={18} color="#7c3aed" />
            Sandbox Latency &amp; Failure Simulation
          </h3>
          <p className="card-subtitle">
            Fine-tune simulated response timing and webhook behavior when testing in Sandbox mode.
          </p>
        </div>

        <div className="form-grid">
          <div className="form-group">
            <label className="form-label" htmlFor="adv-sb-latency">
              Simulated Latency (ms)
            </label>
            <input
              id="adv-sb-latency"
              className="input"
              type="number"
              min={0}
              max={5000}
              value={form.sandbox_latency_ms}
              onChange={(e) => onChangeField('sandbox_latency_ms', e.target.value)}
            />
            {errors.sandbox_latency_ms && (
              <div className="ps-field-error">{errors.sandbox_latency_ms}</div>
            )}
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="adv-sb-fail">
              Simulated Failure Rate (0.0 – 1.0)
            </label>
            <input
              id="adv-sb-fail"
              className="input"
              type="number"
              min={0}
              max={1}
              step="0.05"
              value={form.sandbox_failure_rate}
              onChange={(e) => onChangeField('sandbox_failure_rate', e.target.value)}
            />
            {errors.sandbox_failure_rate && (
              <div className="ps-field-error">{errors.sandbox_failure_rate}</div>
            )}
          </div>

          <div className="form-group full">
            <label className="checkbox-row">
              <input
                type="checkbox"
                checked={form.sandbox_auto_deliver}
                onChange={(e) => onChangeField('sandbox_auto_deliver', e.target.checked)}
              />
              <span>
                Auto-mark Sandbox SMS as DELIVERED (uncheck to stay SENT for manual webhook testing)
              </span>
            </label>
          </div>
        </div>
      </div>

      {/* Group 4: High-Volume Dispatch, Retry Policy & Load Balancing */}
      <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
        <div>
          <h3 className="card-title">
            <Cpu size={18} color="#059669" />
            High-Volume Dispatch, Retries &amp; Load Balancing
          </h3>
          <p className="card-subtitle">
            Operational behavior enforced automatically by the queue worker and campaign scheduler.
          </p>
        </div>

        <div className="gateway-kv-grid">
          <div className="gateway-kv-label">Automatic Retries</div>
          <div className="gateway-kv-value">
            Up to 3 retries with exponential backoff (5s → 10s → 20s) on temporary carrier/network
            failures.
          </div>

          <div className="gateway-kv-label">Load Balancing</div>
          <div className="gateway-kv-value">
            <span>
              Round-robin distribution across {pairedDevicesCount} paired device
              {pairedDevicesCount === 1 ? '' : 's'} &amp; SIM slots when enabled per campaign.
            </span>
          </div>

          <div className="gateway-kv-label">High-Volume Mode</div>
          <div className="gateway-kv-value">
            <span>
              Controlled by Active Route (<strong>{form.dispatch_channel}</strong>) &amp; workspace
              Sending Limits.
            </span>
          </div>
        </div>

        {onNavigate && (
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => onNavigate('bulk')}
            >
              <RefreshCw size={13} />
              Configure Campaign Load Balancing
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => onNavigate('ratelimit')}
            >
              Open Sending Limits
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
