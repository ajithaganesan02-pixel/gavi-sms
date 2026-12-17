import React, { useCallback, useEffect, useState } from 'react';
import { Check, Copy, KeyRound, Plus, Power, ShieldOff, Trash2 } from 'lucide-react';
import { apiKeysApi, extractApiError } from '../services/api';
import { EmptyState, ErrorState, LoadingState } from './EmptyState';
import { StatusBadge } from './StatusBadge';

const AVAILABLE_SCOPES = ['sms:send', 'sms:bulk', 'sms:read'];

export function ApiKeysPanel() {
  const [keys, setKeys] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [rateLimitPerMin, setRateLimitPerMin] = useState('');
  const [scopes, setScopes] = useState(['sms:send', 'sms:bulk', 'sms:read']);
  const [creating, setCreating] = useState(false);

  const [createdKeySecret, setCreatedKeySecret] = useState('');
  const [copied, setCopied] = useState(false);

  const loadKeys = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const list = await apiKeysApi.list();
      setKeys(list || []);
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to load API keys'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadKeys();
  }, [loadKeys]);

  const toggleScope = (scope) => {
    setScopes((prev) =>
      prev.includes(scope) ? prev.filter((s) => s !== scope) : [...prev, scope]
    );
  };

  const handleCreate = async (e) => {
    e.preventDefault();
    setCreating(true);
    setError('');
    setCreatedKeySecret('');
    try {
      const res = await apiKeysApi.create({
        name,
        description: description || null,
        scopes: scopes.length > 0 ? scopes : ['sms:send'],
        rate_limit_per_min: rateLimitPerMin ? Number(rateLimitPerMin) : null,
      });
      setCreatedKeySecret(res.raw_key);
      setName('');
      setDescription('');
      setRateLimitPerMin('');
      await loadKeys();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to create API key'));
    } finally {
      setCreating(false);
    }
  };

  const handleCopy = async () => {
    if (!createdKeySecret) return;
    try {
      await navigator.clipboard.writeText(createdKeySecret);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      console.warn('Handled fallback error');
      setCopied(false);
    }
  };

  const handleToggleActive = async (keyItem) => {
    setError('');
    try {
      if (keyItem.is_active) {
        await apiKeysApi.revoke(keyItem.id);
      } else {
        await apiKeysApi.activate(keyItem.id);
      }
      await loadKeys();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to update API key state'));
    }
  };

  const handleDelete = async (keyItem) => {
    setError('');
    try {
      await apiKeysApi.remove(keyItem.id);
      await loadKeys();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to delete API key'));
    }
  };

  const apiHost = typeof window !== 'undefined' ? window.location.origin : '';

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">
              <KeyRound size={18} color="#fbbf24" />
              Issue Programmatic API Key
            </h2>
            <p className="card-subtitle">
              Keys are SHA-256 hashed in PostgreSQL. External GaviTech services authenticate via{' '}
              <span className="mono">X-API-Key</span>.
            </p>
          </div>
        </div>

        {createdKeySecret && (
          <div className="alert alert-success" style={{ marginBottom: '1rem', flexWrap: 'wrap' }}>
            <div>
              <strong>Copy your new API key now (shown only once):</strong>
              <div className="mono" style={{ marginTop: '0.3rem', wordBreak: 'break-all' }}>
                {createdKeySecret}
              </div>
            </div>
            <button type="button" className="btn btn-secondary btn-sm" onClick={handleCopy}>
              {copied ? <Check size={14} /> : <Copy size={14} />}
              {copied ? 'Copied' : 'Copy Key'}
            </button>
          </div>
        )}

        {error && (
          <div style={{ marginBottom: '1rem' }}>
            <ErrorState error={error} onRetry={loadKeys} />
          </div>
        )}

        <form onSubmit={handleCreate} className="form-grid">
          <div className="form-group">
            <label className="form-label" htmlFor="key-name">
              Service / App Name
            </label>
            <input
              id="key-name"
              className="input"
              placeholder="e.g. Watchman Gate Alert Service"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="key-rl">
              Custom Per-Min Limit (optional)
            </label>
            <input
              id="key-rl"
              className="input"
              type="number"
              min={1}
              max={1000}
              placeholder="Inherits global limit"
              value={rateLimitPerMin}
              onChange={(e) => setRateLimitPerMin(e.target.value)}
            />
          </div>

          <div className="form-group full">
            <label className="form-label" htmlFor="key-desc">
              Description
            </label>
            <input
              id="key-desc"
              className="input"
              placeholder="Purpose or environment"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </div>

          <div className="form-group full">
            <span className="form-label">Permissions (Scopes)</span>
            <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap' }}>
              {AVAILABLE_SCOPES.map((sc) => (
                <label key={sc} className="checkbox-row mono">
                  <input
                    type="checkbox"
                    checked={scopes.includes(sc)}
                    onChange={() => toggleScope(sc)}
                  />
                  {sc}
                </label>
              ))}
            </div>
          </div>

          <div className="form-group full">
            <button type="submit" className="btn btn-primary" disabled={creating}>
              <Plus size={16} />
              {creating ? 'Generating...' : 'Generate API Key'}
            </button>
          </div>
        </form>
      </div>

      <div className="card">
        <div className="card-header">
          <h3 className="card-title">Issued API Keys ({keys.length})</h3>
        </div>

        {loading ? (
          <LoadingState message="Loading API keys..." />
        ) : keys.length === 0 ? (
          <EmptyState
            title="No API keys issued yet"
            description="Generate an API key above to let Watchman, EduTrack, or external apps send SMS."
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Prefix</th>
                  <th>Scopes</th>
                  <th>Status</th>
                  <th>Usage</th>
                  <th>Last Used</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {keys.map((k) => (
                  <tr key={k.id}>
                    <td>
                      <strong>{k.name}</strong>
                      {k.description && (
                        <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
                          {k.description}
                        </div>
                      )}
                    </td>
                    <td className="mono">{k.key_prefix}...</td>
                    <td>
                      <div style={{ display: 'flex', gap: '0.3rem', flexWrap: 'wrap' }}>
                        {k.scopes.map((sc) => (
                          <StatusBadge key={sc} value="INFO" label={sc} />
                        ))}
                      </div>
                    </td>
                    <td>
                      <StatusBadge
                        value={k.is_active ? 'ACTIVE' : 'REVOKED'}
                        label={k.is_active ? 'ACTIVE' : 'REVOKED'}
                      />
                    </td>
                    <td className="mono">{k.usage_count}</td>
                    <td style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                      {k.last_used_at ? new Date(k.last_used_at).toLocaleString() : 'Never'}
                    </td>
                    <td>
                      <div style={{ display: 'flex', gap: '0.35rem' }}>
                        <button
                          type="button"
                          className={`btn btn-sm ${k.is_active ? 'btn-warning' : 'btn-success'}`}
                          onClick={() => handleToggleActive(k)}
                          title={k.is_active ? 'Revoke key' : 'Re-activate key'}
                        >
                          {k.is_active ? <ShieldOff size={13} /> : <Power size={13} />}
                        </button>
                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          onClick={() => handleDelete(k)}
                          title="Delete key"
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

      <div className="card">
        <h3 className="card-title" style={{ marginBottom: '0.65rem' }}>
          Quick Integration Snippet
        </h3>
        <pre className="code-block">{`curl -X POST "${apiHost}/api/v1/sms/send" \\
  -H "Content-Type: application/json" \\
  -H "X-API-Key: <YOUR_GAVISMS_API_KEY>" \\
  -d '{"recipient": "+919876543210", "message": "OTP: 482910"}'`}</pre>
      </div>
    </div>
  );
}
