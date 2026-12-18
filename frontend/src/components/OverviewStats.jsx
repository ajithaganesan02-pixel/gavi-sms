import React, { useEffect, useState } from 'react';
import {
  Activity,
  Check,
  CheckCircle2,
  Copy,
  Cpu,
  Eye,
  EyeOff,
  FlaskConical,
  Globe,
  KeyRound,
  RefreshCw,
  Send,
  ShieldAlert,
  Smartphone,
  Sparkles,
  WifiOff,
  Zap,
} from 'lucide-react';
import { extractApiError, gatewayApi, smsApi, workspaceApi } from '../services/api';
import { encryptTextAesGcm } from '../utils/cryptoUtils';
import { PairedPhoneModal } from './PairedPhoneCard';
import { StatusBadge } from './StatusBadge';

export function OverviewStats({
  stats,
  gatewayConfig,
  gatewayHealth,
  deviceSims,
  pairedDevices = [],
  rateStatus,
  onProbeHealth,
  onRefreshAll,
  onNavigate,
  probingHealth,
  viewMode = 'simple',
  user = null,
  prefillRecipient = '',
}) {
  const [recipient, setRecipient] = useState(prefillRecipient || '');
  const [message, setMessage] = useState('');
  const [simNumber, setSimNumber] = useState(gatewayConfig?.sim_number || 1);
  const [priority, setPriority] = useState(5);
  const [targetDeviceId, setTargetDeviceId] = useState('');
  const [forceSandbox, setForceSandbox] = useState(false);
  const [dispatchImmediately, setDispatchImmediately] = useState(true);
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState('');
  const [sendResult, setSendResult] = useState(null);
  const [copiedKey, setCopiedKey] = useState('');
  const [showServicePass, setShowServicePass] = useState(false);
  const [togglingService, setTogglingService] = useState(false);
  const [starterTemplates, setStarterTemplates] = useState([]);
  const [showPhoneModal, setShowPhoneModal] = useState(false);
  const [enableE2e, setEnableE2e] = useState(false);
  const [e2ePassphrase, setE2ePassphrase] = useState('');
  const [enableMms, setEnableMms] = useState(false);
  const [mmsMediaUrl, setMmsMediaUrl] = useState('');

  useEffect(() => {
    if (prefillRecipient) {
      setRecipient(prefillRecipient);
    }
  }, [prefillRecipient]);

  useEffect(() => {
    workspaceApi
      .getTemplates()
      .then((res) =>
        setStarterTemplates([...(res.custom_templates || []), ...(res.starter_templates || [])])
      )
      .catch(() => setStarterTemplates([]));
  }, [user?.organization_category]);

  const isDev = viewMode === 'developer';

  const hasPairedDevices = pairedDevices.some((d) => d.status === 'PAIRED');
  const activePaired = pairedDevices.find((d) => d.is_live_online);
  const firstPaired = pairedDevices.find((d) => d.status === 'PAIRED') || pairedDevices[0];
  const segments = Math.max(1, Math.ceil((message.length || 1) / 160));
  const healthStatus = activePaired
    ? 'ONLINE'
    : hasPairedDevices
      ? 'OFFLINE'
      : gatewayHealth?.status || gatewayConfig?.last_health_status || 'UNKNOWN';
  const isOnline = healthStatus === 'ONLINE';
  const isSandboxMode = gatewayConfig?.mode === 'FORCE_SANDBOX';
  const showOfflineWarning =
    !isOnline && !isSandboxMode && (hasPairedDevices || healthStatus === 'OFFLINE');

  const serviceHost = typeof window !== 'undefined' ? window.location.origin : '';
  const serviceEndpoint = `${serviceHost}/3rdparty/v1/message`;
  const localCompatEndpoint = `${serviceHost}/message`;

  const handleQuickSend = async (e) => {
    e.preventDefault();
    setSendError('');
    setSendResult(null);
    setSending(true);
    try {
      let outgoingMessage = message;
      let isEncrypted = false;
      let encryptionAlgo = null;
      let encryptionIv = null;

      if (enableE2e) {
        if (!e2ePassphrase.trim()) {
          setSendError('Enter an E2E passphrase before sending an encrypted message.');
          setSending(false);
          return;
        }
        const enc = await encryptTextAesGcm(message, e2ePassphrase.trim());
        outgoingMessage = enc.ciphertext;
        isEncrypted = true;
        encryptionAlgo = enc.algo;
        encryptionIv = enc.iv;
      }

      const trimmedMedia = enableMms && mmsMediaUrl.trim() ? [mmsMediaUrl.trim()] : [];
      const res = await smsApi.send({
        recipient,
        message: outgoingMessage,
        sim_number: Number(simNumber),
        priority: Number(priority),
        device_id: targetDeviceId || null,
        dispatch_immediately: dispatchImmediately,
        force_sandbox: forceSandbox,
        message_type: trimmedMedia.length > 0 ? 'MMS' : 'SMS',
        media_urls: trimmedMedia,
        is_encrypted: isEncrypted,
        encryption_algo: encryptionAlgo,
        encryption_iv: encryptionIv,
      });
      setSendResult(res);
      setMessage('');
      setMmsMediaUrl('');
      onRefreshAll();
    } catch (err) {
      console.error(err);
      setSendError(extractApiError(err, 'Failed to send SMS'));
    } finally {
      setSending(false);
    }
  };

  const handleToggleConfigFlag = async (patch) => {
    if (!gatewayConfig) return;
    setTogglingService(true);
    try {
      await gatewayApi.updateConfig(patch);
      await onRefreshAll();
    } catch {
      console.warn('Handled fallback error');
      // Handled by global error banner
    } finally {
      setTogglingService(false);
    }
  };

  const handleRotatePassword = async () => {
    setTogglingService(true);
    try {
      await gatewayApi.rotateServiceCredentials();
      await onRefreshAll();
    } catch {
      console.warn('Handled fallback error');
      // Handled on refresh
    } finally {
      setTogglingService(false);
    }
  };

  const handleCopyText = async (key, text) => {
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

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      {/* Red Warning Banner ONLY when paired phone or bridge is OFFLINE / heartbeat lost */}
      {showOfflineWarning && (
        <div className="status-banner danger">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
            <WifiOff size={18} />
            <span>
              {hasPairedDevices
                ? `Phone Connection Lost (${firstPaired?.device_name || 'Paired Android'}) — Heartbeat missing or phone switched off.`
                : `Phone Gateway OFFLINE (${gatewayConfig?.gateway_url || 'Check phone Wi-Fi / APK'})`}
            </span>
          </div>
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={onProbeHealth}
              disabled={probingHealth}
            >
              <RefreshCw size={14} />
              {probingHealth ? 'Probing Phone...' : 'Check Phone Health'}
            </button>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => setShowPhoneModal(true)}
            >
              <KeyRound size={14} />
              Connect Phone
            </button>
          </div>
        </div>
      )}

      {/* Compact Sender Phone Strip (opens centered Connect / Manage Phone modal) */}
      <div
        className="card"
        style={{
          padding: '0.85rem 1.1rem',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '0.75rem',
          flexWrap: 'wrap',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', flexWrap: 'wrap' }}>
          <Smartphone size={18} color="#2563eb" />
          {activePaired ? (
            <>
              <span style={{ fontWeight: 600, fontSize: '0.92rem' }}>
                Active Phone: {activePaired.device_name}
              </span>
              {(activePaired.sim_cards || []).map((sim) => (
                <span key={sim.slot} className="sim-pill">
                  <Cpu size={13} color="#059669" />
                  <strong>SIM {sim.slot}:</strong> {sim.carrier || sim.carrierName || 'Active SIM'}
                </span>
              ))}
            </>
          ) : firstPaired ? (
            <span style={{ fontWeight: 600, fontSize: '0.92rem' }}>
              Paired Phone: {firstPaired.device_name}
            </span>
          ) : (
            <span style={{ fontSize: '0.9rem', color: 'var(--text-secondary)' }}>
              No sender phone connected yet — click to generate a 6-digit pairing code.
            </span>
          )}
        </div>

        <button
          type="button"
          className="btn btn-primary btn-sm"
          onClick={() => setShowPhoneModal(true)}
        >
          <KeyRound size={14} />
          {hasPairedDevices ? 'Connect / Manage Phone' : 'Connect My Phone'}
        </button>
      </div>

      <PairedPhoneModal
        isOpen={showPhoneModal}
        onClose={() => setShowPhoneModal(false)}
        devices={pairedDevices}
        onRefresh={onRefreshAll}
      />

      {/* Developer Bridge & Service API Cards (Developer View only) */}
      {isDev && (
        <div className="grid-2">
          {/* Card 1: Android Phone Connection */}
          <div className="card">
            <div className="card-header">
              <div>
                <h2 className="card-title">
                  <Smartphone size={18} color="#2563eb" />
                  {isDev ? 'Local Server (Phone Bridge)' : 'Connected Sender Phone'}
                </h2>
                <p className="card-subtitle">
                  {isDev
                    ? 'Connects directly to your GaviSMS Android App over local Wi-Fi/LAN.'
                    : `Sends SMS from ${user?.organization_name || 'your workspace'} Android SIM.`}
                </p>
              </div>
              <div
                style={{ display: 'flex', gap: '0.45rem', alignItems: 'center', flexWrap: 'wrap' }}
              >
                <a
                  href="/api/v1/gateway/apk"
                  download="gavisms-gateway.apk"
                  className="btn btn-secondary btn-sm"
                  style={{ textDecoration: 'none' }}
                >
                  Download APK
                </a>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => onNavigate?.('gateway')}
                >
                  Configure Phone
                </button>
                <button
                  type="button"
                  className={`switch-btn ${gatewayConfig?.is_enabled ? 'on' : 'off'}`}
                  onClick={() => handleToggleConfigFlag({ is_enabled: !gatewayConfig?.is_enabled })}
                  disabled={togglingService}
                >
                  {gatewayConfig?.is_enabled ? 'Enabled' : 'Disabled'}
                </button>
              </div>
            </div>

            {isDev && (
              <div className="gateway-kv-grid" style={{ marginBottom: '0.9rem' }}>
                <div className="gateway-kv-label">Local Address</div>
                <div className="gateway-kv-value mono">
                  <span>{gatewayConfig?.gateway_url || 'Not configured'}</span>
                  <StatusBadge value={healthStatus} />
                </div>

                <div className="gateway-kv-label">Phone Endpoint</div>
                <div className="gateway-kv-value mono">
                  <span>{gatewayConfig?.message_endpoint || '—'}</span>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => handleCopyText('phone_ep', gatewayConfig?.message_endpoint)}
                    title="Copy phone endpoint"
                  >
                    {copiedKey === 'phone_ep' ? <Check size={13} /> : <Copy size={13} />}
                  </button>
                </div>

                <div className="gateway-kv-label">Username</div>
                <div className="gateway-kv-value mono">{gatewayConfig?.username || '—'}</div>

                <div className="gateway-kv-label">Password</div>
                <div className="gateway-kv-value mono">
                  <span>{gatewayConfig?.has_password ? '••••••••' : 'Not set'}</span>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => onNavigate?.('gateway')}
                  >
                    Configure
                  </button>
                </div>
              </div>
            )}

            <div>
              <div className="form-label" style={{ marginBottom: '0.45rem' }}>
                Active SIM Cards ({deviceSims?.source || 'CHECKING'})
              </div>
              {(deviceSims?.sims || []).length > 0 ? (
                <div className="sim-pill-list">
                  {deviceSims.sims.map((sim) => (
                    <div key={sim.slot} className="sim-pill">
                      <Cpu size={14} color="#2563eb" />
                      <strong>SIM {sim.slot}:</strong>
                      <span>{sim.carrier}</span>
                    </div>
                  ))}
                </div>
              ) : (
                <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                  No physical SIMs reported yet. Connect your Android gateway phone and click{' '}
                  <strong>Check Phone Health</strong>.
                </div>
              )}
            </div>
          </div>

          {/* Card 2: GaviSMS Service Endpoint (Developer View only) */}
          <div className="card">
            <div className="card-header">
              <div>
                <h2 className="card-title">
                  <Globe size={18} color="#059669" />
                  GaviSMS Service API (Own Server)
                </h2>
                <p className="card-subtitle">
                  Drop-in compatible SMS endpoint with Basic Auth for all GaviTech apps.
                </p>
              </div>
              <button
                type="button"
                className={`switch-btn ${gatewayConfig?.cloud_api_enabled ? 'on' : 'off'}`}
                onClick={() =>
                  handleToggleConfigFlag({ cloud_api_enabled: !gatewayConfig?.cloud_api_enabled })
                }
                disabled={togglingService}
              >
                {gatewayConfig?.cloud_api_enabled ? 'Cloud API: ON' : 'Cloud API: OFF'}
              </button>
            </div>

            <div className="gateway-kv-grid" style={{ marginBottom: '0.9rem' }}>
              <div className="gateway-kv-label">Server Address</div>
              <div className="gateway-kv-value mono">
                <span>{serviceEndpoint}</span>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => handleCopyText('svc_ep', serviceEndpoint)}
                  title="Copy Cloud API endpoint"
                >
                  {copiedKey === 'svc_ep' ? <Check size={13} /> : <Copy size={13} />}
                </button>
              </div>

              <div className="gateway-kv-label">Local Route</div>
              <div className="gateway-kv-value mono">
                <span>{localCompatEndpoint}</span>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => handleCopyText('loc_ep', localCompatEndpoint)}
                  title="Copy /message endpoint"
                >
                  {copiedKey === 'loc_ep' ? <Check size={13} /> : <Copy size={13} />}
                </button>
              </div>

              <div className="gateway-kv-label">Username</div>
              <div className="gateway-kv-value mono">
                <span>{gatewayConfig?.service_username || 'gavisms'}</span>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => handleCopyText('svc_user', gatewayConfig?.service_username)}
                  title="Copy username"
                >
                  {copiedKey === 'svc_user' ? <Check size={13} /> : <Copy size={13} />}
                </button>
              </div>

              <div className="gateway-kv-label">Password</div>
              <div className="gateway-kv-value mono">
                <span>
                  {showServicePass ? gatewayConfig?.service_password || '—' : '••••••••••••'}
                </span>
                <div style={{ display: 'flex', gap: '0.3rem' }}>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => setShowServicePass((p) => !p)}
                    title={showServicePass ? 'Hide password' : 'Reveal password'}
                  >
                    {showServicePass ? <EyeOff size={13} /> : <Eye size={13} />}
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => handleCopyText('svc_pass', gatewayConfig?.service_password)}
                    title="Copy password"
                  >
                    {copiedKey === 'svc_pass' ? <Check size={13} /> : <Copy size={13} />}
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={handleRotatePassword}
                    disabled={togglingService}
                    title="Regenerate service password"
                  >
                    <KeyRound size={13} />
                  </button>
                </div>
              </div>
            </div>

            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                gap: '0.5rem',
                flexWrap: 'wrap',
              }}
            >
              <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
                {[
                  { id: 'LIVE_ONLY', label: 'Live Only (Real Phone)' },
                  { id: 'AUTO_FALLBACK', label: 'Auto Fallback' },
                  { id: 'FORCE_SANDBOX', label: 'Force Sandbox' },
                ].map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    className={`btn btn-sm ${
                      gatewayConfig?.mode === m.id ? 'btn-primary' : 'btn-secondary'
                    }`}
                    onClick={() => handleToggleConfigFlag({ mode: m.id })}
                  >
                    {m.label}
                  </button>
                ))}
              </div>
              <button
                type="button"
                className={`switch-btn ${gatewayConfig?.auto_start_worker ? 'on' : 'off'}`}
                onClick={() =>
                  handleToggleConfigFlag({ auto_start_worker: !gatewayConfig?.auto_start_worker })
                }
              >
                Auto Queue: {gatewayConfig?.auto_start_worker ? 'ON' : 'OFF'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* KPI Row */}
      <div className="grid-kpi">
        <div className="kpi-card">
          <div className="kpi-label">
            <span>Messages Count</span>
            <Activity size={16} color="#2563eb" />
          </div>
          <div className="kpi-value">{stats?.total_messages ?? 0}</div>
          <div className="kpi-foot">{stats?.sent_last_24h ?? 0} dispatched in 24h</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">
            <span>Sent &amp; Delivered</span>
            <CheckCircle2 size={16} color="#059669" />
          </div>
          <div className="kpi-value">{(stats?.sent ?? 0) + (stats?.delivered ?? 0)}</div>
          <div className="kpi-foot">{stats?.delivery_rate_pct ?? 100}% delivery success</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">
            <span>Outbox Queue</span>
            <Zap size={16} color="#d97706" />
          </div>
          <div className="kpi-value">{stats?.queued ?? 0}</div>
          <div className="kpi-foot">{stats?.failed ?? 0} failed / retrying</div>
        </div>

        {isDev && (
          <div className="kpi-card">
            <div className="kpi-label">
              <span>Live SIM / Sandbox</span>
              <FlaskConical size={16} color="#7c3aed" />
            </div>
            <div className="kpi-value">
              {stats?.live_gateway_count ?? 0} / {stats?.sandbox_count ?? 0}
            </div>
            <div className="kpi-foot">Physical SIM vs Simulator</div>
          </div>
        )}

        <div className="kpi-card">
          <div className="kpi-label">
            <span>Rate Quota Left</span>
            <ShieldAlert size={16} color="#2563eb" />
          </div>
          <div className="kpi-value">
            {rateStatus ? `${rateStatus.remaining_minute}/${rateStatus.per_minute_limit}` : '—'}
          </div>
          <div className="kpi-foot">
            {rateStatus?.is_throttled ? 'Throttled right now' : 'Per-minute window healthy'}
          </div>
        </div>
      </div>

      {/* Quick Compose SMS (+ Developer Curl Card in Developer View) */}
      <div className={isDev ? 'grid-2' : ''}>
        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">
                <Send size={18} color="#2563eb" />
                Send SMS Message
              </h2>
            </div>
            {isDev && gatewayConfig && <StatusBadge value={gatewayConfig.mode} />}
          </div>

          {sendError && (
            <div className="alert alert-error" style={{ marginBottom: '0.9rem' }}>
              <span>{sendError}</span>
            </div>
          )}

          {sendResult && (
            <div className="alert alert-success" style={{ marginBottom: '0.9rem' }}>
              <span>
                Message <strong>{sendResult.id}</strong> — <StatusBadge value={sendResult.status} />{' '}
                via <StatusBadge value={sendResult.delivery_mode} />
              </span>
            </div>
          )}

          <form className="form-grid" onSubmit={handleQuickSend}>
            <div className="form-group">
              <label className="form-label" htmlFor="quick-recipient">
                Recipient Phone Number
              </label>
              <input
                id="quick-recipient"
                className="input mono"
                type="text"
                placeholder="+919876543210 or 9876543210"
                value={recipient}
                onChange={(e) => setRecipient(e.target.value)}
                required
              />
            </div>

            <div className="form-group">
              <label className="form-label" htmlFor="quick-sim">
                SIM Slot
              </label>
              <select
                id="quick-sim"
                className="select"
                value={simNumber}
                onChange={(e) => setSimNumber(Number(e.target.value))}
              >
                <option value={1}>SIM 1 (Primary)</option>
                <option value={2}>SIM 2 (Secondary)</option>
              </select>
            </div>

            <div className="form-group">
              <label className="form-label" htmlFor="quick-priority">
                Priority Lane
              </label>
              <select
                id="quick-priority"
                className="select"
                value={priority}
                onChange={(e) => setPriority(Number(e.target.value))}
              >
                <option value={1}>Priority 1 — Urgent / Notice (Goes First)</option>
                <option value={5}>Priority 5 — Standard SMS</option>
                <option value={8}>Priority 8 — Low / Bulk</option>
              </select>
            </div>

            {pairedDevices.filter((d) => d.status !== 'PENDING_PAIRING').length > 0 && (
              <div className="form-group">
                <label className="form-label" htmlFor="quick-device">
                  Target Sender Phone
                </label>
                <select
                  id="quick-device"
                  className="select"
                  value={targetDeviceId}
                  onChange={(e) => setTargetDeviceId(e.target.value)}
                >
                  <option value="">Auto (Any Online Workspace Phone)</option>
                  {pairedDevices
                    .filter((d) => d.status !== 'PENDING_PAIRING')
                    .map((d) => (
                      <option key={d.device_id} value={d.device_id}>
                        {d.device_name} ({d.status})
                      </option>
                    ))}
                </select>
              </div>
            )}

            <div className="form-group full">
              <div
                style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}
              >
                <label className="form-label" htmlFor="quick-message">
                  Message Content
                </label>
                <span style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
                  {message.length} chars · {segments} SMS segment{segments > 1 ? 's' : ''}
                </span>
              </div>
              {starterTemplates.length > 0 && (
                <div
                  style={{
                    display: 'flex',
                    gap: '0.35rem',
                    flexWrap: 'wrap',
                    marginBottom: '0.45rem',
                  }}
                >
                  {starterTemplates.slice(0, 4).map((tpl) => (
                    <button
                      key={tpl.key || tpl.id || tpl.title}
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => {
                        setMessage(tpl.body);
                        setPriority(tpl.default_priority || 5);
                      }}
                    >
                      <Sparkles size={12} />
                      {tpl.title}
                    </button>
                  ))}
                </div>
              )}
              <textarea
                id="quick-message"
                className="textarea"
                placeholder="Type your SMS message..."
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                required
              />
            </div>

            <div className="form-group full" style={{ gap: '0.5rem' }}>
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={dispatchImmediately}
                  onChange={(e) => setDispatchImmediately(e.target.checked)}
                />
                Dispatch immediately (uncheck to place in Outbox Queue)
              </label>
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={enableE2e}
                  onChange={(e) => setEnableE2e(e.target.checked)}
                />
                🔒 Encrypt Payload End-to-End (AES-256-GCM)
              </label>
              {enableE2e && (
                <input
                  className="input mono"
                  type="password"
                  placeholder="Enter E2E shared passphrase..."
                  value={e2ePassphrase}
                  onChange={(e) => setE2ePassphrase(e.target.value)}
                />
              )}
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={enableMms}
                  onChange={(e) => setEnableMms(e.target.checked)}
                />
                📎 Attach Media (Opt-in MMS)
              </label>
              {enableMms && (
                <input
                  className="input mono"
                  type="url"
                  placeholder="https://example.com/image.png"
                  value={mmsMediaUrl}
                  onChange={(e) => setMmsMediaUrl(e.target.value)}
                />
              )}
              {isDev && (
                <label className="checkbox-row">
                  <input
                    type="checkbox"
                    checked={forceSandbox}
                    onChange={(e) => setForceSandbox(e.target.checked)}
                  />
                  Force Sandbox Simulator for this message
                </label>
              )}
            </div>

            <div className="form-group full">
              <button className="btn btn-primary" type="submit" disabled={sending}>
                <Send size={16} />
                {sending ? 'Dispatching...' : dispatchImmediately ? 'Send SMS Now' : 'Queue SMS'}
              </button>
            </div>
          </form>
        </div>

        {isDev && (
          <div className="card">
            <div className="card-header">
              <div>
                <h2 className="card-title">
                  <KeyRound size={18} color="#059669" />
                  Drop-In API Usage (SMS Service)
                </h2>
                <p className="card-subtitle">
                  Use the exact same HTTP Basic Auth + JSON contract as mobile gateways to send SMS
                  from Watchman, EduTrack, or CLI.
                </p>
              </div>
            </div>

            <pre className="code-block">{`curl -X POST -u ${gatewayConfig?.service_username || 'gavisms'}:<SERVICE_PASSWORD> \\
  -H "Content-Type: application/json" \\
  -d '{
    "textMessage": { "text": "Hello from GaviSMS!" },
    "phoneNumbers": ["+919876543210"],
    "simNumber": 1
  }' \\
  ${serviceEndpoint}`}</pre>
          </div>
        )}
      </div>
    </div>
  );
}
