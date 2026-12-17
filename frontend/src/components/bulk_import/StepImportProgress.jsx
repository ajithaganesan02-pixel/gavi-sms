import React from 'react';
import { CheckCircle2, Clock, Info, Loader2 } from 'lucide-react';

export function StepImportProgress({ job }) {
  const total = Math.max(1, Number(job?.total_rows || 0));
  const processed = Math.min(total, Number(job?.processed_rows || 0));
  const pct = Number(job?.progress_pct ?? Math.round((processed / total) * 100));

  const radius = 54;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference - (Math.min(100, Math.max(0, pct)) / 100) * circumference;

  const isCompleted = job?.status === 'COMPLETED';
  const stageText = String(job?.current_stage || 'Saving valid contacts...');
  const dupDone =
    isCompleted ||
    stageText.toLowerCase().includes('duplicate') ||
    stageText.toLowerCase().includes('error');
  const errDone = isCompleted || stageText.toLowerCase().includes('error');

  return (
    <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'auto minmax(0, 1fr)',
          gap: '1.75rem',
          alignItems: 'center',
          padding: '0.75rem 0.5rem',
        }}
      >
        {/* Circular Progress Indicator */}
        <div
          style={{
            position: 'relative',
            width: '132px',
            height: '132px',
            display: 'grid',
            placeItems: 'center',
          }}
        >
          <svg width="132" height="132" className="progress-ring-svg">
            <circle
              cx="66"
              cy="66"
              r={radius}
              stroke="#e2e8f0"
              strokeWidth="10"
              fill="transparent"
            />
            <circle
              cx="66"
              cy="66"
              r={radius}
              stroke="#2563eb"
              strokeWidth="10"
              strokeLinecap="round"
              fill="transparent"
              strokeDasharray={circumference}
              strokeDashoffset={strokeDashoffset}
              style={{ transition: 'stroke-dashoffset 0.25s ease' }}
            />
          </svg>
          <div style={{ position: 'absolute', textAlign: 'center' }}>
            <div style={{ fontSize: '1.55rem', fontWeight: 800, color: 'var(--text-primary)' }}>
              {pct}%
            </div>
          </div>
        </div>

        {/* Status Details & Stages */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
          <div>
            <h2 className="card-title" style={{ fontSize: '1.15rem' }}>
              Importing Contacts...
            </h2>
            <p className="card-subtitle">
              Please wait while we securely process records into{' '}
              <strong>{job?.organization_name || 'your workspace'}</strong>.
            </p>
          </div>

          <div className="progress-track" style={{ height: '10px' }}>
            <div className="progress-fill" style={{ width: `${pct}%` }} />
          </div>

          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              flexWrap: 'wrap',
              gap: '0.5rem',
              fontSize: '0.84rem',
              fontWeight: 600,
            }}
          >
            <span>
              Processing {processed.toLocaleString()} of {total.toLocaleString()} records
            </span>
            <span style={{ color: 'var(--text-secondary)' }}>
              Imported: <strong style={{ color: '#059669' }}>{job?.imported_count ?? 0}</strong>{' '}
              &bull; Failed: <strong style={{ color: '#dc2626' }}>{job?.failed_count ?? 0}</strong>
            </span>
          </div>

          <div
            style={{
              display: 'flex',
              flexDirection: 'column',
              gap: '0.4rem',
              marginTop: '0.25rem',
              fontSize: '0.82rem',
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                <CheckCircle2 size={14} color="#059669" />
                Saving valid contacts...
              </span>
              <span style={{ color: '#059669', fontWeight: 600 }}>
                {processed > 0 ? 'Completed' : 'In Progress'}
              </span>
            </div>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                {dupDone ? (
                  <CheckCircle2 size={14} color="#059669" />
                ) : (
                  <Loader2 size={14} className="spin-icon" color="#2563eb" />
                )}
                Skipping duplicate entries...
              </span>
              <span style={{ color: dupDone ? '#059669' : '#2563eb', fontWeight: 600 }}>
                {dupDone ? 'Completed' : 'In Progress'}
              </span>
            </div>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                {isCompleted ? (
                  <CheckCircle2 size={14} color="#059669" />
                ) : (
                  <Clock size={14} color={errDone ? '#2563eb' : '#64748b'} />
                )}
                Processing validation errors...
              </span>
              <span style={{ color: isCompleted ? '#059669' : '#2563eb', fontWeight: 600 }}>
                {isCompleted ? 'Completed' : stageText}
              </span>
            </div>
          </div>
        </div>
      </div>

      <div
        style={{
          padding: '0.75rem 1rem',
          borderRadius: '10px',
          background: '#eff6ff',
          border: '1px solid #bfdbfe',
          display: 'flex',
          alignItems: 'center',
          gap: '0.5rem',
          fontSize: '0.82rem',
          color: '#1d4ed8',
          fontWeight: 500,
        }}
      >
        <Info size={16} />
        <span>You will be taken to the import results summary automatically upon completion.</span>
      </div>
    </div>
  );
}
