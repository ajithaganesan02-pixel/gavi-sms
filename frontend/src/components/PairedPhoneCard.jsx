import React, { useEffect, useState } from 'react';
import {
  Check,
  Copy,
  Cpu,
  KeyRound,
  Plus,
  RefreshCw,
  Smartphone,
  Trash2,
  Wifi,
  X,
} from 'lucide-react';
import { devicesApi, extractApiError } from '../services/api';
import { StatusBadge } from './StatusBadge';

export function PairedPhoneCard({ devices = [], onRefresh, inModal = false, onClose = null }) {
  const [deviceName, setDeviceName] = useState('Office Android Phone');
  const [creating, setCreating] = useState(false);
  const [activeCode, setActiveCode] = useState(null);
  const [error, setError] = useState('');
  const [copiedKey, setCopiedKey] = useState('');

  const serverUrl = typeof window !== 'undefined' ? window.location.origin : '';

  useEffect(() => {
    if (!activeCode?.device_id) return undefined;
    const timer = setInterval(async () => {
      try {
        const latest = await devicesApi.list();
        const match = (latest || []).find((d) => d.device_id === activeCode.device_id);
        if (match && match.status !== 'PENDING_PAIRING') {
          setActiveCode(null);
          await onRefresh?.();
        }
      } catch {
        console.warn('Handled fallback error');
        // Ignore polling errors
      }
    }, 3000);
    return () => clearInterval(timer);
  }, [activeCode?.device_id, onRefresh]);

  const handleGenerateCode = async (e) => {
    e.preventDefault();
    setCreating(true);
    setError('');
    try {
      const res = await devicesApi.createPairingCode(deviceName || 'Office Phone');
      setActiveCode(res);
      await onRefresh?.();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to generate pairing code'));
    } finally {
      setCreating(false);
    }
  };

  const handleUnpair = async (deviceId) => {
    setError('');
    try {
      await devicesApi.unpair(deviceId);
      if (activeCode?.device_id === deviceId) {
        setActiveCode(null);
      }
      await onRefresh?.();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to unpair phone'));
    }
  };

  const handleCopy = async (key, text) => {
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      setTimeout(() => setCopiedKey(''), 1800);
    } catch {
      console.warn('Handled fallback error');
      setCopiedKey('');
    }
  };

  const formattedCode = (raw) =>
    raw && raw.length === 6 ? `${raw.slice(0, 3)} ${raw.slice(3)}` : raw;

  return (
    <div
      className="card"
      style={inModal ? { border: 'none', boxShadow: 'none', padding: '1.35rem' } : undefined}
    >
      <div className="card-header">
        <div>
          <h2 className="card-title">
            <Wifi size={18} color="#059669" />
            Connect My Phone (Cloud Sync · No IP Setup)
          </h2>
          <p className="card-subtitle">
            Install the GaviSMS APK on your phone, enter the 6-digit pairing code, and send SMS over
            Mobile Data or Wi-Fi from your own SIM card.
          </p>
        </div>
        <div style={{ display: 'flex', gap: '0.45rem', flexWrap: 'wrap' }}>
          <a
            href="/api/v1/gateway/apk"
            download="gavisms-gateway.apk"
            className="btn btn-secondary btn-sm"
            style={{ textDecoration: 'none' }}
          >
            <Smartphone size={14} />
            Download APK
          </a>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => onRefresh?.()}>
            <RefreshCw size={14} />
            Refresh Phones
          </button>
          {inModal && onClose && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={onClose}
              aria-label="Close phone modal"
            >
              <X size={14} />
              Close
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="alert alert-error" style={{ marginBottom: '0.9rem' }}>
          <span>{error}</span>
        </div>
      )}

      <form
        onSubmit={handleGenerateCode}
        style={{
          display: 'flex',
          gap: '0.6rem',
          flexWrap: 'wrap',
          alignItems: 'flex-end',
          marginBottom: '1rem',
        }}
      >
        <div className="form-group" style={{ flex: '1 1 220px', marginBottom: 0 }}>
          <label className="form-label" htmlFor="pair-device-name">
            Phone Name / Label
          </label>
          <input
            id="pair-device-name"
            className="input"
            placeholder="e.g. Adhitha Store Phone / School Office Phone"
            value={deviceName}
            onChange={(e) => setDeviceName(e.target.value)}
            required
          />
        </div>
        <button type="submit" className="btn btn-primary" disabled={creating}>
          <Plus size={16} />
          {creating ? 'Generating...' : 'Generate 6-Digit Pairing Code'}
        </button>
      </form>

      {activeCode && (
        <div
          style={{
            padding: '1rem',
            marginBottom: '1rem',
            borderRadius: '10px',
            background: 'var(--bg-subtle)',
            border: '1px dashed #2563eb',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: '1rem',
            flexWrap: 'wrap',
          }}
        >
          <div>
            <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', fontWeight: 600 }}>
              STEP 1 · OPEN GAVISMS ANDROID APP &amp; ENTER PAIRING CODE
            </div>
            <div
              className="mono"
              style={{
                fontSize: '2rem',
                fontWeight: 800,
                letterSpacing: '0.18rem',
                color: '#2563eb',
                margin: '0.25rem 0',
              }}
            >
              {formattedCode(activeCode.pairing_code)}
            </div>
            <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
              Workspace: <strong>{activeCode.organization_name}</strong> · Phone:{' '}
              <strong>{activeCode.device_name}</strong> · Expires in 15 mins
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem' }}>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => handleCopy('pair_code', activeCode.pairing_code)}
            >
              {copiedKey === 'pair_code' ? <Check size={13} /> : <Copy size={13} />}
              Copy 6-Digit Code
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => handleCopy('pair_url', serverUrl)}
            >
              {copiedKey === 'pair_url' ? <Check size={13} /> : <Copy size={13} />}
              Copy Server URL ({serverUrl})
            </button>
          </div>
        </div>
      )}

      <div>
        <div className="form-label" style={{ marginBottom: '0.5rem' }}>
          Paired Workspace Phones ({devices.length})
        </div>
        {devices.length === 0 ? (
          <div style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
            No phones paired via 6-digit code yet. Click{' '}
            <strong>Generate 6-Digit Pairing Code</strong> above to connect your Android phone.
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.55rem' }}>
            {devices.map((d) => (
              <div
                key={d.device_id}
                style={{
                  padding: '0.75rem 0.9rem',
                  borderRadius: '8px',
                  border: '1px solid var(--border-color)',
                  background: 'var(--bg-subtle)',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  gap: '0.75rem',
                  flexWrap: 'wrap',
                }}
              >
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                    <Smartphone size={15} color="#2563eb" />
                    <strong>{d.device_name}</strong>
                    <StatusBadge value={d.status} />
                    {d.pairing_code && (
                      <span className="mono" style={{ fontSize: '0.82rem', color: '#2563eb' }}>
                        <KeyRound size={12} style={{ verticalAlign: 'middle' }} /> Code:{' '}
                        <strong>{formattedCode(d.pairing_code)}</strong>
                      </span>
                    )}
                  </div>
                  <div
                    style={{
                      fontSize: '0.76rem',
                      color: 'var(--text-secondary)',
                      marginTop: '0.25rem',
                    }}
                  >
                    ID: <span className="mono">{d.device_id}</span>
                    {d.last_seen_at &&
                      ` · Last heartbeat: ${new Date(d.last_seen_at).toLocaleTimeString()}`}
                  </div>
                  {(d.sim_cards || []).length > 0 && (
                    <div className="sim-pill-list" style={{ marginTop: '0.4rem' }}>
                      {d.sim_cards.map((sim) => (
                        <div key={sim.slot} className="sim-pill">
                          <Cpu size={13} color="#059669" />
                          <strong>SIM {sim.slot}:</strong>
                          <span>{sim.carrier || sim.carrierName || 'Active SIM'}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => handleUnpair(d.device_id)}
                  title="Unpair this phone"
                >
                  <Trash2 size={14} />
                  Unpair
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export function PairedPhoneModal({ isOpen, onClose, devices = [], onRefresh }) {
  useEffect(() => {
    if (!isOpen) return undefined;
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        onClose?.();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Connect My Phone"
      onClick={(e) => {
        if (e.target === e.currentTarget) {
          onClose?.();
        }
      }}
    >
      <div className="modal-card">
        <PairedPhoneCard devices={devices} onRefresh={onRefresh} inModal onClose={onClose} />
      </div>
    </div>
  );
}
