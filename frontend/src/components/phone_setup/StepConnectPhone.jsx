import React, { useEffect, useState } from 'react';
import {
  Check,
  CheckCircle2,
  Copy,
  Cpu,
  Download,
  KeyRound,
  Plus,
  RefreshCw,
  Smartphone,
  Trash2,
  Wifi,
} from 'lucide-react';
import { devicesApi, extractApiError } from '../../services/api';
import { StatusBadge } from '../StatusBadge';
import { classifyPairedDevices, formatPairingCode, formatRelativeOrTime } from './phoneSetupUtils';

export function StepConnectPhone({ devices = [], selectedSim = 1, onRefresh, refreshing = false }) {
  const { pending, registered } = classifyPairedDevices(devices);
  const [showPairingForm, setShowPairingForm] = useState(false);
  const [deviceName, setDeviceName] = useState('Office Android Phone');
  const [creating, setCreating] = useState(false);
  const [activeCode, setActiveCode] = useState(null);
  const [copiedKey, setCopiedKey] = useState('');
  const [confirmUnpairId, setConfirmUnpairId] = useState('');
  const [unpairingId, setUnpairingId] = useState('');
  const [error, setError] = useState('');
  const [pairNotice, setPairNotice] = useState('');

  const serverUrl = typeof window !== 'undefined' ? window.location.origin : '';
  const pendingFromServer = pending[0] || null;
  const displayedCode =
    activeCode ||
    (pendingFromServer
      ? {
          device_id: pendingFromServer.device_id,
          device_name: pendingFromServer.device_name,
          pairing_code: pendingFromServer.pairing_code,
          organization_name: '',
        }
      : null);

  // Auto-poll every 3s while a pairing code is waiting for the Android phone to finish pairing
  useEffect(() => {
    const waitingId = displayedCode?.device_id;
    if (!waitingId) return undefined;

    const timer = setInterval(async () => {
      try {
        const latest = await devicesApi.list();
        const match = (latest || []).find((d) => d.device_id === waitingId);
        if (match && match.status !== 'PENDING_PAIRING') {
          setActiveCode(null);
          setShowPairingForm(false);
          setPairNotice(`'${match.device_name}' connected successfully.`);
          await onRefresh?.();
        }
      } catch {
        console.warn('Handled fallback error');
        // Ignore transient polling failures
      }
    }, 3000);

    return () => clearInterval(timer);
  }, [displayedCode?.device_id, onRefresh]);

  const handleGenerateCode = async (e) => {
    e.preventDefault();
    setCreating(true);
    setError('');
    setPairNotice('');
    try {
      const res = await devicesApi.createPairingCode(deviceName.trim() || 'Office Phone');
      setActiveCode(res);
      await onRefresh?.();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Could not generate pairing code'));
    } finally {
      setCreating(false);
    }
  };

  const handleUnpair = async (deviceId) => {
    setUnpairingId(deviceId);
    setError('');
    setPairNotice('');
    try {
      await devicesApi.unpair(deviceId);
      if (activeCode?.device_id === deviceId) {
        setActiveCode(null);
      }
      setConfirmUnpairId('');
      await onRefresh?.();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to disconnect phone'));
    } finally {
      setUnpairingId('');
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

  const showEmptyState = registered.length === 0 && !showPairingForm && !displayedCode;

  return (
    <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      <div className="card-header" style={{ marginBottom: 0 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
          <span className="ps-step-badge">1</span>
          <div>
            <h3 className="card-title">Connect Your Phone</h3>
            <p className="card-subtitle">
              Link your Android phone using a 6-digit code to send SMS through your SIM card.
            </p>
          </div>
        </div>

        <div style={{ display: 'flex', gap: '0.45rem', flexWrap: 'wrap' }}>
          <a
            href="/api/v1/gateway/apk"
            download="gavisms-gateway.apk"
            className="btn btn-secondary btn-sm"
            style={{ textDecoration: 'none' }}
          >
            <Download size={14} />
            Download Android App
          </a>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => onRefresh?.()}
            disabled={refreshing}
          >
            <RefreshCw size={14} className={refreshing ? 'spin' : undefined} />
            Refresh Connection
          </button>
          {registered.length > 0 && !showPairingForm && !displayedCode && (
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => {
                setPairNotice('');
                setShowPairingForm(true);
              }}
            >
              <Plus size={14} />
              Connect Phone
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="alert alert-error">
          <span>{error}</span>
        </div>
      )}

      {pairNotice && (
        <div className="alert alert-success">
          <CheckCircle2 size={16} />
          <span>{pairNotice}</span>
        </div>
      )}

      {showEmptyState && (
        <div
          style={{
            padding: '1.35rem',
            borderRadius: '12px',
            background: 'var(--bg-subtle)',
            border: '1px dashed var(--border-strong)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: '1rem',
            flexWrap: 'wrap',
          }}
        >
          <div
            style={{ display: 'flex', alignItems: 'flex-start', gap: '0.85rem', maxWidth: '560px' }}
          >
            <div
              className="inbox-avatar"
              style={{ background: '#eff6ff', color: '#2563eb', width: '40px', height: '40px' }}
            >
              <Smartphone size={20} />
            </div>
            <div>
              <strong style={{ fontSize: '0.94rem', color: 'var(--text-primary)' }}>
                No Android Phone Connected Yet
              </strong>
              <p
                style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', marginTop: '0.2rem' }}
              >
                Install the GaviSMS Android App on your phone and pair it in seconds over Wi-Fi or
                Mobile Data—no IP address setup needed.
              </p>
            </div>
          </div>

          <button
            type="button"
            className="btn btn-primary"
            onClick={() => setShowPairingForm(true)}
          >
            <Wifi size={16} />
            Connect Phone
          </button>
        </div>
      )}

      {(showPairingForm || displayedCode) && (
        <div
          style={{
            padding: '1rem',
            borderRadius: '12px',
            background: 'var(--bg-subtle)',
            border: '1px solid var(--border-color)',
            display: 'flex',
            flexDirection: 'column',
            gap: '0.9rem',
          }}
        >
          <form
            onSubmit={handleGenerateCode}
            style={{ display: 'flex', gap: '0.6rem', flexWrap: 'wrap', alignItems: 'flex-end' }}
          >
            <div className="form-group" style={{ flex: '1 1 220px', marginBottom: 0 }}>
              <label className="form-label" htmlFor="ps-phone-name">
                Phone Name
              </label>
              <input
                id="ps-phone-name"
                className="input"
                placeholder="e.g. School Office Phone"
                value={deviceName}
                onChange={(e) => setDeviceName(e.target.value)}
                required
              />
            </div>

            <button type="submit" className="btn btn-primary" disabled={creating}>
              <KeyRound size={15} />
              {creating
                ? 'Generating Code...'
                : displayedCode
                  ? 'Generate New Code'
                  : 'Generate Pairing Code'}
            </button>

            {showPairingForm && !displayedCode && (
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setShowPairingForm(false)}
              >
                Cancel
              </button>
            )}
          </form>

          {displayedCode && (
            <div
              style={{
                padding: '1rem',
                borderRadius: '10px',
                background: 'var(--bg-secondary)',
                border: '1.5px dashed #2563eb',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                gap: '1rem',
                flexWrap: 'wrap',
              }}
            >
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem' }}>
                <div
                  style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}
                >
                  <StatusBadge value="CONNECTING" label="Connecting · Waiting for phone" />
                  <span style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                    for <strong>{displayedCode.device_name}</strong> · Expires in 15 mins
                  </span>
                </div>

                <div
                  className="mono"
                  style={{
                    fontSize: '2rem',
                    fontWeight: 800,
                    letterSpacing: '0.2rem',
                    color: '#2563eb',
                  }}
                >
                  {formatPairingCode(displayedCode.pairing_code)}
                </div>

                <ol
                  style={{
                    fontSize: '0.8rem',
                    color: 'var(--text-secondary)',
                    paddingLeft: '1.15rem',
                    margin: 0,
                    lineHeight: 1.5,
                  }}
                >
                  <li>
                    Open the <strong>GaviSMS Android App</strong> on your phone.
                  </li>
                  <li>Enter this Server URL if asked, then type the 6-digit code above.</li>
                  <li>Keep this screen open — status updates automatically once paired.</li>
                </ol>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem' }}>
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => handleCopy('code', displayedCode.pairing_code)}
                >
                  {copiedKey === 'code' ? <Check size={13} /> : <Copy size={13} />}
                  {copiedKey === 'code' ? 'Code Copied' : 'Copy Pairing Code'}
                </button>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => handleCopy('url', serverUrl)}
                >
                  {copiedKey === 'url' ? <Check size={13} /> : <Copy size={13} />}
                  {copiedKey === 'url' ? 'URL Copied' : 'Copy Server URL'}
                </button>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => handleUnpair(displayedCode.device_id)}
                  disabled={unpairingId === displayedCode.device_id}
                >
                  Cancel Code
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {registered.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
          {registered.map((dev) => {
            const isOnline = Boolean(dev.is_live_online || dev.status === 'ONLINE');
            const sims = dev.sim_cards || [];
            const activeSimObj = sims.find((s) => Number(s.slot) === Number(selectedSim));
            return (
              <div
                key={dev.device_id}
                style={{
                  padding: '0.9rem 1rem',
                  borderRadius: '10px',
                  border: '1px solid var(--border-color)',
                  background: 'var(--bg-subtle)',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  gap: '0.85rem',
                  flexWrap: 'wrap',
                }}
              >
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.3rem' }}>
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: '0.5rem',
                      flexWrap: 'wrap',
                    }}
                  >
                    <Smartphone size={16} color={isOnline ? '#059669' : '#64748b'} />
                    <strong style={{ fontSize: '0.95rem' }}>{dev.device_name}</strong>
                    <StatusBadge
                      value={isOnline ? 'CONNECTED' : 'OFFLINE'}
                      label={isOnline ? 'Connected' : 'Offline'}
                    />
                  </div>

                  <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                    Last connected: <strong>{formatRelativeOrTime(dev.last_seen_at)}</strong>
                    {' · '}Selected SIM: <strong>SIM {selectedSim}</strong>
                    {activeSimObj?.carrier ? ` (${activeSimObj.carrier})` : ''}
                  </div>

                  {sims.length > 0 && (
                    <div className="sim-pill-list" style={{ marginTop: '0.2rem' }}>
                      {sims.map((sim) => (
                        <div key={sim.slot} className="sim-pill">
                          <Cpu size={13} color="#059669" />
                          <strong>SIM {sim.slot}:</strong>
                          <span>{sim.carrier || sim.carrierName || 'Active SIM'}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {confirmUnpairId === dev.device_id ? (
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                    <button
                      type="button"
                      className="btn btn-danger btn-sm"
                      onClick={() => handleUnpair(dev.device_id)}
                      disabled={unpairingId === dev.device_id}
                    >
                      {unpairingId === dev.device_id ? 'Disconnecting...' : 'Confirm Disconnect'}
                    </button>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => setConfirmUnpairId('')}
                    >
                      Cancel
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => setConfirmUnpairId(dev.device_id)}
                  >
                    <Trash2 size={14} />
                    Disconnect Phone
                  </button>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
