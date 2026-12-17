import React, { useCallback, useEffect, useState } from 'react';
import { Building2, Check, CloudUpload } from 'lucide-react';
import { contactImportApi, extractApiError, triggerBlobDownload } from '../../services/api';
import { ErrorState, LoadingState } from '../EmptyState';
import { RecentImportsTable } from './RecentImportsTable';
import { StepImportProgress } from './StepImportProgress';
import { StepImportSuccess } from './StepImportSuccess';
import { StepUploadFile } from './StepUploadFile';
import { StepValidatePreview } from './StepValidatePreview';

const WIZARD_STEPS = [
  { id: 1, title: 'Upload File', subtitle: 'CSV or XLSX' },
  { id: 2, title: 'Validate & Preview', subtitle: 'Check errors' },
  { id: 3, title: 'Import', subtitle: 'Save contacts' },
];

export function BulkImportWizard({ user, onViewContacts, onCreateCampaign, onStatsChanged }) {
  const [importConfig, setImportConfig] = useState(null);
  const [configLoading, setConfigLoading] = useState(true);
  const [error, setError] = useState('');

  const [step, setStep] = useState(1);
  const [selectedImportType, setSelectedImportType] = useState('');
  const [parsedFile, setParsedFile] = useState(null);
  const [parsing, setParsing] = useState(false);
  const [downloadingFormat, setDownloadingFormat] = useState('');

  const [mapping, setMapping] = useState({});
  const [defaultGroup, setDefaultGroup] = useState('Contacts');

  const [validation, setValidation] = useState(null);
  const [validating, setValidating] = useState(false);

  const [executing, setExecuting] = useState(false);
  const [activeJob, setActiveJob] = useState(null);

  const [recentJobs, setRecentJobs] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(true);

  const loadConfigAndHistory = useCallback(async () => {
    setError('');
    try {
      const [cfg, hist] = await Promise.all([
        contactImportApi.getConfig(),
        contactImportApi.listJobs(25),
      ]);
      setImportConfig(cfg);
      if (cfg.import_types?.length) {
        setSelectedImportType((prev) => prev || cfg.import_types[0].key);
        setDefaultGroup((prev) => prev || cfg.import_types[0].default_group || 'Contacts');
      }
      setRecentJobs(hist.items || []);
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to load Bulk Import configuration'));
    } finally {
      setConfigLoading(false);
      setHistoryLoading(false);
    }
  }, []);

  const refreshHistory = useCallback(async () => {
    setHistoryLoading(true);
    try {
      const hist = await contactImportApi.listJobs(25);
      setRecentJobs(hist.items || []);
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to refresh import history'));
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  useEffect(() => {
    loadConfigAndHistory();
  }, [loadConfigAndHistory]);

  // Poll active import job while PROCESSING
  useEffect(() => {
    if (!activeJob || activeJob.status !== 'PROCESSING') return undefined;
    const timer = setInterval(async () => {
      try {
        const latest = await contactImportApi.getJob(activeJob.id);
        setActiveJob(latest);
        if (latest.status === 'COMPLETED' || latest.status === 'FAILED') {
          clearInterval(timer);
          await refreshHistory();
          onStatsChanged?.();
          if (latest.status === 'FAILED') {
            setError(latest.current_stage || 'Bulk import job failed');
          }
        }
      } catch (err) {
        console.error(err);
        clearInterval(timer);
        setError(extractApiError(err, 'Lost connection while polling import progress'));
      }
    }, 500);
    return () => clearInterval(timer);
  }, [activeJob, refreshHistory, onStatsChanged]);

  const activeTypeDef =
    importConfig?.import_types?.find((t) => t.key === selectedImportType) ||
    importConfig?.import_types?.[0] ||
    null;

  const handleSelectImportType = (newKey) => {
    setSelectedImportType(newKey);
    const match = importConfig?.import_types?.find((t) => t.key === newKey);
    if (match?.default_group) {
      setDefaultGroup(match.default_group);
    }
    setValidation(null);
  };

  const handleDownloadTemplate = async (format = 'csv') => {
    setDownloadingFormat(format);
    setError('');
    try {
      await contactImportApi.downloadTemplate(
        selectedImportType || activeTypeDef?.key || 'Contacts',
        format
      );
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to download template'));
    } finally {
      setDownloadingFormat('');
    }
  };

  const handleFileSelected = async (file) => {
    setError('');
    setValidation(null);
    setActiveJob(null);

    if (!/\.(csv|xlsx|txt)$/i.test(file?.name || '')) {
      setParsedFile(null);
      setError('Unsupported file format. Please upload a .csv or .xlsx file.');
      return;
    }
    if (file.size === 0) {
      setParsedFile(null);
      setError('The uploaded file is empty. Please fill in your contacts and upload again.');
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setParsedFile(null);
      setError('File size exceeds the 10 MB maximum limit.');
      return;
    }

    setParsing(true);
    try {
      const parsed = await contactImportApi.parseFile(
        file,
        selectedImportType || activeTypeDef?.key
      );
      setParsedFile(parsed);
      setMapping(parsed.suggested_mapping || {});
      if (activeTypeDef?.default_group) {
        setDefaultGroup(activeTypeDef.default_group);
      }
    } catch (err) {
      console.error(err);
      setParsedFile(null);
      setError(extractApiError(err, 'Could not read uploaded CSV/XLSX file'));
    } finally {
      setParsing(false);
    }
  };

  const handleClearFile = () => {
    setParsedFile(null);
    setMapping({});
    setValidation(null);
    setActiveJob(null);
    setStep(1);
  };

  const handleValidate = async () => {
    if (!parsedFile?.rows?.length) return;
    setValidating(true);
    setError('');
    try {
      const res = await contactImportApi.validateRows({
        import_type: selectedImportType || activeTypeDef?.key || 'Contacts',
        default_group: defaultGroup,
        mapping,
        rows: parsedFile.rows,
      });
      if (res.missing_required_fields?.length > 0) {
        setError(
          `Missing required column(s): ${res.missing_required_fields.join(', ')}. Please download and fill the template.`
        );
        return;
      }
      setValidation(res);
      setStep(2);
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Validation failed'));
    } finally {
      setValidating(false);
    }
  };

  const handleExecuteImport = async () => {
    if (!parsedFile?.rows?.length || executing || activeJob?.status === 'PROCESSING') return;
    setExecuting(true);
    setError('');
    try {
      const job = await contactImportApi.executeImport({
        import_type: selectedImportType || activeTypeDef?.key || 'Contacts',
        file_name: parsedFile.file_name,
        file_size_bytes: parsedFile.file_size_bytes,
        default_group: defaultGroup,
        mapping,
        rows: parsedFile.rows,
      });
      setActiveJob(job);
      setStep(3);
      if (job.status === 'COMPLETED') {
        await refreshHistory();
        onStatsChanged?.();
      }
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to launch contact import'));
    } finally {
      setExecuting(false);
    }
  };

  const handleStepClick = (targetStep) => {
    if (step === 3 && activeJob?.status === 'PROCESSING') return;
    if (step === 3 && activeJob?.status === 'COMPLETED') return;
    if (targetStep < step) {
      setStep(targetStep);
    }
  };

  const handleResetWizard = () => {
    setParsedFile(null);
    setMapping({});
    setValidation(null);
    setActiveJob(null);
    setStep(1);
    setError('');
  };

  if (configLoading) {
    return <LoadingState message="Loading organization Bulk Import module..." />;
  }

  const orgName = importConfig?.organization_name || user?.organization_name || 'Organization';
  const orgTypeLabel =
    importConfig?.organization_type_label || user?.organization_category || 'Workspace';

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem' }}>
      {/* Header + Authenticated Organization Context Banner */}
      <div className="card" style={{ padding: '1.1rem 1.25rem' }}>
        <div
          style={{ display: 'flex', alignItems: 'center', gap: '0.8rem', marginBottom: '0.85rem' }}
        >
          <div className="brand-icon" style={{ width: '44px', height: '44px' }}>
            <CloudUpload size={22} />
          </div>
          <h1 style={{ fontSize: '1.25rem', fontWeight: 800, color: 'var(--text-primary)' }}>
            Bulk Import
          </h1>
        </div>

        <div className="import-org-bar">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', flexWrap: 'wrap' }}>
            <Building2 size={18} color="#2563eb" />
            <span style={{ fontSize: '0.88rem', color: '#1e3a8a' }}>
              <strong>Organization:</strong> {orgName} &nbsp;|&nbsp; <strong>Type:</strong>{' '}
              {orgTypeLabel} &nbsp;|&nbsp; <strong>Import Type:</strong>{' '}
              {activeTypeDef?.label || 'Contacts'}
            </span>
          </div>
          <span style={{ fontSize: '0.76rem', color: '#3b82f6', fontWeight: 600 }}>
            Isolated Workspace Import
          </span>
        </div>
      </div>

      {error && <ErrorState error={error} onRetry={loadConfigAndHistory} />}

      {/* 3-Step Wizard Stepper */}
      <div className="wizard-stepper" role="tablist" aria-label="Bulk Import Steps">
        {WIZARD_STEPS.map((st) => {
          const isCompleted = st.id < step || (st.id === 3 && activeJob?.status === 'COMPLETED');
          const isActive = st.id === step && !(st.id === 3 && activeJob?.status === 'COMPLETED');
          const canGoBack = st.id < step && !(step === 3 && activeJob);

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
              onClick={() => canGoBack && handleStepClick(st.id)}
            >
              <span className="wizard-step-circle">
                {isCompleted ? <Check size={14} /> : st.id}
              </span>
              <div>
                <div className="wizard-step-title">{st.title}</div>
                <div className="wizard-step-sub">{st.subtitle}</div>
              </div>
            </button>
          );
        })}
      </div>

      {/* Active Step Content */}
      {step === 1 && (
        <StepUploadFile
          importConfig={importConfig}
          selectedImportType={selectedImportType}
          onSelectImportType={handleSelectImportType}
          parsedFile={parsedFile}
          parsing={parsing}
          validating={validating}
          downloadingFormat={downloadingFormat}
          onFileSelected={handleFileSelected}
          onClearFile={handleClearFile}
          onDownloadTemplate={handleDownloadTemplate}
          onContinue={handleValidate}
        />
      )}

      {step === 2 && validation && (
        <StepValidatePreview
          validation={validation}
          typeDef={activeTypeDef}
          executing={executing}
          onDownloadErrorReport={() =>
            triggerBlobDownload(
              validation.error_report_csv,
              `gavisms-validation-errors-${Date.now()}.csv`
            )
          }
          onBack={() => setStep(1)}
          onExecuteImport={handleExecuteImport}
        />
      )}

      {step === 3 && activeJob && activeJob.status === 'COMPLETED' && (
        <StepImportSuccess
          job={activeJob}
          onViewContacts={onViewContacts}
          onCreateCampaign={onCreateCampaign}
          onDownloadErrorReport={(jobId) => contactImportApi.downloadJobErrorReport(jobId)}
          onImportAnother={handleResetWizard}
        />
      )}

      {step === 3 && activeJob && activeJob.status !== 'COMPLETED' && (
        <StepImportProgress job={activeJob} />
      )}

      {/* Recent Imports Section Below Wizard */}
      <RecentImportsTable
        jobs={recentJobs}
        loading={historyLoading}
        onDownloadReport={(jobId) => contactImportApi.downloadJobErrorReport(jobId)}
      />
    </div>
  );
}
