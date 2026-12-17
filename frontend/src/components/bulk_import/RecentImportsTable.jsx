import React, { useState } from 'react';
import { Clock, Download, Eye, X } from 'lucide-react';
import { EmptyState, LoadingState } from '../EmptyState';
import { StatusBadge } from '../StatusBadge';

export function RecentImportsTable({ jobs = [], loading, onDownloadReport }) {
  const [showAll, setShowAll] = useState(false);
  const [selectedJob, setSelectedJob] = useState(null);

  const visibleJobs = showAll ? jobs : jobs.slice(0, 5);

  return (
    <div className="card">
      <div className="card-header">
        <div>
          <h3 className="card-title">
            <Clock size={17} color="#2563eb" />
            Recent Imports
          </h3>
        </div>
        {jobs.length > 5 && (
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setShowAll((prev) => !prev)}
            >
              {showAll ? 'Show Latest 5' : `View All History (${jobs.length})`}
            </button>
          </div>
        )}
      </div>

      {loading ? (
        <LoadingState message="Loading organization import history..." />
      ) : visibleJobs.length === 0 ? (
        <EmptyState
          title="No import history yet"
          description="Your organization's completed and in-progress CSV/XLSX bulk imports will appear here."
        />
      ) : (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Date &amp; Time</th>
                <th>Organization</th>
                <th>Import Type</th>
                <th>File Name</th>
                <th>Total Rows</th>
                <th>Success</th>
                <th>Failed</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {visibleJobs.map((job) => (
                <tr key={job.id}>
                  <td
                    style={{
                      fontSize: '0.79rem',
                      color: 'var(--text-secondary)',
                      whiteSpace: 'nowrap',
                    }}
                  >
                    {new Date(job.created_at).toLocaleString()}
                  </td>
                  <td>
                    <strong>{job.organization_name}</strong>
                  </td>
                  <td>{job.import_type}</td>
                  <td className="mono" style={{ fontSize: '0.8rem' }}>
                    {job.file_name}
                  </td>
                  <td className="mono">{(job.total_rows ?? 0).toLocaleString()}</td>
                  <td className="mono" style={{ color: '#047857', fontWeight: 600 }}>
                    {(job.imported_count ?? 0).toLocaleString()}
                  </td>
                  <td
                    className="mono"
                    style={{ color: job.failed_count > 0 ? '#b91c1c' : 'var(--text-secondary)' }}
                  >
                    {(job.failed_count ?? 0).toLocaleString()}
                  </td>
                  <td>
                    <StatusBadge value={job.status} />
                  </td>
                  <td>
                    <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap' }}>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => setSelectedJob(job)}
                        title="View import details"
                      >
                        <Eye size={13} />
                        View Details
                      </button>
                      {job.has_error_report && (
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => onDownloadReport(job.id)}
                          title="Download validation & duplicate report"
                        >
                          <Download size={13} />
                          Report
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {selectedJob && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Import Job Details"
          onClick={(e) => {
            if (e.target === e.currentTarget) setSelectedJob(null);
          }}
        >
          <div className="modal-card">
            <div className="card" style={{ border: 'none', boxShadow: 'none', padding: '1.25rem' }}>
              <div className="card-header">
                <div>
                  <h3 className="card-title">Import Details — {selectedJob.file_name}</h3>
                  <p className="card-subtitle">
                    Job <span className="mono">{selectedJob.id}</span> &bull;{' '}
                    {selectedJob.organization_name}
                  </p>
                </div>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => setSelectedJob(null)}
                >
                  <X size={14} />
                  Close
                </button>
              </div>

              <div className="gateway-kv-grid" style={{ marginBottom: '0.9rem' }}>
                <div className="gateway-kv-label">Organization</div>
                <div className="gateway-kv-value">{selectedJob.organization_name}</div>

                <div className="gateway-kv-label">Import Type</div>
                <div className="gateway-kv-value">{selectedJob.import_type}</div>

                <div className="gateway-kv-label">Status</div>
                <div className="gateway-kv-value">
                  <StatusBadge value={selectedJob.status} />
                </div>

                <div className="gateway-kv-label">Breakdown</div>
                <div className="gateway-kv-value">
                  {selectedJob.imported_count} imported &bull; {selectedJob.duplicate_count}{' '}
                  duplicates &bull; {selectedJob.failed_count} failed (of {selectedJob.total_rows}{' '}
                  total)
                </div>

                <div className="gateway-kv-label">Groups Affected</div>
                <div className="gateway-kv-value">
                  {selectedJob.groups_affected?.length
                    ? selectedJob.groups_affected
                        .map((g) => `${g} (${selectedJob.group_counts?.[g] ?? 0})`)
                        .join(', ')
                    : '—'}
                </div>

                <div className="gateway-kv-label">Triggered By</div>
                <div className="gateway-kv-value">{selectedJob.created_by}</div>
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.5rem' }}>
                {selectedJob.has_error_report && (
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => onDownloadReport(selectedJob.id)}
                  >
                    <Download size={14} />
                    Download Error Report
                  </button>
                )}
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => setSelectedJob(null)}
                >
                  Done
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
