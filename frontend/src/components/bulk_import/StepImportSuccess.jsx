import React from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FilePlus2,
  FileSpreadsheet,
  Send,
  Users,
  XCircle,
} from 'lucide-react';
import { StatusBadge } from '../StatusBadge';

export function StepImportSuccess({
  job,
  onViewContacts,
  onCreateCampaign,
  onDownloadErrorReport,
  onImportAnother,
}) {
  const groupsAffected = job?.groups_affected || [];
  const groupCounts = job?.group_counts || {};

  return (
    <div
      className="card"
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        textAlign: 'center',
        gap: '1.15rem',
        padding: '2rem 1.5rem',
      }}
    >
      <div
        style={{
          width: '62px',
          height: '62px',
          borderRadius: '999px',
          background: '#ecfdf5',
          border: '1px solid #a7f3d0',
          display: 'grid',
          placeItems: 'center',
        }}
      >
        <CheckCircle2 size={32} color="#059669" />
      </div>

      <div>
        <h2 style={{ fontSize: '1.35rem', fontWeight: 800, color: 'var(--text-primary)' }}>
          Import Completed Successfully!
        </h2>
        <p style={{ fontSize: '0.88rem', color: 'var(--text-secondary)', marginTop: '0.3rem' }}>
          Contacts from <strong className="mono">{job?.file_name}</strong> have been imported into{' '}
          <strong>{job?.organization_name}</strong> ({job?.import_type}).
        </p>
      </div>

      {groupsAffected.length > 0 && (
        <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap', justifyContent: 'center' }}>
          {groupsAffected.map((grp) => (
            <StatusBadge
              key={grp}
              value="INFO"
              label={`${grp}: ${groupCounts[grp] ?? 0} imported`}
            />
          ))}
        </div>
      )}

      {/* 4 Summary Metric Cards */}
      <div className="metric-tint-grid" style={{ width: '100%', textAlign: 'left' }}>
        <div className="metric-tint-card blue">
          <Users size={22} color="#2563eb" />
          <div>
            <div style={{ fontSize: '1.35rem', fontWeight: 800 }}>
              {(job?.imported_count ?? 0).toLocaleString()}
            </div>
            <div style={{ fontSize: '0.76rem', color: 'var(--text-secondary)', fontWeight: 600 }}>
              Imported Records
            </div>
          </div>
        </div>

        <div className="metric-tint-card amber">
          <AlertTriangle size={22} color="#d97706" />
          <div>
            <div style={{ fontSize: '1.35rem', fontWeight: 800, color: '#b45309' }}>
              {(job?.duplicate_count ?? 0).toLocaleString()}
            </div>
            <div style={{ fontSize: '0.76rem', color: '#92400e', fontWeight: 600 }}>
              Skipped (Duplicates)
            </div>
          </div>
        </div>

        <div className="metric-tint-card red">
          <XCircle size={22} color="#dc2626" />
          <div>
            <div style={{ fontSize: '1.35rem', fontWeight: 800, color: '#b91c1c' }}>
              {(job?.failed_count ?? 0).toLocaleString()}
            </div>
            <div style={{ fontSize: '0.76rem', color: '#991b1b', fontWeight: 600 }}>
              Failed (Invalid Data)
            </div>
          </div>
        </div>

        <div className="metric-tint-card">
          <FileSpreadsheet size={22} color="#475569" />
          <div>
            <div style={{ fontSize: '1.35rem', fontWeight: 800 }}>
              {(job?.total_rows ?? 0).toLocaleString()}
            </div>
            <div style={{ fontSize: '0.76rem', color: 'var(--text-secondary)', fontWeight: 600 }}>
              Total Rows
            </div>
          </div>
        </div>
      </div>

      {/* Action Buttons */}
      <div
        style={{
          display: 'flex',
          gap: '0.65rem',
          flexWrap: 'wrap',
          justifyContent: 'center',
          marginTop: '0.35rem',
        }}
      >
        <button type="button" className="btn btn-secondary" onClick={onViewContacts}>
          <Users size={15} />
          View Imported Contacts
        </button>
        <button
          type="button"
          className="btn btn-primary"
          onClick={() => onCreateCampaign(groupsAffected[0] || '')}
        >
          <Send size={15} />
          Create Bulk Campaign
        </button>
        {(job?.failed_count ?? 0) > 0 && job?.has_error_report && (
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => onDownloadErrorReport(job.id)}
          >
            <Download size={15} />
            Download Error Report
          </button>
        )}
        <button type="button" className="btn btn-secondary" onClick={onImportAnother}>
          <FilePlus2 size={15} />
          Import Another File
        </button>
      </div>
    </div>
  );
}
