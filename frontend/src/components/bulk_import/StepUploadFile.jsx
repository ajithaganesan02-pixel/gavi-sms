import React, { useRef, useState } from 'react';
import { ArrowRight, CheckCircle2, CloudUpload, FileUp, Trash2 } from 'lucide-react';
import { TemplateDownloadButton } from '../TemplateDownloadButton';

function formatBytes(bytes) {
  const num = Number(bytes || 0);
  if (num < 1024) return `${num} B`;
  if (num < 1024 * 1024) return `${(num / 1024).toFixed(1)} KB`;
  return `${(num / (1024 * 1024)).toFixed(2)} MB`;
}

export function StepUploadFile({
  importConfig,
  selectedImportType,
  onSelectImportType,
  parsedFile,
  parsing,
  validating = false,
  downloadingFormat,
  onFileSelected,
  onClearFile,
  onDownloadTemplate,
  onContinue,
}) {
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef(null);

  const importTypes = importConfig?.import_types || [];
  const activeTypeDef =
    importTypes.find((t) => t.key === selectedImportType) || importTypes[0] || null;

  const handleDrop = (e) => {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer?.files?.[0];
    if (file) {
      onFileSelected(file);
    }
  };

  const handleInputChange = (e) => {
    const file = e.target.files?.[0];
    if (file) {
      onFileSelected(file);
    }
    e.target.value = '';
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.05rem' }}>
      <div className="card">
        <div className="card-header" style={{ marginBottom: '0.9rem' }}>
          <h2 className="card-title">
            <FileUp size={18} color="#2563eb" />
            Upload Your File
          </h2>

          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '0.55rem',
              flexWrap: 'wrap',
              position: 'relative',
            }}
          >
            <select
              id="bulk-import-type"
              className="select"
              style={{
                width: 'auto',
                minWidth: '175px',
                padding: '0.42rem 0.7rem',
                fontSize: '0.82rem',
              }}
              aria-label="Select Import Type"
              value={activeTypeDef?.key || ''}
              onChange={(e) => onSelectImportType(e.target.value)}
            >
              {importTypes.map((opt) => (
                <option key={opt.key} value={opt.key}>
                  {opt.label}
                </option>
              ))}
            </select>

            <TemplateDownloadButton
              downloadingFormat={downloadingFormat}
              onDownload={onDownloadTemplate}
            />
          </div>
        </div>

        <div
          className={`dropzone-box ${dragging ? 'dragging' : ''}`}
          style={{ padding: '2.35rem 1.25rem' }}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
        >
          <CloudUpload size={38} color="#60a5fa" />
          <div style={{ fontWeight: 700, fontSize: '1.05rem', color: 'var(--text-primary)' }}>
            Drag &amp; Drop your file here
          </div>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => inputRef.current?.click()}
            disabled={parsing}
            style={{ marginTop: '0.25rem' }}
          >
            <FileUp size={15} />
            {parsing ? 'Reading File...' : 'Choose File'}
          </button>
          <input
            ref={inputRef}
            type="file"
            accept=".csv,.xlsx,.txt"
            onChange={handleInputChange}
            style={{ display: 'none' }}
          />
          <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>
            Supported formats: CSV, XLSX &nbsp;|&nbsp; Maximum file size: 10 MB
          </div>
        </div>
      </div>

      {/* Uploaded File Confirmation Strip */}
      {parsedFile && (
        <div className="status-banner online" style={{ padding: '0.85rem 1.15rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', flexWrap: 'wrap' }}>
            <CheckCircle2 size={18} />
            <span>
              File Uploaded Successfully! <strong className="mono">{parsedFile.file_name}</strong> (
              {formatBytes(parsedFile.file_size_bytes)}) &nbsp;&bull;&nbsp;{' '}
              <strong>{parsedFile.total_rows.toLocaleString()}</strong> rows detected
            </span>
          </div>
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
            <button type="button" className="btn btn-secondary btn-sm" onClick={onClearFile}>
              <Trash2 size={13} />
              Clear
            </button>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={onContinue}
              disabled={validating}
            >
              {validating ? 'Validating...' : 'Validate & Preview'}
              <ArrowRight size={14} />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
