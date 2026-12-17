import React, { useCallback, useEffect, useState } from 'react';
import { Plus, RefreshCw, Send, Trash2, Webhook } from 'lucide-react';
import { extractApiError, webhooksApi } from '../services/api';
import { EmptyState, ErrorState, LoadingState } from './EmptyState';
import { StatusBadge } from './StatusBadge';

const WEBHOOK_EVENTS = [
  'sms:received',
  'sms:sent',
  'sms:delivered',
  'sms:failed',
  'sms:cancelled',
  'system:ping',
];

export function WebhooksPanel() {
  const [hooks, setHooks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [name, setName] = useState('');
  const [url, setUrl] = useState('');
  const [eventType, setEventType] = useState('sms:received');
  const [syncToDevice, setSyncToDevice] = useState(true);
  const [creating, setCreating] = useState(false);
  const [busyId, setBusyId] = useState('');

  const loadHooks = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await webhooksApi.list();
      setHooks(data || []);
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to load webhook subscriptions'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadHooks();
  }, [loadHooks]);

  const handleCreate = async (e) => {
    e.preventDefault();
    setCreating(true);
    setError('');
    try {
      await webhooksApi.create({
        name,
        url,
        event_type: eventType,
        sync_to_device: syncToDevice,
      });
      setName('');
      setUrl('');
      await loadHooks();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to register webhook'));
    } finally {
      setCreating(false);
    }
  };

  const handleTest = async (id) => {
    setBusyId(id);
    setError('');
    try {
      await webhooksApi.test(id);
      await loadHooks();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Webhook test failed'));
    } finally {
      setBusyId('');
    }
  };

  const handleDelete = async (id) => {
    setBusyId(id);
    setError('');
    try {
      await webhooksApi.remove(id);
      await loadHooks();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to delete webhook'));
    } finally {
      setBusyId('');
    }
  };

  const origin = typeof window !== 'undefined' ? window.location.origin : '';

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">
              <Webhook size={18} color="#2563eb" />
              Register Event Webhook
            </h2>
            <p className="card-subtitle">
              Receive real-time HTTP callbacks when SMS messages are received, sent, delivered, or
              fail. Inbound device webhook receiver:{' '}
              <span className="mono">{origin}/api/v1/webhooks/smsgate</span>
            </p>
          </div>
        </div>

        {error && (
          <div style={{ marginBottom: '1rem' }}>
            <ErrorState error={error} onRetry={loadHooks} />
          </div>
        )}

        <form onSubmit={handleCreate} className="form-grid">
          <div className="form-group">
            <label className="form-label" htmlFor="wh-name">
              Subscription Name
            </label>
            <input
              id="wh-name"
              className="input"
              placeholder="e.g. Watchman Delivery Hook"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="wh-event">
              Trigger Event
            </label>
            <select
              id="wh-event"
              className="select mono"
              value={eventType}
              onChange={(e) => setEventType(e.target.value)}
            >
              {WEBHOOK_EVENTS.map((ev) => (
                <option key={ev} value={ev}>
                  {ev}
                </option>
              ))}
            </select>
          </div>

          <div className="form-group full">
            <label className="form-label" htmlFor="wh-url">
              Destination Callback URL
            </label>
            <input
              id="wh-url"
              className="input mono"
              type="url"
              placeholder="https://your-service.internal/hooks/sms"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              required
            />
          </div>

          <div className="form-group full">
            <label className="checkbox-row">
              <input
                type="checkbox"
                checked={syncToDevice}
                onChange={(e) => setSyncToDevice(e.target.checked)}
              />
              Also register directly on connected Android phone gateway (/webhooks)
            </label>
          </div>

          <div className="form-group full">
            <button type="submit" className="btn btn-primary" disabled={creating}>
              <Plus size={16} />
              {creating ? 'Registering...' : 'Register Webhook'}
            </button>
          </div>
        </form>
      </div>

      <div className="card">
        <div className="card-header">
          <h3 className="card-title">Configured Webhooks ({hooks.length})</h3>
          <button type="button" className="btn btn-secondary btn-sm" onClick={loadHooks}>
            <RefreshCw size={14} />
            Refresh
          </button>
        </div>

        {loading ? (
          <LoadingState message="Loading webhooks..." />
        ) : hooks.length === 0 ? (
          <EmptyState
            title="No webhooks registered"
            description="Add a webhook endpoint above to subscribe to SMS delivery and incoming message events."
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Event</th>
                  <th>Target URL</th>
                  <th>Device Sync</th>
                  <th>Last Status</th>
                  <th>Deliveries</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {hooks.map((h) => (
                  <tr key={h.id}>
                    <td>
                      <strong>{h.name}</strong>
                      <div
                        className="mono"
                        style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}
                      >
                        {h.id}
                      </div>
                    </td>
                    <td className="mono">
                      <StatusBadge value="INFO" label={h.event_type} />
                    </td>
                    <td className="mono" style={{ maxWidth: '240px', wordBreak: 'break-all' }}>
                      {h.url}
                    </td>
                    <td>
                      <StatusBadge
                        value={h.synced_to_device ? 'ONLINE' : 'PENDING'}
                        label={h.synced_to_device ? 'SYNCED' : 'LOCAL ONLY'}
                      />
                    </td>
                    <td className="mono">{h.last_status || '—'}</td>
                    <td className="mono">{h.delivery_count}</td>
                    <td>
                      <div style={{ display: 'flex', gap: '0.35rem' }}>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          disabled={busyId === h.id}
                          onClick={() => handleTest(h.id)}
                          title="Send test webhook payload"
                        >
                          <Send size={13} />
                        </button>
                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          disabled={busyId === h.id}
                          onClick={() => handleDelete(h.id)}
                          title="Delete webhook"
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
