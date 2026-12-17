import React from 'react';
import { Check, FlaskConical, Globe, Lock, Smartphone } from 'lucide-react';
import { StatusBadge } from '../StatusBadge';
import { canUseTelecomDlt } from './phoneSetupUtils';

export function StepChooseMethod({
  selectedMethod,
  onSelectMethod,
  diagnostics,
  form,
  config,
  user,
}) {
  const telecomAllowed = canUseTelecomDlt(user);
  const telecomReady =
    Boolean(form.telecom_api_url.trim()) &&
    Boolean(form.telecom_sender_id.trim()) &&
    (Boolean(form.telecom_api_key.trim()) || Boolean(config?.has_telecom_api_key));

  const methods = [
    {
      id: 'ANDROID_SIM',
      title: 'Android SIM Gateway',
      purpose: 'Send SMS using your connected Android phone and SIM card.',
      icon: Smartphone,
      iconColor: '#2563eb',
      disabled: false,
      statusKey:
        diagnostics.onlineCount > 0 || diagnostics.phoneStatusKey === 'CONNECTED'
          ? 'CONNECTED'
          : diagnostics.phoneStatusKey === 'CONNECTING'
            ? 'CONNECTING'
            : diagnostics.pairedCount > 0
              ? 'OFFLINE'
              : 'CONFIG_REQUIRED',
      statusLabel:
        diagnostics.onlineCount > 0 || diagnostics.phoneStatusKey === 'CONNECTED'
          ? 'Phone Connected'
          : diagnostics.phoneStatusKey === 'CONNECTING'
            ? 'Connecting'
            : diagnostics.pairedCount > 0
              ? 'Phone Offline'
              : 'Phone Needed',
    },
    {
      id: 'TELECOM_API',
      title: 'Telecom API / DLT',
      purpose: 'Send SMS using a configured telecom provider for high-volume delivery.',
      icon: Globe,
      iconColor: '#059669',
      disabled: !telecomAllowed,
      statusKey: !telecomAllowed ? 'WARNING' : telecomReady ? 'READY' : 'CONFIG_REQUIRED',
      statusLabel: !telecomAllowed ? 'Plan Locked' : telecomReady ? 'Configured' : 'Setup Required',
    },
    {
      id: 'SANDBOX',
      title: 'Sandbox / Test Mode',
      purpose: 'Test the SMS workflow without sending real messages.',
      icon: FlaskConical,
      iconColor: '#7c3aed',
      disabled: false,
      statusKey: 'SANDBOX',
      statusLabel: selectedMethod === 'SANDBOX' ? 'Active' : 'Available',
    },
  ];

  return (
    <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
        <span className="ps-step-badge">2</span>
        <div>
          <h3 className="card-title">Choose SMS Sending Method</h3>
          <p className="card-subtitle">Pick how GaviSMS delivers messages for this workspace.</p>
        </div>
      </div>

      <div className="ps-method-grid">
        {methods.map((item) => {
          const Icon = item.icon;
          const isSelected = selectedMethod === item.id;
          return (
            <button
              key={item.id}
              type="button"
              className={`ps-method-card ${isSelected ? 'selected' : ''}`}
              onClick={() => !item.disabled && onSelectMethod(item.id)}
              disabled={item.disabled}
              aria-pressed={isSelected}
            >
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: '0.5rem',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                    <Icon size={17} color={item.iconColor} />
                    <strong style={{ fontSize: '0.92rem', color: 'var(--text-primary)' }}>
                      {item.title}
                    </strong>
                  </div>
                  <StatusBadge value={item.statusKey} label={item.statusLabel} />
                </div>

                <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', lineHeight: 1.45 }}>
                  {item.purpose}
                </p>
              </div>

              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  paddingTop: '0.5rem',
                  borderTop: '1px solid var(--border-color)',
                  fontSize: '0.8rem',
                  fontWeight: 600,
                  color: isSelected ? 'var(--accent-primary)' : 'var(--text-secondary)',
                }}
              >
                {item.disabled ? (
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
                    <Lock size={13} />
                    Disabled on current plan
                  </span>
                ) : isSelected ? (
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
                    <Check size={14} />
                    Selected
                  </span>
                ) : (
                  <span>Select Method →</span>
                )}
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
