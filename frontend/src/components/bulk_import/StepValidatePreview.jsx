import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  Search,
  XCircle,
} from 'lucide-react';
import { StatusBadge } from '../StatusBadge';

function mergeDuplicatePreviewRows(rawRows) {
  const result = [];
  const byMobile = new Map();

  for (const row of rawRows) {
    const key = row.mobile_e164;
    if (!key) {
      result.push({ ...row, mergedCount: 1, mergedRowNumbers: [row.row_number] });
      continue;
    }

    const existing = byMobile.get(key);
    if (!existing) {
      const entry = {
        ...row,
        extra_fields: { ...(row.extra_fields || {}) },
        errors: [...(row.errors || [])],
        mergedCount: 1,
        mergedRowNumbers: [row.row_number],
      };
      byMobile.set(key, entry);
      result.push(entry);
    } else {
      existing.mergedCount += 1;
      existing.mergedRowNumbers.push(row.row_number);
      if (row.full_name && !existing.full_name.split(', ').includes(row.full_name)) {
        existing.full_name = `${existing.full_name}, ${row.full_name}`;
      }
      if (row.group_name && !existing.group_name.split(', ').includes(row.group_name)) {
        existing.group_name = `${existing.group_name}, ${row.group_name}`;
      }
      for (const [k, v] of Object.entries(row.extra_fields || {})) {
        if (!v) continue;
        if (!existing.extra_fields[k]) {
          existing.extra_fields[k] = v;
        } else if (!String(existing.extra_fields[k]).split(', ').includes(v)) {
          existing.extra_fields[k] = `${existing.extra_fields[k]}, ${v}`;
        }
      }
      if (row.status === 'VALID') {
        existing.status = 'VALID';
      }
    }
  }
  return result;
}

export function StepValidatePreview({
  validation,
  typeDef,
  executing,
  onDownloadErrorReport,
  onBack,
  onExecuteImport,
}) {
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);

  const previewRows = useMemo(
    () => mergeDuplicatePreviewRows(validation?.preview_rows || []),
    [validation]
  );
  const extraHeaders = useMemo(() => {
    const keys = [];
    for (const row of previewRows.slice(0, 50)) {
      for (const k of Object.keys(row.extra_fields || {})) {
        if (!keys.includes(k)) keys.push(k);
      }
    }
    return keys;
  }, [previewRows]);

  const filteredRows = useMemo(() => {
    const q = search.trim().toLowerCase();
    return previewRows.filter((r) => {
      if (statusFilter !== 'ALL' && r.status !== statusFilter) return false;
      if (!q) return true;
      return (
        String(r.full_name || '')
          .toLowerCase()
          .includes(q) ||
        String(r.mobile_raw || '')
          .toLowerCase()
          .includes(q) ||
        String(r.group_name || '')
          .toLowerCase()
          .includes(q) ||
        (r.errors || []).join(' ').toLowerCase().includes(q)
      );
    });
  }, [previewRows, search, statusFilter]);

  const totalPages = Math.max(1, Math.ceil(filteredRows.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const pageRows = filteredRows.slice((safePage - 1) * pageSize, safePage * pageSize);

  const issues = validation?.issues_summary || [];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      {/* 4 Summary Metric Cards */}
      <div className="metric-tint-grid">
        <div className="metric-tint-card blue">
          <FileSpreadsheet size={24} color="#2563eb" />
          <div>
            <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', fontWeight: 600 }}>
              Total Rows
            </div>
            <div style={{ fontSize: '1.45rem', fontWeight: 800 }}>
              {(validation?.total_rows || 0).toLocaleString()}
            </div>
          </div>
        </div>

        <div className="metric-tint-card green">
          <CheckCircle2 size={24} color="#059669" />
          <div>
            <div style={{ fontSize: '0.78rem', color: '#065f46', fontWeight: 600 }}>
              Valid Contacts
            </div>
            <div style={{ fontSize: '1.45rem', fontWeight: 800, color: '#047857' }}>
              {(validation?.valid_count || 0).toLocaleString()}
            </div>
          </div>
        </div>

        <div className="metric-tint-card amber">
          <AlertTriangle size={24} color="#d97706" />
          <div>
            <div style={{ fontSize: '0.78rem', color: '#92400e', fontWeight: 600 }}>Duplicates</div>
            <div style={{ fontSize: '1.45rem', fontWeight: 800, color: '#b45309' }}>
              {(validation?.duplicate_count || 0).toLocaleString()}
            </div>
          </div>
        </div>

        <div className="metric-tint-card red">
          <XCircle size={24} color="#dc2626" />
          <div>
            <div style={{ fontSize: '0.78rem', color: '#991b1b', fontWeight: 600 }}>
              Invalid Rows
            </div>
            <div style={{ fontSize: '1.45rem', fontWeight: 800, color: '#b91c1c' }}>
              {(validation?.invalid_count || 0).toLocaleString()}
            </div>
          </div>
        </div>
      </div>

      {/* Preview Table + Issues Panel */}
      <div className="validate-layout">
        <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              gap: '0.65rem',
              flexWrap: 'wrap',
            }}
          >
            <div>
              <h3 className="card-title">Preview Data ({filteredRows.length} rows)</h3>
              <p className="card-subtitle">
                Import Type: <strong>{typeDef?.label || 'Contacts'}</strong>
              </p>
            </div>
            <div
              style={{ display: 'flex', gap: '0.45rem', flexWrap: 'wrap', alignItems: 'center' }}
            >
              <div style={{ position: 'relative' }}>
                <input
                  className="input"
                  style={{ paddingLeft: '1.9rem', width: '190px' }}
                  placeholder="Search preview..."
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setPage(1);
                  }}
                />
                <Search
                  size={13}
                  style={{
                    position: 'absolute',
                    left: '0.6rem',
                    top: '50%',
                    transform: 'translateY(-50%)',
                    color: 'var(--text-muted)',
                  }}
                />
              </div>
              <select
                className="select"
                style={{ width: '130px' }}
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setPage(1);
                }}
                aria-label="Filter validation status"
              >
                <option value="ALL">All Statuses</option>
                <option value="VALID">Valid Only</option>
                <option value="DUPLICATE">Duplicates</option>
                <option value="INVALID">Invalid</option>
              </select>
              <select
                className="select"
                style={{ width: '110px' }}
                value={pageSize}
                onChange={(e) => {
                  setPageSize(Number(e.target.value));
                  setPage(1);
                }}
                aria-label="Rows per page"
              >
                <option value={5}>5 / page</option>
                <option value={10}>10 / page</option>
                <option value={25}>25 / page</option>
                <option value={100}>100 / page</option>
              </select>
            </div>
          </div>

          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Contact Name</th>
                  <th>Mobile Number</th>
                  <th>Group</th>
                  {extraHeaders.map((h) => (
                    <th key={h}>{h}</th>
                  ))}
                  <th>Status</th>
                  <th>Details</th>
                </tr>
              </thead>
              <tbody>
                {pageRows.length === 0 ? (
                  <tr>
                    <td
                      colSpan={6 + extraHeaders.length}
                      style={{ textAlign: 'center', color: 'var(--text-muted)' }}
                    >
                      No matching rows found.
                    </td>
                  </tr>
                ) : (
                  pageRows.map((r) => (
                    <tr key={r.row_number}>
                      <td className="mono">{r.row_number}</td>
                      <td>
                        <strong>{r.full_name}</strong>
                      </td>
                      <td className="mono">{r.mobile_e164 || r.mobile_raw || '—'}</td>
                      <td>{r.group_name}</td>
                      {extraHeaders.map((h) => (
                        <td key={h}>{r.extra_fields?.[h] || '—'}</td>
                      ))}
                      <td>
                        <div
                          style={{
                            display: 'flex',
                            alignItems: 'center',
                            gap: '0.35rem',
                            flexWrap: 'wrap',
                          }}
                        >
                          <StatusBadge
                            value={
                              r.status === 'VALID'
                                ? 'SUCCESS'
                                : r.status === 'DUPLICATE'
                                  ? 'WARN'
                                  : 'ERROR'
                            }
                            label={r.status}
                          />
                          {r.mergedCount > 1 && (
                            <StatusBadge value="INFO" label={`Merged ×${r.mergedCount}`} />
                          )}
                        </div>
                      </td>
                      <td
                        style={{
                          fontSize: '0.78rem',
                          color: r.errors?.length ? '#b91c1c' : '#047857',
                        }}
                      >
                        {r.mergedCount > 1
                          ? `${r.errors?.length ? `${r.errors.join('; ')} · ` : ''}Merged rows #${r.mergedRowNumbers.join(', #')}`
                          : r.errors?.length
                            ? r.errors.join('; ')
                            : 'Ready'}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {totalPages > 1 && (
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                fontSize: '0.8rem',
              }}
            >
              <span style={{ color: 'var(--text-secondary)' }}>
                Page {safePage} of {totalPages}
              </span>
              <div style={{ display: 'flex', gap: '0.4rem' }}>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  disabled={safePage <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  Previous
                </button>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  disabled={safePage >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Right: Issues Found Panel */}
        <div
          className="card"
          style={{
            background: issues.length > 0 ? '#fff7f7' : '#f0fdf4',
            borderColor: issues.length > 0 ? '#fecaca' : '#bbf7d0',
            display: 'flex',
            flexDirection: 'column',
            gap: '0.85rem',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            {issues.length > 0 ? (
              <AlertTriangle size={18} color="#dc2626" />
            ) : (
              <CheckCircle2 size={18} color="#059669" />
            )}
            <h3 className="card-title">Issues Found</h3>
          </div>

          {issues.length === 0 ? (
            <p style={{ fontSize: '0.84rem', color: '#047857' }}>
              No errors or duplicates detected — all rows are ready for import.
            </p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
              {issues.map((iss) => (
                <div
                  key={iss.code}
                  style={{
                    padding: '0.6rem 0.75rem',
                    borderRadius: '8px',
                    background: '#ffffff',
                    border: '1px solid #fecaca',
                  }}
                >
                  <div style={{ fontWeight: 700, fontSize: '0.86rem', color: '#991b1b' }}>
                    {iss.count} {iss.label}
                  </div>
                  {iss.examples?.length > 0 && (
                    <div
                      style={{
                        fontSize: '0.74rem',
                        color: 'var(--text-secondary)',
                        marginTop: '0.15rem',
                      }}
                    >
                      e.g. {iss.examples.join(', ')}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          {(validation?.invalid_count || 0) > 0 && validation?.error_report_csv && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={onDownloadErrorReport}
            >
              <Download size={14} />
              Download Error Report
            </button>
          )}
        </div>
      </div>

      {/* Footer Banner & Action Controls */}
      <div
        className={`status-banner ${validation?.can_import ? 'online' : 'danger'}`}
        style={{ padding: '0.85rem 1.15rem' }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem' }}>
          {validation?.can_import ? <CheckCircle2 size={18} /> : <XCircle size={18} />}
          <span>
            {validation?.can_import
              ? `File validation completed! ${validation.valid_count.toLocaleString()} valid contacts will be imported.`
              : 'No new valid contacts found to import. Review duplicates/errors or upload another file.'}
          </span>
        </div>
        <div style={{ display: 'flex', gap: '0.55rem', flexWrap: 'wrap' }}>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={onBack}
            disabled={executing}
          >
            <ArrowLeft size={14} />
            Back
          </button>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={onExecuteImport}
            disabled={!validation?.can_import || executing}
          >
            {executing ? 'Starting Import...' : 'Import Contacts'}
            <ArrowRight size={14} />
          </button>
        </div>
      </div>
    </div>
  );
}
