import React, { useState } from 'react';
import { ChevronDown, ChevronUp, Eye, EyeOff, FlaskConical, Smartphone } from 'lucide-react';
import {
  classifyPairedDevices,
  getAvailableSimOptions,
  isPlaceholderGatewayUrl,
} from './phoneSetupUtils';

export function StepEssentialConfig({
  selectedMethod,
  form,
  config,
  errors = {},
  pairedDevices = [],
  deviceSims = null,
  onChangeField,
  onSwitchToConnect,
}) {
  const [showApiKey, setShowApiKey] = useState(false);
  const [showDltOptional, setShowDltOptional] = useState(
    Boolean(form.telecom_dlt_entity_id.trim() || form.telecom_dlt_template_id.trim())
  );

  const simOptions = getAvailableSimOptions(pairedDevices, deviceSims);
  const { primary, online } = classifyPairedDevices(pairedDevices);
  const hasCustomLanBridge = !isPlaceholderGatewayUrl(form.gateway_url);

  return (
    <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
        <span className="ps-step-badge">3</span>
        <div>
          <h3 className="card-title">Essential Configuration</h3>
          <p className="card-subtitle">
            {selectedMethod === 'ANDROID_SIM' && 'Choose which phone and SIM card sends your SMS.'}
            {selectedMethod === 'TELECOM_API' &&
              'Enter your telecom provider credentials and approved Sender ID.'}
            {selectedMethod === 'SANDBOX' &&
              'Test campaigns safely without sending real carrier SMS.'}
          </p>
        </div>
      </div>

      {selectedMethod === 'ANDROID_SIM' && (
        <div className="form-grid">
          <div className="form-group">
            <label className="form-label">Active Phone / Gateway</label>
            <div
              style={{
                padding: '0.6rem 0.78rem',
                borderRadius: 'var(--radius-sm)',
                border: '1px solid var(--border-color)',
                background: 'var(--bg-subtle)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: '0.5rem',
                fontSize: '0.84rem',
              }}
            >
              <span style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                <Smartphone size={15} color="#2563eb" />
                {online.length > 0
                  ? `${online[0].device_name} (Cloud Sync)`
                  : primary
                    ? `${primary.device_name} (Offline)`
                    : hasCustomLanBridge
                      ? `${form.gateway_name || 'Local Wi-Fi Bridge'}`
                      : 'No phone paired yet'}
              </span>
              {!primary && onSwitchToConnect && (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={onSwitchToConnect}
                >
                  Connect Phone
                </button>
              )}
            </div>
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="ps-sim-select">
              Default SIM Slot
            </label>
            <select
              id="ps-sim-select"
              className="select"
              value={form.sim_number}
              onChange={(e) => onChangeField('sim_number', Number(e.target.value))}
            >
              {simOptions.map((opt) => (
                <option key={opt.slot} value={opt.slot}>
                  SIM {opt.slot}
                  {opt.carrier ? ` — ${opt.carrier}` : opt.detected ? ' — Active' : ''}
                </option>
              ))}
            </select>
            {errors.sim_number && <div className="ps-field-error">{errors.sim_number}</div>}
          </div>

          <div className="form-group full">
            <label className="checkbox-row">
              <input
                type="checkbox"
                checked={form.is_enabled}
                onChange={(e) => onChangeField('is_enabled', e.target.checked)}
              />
              <span>Enable SMS sending (uncheck to pause outgoing messages in queue)</span>
            </label>
          </div>
        </div>
      )}

      {selectedMethod === 'TELECOM_API' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <div className="form-grid">
            <div className="form-group">
              <label className="form-label" htmlFor="ps-dlt-provider">
                Provider Name
              </label>
              <input
                id="ps-dlt-provider"
                className="input"
                placeholder="e.g. MSG91, Fast2SMS, Custom DLT HTTP"
                value={form.telecom_provider_name}
                onChange={(e) => onChangeField('telecom_provider_name', e.target.value)}
              />
              {errors.telecom_provider_name && (
                <div className="ps-field-error">{errors.telecom_provider_name}</div>
              )}
            </div>

            <div className="form-group">
              <label className="form-label" htmlFor="ps-dlt-sender">
                Approved Sender ID
              </label>
              <input
                id="ps-dlt-sender"
                className="input mono"
                placeholder="e.g. GAVISM"
                value={form.telecom_sender_id}
                onChange={(e) => onChangeField('telecom_sender_id', e.target.value)}
              />
              {errors.telecom_sender_id && (
                <div className="ps-field-error">{errors.telecom_sender_id}</div>
              )}
            </div>

            <div className="form-group">
              <label className="form-label" htmlFor="ps-dlt-url">
                API Endpoint URL
              </label>
              <input
                id="ps-dlt-url"
                className="input mono"
                placeholder="https://api.provider.com/v1/sms/send"
                value={form.telecom_api_url}
                onChange={(e) => onChangeField('telecom_api_url', e.target.value)}
              />
              {errors.telecom_api_url && (
                <div className="ps-field-error">{errors.telecom_api_url}</div>
              )}
            </div>

            <div className="form-group">
              <label className="form-label" htmlFor="ps-dlt-key">
                API Key / Credential{' '}
                {config?.has_telecom_api_key && !form.telecom_api_key
                  ? '(Saved — leave blank to keep)'
                  : ''}
              </label>
              <div className="ps-input-secret-wrap">
                <input
                  id="ps-dlt-key"
                  className="input mono"
                  type={showApiKey ? 'text' : 'password'}
                  placeholder={
                    config?.has_telecom_api_key ? '••••••••••••' : 'Enter API Key or Token'
                  }
                  value={form.telecom_api_key}
                  onChange={(e) => onChangeField('telecom_api_key', e.target.value)}
                  autoComplete="new-password"
                />
                <button
                  type="button"
                  className="ps-secret-toggle"
                  onClick={() => setShowApiKey((prev) => !prev)}
                  aria-label={showApiKey ? 'Hide API key' : 'Show typed API key'}
                >
                  {showApiKey ? <EyeOff size={15} /> : <Eye size={15} />}
                </button>
              </div>
              {errors.telecom_api_key && (
                <div className="ps-field-error">{errors.telecom_api_key}</div>
              )}
            </div>
          </div>

          <div>
            <button
              type="button"
              className="ps-disclosure-btn"
              onClick={() => setShowDltOptional((prev) => !prev)}
              aria-expanded={showDltOptional}
            >
              <span>DLT Compliance IDs (Optional)</span>
              {showDltOptional ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
            </button>

            {showDltOptional && (
              <div className="form-grid" style={{ marginTop: '0.75rem' }}>
                <div className="form-group">
                  <label className="form-label" htmlFor="ps-dlt-entity">
                    DLT Entity / PE ID
                  </label>
                  <input
                    id="ps-dlt-entity"
                    className="input mono"
                    placeholder="Optional DLT Entity ID"
                    value={form.telecom_dlt_entity_id}
                    onChange={(e) => onChangeField('telecom_dlt_entity_id', e.target.value)}
                  />
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="ps-dlt-template">
                    Default DLT Template ID
                  </label>
                  <input
                    id="ps-dlt-template"
                    className="input mono"
                    placeholder="Optional default DLT Template ID"
                    value={form.telecom_dlt_template_id}
                    onChange={(e) => onChangeField('telecom_dlt_template_id', e.target.value)}
                  />
                </div>
              </div>
            )}
          </div>

          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={form.is_enabled}
              onChange={(e) => onChangeField('is_enabled', e.target.checked)}
            />
            <span>Enable SMS sending for this workspace</span>
          </label>
        </div>
      )}

      {selectedMethod === 'SANDBOX' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
          <div className="status-banner sandbox">
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
              <FlaskConical size={18} />
              <span style={{ fontSize: '0.84rem' }}>
                <strong>Test Mode Active:</strong> Outgoing SMS stay inside the GaviSMS simulator
                and never consume carrier balance.
              </span>
            </div>
          </div>

          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={form.mode === 'FORCE_SANDBOX'}
              onChange={(e) =>
                onChangeField('mode', e.target.checked ? 'FORCE_SANDBOX' : 'LIVE_ONLY')
              }
            />
            <span>Enable Sandbox Test Mode for all outgoing messages</span>
          </label>

          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={form.sandbox_auto_deliver}
              onChange={(e) => onChangeField('sandbox_auto_deliver', e.target.checked)}
            />
            <span>
              Automatically mark test messages as Delivered (uncheck to leave Sent for webhook
              testing)
            </span>
          </label>
        </div>
      )}
    </div>
  );
}
