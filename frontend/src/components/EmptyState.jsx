import React from 'react';
import { AlertCircle, Inbox, Loader2 } from 'lucide-react';

export function LoadingState({ message = 'Loading data...' }) {
  return (
    <div className="empty-state" role="status" aria-live="polite">
      <Loader2 size={28} className="spin-icon" />
      <p>{message}</p>
    </div>
  );
}

export function ErrorState({ error, onRetry }) {
  return (
    <div className="alert alert-error" role="alert">
      <span style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
        <AlertCircle size={18} />
        {error}
      </span>
      {onRetry && (
        <button type="button" className="btn btn-secondary btn-sm" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({ title = 'Nothing here yet', description }) {
  return (
    <div className="empty-state">
      <Inbox size={30} />
      <strong>{title}</strong>
      {description && <p style={{ fontSize: '0.84rem', maxWidth: '420px' }}>{description}</p>}
    </div>
  );
}
