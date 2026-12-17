import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Download, Pause, Play, Radio, RefreshCw, Trash2 } from 'lucide-react';
import { extractApiError, logsApi } from '../services/api';
import { EmptyState, ErrorState, LoadingState } from './EmptyState';
import { StatusBadge } from './StatusBadge';

export function LiveLogsPanel() {
  const [logs, setLogs] = useState([]);
  const [levelFilter, setLevelFilter] = useState('ALL');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [streaming, setStreaming] = useState(true);
  const [streamState, setStreamState] = useState('CONNECTING');
  const eventSourceRef = useRef(null);

  const loadInitialLogs = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await logsApi.list({
        level: levelFilter,
        search: search || undefined,
        limit: 150,
      });
      setLogs(res.items || []);
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to load logs'));
    } finally {
      setLoading(false);
    }
  }, [levelFilter, search]);

  useEffect(() => {
    loadInitialLogs();
  }, [loadInitialLogs]);

  useEffect(() => {
    if (!streaming) {
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
        eventSourceRef.current = null;
      }
      setStreamState('PAUSED');
      return undefined;
    }

    const es = logsApi.createEventSource();
    eventSourceRef.current = es;
    setStreamState('CONNECTING');

    es.addEventListener('connected', () => {
      setStreamState('STREAMING');
    });

    es.addEventListener('log', (event) => {
      try {
        const entry = JSON.parse(event.data);
        setLogs((prev) => [entry, ...prev].slice(0, 300));
      } catch {
        console.warn('Handled fallback error');
        // Ignore malformed SSE event line
      }
    });

    es.onerror = () => {
      setStreamState('RECONNECTING');
    };

    return () => {
      es.close();
      eventSourceRef.current = null;
    };
  }, [streaming]);

  const handleClear = async () => {
    setError('');
    try {
      await logsApi.clear();
      await loadInitialLogs();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to clear logs'));
    }
  };

  const handleExport = () => {
    const blob = new Blob([JSON.stringify(logs, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `gavisms-logs-${new Date().toISOString().slice(0, 19)}.json`;
    link.click();
    URL.revokeObjectURL(url);
  };

  const visibleLogs = logs.filter((entry) => {
    if (levelFilter !== 'ALL' && entry.level !== levelFilter) return false;
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      const hay = `${entry.event_type} ${entry.message} ${entry.message_id || ''}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  return (
    <div className="card">
      <div className="card-header">
        <div>
          <h2 className="card-title">
            <Radio size={18} color="#34d399" />
            Live Telemetry &amp; Gateway Logs
          </h2>
          <p className="card-subtitle">
            Real-time Server-Sent Events stream from Android SMS Gateway, Sandbox Simulator, Queue
            Worker, and Rate Limiter.
          </p>
        </div>

        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', alignItems: 'center' }}>
          <StatusBadge
            value={
              streamState === 'STREAMING' ? 'ONLINE' : streamState === 'PAUSED' ? 'PENDING' : 'WARN'
            }
            label={streamState}
          />
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => setStreaming((prev) => !prev)}
          >
            {streaming ? <Pause size={14} /> : <Play size={14} />}
            {streaming ? 'Pause Stream' : 'Resume Stream'}
          </button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={loadInitialLogs}>
            <RefreshCw size={14} />
          </button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={handleExport}>
            <Download size={14} />
            Export
          </button>
          <button type="button" className="btn btn-danger btn-sm" onClick={handleClear}>
            <Trash2 size={14} />
            Clear
          </button>
        </div>
      </div>

      <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap', marginBottom: '1rem' }}>
        <input
          className="input"
          style={{ flex: '1 1 240px' }}
          placeholder="Filter live logs by event, message ID, or text..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <select
          className="select"
          style={{ width: '160px' }}
          value={levelFilter}
          onChange={(e) => setLevelFilter(e.target.value)}
          aria-label="Filter log level"
        >
          <option value="ALL">All Levels</option>
          <option value="INFO">INFO</option>
          <option value="SUCCESS">SUCCESS</option>
          <option value="WARN">WARN</option>
          <option value="ERROR">ERROR</option>
        </select>
      </div>

      {error && (
        <div style={{ marginBottom: '1rem' }}>
          <ErrorState error={error} onRetry={loadInitialLogs} />
        </div>
      )}

      {loading && logs.length === 0 ? (
        <LoadingState message="Connecting to Live Logs stream..." />
      ) : visibleLogs.length === 0 ? (
        <EmptyState
          title="No log events match current filters"
          description="Send a test SMS or probe the Android SMS Gateway health to watch events stream in real time."
        />
      ) : (
        <div className="log-terminal" aria-live="polite">
          {visibleLogs.map((entry, idx) => (
            <div key={`${entry.id || idx}-${entry.created_at}`} className="log-row">
              <span style={{ color: 'var(--text-muted)' }}>
                {new Date(entry.created_at).toLocaleTimeString()}
              </span>
              <span>
                <StatusBadge value={entry.level} />
              </span>
              <span style={{ color: 'var(--accent-primary)', fontWeight: 600 }}>
                {entry.event_type}
              </span>
              <span style={{ color: 'var(--text-primary)', wordBreak: 'break-word' }}>
                {entry.message}
                {entry.details && (
                  <span style={{ color: 'var(--text-secondary)', marginLeft: '0.5rem' }}>
                    {JSON.stringify(entry.details)}
                  </span>
                )}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
