import React from 'react';
import { ArrowLeft, CheckCircle2, Send } from 'lucide-react';
import { StatusBadge } from '../StatusBadge';

export function StepReviewLaunch({
  campaignName,
  selectedGroups = [],
  selectedContacts = [],
  templateText,
  preview,
  previewLoading,
  sending,
  onBack,
  onLaunch,
}) {
  const segments = Math.max(1, Math.ceil((templateText.length || 1) / 160));
  const validCount = preview?.valid_count ?? selectedContacts.length;
  const estimatedSms = validCount * segments;

  const recipientParts = [];
  if (selectedGroups.length > 0) recipientParts.push(selectedGroups.join(', '));
  if (selectedContacts.length > 0) recipientParts.push(`${selectedContacts.length} individual`);

  return (
    <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '1.1rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem' }}>
        <CheckCircle2 size={20} color="#2563eb" />
        <h2 className="card-title">Review Your Campaign</h2>
      </div>

      <div className="campaign-review-grid">
        {/* Left: Campaign Summary Box */}
        <div
          style={{
            border: '1px solid var(--border-color)',
            borderRadius: '12px',
            padding: '1rem 1.15rem',
            background: 'var(--bg-subtle)',
          }}
        >
          <div className="gateway-kv-grid">
            <div className="gateway-kv-label">Campaign Name</div>
            <div className="gateway-kv-value" style={{ fontWeight: 700 }}>
              {campaignName}
            </div>

            <div className="gateway-kv-label">Recipients</div>
            <div className="gateway-kv-value">
              {previewLoading
                ? 'Validating...'
                : `${validCount.toLocaleString()} Contacts${
                    recipientParts.length ? ` (${recipientParts.join(' + ')})` : ''
                  }`}
            </div>

            <div className="gateway-kv-label">Message</div>
            <div
              className="gateway-kv-value"
              style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}
            >
              {templateText}
            </div>

            <div className="gateway-kv-label">Estimated SMS</div>
            <div className="gateway-kv-value" style={{ fontWeight: 700 }}>
              {estimatedSms.toLocaleString()} SMS
            </div>
          </div>

          {preview && (preview.duplicate_count > 0 || preview.invalid_count > 0) && (
            <div
              style={{ display: 'flex', gap: '0.45rem', flexWrap: 'wrap', marginTop: '0.75rem' }}
            >
              <StatusBadge value="WARN" label={`Duplicates skipped: ${preview.duplicate_count}`} />
              {preview.invalid_count > 0 && (
                <StatusBadge value="ERROR" label={`Invalid skipped: ${preview.invalid_count}`} />
              )}
            </div>
          )}
        </div>

        {/* Right: Ready to Launch Card */}
        <div className="campaign-ready-card">
          <div
            style={{
              width: '50px',
              height: '50px',
              borderRadius: '999px',
              background: '#10b981',
              color: '#ffffff',
              display: 'grid',
              placeItems: 'center',
            }}
          >
            <CheckCircle2 size={26} />
          </div>
          <div style={{ fontSize: '1.15rem', fontWeight: 800, color: '#065f46' }}>
            {previewLoading ? 'Checking Recipients...' : 'Ready to Launch!'}
          </div>
          <div style={{ fontSize: '0.84rem', color: '#047857' }}>
            Your campaign is ready to be sent.
          </div>
        </div>
      </div>

      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '0.75rem',
        }}
      >
        <button type="button" className="btn btn-secondary" onClick={onBack} disabled={sending}>
          <ArrowLeft size={15} />
          Back
        </button>
        <button
          type="button"
          className="btn btn-primary"
          onClick={onLaunch}
          disabled={sending || previewLoading || validCount === 0}
        >
          <Send size={15} />
          {sending ? 'Launching Campaign...' : 'Launch Campaign'}
        </button>
      </div>
    </div>
  );
}
