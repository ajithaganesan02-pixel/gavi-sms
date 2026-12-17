import React from 'react';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  ChevronRight,
  Columns3,
  Download,
  Lightbulb,
} from 'lucide-react';

export function StepMapColumns({
  parsedFile,
  typeDef,
  mapping,
  defaultGroup,
  onDefaultGroupChange,
  onMappingChange,
  onDownloadTemplate,
  validating,
  onBack,
  onValidate,
}) {
  const headers = parsedFile?.headers || [];
  const sampleValues = parsedFile?.sample_values || {};
  const systemFields = typeDef?.fields || [];

  const requiredFields = systemFields.filter((f) => f.required);
  const missingRequired = requiredFields.filter((f) => !(mapping?.[f.key] || '').trim());

  const mappedFileCols = new Set(Object.values(mapping || {}).filter(Boolean));

  return (
    <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      <div className="card-header" style={{ marginBottom: 0 }}>
        <div>
          <h2 className="card-title">
            <Columns3 size={18} color="#2563eb" />
            Map Columns
          </h2>
          <p className="card-subtitle">
            Match columns from <strong className="mono">{parsedFile?.file_name}</strong> to{' '}
            <strong>{typeDef?.label || 'System'}</strong> fields.
          </p>
        </div>
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          onClick={() => onDownloadTemplate('csv')}
        >
          <Download size={14} />
          Download Template
        </button>
      </div>

      {missingRequired.length > 0 && (
        <div className="alert alert-error">
          <span style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
            <AlertCircle size={16} />
            Required field mapping missing:{' '}
            <strong>{missingRequired.map((f) => f.label).join(', ')}</strong>
          </span>
        </div>
      )}

      <div className="mapping-grid">
        {/* Left Panel: Detected File Columns */}
        <div className="mapping-panel">
          <div style={{ fontWeight: 700, fontSize: '0.88rem' }}>
            Your File Columns ({headers.length})
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem' }}>
            {headers.map((col) => {
              const isMapped = mappedFileCols.has(col);
              const firstSample = (sampleValues[col] || [])[0] || '—';
              return (
                <div
                  key={col}
                  style={{
                    padding: '0.55rem 0.7rem',
                    borderRadius: '8px',
                    background: 'var(--bg-card)',
                    border: `1px solid ${isMapped ? '#93c5fd' : 'var(--border-color)'}`,
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    gap: '0.5rem',
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div
                      style={{
                        fontWeight: 600,
                        fontSize: '0.83rem',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        whiteSpace: 'nowrap',
                      }}
                    >
                      {col}
                    </div>
                    <div
                      style={{
                        fontSize: '0.72rem',
                        color: 'var(--text-muted)',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        whiteSpace: 'nowrap',
                      }}
                    >
                      Sample: {firstSample}
                    </div>
                  </div>
                  <ChevronRight size={14} color={isMapped ? '#2563eb' : '#94a3b8'} />
                </div>
              );
            })}
          </div>
        </div>

        {/* Center Panel: Map to System Fields */}
        <div className="mapping-panel">
          <div style={{ fontWeight: 700, fontSize: '0.88rem' }}>Map to System Fields</div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
            {systemFields.map((field) => {
              const selectedCol = mapping?.[field.key] || '';
              const previewVal = selectedCol ? (sampleValues[selectedCol] || [])[0] : '';
              const hasMissingErr = field.required && !selectedCol;

              return (
                <div
                  key={field.key}
                  style={{
                    display: 'grid',
                    gridTemplateColumns: 'minmax(130px, 0.9fr) minmax(150px, 1.1fr)',
                    gap: '0.65rem',
                    alignItems: 'center',
                    padding: '0.45rem 0.6rem',
                    borderRadius: '8px',
                    background: 'var(--bg-card)',
                    border: `1px solid ${hasMissingErr ? '#fca5a5' : 'var(--border-color)'}`,
                  }}
                >
                  <div>
                    <div style={{ fontWeight: 600, fontSize: '0.83rem' }}>
                      {field.label}
                      {field.required && <span style={{ color: '#dc2626' }}> *</span>}
                    </div>
                    <div style={{ fontSize: '0.71rem', color: 'var(--text-muted)' }}>
                      {previewVal ? `e.g. ${previewVal}` : field.description}
                    </div>
                  </div>
                  <select
                    className="select"
                    aria-label={`Map ${field.label}`}
                    value={selectedCol}
                    onChange={(e) => onMappingChange(field.key, e.target.value)}
                  >
                    <option value="">
                      {field.required ? '-- Select Column --' : '-- Skip / Unmapped --'}
                    </option>
                    {headers.map((col) => (
                      <option key={col} value={col}>
                        {col}
                      </option>
                    ))}
                  </select>
                </div>
              );
            })}

            {!mapping?.group_name && (
              <div
                style={{
                  padding: '0.55rem 0.7rem',
                  borderRadius: '8px',
                  background: '#eff6ff',
                  border: '1px solid #bfdbfe',
                }}
              >
                <label className="form-label" htmlFor="default-import-group">
                  Default Target Group (since Group column is unmapped)
                </label>
                <input
                  id="default-import-group"
                  className="input"
                  style={{ marginTop: '0.3rem' }}
                  value={defaultGroup}
                  onChange={(e) => onDefaultGroupChange(e.target.value)}
                  placeholder={typeDef?.default_group || 'Contacts'}
                />
              </div>
            )}
          </div>
        </div>

        {/* Right Panel: Mapping Tips */}
        <div className="mapping-panel" style={{ background: '#f8fafc' }}>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '0.45rem',
              fontWeight: 700,
              fontSize: '0.88rem',
            }}
          >
            <Lightbulb size={16} color="#2563eb" />
            Mapping Tips
          </div>
          <div
            style={{
              display: 'flex',
              flexDirection: 'column',
              gap: '0.6rem',
              fontSize: '0.8rem',
              color: 'var(--text-secondary)',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.45rem' }}>
              <CheckCircle2 size={15} color="#059669" style={{ flexShrink: 0, marginTop: '2px' }} />
              <span>
                Fields marked with <strong style={{ color: '#dc2626' }}>*</strong> are mandatory for
                SMS contacts.
              </span>
            </div>
            <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.45rem' }}>
              <CheckCircle2 size={15} color="#059669" style={{ flexShrink: 0, marginTop: '2px' }} />
              <span>
                <strong>Mobile Number</strong> must contain valid phone digits so SMS delivery
                succeeds.
              </span>
            </div>
            <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.45rem' }}>
              <CheckCircle2 size={15} color="#059669" style={{ flexShrink: 0, marginTop: '2px' }} />
              <span>
                Optional fields can stay unmapped — any mapped metadata is saved into the workspace
                contact record.
              </span>
            </div>
          </div>
        </div>
      </div>

      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '0.75rem',
          flexWrap: 'wrap',
          paddingTop: '0.25rem',
        }}
      >
        <button type="button" className="btn btn-secondary" onClick={onBack}>
          <ArrowLeft size={15} />
          Back
        </button>
        <button
          type="button"
          className="btn btn-primary"
          onClick={onValidate}
          disabled={missingRequired.length > 0 || validating}
        >
          {validating ? 'Validating Data...' : 'Validate Data'}
          <ArrowRight size={15} />
        </button>
      </div>
    </div>
  );
}
