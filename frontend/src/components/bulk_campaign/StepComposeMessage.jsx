import React, { useState } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  Bell,
  Calendar,
  ChevronDown,
  ChevronUp,
  GraduationCap,
  MessageSquare,
  Pencil,
  Settings,
} from 'lucide-react';

export function StepComposeMessage({
  categoryTemplates = [],
  selectedTemplateKey,
  onSelectTemplate,
  batchName,
  onBatchNameChange,
  templateText,
  onTemplateTextChange,
  priority,
  onPriorityChange,
  pairedDevices = [],
  targetDeviceId,
  onTargetDeviceChange,
  deduplicate,
  onDeduplicateChange,
  processImmediately,
  onProcessImmediatelyChange,
  loadBalanceDevices,
  onLoadBalanceDevicesChange,
  loadBalanceSims,
  onLoadBalanceSimsChange,
  onBack,
  onNext,
}) {
  const [showAdvanced, setShowAdvanced] = useState(false);

  const charCount = templateText.length;
  const segments = Math.max(1, Math.ceil((charCount || 1) / 160));

  const templateIcons = [Calendar, GraduationCap, Bell];

  return (
    <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
        <div
          className="inbox-avatar"
          style={{ background: '#eff6ff', color: '#2563eb', width: '36px', height: '36px' }}
        >
          <MessageSquare size={18} />
        </div>
        <h2 className="card-title">Compose Message</h2>
      </div>

      {/* Template Chips + Message Textarea + Character Counter */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
        <div style={{ display: 'flex', gap: '0.45rem', flexWrap: 'wrap' }}>
          {categoryTemplates.map((tpl, idx) => {
            const key = tpl.key || String(tpl.id || tpl.title);
            const Icon = templateIcons[idx % templateIcons.length];
            const active = selectedTemplateKey === key;
            return (
              <button
                key={key}
                type="button"
                className={`btn btn-sm ${active ? 'btn-primary' : 'btn-secondary'}`}
                onClick={() => onSelectTemplate(key, tpl)}
              >
                <Icon size={13} />
                {tpl.title}
              </button>
            );
          })}
          <button
            type="button"
            className={`btn btn-sm ${selectedTemplateKey === 'CUSTOM' ? 'btn-primary' : 'btn-secondary'}`}
            onClick={() => onSelectTemplate('CUSTOM', null)}
          >
            <Pencil size={13} />
            Custom Message
          </button>
        </div>

        <textarea
          id="bulk-template"
          className="textarea"
          rows={5}
          placeholder="Type your SMS message here... (Use {{name}} to personalize per recipient)"
          value={templateText}
          onChange={(e) => onTemplateTextChange(e.target.value)}
          required
        />

        <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', fontWeight: 500 }}>
          Characters: <strong>{charCount}</strong> &nbsp;|&nbsp; SMS:{' '}
          <strong>
            {segments} {segments === 1 ? 'segment' : 'segments'}
          </strong>
        </div>
      </div>

      {/* Collapsible Advanced Settings */}
      <div
        style={{
          border: '1px solid var(--border-color)',
          borderRadius: '10px',
          background: 'var(--bg-subtle)',
          overflow: 'hidden',
        }}
      >
        <button
          type="button"
          onClick={() => setShowAdvanced((prev) => !prev)}
          style={{
            width: '100%',
            padding: '0.7rem 0.95rem',
            border: 'none',
            background: 'transparent',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            cursor: 'pointer',
            fontFamily: 'var(--font-body)',
            fontSize: '0.84rem',
            fontWeight: 600,
            color: 'var(--text-primary)',
          }}
        >
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.45rem' }}>
            <Settings size={15} color="#2563eb" />
            Advanced Settings (Optional)
          </span>
          {showAdvanced ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
        </button>

        {showAdvanced && (
          <div
            className="form-grid"
            style={{
              padding: '0.85rem 0.95rem',
              borderTop: '1px solid var(--border-color)',
              background: 'var(--bg-card)',
            }}
          >
            <div className="form-group">
              <label className="form-label" htmlFor="bulk-name">
                Campaign Name
              </label>
              <input
                id="bulk-name"
                className="input"
                placeholder="e.g. Monthly Update"
                value={batchName}
                onChange={(e) => onBatchNameChange(e.target.value)}
              />
            </div>

            <div className="form-group">
              <label className="form-label" htmlFor="bulk-priority">
                Priority Lane
              </label>
              <select
                id="bulk-priority"
                className="select"
                value={priority}
                onChange={(e) => onPriorityChange(Number(e.target.value))}
              >
                <option value={8}>Priority 8 — Bulk Campaign</option>
                <option value={5}>Priority 5 — Standard</option>
                <option value={1}>Priority 1 — Emergency Broadcast</option>
              </select>
            </div>

            {pairedDevices.filter((d) => d.status !== 'PENDING_PAIRING').length > 0 && (
              <div className="form-group full">
                <label className="form-label" htmlFor="bulk-device">
                  Target Sender Phone
                </label>
                <select
                  id="bulk-device"
                  className="select"
                  value={targetDeviceId}
                  onChange={(e) => onTargetDeviceChange(e.target.value)}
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

            <div className="form-group full" style={{ gap: '0.45rem' }}>
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={deduplicate}
                  onChange={(e) => onDeduplicateChange(e.target.checked)}
                />
                Deduplicate identical phone numbers
              </label>
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={processImmediately}
                  onChange={(e) => onProcessImmediatelyChange(e.target.checked)}
                />
                Start sending immediately (respects rate limits)
              </label>
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={loadBalanceDevices}
                  onChange={(e) => onLoadBalanceDevicesChange(e.target.checked)}
                />
                Load balance across online paired phones
              </label>
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={loadBalanceSims}
                  onChange={(e) => onLoadBalanceSimsChange(e.target.checked)}
                />
                Alternate messages across SIM 1 &amp; SIM 2
              </label>
            </div>
          </div>
        )}
      </div>

      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '0.75rem',
        }}
      >
        <button type="button" className="btn btn-secondary" onClick={onBack}>
          <ArrowLeft size={15} />
          Back
        </button>
        <button
          type="button"
          className="btn btn-primary"
          onClick={onNext}
          disabled={!templateText.trim()}
        >
          Next: Review &amp; Send
          <ArrowRight size={15} />
        </button>
      </div>
    </div>
  );
}
