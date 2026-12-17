import React, { useCallback, useEffect, useState } from 'react';
import {
  Check,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Download,
  Mail,
  MailOpen,
  MessageSquare,
  MoreVertical,
  Pin,
  PinOff,
  RefreshCw,
  Search,
  Trash2,
  Users,
} from 'lucide-react';
import { extractApiError, inboxApi } from '../services/api';
import { EmptyState, ErrorState, LoadingState } from './EmptyState';
import { InboxDetailsDrawer } from './inbox/InboxDetailsDrawer';
import { formatInboxTimestamp, resolveAvatarMeta, truncateOverview } from './inbox/inboxUtils';

const PAGE_SIZE = 10;

export function InboxPanel({ user, gatewayConfig, phoneStatus, onStatsChanged }) {
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [summary, setSummary] = useState({
    total_messages: 0,
    recent_7d: 0,
    unique_senders: 0,
    unread_count: 0,
  });

  const [dateRange, setDateRange] = useState('7d');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);

  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const [selectedIds, setSelectedIds] = useState([]);
  const [activeMessage, setActiveMessage] = useState(null);
  const [openMenuId, setOpenMenuId] = useState(null);
  const [confirmDelete, setConfirmDelete] = useState(null); // { mode: 'single'|'bulk', ids: string[], label: string }
  const [deleting, setDeleting] = useState(false);

  const loadInbox = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await inboxApi.list({
        limit: PAGE_SIZE,
        offset: (page - 1) * PAGE_SIZE,
        date_range: dateRange,
        search: search.trim() || undefined,
      });
      const fetched = res.items || [];
      setItems(fetched);
      setTotal(res.total || 0);
      if (res.summary) {
        setSummary(res.summary);
      }
      setActiveMessage((prev) => (prev ? fetched.find((m) => m.id === prev.id) || prev : null));
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to load incoming replies'));
    } finally {
      setLoading(false);
    }
  }, [page, dateRange, search]);

  useEffect(() => {
    loadInbox();
  }, [loadInbox]);

  useEffect(() => {
    if (!openMenuId) return undefined;
    const handleDocClick = () => setOpenMenuId(null);
    window.addEventListener('click', handleDocClick);
    return () => window.removeEventListener('click', handleDocClick);
  }, [openMenuId]);

  const handleSyncFromPhone = async () => {
    setSyncing(true);
    setError('');
    setNotice('');
    try {
      const res = await inboxApi.syncFromPhone(50);
      setNotice(
        `Synced ${res.imported} new incoming SMS from Android phone (${res.fetched} fetched).`
      );
      await loadInbox();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Could not sync incoming SMS from phone'));
    } finally {
      setSyncing(false);
    }
  };

  const handleUpdateState = async (msg, patch) => {
    setOpenMenuId(null);
    setError('');
    try {
      const updated = await inboxApi.updateMessage(msg.id, patch);
      setItems((prev) => prev.map((m) => (m.id === msg.id ? updated : m)));
      if (activeMessage?.id === msg.id) {
        setActiveMessage(updated);
      }
      await loadInbox();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to update message status'));
    }
  };

  const handleBulkMarkRead = async () => {
    if (!selectedIds.length) return;
    setError('');
    try {
      await inboxApi.bulkAction(selectedIds, 'mark_read');
      setSelectedIds([]);
      await loadInbox();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to mark selected messages as read'));
    }
  };

  const handleConfirmDelete = async () => {
    if (!confirmDelete || deleting) return;
    setDeleting(true);
    setError('');
    try {
      if (confirmDelete.mode === 'single') {
        await inboxApi.deleteMessage(confirmDelete.ids[0]);
      } else {
        await inboxApi.bulkAction(confirmDelete.ids, 'delete');
      }
      if (activeMessage && confirmDelete.ids.includes(activeMessage.id)) {
        setActiveMessage(null);
      }
      setSelectedIds((prev) => prev.filter((id) => !confirmDelete.ids.includes(id)));
      setConfirmDelete(null);
      await loadInbox();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to delete incoming message(s)'));
    } finally {
      setDeleting(false);
    }
  };

  const toggleSelectOne = (id) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const visibleIds = items.map((m) => m.id);
  const allVisibleSelected =
    visibleIds.length > 0 && visibleIds.every((id) => selectedIds.includes(id));

  const toggleSelectAll = () => {
    if (allVisibleSelected) {
      setSelectedIds((prev) => prev.filter((id) => !visibleIds.includes(id)));
    } else {
      setSelectedIds((prev) => Array.from(new Set([...prev, ...visibleIds])));
    }
  };

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const rangeStart = total === 0 ? 0 : (safePage - 1) * PAGE_SIZE + 1;
  const rangeEnd = Math.min(total, safePage * PAGE_SIZE);

  const smsReady =
    gatewayConfig?.is_enabled !== false &&
    (phoneStatus === 'ONLINE' ||
      gatewayConfig?.mode === 'FORCE_SANDBOX' ||
      gatewayConfig?.mode === 'AUTO_FALLBACK');

  const smsStatusLabel =
    gatewayConfig?.is_enabled === false ? 'SMS Paused' : smsReady ? 'SMS Ready' : 'Phone Offline';

  const pageNumbers = Array.from({ length: totalPages }, (_, idx) => idx + 1).slice(
    Math.max(0, safePage - 3),
    Math.max(5, safePage + 2)
  );

  return (
    <div className={`inbox-workspace-layout ${activeMessage ? 'with-drawer' : ''}`}>
      {/* Left Main Content */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem', minWidth: 0 }}>
        {/* Header Bar */}
        <div
          className="card"
          style={{
            padding: '1rem 1.2rem',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: '0.85rem',
            flexWrap: 'wrap',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.8rem' }}>
            <div className="brand-icon" style={{ width: '42px', height: '42px' }}>
              <MessageSquare size={20} />
            </div>
            <h2 style={{ fontSize: '1.22rem', fontWeight: 800, color: 'var(--text-primary)' }}>
              Incoming Replies
            </h2>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem', flexWrap: 'wrap' }}>
            <span className={`badge ${smsReady ? 'badge-success' : 'badge-warning'}`}>
              <span
                style={{
                  width: '7px',
                  height: '7px',
                  borderRadius: '999px',
                  background: smsReady ? '#10b981' : '#f59e0b',
                }}
              />
              {smsStatusLabel}
            </span>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={handleSyncFromPhone}
              disabled={syncing}
            >
              <Download size={14} />
              {syncing ? 'Syncing...' : 'Sync from Phone'}
            </button>
          </div>
        </div>

        {/* 3 Compact Summary Cards */}
        <div className="inbox-summary-grid">
          <div className="metric-tint-card blue">
            <div className="inbox-avatar" style={{ background: '#dbeafe', color: '#2563eb' }}>
              <MessageSquare size={18} />
            </div>
            <div>
              <div style={{ fontSize: '1.38rem', fontWeight: 800 }}>
                {(summary.total_messages ?? 0).toLocaleString()}
              </div>
              <div style={{ fontSize: '0.77rem', color: 'var(--text-secondary)', fontWeight: 600 }}>
                Total Messages
              </div>
            </div>
          </div>

          <div className="metric-tint-card green">
            <div className="inbox-avatar" style={{ background: '#d1fae5', color: '#059669' }}>
              <CheckCircle2 size={18} />
            </div>
            <div>
              <div style={{ fontSize: '1.38rem', fontWeight: 800, color: '#047857' }}>
                {(summary.recent_7d ?? 0).toLocaleString()}
              </div>
              <div style={{ fontSize: '0.77rem', color: '#065f46', fontWeight: 600 }}>
                Recent (Last 7 Days)
              </div>
            </div>
          </div>

          <div className="metric-tint-card purple">
            <div className="inbox-avatar" style={{ background: '#ede9fe', color: '#7c3aed' }}>
              <Users size={18} />
            </div>
            <div>
              <div style={{ fontSize: '1.38rem', fontWeight: 800, color: '#6d28d9' }}>
                {(summary.unique_senders ?? 0).toLocaleString()}
              </div>
              <div style={{ fontSize: '0.77rem', color: '#5b21b6', fontWeight: 600 }}>
                Unique Senders
              </div>
            </div>
          </div>
        </div>

        {/* Search & Date Filters */}
        <div className="card" style={{ padding: '0.8rem 1rem' }}>
          <div className="inbox-toolbar">
            <select
              className="select"
              value={dateRange}
              onChange={(e) => {
                setDateRange(e.target.value);
                setPage(1);
              }}
              aria-label="Filter incoming replies by date range"
            >
              <option value="7d">Last 7 Days</option>
              <option value="today">Today</option>
              <option value="30d">Last 30 Days</option>
              <option value="all">All Time</option>
            </select>

            <div style={{ position: 'relative' }}>
              <input
                className="input"
                style={{ paddingLeft: '2.05rem' }}
                placeholder="Search by mobile number..."
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
              />
              <Search
                size={14}
                style={{
                  position: 'absolute',
                  left: '0.7rem',
                  top: '50%',
                  transform: 'translateY(-50%)',
                  color: 'var(--text-muted)',
                }}
              />
            </div>

            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={loadInbox}
              disabled={loading}
            >
              <RefreshCw size={14} />
              Refresh
            </button>
          </div>
        </div>

        {notice && (
          <div className="alert alert-success">
            <span>{notice}</span>
          </div>
        )}

        {error && <ErrorState error={error} onRetry={loadInbox} />}

        {/* Message List Card */}
        <div className="inbox-list-card">
          {/* Bulk Selection Header */}
          <div className="inbox-bulk-bar">
            <label
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '0.55rem',
                fontSize: '0.84rem',
                fontWeight: 600,
                cursor: 'pointer',
              }}
            >
              <input
                type="checkbox"
                checked={allVisibleSelected}
                onChange={toggleSelectAll}
                disabled={items.length === 0}
              />
              <span>
                Select All{selectedIds.length > 0 ? ` (${selectedIds.length} selected)` : ''}
              </span>
            </label>

            {selectedIds.length > 0 && (
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={handleBulkMarkRead}
                  style={{ color: '#1d4ed8' }}
                >
                  <Check size={14} />
                  Mark as Read
                </button>
                <button
                  type="button"
                  className="btn btn-danger btn-sm"
                  onClick={() =>
                    setConfirmDelete({
                      mode: 'bulk',
                      ids: selectedIds,
                      label: `${selectedIds.length} selected message(s)`,
                    })
                  }
                >
                  <Trash2 size={14} />
                  Delete
                </button>
              </div>
            )}
          </div>

          {loading ? (
            <LoadingState message="Loading incoming replies..." />
          ) : items.length === 0 ? (
            <EmptyState
              title="No incoming messages found"
              description={
                dateRange !== 'all' || search.trim()
                  ? 'Try switching the date filter to All Time or clearing your search.'
                  : 'Replies received on your workspace phone SIM or synced inbox will appear here.'
              }
            />
          ) : (
            <div>
              {items.map((msg) => {
                const avatar = resolveAvatarMeta(msg.sender_group, user?.organization_category);
                const AvatarIcon = avatar.Icon;
                const isSelected = selectedIds.includes(msg.id);
                const isActive = activeMessage?.id === msg.id;
                const rowClasses = [
                  'inbox-row',
                  !msg.is_read ? 'unread' : '',
                  isActive ? 'selected' : '',
                ]
                  .filter(Boolean)
                  .join(' ');

                return (
                  <div
                    key={msg.id}
                    role="button"
                    tabIndex={0}
                    className={rowClasses}
                    onClick={() => {
                      setOpenMenuId(null);
                      setActiveMessage(msg);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        setActiveMessage(msg);
                      }
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={isSelected}
                      aria-label={`Select message from ${msg.sender_phone}`}
                      onClick={(e) => e.stopPropagation()}
                      onChange={() => toggleSelectOne(msg.id)}
                    />

                    <div
                      className="inbox-avatar"
                      style={{ background: avatar.bg, color: avatar.color }}
                    >
                      <AvatarIcon size={18} />
                    </div>

                    <div style={{ minWidth: 0 }}>
                      <div
                        style={{
                          fontWeight: msg.is_read ? 600 : 700,
                          fontSize: '0.92rem',
                          color: 'var(--text-primary)',
                        }}
                      >
                        {msg.sender_name || msg.sender_phone}
                      </div>
                      <div
                        className="mono"
                        style={{ fontSize: '0.76rem', color: 'var(--text-secondary)' }}
                      >
                        {msg.sender_phone}
                      </div>
                      <div
                        style={{
                          fontSize: '0.82rem',
                          color: 'var(--text-secondary)',
                          marginTop: '0.15rem',
                          whiteSpace: 'nowrap',
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                        }}
                      >
                        {truncateOverview(msg.message_text, 60)}
                      </div>
                    </div>

                    <div
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: '0.55rem',
                        flexShrink: 0,
                      }}
                    >
                      <span
                        style={{
                          fontSize: '0.76rem',
                          color: 'var(--text-muted)',
                          whiteSpace: 'nowrap',
                        }}
                      >
                        {formatInboxTimestamp(msg.received_at)}
                      </span>
                      {msg.is_pinned && <Pin size={14} color="#2563eb" title="Pinned message" />}
                      {!msg.is_read && (
                        <span
                          title="Unread message"
                          style={{
                            width: '8px',
                            height: '8px',
                            borderRadius: '999px',
                            background: '#10b981',
                            display: 'inline-block',
                          }}
                        />
                      )}
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        style={{
                          padding: '0.28rem 0.35rem',
                          borderColor: 'transparent',
                          background: 'transparent',
                        }}
                        aria-label="Message actions"
                        onClick={(e) => {
                          e.stopPropagation();
                          setOpenMenuId((prev) => (prev === msg.id ? null : msg.id));
                        }}
                      >
                        <MoreVertical size={15} />
                      </button>
                    </div>

                    {openMenuId === msg.id && (
                      <div
                        className="inbox-menu-popover"
                        role="menu"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <button
                          type="button"
                          className="inbox-menu-item"
                          onClick={() => handleUpdateState(msg, { is_pinned: !msg.is_pinned })}
                        >
                          {msg.is_pinned ? <PinOff size={14} /> : <Pin size={14} />}
                          {msg.is_pinned ? 'Unpin Message' : 'Pin Message'}
                        </button>
                        <button
                          type="button"
                          className="inbox-menu-item"
                          onClick={() => handleUpdateState(msg, { is_read: !msg.is_read })}
                        >
                          {msg.is_read ? <Mail size={14} /> : <MailOpen size={14} />}
                          {msg.is_read ? 'Mark as Unread' : 'Mark as Read'}
                        </button>
                        <button
                          type="button"
                          className="inbox-menu-item danger"
                          onClick={() => {
                            setOpenMenuId(null);
                            setConfirmDelete({
                              mode: 'single',
                              ids: [msg.id],
                              label: `message from ${msg.sender_name || msg.sender_phone}`,
                            });
                          }}
                        >
                          <Trash2 size={14} />
                          Delete Message
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {/* Pagination Footer */}
          <div className="inbox-pagination-bar">
            <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
              Showing <strong>{rangeStart}</strong> - <strong>{rangeEnd}</strong> of{' '}
              <strong>{total.toLocaleString()}</strong> messages
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '0.3rem' }}>
              <button
                type="button"
                className="page-btn"
                disabled={safePage <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                aria-label="Previous page"
              >
                <ChevronLeft size={14} />
              </button>
              {pageNumbers.map((num) => (
                <button
                  key={num}
                  type="button"
                  className={`page-btn ${num === safePage ? 'active' : ''}`}
                  onClick={() => setPage(num)}
                >
                  {num}
                </button>
              ))}
              <button
                type="button"
                className="page-btn"
                disabled={safePage >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                aria-label="Next page"
              >
                <ChevronRight size={14} />
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Right Side Message Details Drawer (~30-34% width on desktop, full screen on <=1080px) */}
      <InboxDetailsDrawer
        message={activeMessage}
        orgCategory={user?.organization_category}
        onClose={() => setActiveMessage(null)}
        onReplySent={onStatsChanged}
      />

      {/* Delete Confirmation Modal */}
      {confirmDelete && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Confirm Message Deletion"
          onClick={(e) => {
            if (e.target === e.currentTarget && !deleting) setConfirmDelete(null);
          }}
        >
          <div className="modal-card" style={{ maxWidth: '430px' }}>
            <h3 style={{ fontSize: '1.05rem', fontWeight: 700, marginBottom: '0.45rem' }}>
              Confirm Delete
            </h3>
            <p
              style={{ fontSize: '0.86rem', color: 'var(--text-secondary)', marginBottom: '1rem' }}
            >
              Are you sure you want to permanently delete {confirmDelete.label} from{' '}
              <strong>{user?.organization_name || 'this workspace'}</strong>?
            </p>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.5rem' }}>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setConfirmDelete(null)}
                disabled={deleting}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-sm"
                style={{ background: '#dc2626', borderColor: '#dc2626', color: '#ffffff' }}
                onClick={handleConfirmDelete}
                disabled={deleting}
              >
                <Trash2 size={14} />
                {deleting ? 'Deleting...' : 'Delete'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
