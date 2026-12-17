import React, { useEffect, useState } from 'react';
import { CheckCircle2, FileSpreadsheet, FileUp, Trash2, Users } from 'lucide-react';
import { contactImportApi, contactsApi, extractApiError } from '../services/api';
import { StatusBadge } from './StatusBadge';
import { TemplateDownloadButton } from './TemplateDownloadButton';

function escapeCsvCell(val) {
  const s = String(val ?? '');
  if (s.includes(',') || s.includes('"') || s.includes('\n') || s.includes('\r')) {
    return `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}

function normalizeParsedUpload(parsed, fallbackGroup) {
  const headers = parsed?.headers || [];
  const rows = parsed?.rows || [];
  const map = parsed?.suggested_mapping || {};

  const nameCol = map.full_name || headers.find((h) => /name/i.test(h)) || '';
  const phoneCol =
    map.phone || headers.find((h) => /phone|mobile|number/i.test(h)) || headers[0] || '';
  const groupCol =
    map.group_name || headers.find((h) => /team|group|dept|department/i.test(h)) || '';
  const extraCols = headers.filter((h) => h && h !== nameCol && h !== phoneCol && h !== groupCol);

  const teams = {};
  const sample = [];
  const csvLines = ['name,phone,team,branch'];
  let validRows = 0;
  let invalidRows = 0;

  for (const row of rows) {
    const phone = String((phoneCol ? row[phoneCol] : '') || '').trim();
    const digits = phone.replace(/\D/g, '');
    const name = String((nameCol ? row[nameCol] : '') || phone).trim();
    const team = String((groupCol ? row[groupCol] : '') || fallbackGroup || 'Contacts').trim();
    const branch = extraCols
      .map((c) => String(row[c] || '').trim())
      .filter(Boolean)
      .join(' · ');

    const isValid = digits.length >= 7 && digits.length <= 15;
    if (isValid) {
      validRows += 1;
      teams[team] = (teams[team] || 0) + 1;
    } else {
      invalidRows += 1;
    }

    csvLines.push([name, phone, team, branch].map(escapeCsvCell).join(','));

    if (sample.length < 5) {
      sample.push({ name, phone, team, branch, isValid });
    }
  }

  return {
    csvText: csvLines.join('\n'),
    summary: {
      totalRows: rows.length,
      validRows,
      invalidRows,
      teams,
      sample,
    },
  };
}

export function CsvImportModal({
  isOpen,
  onClose,
  mode = 'contacts',
  suggestedGroups = ['Contacts'],
  defaultGroup = 'Contacts',
  onImported,
  onUseCampaignCsv,
}) {
  const fallbackGroup = defaultGroup || suggestedGroups[0] || 'Contacts';
  const [fileName, setFileName] = useState('');
  const [rawText, setRawText] = useState('');
  const [summary, setSummary] = useState({
    totalRows: 0,
    validRows: 0,
    invalidRows: 0,
    teams: {},
    sample: [],
  });
  const [saveForReuse, setSaveForReuse] = useState(true);
  const [parsing, setParsing] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [downloadingFormat, setDownloadingFormat] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    if (!isOpen) return undefined;
    const handleKey = (e) => {
      if (e.key === 'Escape') {
        onClose?.();
      }
    };
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const handleDownloadTemplate = async (format = 'csv') => {
    setDownloadingFormat(format);
    setError('');
    try {
      await contactImportApi.downloadTemplate(fallbackGroup, format);
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to download template'));
    } finally {
      setDownloadingFormat('');
    }
  };

  const handleFileChange = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    setError('');

    if (!/\.(csv|xlsx|txt)$/i.test(file.name)) {
      setError('Unsupported file format. Please upload a .csv or .xlsx file.');
      return;
    }
    if (file.size === 0) {
      setError('The uploaded file is empty.');
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setError('File exceeds maximum allowed size of 10 MB.');
      return;
    }

    setParsing(true);
    try {
      const parsed = await contactImportApi.parseFile(file, fallbackGroup);
      const normalized = normalizeParsedUpload(parsed, fallbackGroup);
      setFileName(file.name);
      setRawText(normalized.csvText);
      setSummary(normalized.summary);
    } catch (err) {
      console.error(err);
      setFileName('');
      setRawText('');
      setError(extractApiError(err, 'Failed to read uploaded CSV/Excel file'));
    } finally {
      setParsing(false);
    }
  };

  const handleClearFile = () => {
    setFileName('');
    setRawText('');
    setSummary({ totalRows: 0, validRows: 0, invalidRows: 0, teams: {}, sample: [] });
    setError('');
  };

  const handleSubmit = async () => {
    if (!rawText.trim()) {
      setError('Please upload a filled CSV or Excel file first.');
      return;
    }
    setSubmitting(true);
    setError('');
    try {
      const targetGroup = (fallbackGroup || 'Contacts').trim() || 'Contacts';
      if (mode === 'contacts') {
        const res = await contactsApi.importBulk({
          group_name: targetGroup,
          raw_text: rawText,
        });
        await onImported?.(res);
        handleClearFile();
        onClose?.();
      } else {
        let importResult = null;
        if (saveForReuse) {
          importResult = await contactsApi.importBulk({
            group_name: targetGroup,
            raw_text: rawText,
          });
        }
        await onUseCampaignCsv?.({
          rawText,
          fileName: fileName || 'uploaded-contacts.csv',
          totalValid: summary.validRows,
          teams: Object.keys(summary.teams),
          savedToWorkspace: saveForReuse,
          importResult,
        });
        handleClearFile();
        onClose?.();
      }
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to import contacts'));
    } finally {
      setSubmitting(false);
    }
  };

  const teamEntries = Object.entries(summary.teams || {});

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Upload Contacts CSV or Excel"
      onClick={(e) => {
        if (e.target === e.currentTarget) {
          onClose?.();
        }
      }}
    >
      <div className="modal-card">
        <div className="card" style={{ border: 'none', boxShadow: 'none', padding: '1.35rem' }}>
          <div className="card-header">
            <h2 className="card-title">
              <FileSpreadsheet size={18} color="#2563eb" />
              {mode === 'contacts'
                ? 'Upload Contacts CSV / Excel'
                : 'Upload Recipients CSV / Excel'}
            </h2>

            <TemplateDownloadButton
              downloadingFormat={downloadingFormat}
              onDownload={handleDownloadTemplate}
            />
          </div>

          {error && (
            <div className="alert alert-error" style={{ marginBottom: '0.9rem' }}>
              <span>{error}</span>
            </div>
          )}

          {/* Upload CSV or Excel File Box */}
          <div
            style={{
              padding: '1.5rem 1.1rem',
              borderRadius: '10px',
              border: '2px dashed var(--border-color)',
              background: 'var(--bg-surface)',
              textAlign: 'center',
              marginBottom: '0.9rem',
            }}
          >
            {!rawText ? (
              <div
                style={{
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'center',
                  gap: '0.55rem',
                }}
              >
                <FileUp size={26} color="#2563eb" />
                <div style={{ fontWeight: 600, fontSize: '0.92rem' }}>
                  Choose Filled CSV or Excel (.xlsx) File
                </div>
                <label
                  className="btn btn-primary btn-sm"
                  style={{ cursor: 'pointer', marginTop: '0.25rem' }}
                >
                  <FileUp size={14} />
                  {parsing ? 'Reading File...' : 'Upload File'}
                  <input
                    type="file"
                    accept=".csv,.xlsx,.txt"
                    onChange={handleFileChange}
                    disabled={parsing}
                    style={{ display: 'none' }}
                  />
                </label>
                <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                  Supported formats: CSV, XLSX &nbsp;|&nbsp; Maximum file size: 10 MB
                </div>
              </div>
            ) : (
              <div style={{ textAlign: 'left' }}>
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    gap: '0.5rem',
                    flexWrap: 'wrap',
                    marginBottom: '0.65rem',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                    <CheckCircle2 size={16} color="#059669" />
                    <strong>{fileName || 'Uploaded File'}</strong>
                  </div>
                  <div style={{ display: 'flex', gap: '0.4rem' }}>
                    <label className="btn btn-secondary btn-sm" style={{ cursor: 'pointer' }}>
                      Change File
                      <input
                        type="file"
                        accept=".csv,.xlsx,.txt"
                        onChange={handleFileChange}
                        disabled={parsing}
                        style={{ display: 'none' }}
                      />
                    </label>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={handleClearFile}
                    >
                      <Trash2 size={13} />
                      Remove
                    </button>
                  </div>
                </div>

                <div
                  style={{
                    display: 'flex',
                    gap: '0.45rem',
                    flexWrap: 'wrap',
                    marginBottom: '0.65rem',
                  }}
                >
                  <StatusBadge value="INFO" label={`Rows: ${summary.totalRows}`} />
                  <StatusBadge value="SUCCESS" label={`Valid: ${summary.validRows}`} />
                  {summary.invalidRows > 0 && (
                    <StatusBadge value="ERROR" label={`Invalid: ${summary.invalidRows}`} />
                  )}
                </div>

                {teamEntries.length > 0 && (
                  <div style={{ marginBottom: '0.75rem' }}>
                    <div
                      style={{
                        fontSize: '0.76rem',
                        color: 'var(--text-secondary)',
                        marginBottom: '0.3rem',
                      }}
                    >
                      Teams detected in file:
                    </div>
                    <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
                      {teamEntries.map(([teamName, cnt]) => (
                        <span key={teamName} className="sim-pill">
                          <Users size={12} color="#2563eb" />
                          <strong>{teamName}:</strong> {cnt}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {summary.sample.length > 0 && (
                  <div className="table-wrap">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Name</th>
                          <th>Phone</th>
                          <th>Team</th>
                          <th>Details</th>
                        </tr>
                      </thead>
                      <tbody>
                        {summary.sample.map((r, i) => (
                          <tr key={`${r.phone}-${i}`}>
                            <td>{r.name}</td>
                            <td className="mono">{r.phone}</td>
                            <td>{r.team}</td>
                            <td>{r.branch || '—'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </div>

          {mode === 'campaign' && rawText && (
            <label className="checkbox-row" style={{ marginBottom: '0.9rem' }}>
              <input
                type="checkbox"
                checked={saveForReuse}
                onChange={(e) => setSaveForReuse(e.target.checked)}
              />
              Save these uploaded contacts to Workspace Teams for future reuse
            </label>
          )}

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.5rem' }}>
            <button type="button" className="btn btn-secondary btn-sm" onClick={onClose}>
              Cancel
            </button>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={handleSubmit}
              disabled={!rawText.trim() || submitting || parsing}
            >
              <CheckCircle2 size={14} />
              {submitting
                ? 'Saving...'
                : mode === 'contacts'
                  ? `Save ${summary.validRows || ''} Contacts`
                  : saveForReuse
                    ? 'Save & Use for Campaign'
                    : 'Use for This Campaign'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
