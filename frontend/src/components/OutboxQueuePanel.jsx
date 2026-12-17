import React, { useCallback, useEffect, useState } from 'react';
import {
  CheckCircle2,
  Download,
  Eye,
  MessageSquare,
  RefreshCw,
  RotateCcw,
  Search,
  X,
  XCircle,
} from 'lucide-react';
import { extractApiError, smsApi } from '../services/api';
import { EmptyState, ErrorState, LoadingState } from './EmptyState';
import { StatusBadge } from './StatusBadge';

export function OutboxQueuePanel({ onStatsChanged, viewMode = 'simple' }) {
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [selectedMsg, setSelectedMsg] = useState(null);
  const [busyId, setBusyId] = useState('');
  const [syncingStatus, setSyncingStatus] = useState(false);

  const loadOutbox = useCallback(
    async ({ silent = false } = {}) => {
      if (!silent) {
        setLoading(true);
        setError('');
      }
      try {
        const res = await smsApi.listOutbox({
          status: statusFilter,
          search: search || undefined,
          limit: 100,
        });
        setItems(res.items || []);
        setTotal(res.total || 0);
      } catch (err) {
        console.error(err);
        if (!silent) {
          setError(extractApiError(err, 'Failed to load SMS outbox queue'));
        }
      } finally {
        if (!silent) {
          setLoading(false);
        }
      }
    },
    [statusFilter, search]
  );

  useEffect(() => {
    loadOutbox();
    const timer = setInterval(() => {
      loadOutbox({ silent: true });
    }, 5000);
    return () => clearInterval(timer);
  }, [loadOutbox]);

  useEffect(() => {
    if (!selectedMsg) return undefined;
    const handleKey = (e) => {
      if (e.key === 'Escape') {
        setSelectedMsg(null);
      }
    };
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [selectedMsg]);

  const handleRetry = async (id, forceSandbox = false) => {
    setBusyId(id);
    setError('');
    try {
      await smsApi.retryMessage(id, forceSandbox);
      await loadOutbox({ silent: true });
      onStatsChanged?.();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Retry failed'));
      await loadOutbox({ silent: true });
    } finally {
      setBusyId('');
    }
  };

  const handleCancel = async (id) => {
    setBusyId(id);
    setError('');
    try {
      await smsApi.cancelMessage(id);
      await loadOutbox();
      onStatsChanged?.();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Cancel failed'));
    } finally {
      setBusyId('');
    }
  };

  const handleSimulateDelivery = async (id, eventName) => {
    setBusyId(id);
    setError('');
    try {
      await smsApi.simulateSandboxWebhook(id, eventName);
      await loadOutbox();
      onStatsChanged?.();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Webhook simulation failed'));
    } finally {
      setBusyId('');
    }
  };

  const handleSyncPhoneStatus = async () => {
    setSyncingStatus(true);
    setError('');
    try {
      await smsApi.syncPhoneStatus(25);
      await loadOutbox();
      onStatsChanged?.();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to sync status from phone'));
    } finally {
      setSyncingStatus(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">SMS Outbox Queue ({total})</h2>
          </div>
          <div style={{ display: 'flex', gap: '0.6rem', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={handleSyncPhoneStatus}
              disabled={syncingStatus}
            >
              <RefreshCw size={14} />
              {syncingStatus ? 'Syncing...' : 'Sync Phone Status'}
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => smsApi.downloadAuditCsv({ status: statusFilter })}
              title="Download official Delivery Audit Proof CSV"
            >
              <Download size={14} />
              Audit Proof CSV
            </button>
          </div>
        </div>

        <div
          style={{
            display: 'flex',
            gap: '0.75rem',
            flexWrap: 'wrap',
            marginBottom: '1rem',
          }}
        >
          <div style={{ position: 'relative', flex: '1 1 240px' }}>
            <Search
              size={15}
              style={{
                position: 'absolute',
                left: '0.7rem',
                top: '50%',
                transform: 'translateY(-50%)',
                color: 'var(--text-muted)',
              }}
            />
            <input
              className="input"
              style={{ paddingLeft: '2.1rem' }}
              placeholder="Search phone, message ID, provider ID, or text..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          <select
            className="select"
            style={{ width: '170px' }}
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            aria-label="Filter by status"
          >
            <option value="ALL">All Statuses</option>
            <option value="QUEUED">QUEUED</option>
            <option value="PROCESSING">PROCESSING</option>
            <option value="SENT">SENT</option>
            <option value="DELIVERED">DELIVERED</option>
            <option value="FAILED">FAILED</option>
            <option value="CANCELLED">CANCELLED</option>
          </select>
        </div>

        {error && (
          <div style={{ marginBottom: '1rem' }}>
            <ErrorState error={error} onRetry={loadOutbox} />
          </div>
        )}

        {loading ? (
          <LoadingState message="Loading SMS Outbox Queue..." />
        ) : items.length === 0 ? (
          <EmptyState
            title="Outbox queue is empty"
            description="Send a single SMS or launch a Bulk SMS campaign to populate the PostgreSQL outbox."
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Message ID</th>
                  <th>Recipient</th>
                  <th>Content</th>
                  <th>Status</th>
                  <th>Created</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {items.map((msg) => (
                  <tr key={msg.id}>
                    <td className="mono" style={{ fontSize: '0.78rem' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                        <span>{msg.id}</span>
                        <StatusBadge
                          value={msg.priority <= 2 ? 'ERROR' : msg.priority >= 7 ? 'INFO' : 'WARN'}
                          label={msg.priority <= 2 ? `P${msg.priority} URGENT` : `P${msg.priority}`}
                        />
                      </div>
                      {msg.batch_id && (
                        <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)' }}>
                          {msg.batch_id}
                        </div>
                      )}
                    </td>
                    <td className="mono">{msg.recipient_e164}</td>
                    <td style={{ maxWidth: '280px' }}>
                      <div
                        style={{
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                          whiteSpace: 'nowrap',
                        }}
                        title={msg.message_text}
                      >
                        {msg.message_text}
                      </div>
                      {msg.error_message && (
                        <div style={{ fontSize: '0.74rem', color: '#fb7185' }}>
                          {msg.error_message}
                        </div>
                      )}
                    </td>
                    <td>
                      <StatusBadge value={msg.status} />
                    </td>
                    <td style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                      {new Date(msg.created_at).toLocaleString()}
                    </td>
                    <td>
                      <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap' }}>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => setSelectedMsg(msg)}
                          title="Inspect gateway payload"
                        >
                          <Eye size={13} />
                        </button>

                        {(msg.status === 'FAILED' || msg.status === 'QUEUED') && (
                          <button
                            type="button"
                            className="btn btn-warning btn-sm"
                            disabled={busyId === msg.id}
                            onClick={() => handleRetry(msg.id, false)}
                            title="Retry dispatch"
                          >
                            <RotateCcw size={13} />
                          </button>
                        )}

                        {msg.status === 'QUEUED' && (
                          <button
                            type="button"
                            className="btn btn-danger btn-sm"
                            disabled={busyId === msg.id}
                            onClick={() => handleCancel(msg.id)}
                            title="Cancel queued SMS"
                          >
                            <XCircle size={13} />
                          </button>
                        )}

                        {msg.delivery_mode === 'SANDBOX' && msg.status === 'SENT' && (
                          <button
                            type="button"
                            className="btn btn-success btn-sm"
                            disabled={busyId === msg.id}
                            onClick={() => handleSimulateDelivery(msg.id, 'sms:delivered')}
                            title="Simulate delivery webhook"
                          >
                            <CheckCircle2 size={13} />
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
      </div>

      {selectedMsg && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Message Details"
          onClick={(e) => {
            if (e.target === e.currentTarget) setSelectedMsg(null);
          }}
        >
          <div className="modal-card" style={{ maxWidth: '560px' }}>
            <div className="card" style={{ border: 'none', boxShadow: 'none', padding: '1.25rem' }}>
              <div className="card-header">
                <h3 className="card-title">
                  <MessageSquare size={18} color="#2563eb" />
                  Message Details
                </h3>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => setSelectedMsg(null)}
                  aria-label="Close message details"
                >
                  <X size={14} />
                </button>
              </div>

              <div className="gateway-kv-grid" style={{ marginBottom: '0.9rem' }}>
                <div className="gateway-kv-label">To</div>
                <div className="gateway-kv-value mono">{selectedMsg.recipient_e164}</div>

                <div className="gateway-kv-label">Status</div>
                <div className="gateway-kv-value">
                  <StatusBadge value={selectedMsg.status} />
                </div>

                <div className="gateway-kv-label">Phone / SIM</div>
                <div className="gateway-kv-value">
                  {selectedMsg.gateway_response?.paired_device_name
                    ? `${selectedMsg.gateway_response.paired_device_name} · `
                    : ''}
                  SIM {selectedMsg.sim_number || 1}
                </div>

                <div className="gateway-kv-label">Sent At</div>
                <div className="gateway-kv-value">
                  {new Date(selectedMsg.sent_at || selectedMsg.created_at).toLocaleString()}
                </div>
              </div>

              {selectedMsg.error_message && (
                <div className="alert alert-error" style={{ marginBottom: '0.9rem' }}>
                  <span>{selectedMsg.error_message}</span>
                </div>
              )}

              <div
                style={{
                  padding: '0.85rem 1rem',
                  borderRadius: '10px',
                  background: 'var(--bg-subtle)',
                  border: '1px solid var(--border-color)',
                  marginBottom: '0.9rem',
                }}
              >
                <div
                  style={{
                    fontSize: '0.76rem',
                    fontWeight: 700,
                    color: 'var(--text-secondary)',
                    marginBottom: '0.35rem',
                  }}
                >
                  Full Message
                </div>
                <div
                  style={{
                    fontSize: '0.9rem',
                    lineHeight: 1.55,
                    color: 'var(--text-primary)',
                    whiteSpace: 'pre-wrap',
                    wordBreak: 'break-word',
                  }}
                >
                  {selectedMsg.message_text}
                </div>
              </div>

              {viewMode === 'developer' && (
                <details style={{ marginBottom: '0.9rem' }}>
                  <summary
                    style={{
                      cursor: 'pointer',
                      fontSize: '0.8rem',
                      fontWeight: 600,
                      color: 'var(--text-secondary)',
                      marginBottom: '0.4rem',
                    }}
                  >
                    Technical JSON Payload
                  </summary>
                  <pre className="code-block">{JSON.stringify(selectedMsg, null, 2)}</pre>
                </details>
              )}

              <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => setSelectedMsg(null)}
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
