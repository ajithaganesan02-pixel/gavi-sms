import React, { useCallback, useEffect, useState } from 'react';
import { Check, Layers, Send } from 'lucide-react';
import { bulkApi, contactsApi, extractApiError, workspaceApi } from '../services/api';
import { StepComposeMessage } from './bulk_campaign/StepComposeMessage';
import { StepReviewLaunch } from './bulk_campaign/StepReviewLaunch';
import { StepSelectRecipients } from './bulk_campaign/StepSelectRecipients';
import { CsvImportModal } from './CsvImportModal';
import { EmptyState, ErrorState, LoadingState } from './EmptyState';
import { StatusBadge } from './StatusBadge';

const CAMPAIGN_STEPS = [
  { id: 1, title: 'Select Recipients' },
  { id: 2, title: 'Compose Message' },
  { id: 3, title: 'Review & Send' },
];

export function BulkSmsPanel({
  onStatsChanged,
  preselectedGroup = '',
  pairedDevices = [],
  gatewayConfig = null,
  phoneStatus = 'ONLINE',
}) {
  const [step, setStep] = useState(1);

  // Step 1 state
  const [contactGroups, setContactGroups] = useState([]);
  const [allContacts, setAllContacts] = useState([]);
  const [selectedGroups, setSelectedGroups] = useState(() =>
    preselectedGroup ? [preselectedGroup] : []
  );
  const [selectedContacts, setSelectedContacts] = useState([]);
  const [rawText, setRawText] = useState('');
  const [uploadedCsvMeta, setUploadedCsvMeta] = useState(null);
  const [showCsvModal, setShowCsvModal] = useState(false);

  // Step 2 state
  const [categoryTemplates, setCategoryTemplates] = useState([]);
  const [selectedTemplateKey, setSelectedTemplateKey] = useState('CUSTOM');
  const [batchName, setBatchName] = useState('');
  const [templateText, setTemplateText] = useState('');
  const [priority, setPriority] = useState(8);
  const [targetDeviceId, setTargetDeviceId] = useState('');
  const [loadBalanceDevices, setLoadBalanceDevices] = useState(true);
  const [loadBalanceSims, setLoadBalanceSims] = useState(false);
  const [deduplicate, setDeduplicate] = useState(true);
  const [processImmediately, setProcessImmediately] = useState(true);

  // Step 3 state
  const [preview, setPreview] = useState(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  // History
  const [batches, setBatches] = useState([]);
  const [batchesLoading, setBatchesLoading] = useState(true);

  const loadData = useCallback(async () => {
    setBatchesLoading(true);
    try {
      const [list, contactRes, tplRes] = await Promise.all([
        bulkApi.listBatches(25),
        contactsApi.list({ limit: 1000 }).catch((err) => {
          console.error(err);
          return { groups: [], items: [] };
        }),
        workspaceApi.getTemplates().catch((err) => {
          console.error(err);
          return { starter_templates: [], custom_templates: [] };
        }),
      ]);
      setBatches(list || []);
      setContactGroups(contactRes.groups || []);
      setAllContacts(contactRes.items || []);
      setCategoryTemplates([
        ...(tplRes.custom_templates || []),
        ...(tplRes.starter_templates || []),
      ]);
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to load bulk campaigns'));
    } finally {
      setBatchesLoading(false);
    }
  }, []);

  useEffect(() => {
    if (preselectedGroup) {
      setSelectedGroups((prev) =>
        prev.includes(preselectedGroup) ? prev : [...prev, preselectedGroup]
      );
    }
  }, [preselectedGroup]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const toggleGroup = (name) => {
    setSelectedGroups((prev) =>
      prev.includes(name) ? prev.filter((g) => g !== name) : [...prev, name]
    );
  };

  const toggleContact = (contact) => {
    setSelectedContacts((prev) =>
      prev.some((c) => c.id === contact.id)
        ? prev.filter((c) => c.id !== contact.id)
        : [...prev, contact]
    );
  };

  const handleUseCampaignCsv = async ({
    rawText: csvText,
    fileName,
    totalValid,
    teams,
    savedToWorkspace,
    importResult,
  }) => {
    setError('');
    if (savedToWorkspace) {
      await loadData();
      const targetTeams =
        importResult?.groups_affected?.length > 0 ? importResult.groups_affected : teams || [];
      if (targetTeams.length > 0) {
        setSelectedGroups((prev) => Array.from(new Set([...prev, ...targetTeams])));
      }
      setRawText('');
      setUploadedCsvMeta(null);
      setSuccess(
        `Saved ${importResult?.imported ?? totalValid} contacts into workspace teams (${targetTeams.join(', ')}) and selected them.`
      );
    } else {
      setRawText(csvText);
      setUploadedCsvMeta({ fileName, totalValid: totalValid || 0 });
    }
  };

  const handleSelectTemplate = (key, tpl) => {
    setSelectedTemplateKey(key);
    if (tpl) {
      setBatchName(tpl.title || '');
      setTemplateText(tpl.body || '');
      setPriority(tpl.default_priority || 5);
    } else {
      if (!batchName) setBatchName('');
    }
  };

  const buildRecipientPayload = () =>
    selectedContacts.map((c) => ({
      phone: c.phone_e164,
      name: c.full_name,
      variables: { name: c.full_name, group: c.group_name },
    }));

  const effectiveCampaignName =
    batchName.trim() || `Campaign ${new Date().toLocaleDateString('en-GB')}`;

  const goToReviewStep = async () => {
    setError('');
    setStep(3);
    setPreviewLoading(true);
    try {
      const res = await bulkApi.preview({
        message_template: templateText,
        recipients: buildRecipientPayload(),
        raw_text: rawText.trim() ? rawText : null,
        group_name: selectedGroups.length === 1 ? selectedGroups[0] : null,
        group_names: selectedGroups,
        deduplicate,
      });
      setPreview(res);
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to validate campaign recipients'));
    } finally {
      setPreviewLoading(false);
    }
  };

  const handleLaunchCampaign = async () => {
    setSending(true);
    setError('');
    setSuccess('');
    try {
      const batch = await bulkApi.send({
        batch_name: effectiveCampaignName,
        message_template: templateText,
        recipients: buildRecipientPayload(),
        raw_text: rawText.trim() ? rawText : null,
        group_name: selectedGroups.length === 1 ? selectedGroups[0] : null,
        group_names: selectedGroups,
        priority: Number(priority),
        device_id: targetDeviceId || null,
        load_balance_devices: loadBalanceDevices,
        load_balance_sims: loadBalanceSims,
        deduplicate,
        process_immediately: processImmediately,
      });
      setSuccess(
        `Campaign '${batch.name}' (${batch.id}) queued ${batch.total_count} SMS (${batch.invalid_count} invalid/duplicates skipped).`
      );
      setStep(1);
      setPreview(null);
      setTemplateText('');
      setBatchName('');
      setSelectedTemplateKey('CUSTOM');
      setSelectedContacts([]);
      setRawText('');
      setUploadedCsvMeta(null);
      await loadData();
      onStatsChanged?.();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to launch bulk campaign'));
    } finally {
      setSending(false);
    }
  };

  const smsReady =
    gatewayConfig?.is_enabled !== false &&
    (phoneStatus === 'ONLINE' ||
      gatewayConfig?.mode === 'FORCE_SANDBOX' ||
      gatewayConfig?.mode === 'AUTO_FALLBACK');

  const smsStatusLabel =
    gatewayConfig?.is_enabled === false ? 'SMS Paused' : smsReady ? 'SMS Ready' : 'Phone Offline';

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem' }}>
      {/* Page Header + SMS Ready Status */}
      <div
        className="card"
        style={{
          padding: '1rem 1.2rem',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '0.85rem',
          flexWrap: 'wrap',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.8rem' }}>
          <div className="brand-icon" style={{ width: '42px', height: '42px' }}>
            <Send size={20} />
          </div>
          <h1 style={{ fontSize: '1.22rem', fontWeight: 800, color: 'var(--text-primary)' }}>
            Bulk Campaigns
          </h1>
        </div>

        <span className={`badge ${smsReady ? 'badge-success' : 'badge-warning'}`}>
          <span
            style={{
              width: '7px',
              height: '7px',
              borderRadius: '999px',
              background: smsReady ? '#10b981' : '#f59e0b',
            }}
          />
          {smsStatusLabel}
        </span>
      </div>

      {/* 3-Step Horizontal Stepper */}
      <div className="campaign-stepper" role="tablist" aria-label="Bulk Campaign Steps">
        {CAMPAIGN_STEPS.map((st) => {
          const isCompleted = st.id < step;
          const isActive = st.id === step;
          const canGoBack = st.id < step;
          return (
            <button
              key={st.id}
              type="button"
              role="tab"
              aria-selected={isActive}
              disabled={!canGoBack && !isActive}
              className={`wizard-step ${isActive ? 'active' : ''} ${isCompleted ? 'done' : ''} ${
                canGoBack ? 'clickable' : ''
              }`}
              onClick={() => canGoBack && setStep(st.id)}
            >
              <span className="wizard-step-circle">
                {isCompleted ? <Check size={14} /> : st.id}
              </span>
              <span className="wizard-step-title">{st.title}</span>
            </button>
          );
        })}
      </div>

      {error && <ErrorState error={error} />}
      {success && (
        <div className="alert alert-success">
          <span>{success}</span>
        </div>
      )}

      {/* Active Step Content */}
      {step === 1 && (
        <StepSelectRecipients
          contactGroups={contactGroups}
          allContacts={allContacts}
          selectedGroups={selectedGroups}
          selectedContacts={selectedContacts}
          rawText={rawText}
          uploadedCsvMeta={uploadedCsvMeta}
          onToggleGroup={toggleGroup}
          onToggleContact={toggleContact}
          onOpenCsvModal={() => setShowCsvModal(true)}
          onClearCsv={() => {
            setRawText('');
            setUploadedCsvMeta(null);
          }}
          onNext={() => setStep(2)}
        />
      )}

      {step === 2 && (
        <StepComposeMessage
          categoryTemplates={categoryTemplates}
          selectedTemplateKey={selectedTemplateKey}
          onSelectTemplate={handleSelectTemplate}
          batchName={batchName}
          onBatchNameChange={setBatchName}
          templateText={templateText}
          onTemplateTextChange={setTemplateText}
          priority={priority}
          onPriorityChange={setPriority}
          pairedDevices={pairedDevices}
          targetDeviceId={targetDeviceId}
          onTargetDeviceChange={setTargetDeviceId}
          deduplicate={deduplicate}
          onDeduplicateChange={setDeduplicate}
          processImmediately={processImmediately}
          onProcessImmediatelyChange={setProcessImmediately}
          loadBalanceDevices={loadBalanceDevices}
          onLoadBalanceDevicesChange={setLoadBalanceDevices}
          loadBalanceSims={loadBalanceSims}
          onLoadBalanceSimsChange={setLoadBalanceSims}
          onBack={() => setStep(1)}
          onNext={goToReviewStep}
        />
      )}

      {step === 3 && (
        <StepReviewLaunch
          campaignName={effectiveCampaignName}
          selectedGroups={selectedGroups}
          selectedContacts={selectedContacts}
          templateText={templateText}
          preview={preview}
          previewLoading={previewLoading}
          sending={sending}
          onBack={() => setStep(2)}
          onLaunch={handleLaunchCampaign}
        />
      )}

      {/* Recent Bulk Campaigns Table */}
      <div className="card">
        <div className="card-header">
          <h3 className="card-title">
            <Layers size={17} color="#2563eb" />
            Recent Bulk Campaigns
          </h3>
        </div>

        {batchesLoading ? (
          <LoadingState message="Loading bulk batches..." />
        ) : batches.length === 0 ? (
          <EmptyState
            title="No bulk campaigns yet"
            description="Select recipients above, compose your message, and launch your first bulk campaign."
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Batch ID</th>
                  <th>Campaign</th>
                  <th>Status</th>
                  <th>Progress</th>
                  <th>Created</th>
                </tr>
              </thead>
              <tbody>
                {batches.map((b) => {
                  const completed = b.sent_count + b.delivered_count + b.failed_count;
                  const pct = b.total_count > 0 ? Math.round((completed / b.total_count) * 100) : 0;
                  return (
                    <tr key={b.id}>
                      <td className="mono">{b.id}</td>
                      <td>
                        <strong>{b.name}</strong>
                        <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
                          {b.total_count} queued ({b.invalid_count} skipped)
                        </div>
                      </td>
                      <td>
                        <StatusBadge value={b.status} />
                      </td>
                      <td style={{ minWidth: '180px' }}>
                        <div className="progress-track">
                          <div className="progress-fill" style={{ width: `${pct}%` }} />
                        </div>
                        <div style={{ fontSize: '0.74rem', marginTop: '0.25rem' }}>
                          {b.sent_count + b.delivered_count}/{b.total_count} sent &bull;{' '}
                          {b.failed_count} failed
                        </div>
                      </td>
                      <td style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                        {new Date(b.created_at).toLocaleString()}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <CsvImportModal
        isOpen={showCsvModal}
        onClose={() => setShowCsvModal(false)}
        mode="campaign"
        suggestedGroups={contactGroups.map((g) => g.group_name)}
        defaultGroup={selectedGroups[0] || contactGroups[0]?.group_name || 'Contacts'}
        onUseCampaignCsv={handleUseCampaignCsv}
      />
    </div>
  );
}
