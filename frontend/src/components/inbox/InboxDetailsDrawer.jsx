import React, { useEffect, useState } from 'react';
import {
  ArrowLeft,
  CheckCircle2,
  Clock,
  Cpu,
  FileText,
  MessageSquare,
  Send,
  X,
} from 'lucide-react';
import { extractApiError, smsApi } from '../../services/api';
import { formatFullTimestamp, resolveAvatarMeta, truncateOverview } from './inboxUtils';

export function InboxDetailsDrawer({ message, orgCategory, onClose, onReplySent }) {
  const [replyText, setReplyText] = useState('');
  const [sending, setSending] = useState(false);
  const [replyError, setReplyError] = useState('');
  const [replySuccess, setReplySuccess] = useState('');

  useEffect(() => {
    setReplyText('');
    setReplyError('');
    setReplySuccess('');
  }, [message?.id]);

  if (!message) return null;

  const avatar = resolveAvatarMeta(message.sender_group, orgCategory);
  const AvatarIcon = avatar.Icon;
  const senderTitle = message.sender_name || message.sender_phone;
  const charCount = replyText.length;

  const handleSendReply = async (e) => {
    e.preventDefault();
    if (!replyText.trim() || sending) return;
    setSending(true);
    setReplyError('');
    setReplySuccess('');
    try {
      const res = await smsApi.send({
        recipient: message.sender_phone,
        message: replyText.trim(),
        sim_number: message.sim_number || 1,
        priority: 3,
        dispatch_immediately: true,
      });
      setReplySuccess(
        `Reply queued/sent to ${message.sender_phone} (${res.status} · SIM ${res.sim_number}).`
      );
      setReplyText('');
      onReplySent?.();
    } catch (err) {
      console.error(err);
      setReplyError(extractApiError(err, 'Failed to send SMS reply'));
    } finally {
      setSending(false);
    }
  };

  return (
    <aside className="inbox-drawer" aria-label="Message Details">
      {/* Drawer Header */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          paddingBottom: '0.75rem',
          borderBottom: '1px solid var(--border-color)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            style={{ padding: '0.3rem 0.45rem' }}
            onClick={onClose}
            aria-label="Back to inbox list"
          >
            <ArrowLeft size={15} />
          </button>
          <h3 style={{ fontSize: '1.02rem', fontWeight: 700, color: 'var(--text-primary)' }}>
            Message Details
          </h3>
        </div>
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          style={{ padding: '0.3rem 0.45rem' }}
          onClick={onClose}
          aria-label="Close details panel"
        >
          <X size={15} />
        </button>
      </div>

      {/* Sender Info Card */}
      <div
        style={{
          padding: '0.85rem',
          borderRadius: '10px',
          background: 'var(--bg-subtle)',
          border: '1px solid var(--border-color)',
          display: 'flex',
          flexDirection: 'column',
          gap: '0.65rem',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
          <div className="inbox-avatar" style={{ background: avatar.bg, color: avatar.color }}>
            <AvatarIcon size={18} />
          </div>
          <div style={{ minWidth: 0 }}>
            <div style={{ fontWeight: 700, fontSize: '0.96rem', color: 'var(--text-primary)' }}>
              {senderTitle}
            </div>
            <div className="mono" style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
              {message.sender_phone}
            </div>
          </div>
        </div>

        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '0.8rem',
            flexWrap: 'wrap',
            fontSize: '0.76rem',
            color: 'var(--text-secondary)',
            paddingTop: '0.45rem',
            borderTop: '1px solid var(--border-color)',
          }}
        >
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}>
            <Cpu size={13} color="#2563eb" />
            SIM {message.sim_number || 1} ({message.source || 'GATEWAY'})
          </span>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}>
            <Clock size={13} color="#64748b" />
            {formatFullTimestamp(message.received_at)}
          </span>
        </div>
      </div>

      {/* Short Message Overview */}
      <div
        style={{
          padding: '0.8rem 0.9rem',
          borderRadius: '10px',
          background: '#eff6ff',
          border: '1px solid #bfdbfe',
        }}
      >
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '0.4rem',
            fontSize: '0.8rem',
            fontWeight: 700,
            color: '#1e3a8a',
            marginBottom: '0.25rem',
          }}
        >
          <MessageSquare size={14} color="#2563eb" />
          Message Overview
        </div>
        <div style={{ fontSize: '0.83rem', color: '#1e40af' }}>
          {truncateOverview(message.message_text, 64)}
        </div>
      </div>

      {/* Full Message Content */}
      <div
        style={{
          padding: '0.9rem',
          borderRadius: '10px',
          background: 'var(--bg-card)',
          border: '1px solid var(--border-color)',
        }}
      >
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '0.4rem',
            fontSize: '0.82rem',
            fontWeight: 700,
            color: 'var(--text-primary)',
            marginBottom: '0.45rem',
          }}
        >
          <FileText size={14} color="#2563eb" />
          Full Message
        </div>
        <div
          style={{
            fontSize: '0.88rem',
            lineHeight: 1.55,
            color: 'var(--text-primary)',
            whiteSpace: 'pre-wrap',
            wordBreak: 'break-word',
          }}
        >
          {message.message_text}
        </div>
      </div>

      {/* Reply Composer */}
      <form
        onSubmit={handleSendReply}
        style={{
          padding: '0.9rem',
          borderRadius: '10px',
          background: 'var(--bg-subtle)',
          border: '1px solid var(--border-color)',
          display: 'flex',
          flexDirection: 'column',
          gap: '0.65rem',
        }}
      >
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '0.4rem',
            fontSize: '0.84rem',
            fontWeight: 700,
          }}
        >
          <Send size={14} color="#2563eb" />
          Reply to <span className="mono">{message.sender_phone}</span>
        </div>

        {replyError && (
          <div
            className="alert alert-error"
            style={{ fontSize: '0.78rem', padding: '0.5rem 0.65rem' }}
          >
            <span>{replyError}</span>
          </div>
        )}
        {replySuccess && (
          <div
            className="alert alert-success"
            style={{ fontSize: '0.78rem', padding: '0.5rem 0.65rem' }}
          >
            <span style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
              <CheckCircle2 size={14} />
              {replySuccess}
            </span>
          </div>
        )}

        <div style={{ position: 'relative' }}>
          <textarea
            className="textarea"
            rows={3}
            placeholder="Type your reply message..."
            value={replyText}
            onChange={(e) => setReplyText(e.target.value)}
            maxLength={1600}
            required
          />
          <div
            style={{
              textAlign: 'right',
              fontSize: '0.72rem',
              color: 'var(--text-muted)',
              marginTop: '0.2rem',
            }}
          >
            {charCount} / 160{charCount > 160 ? ` (${Math.ceil(charCount / 160)} segments)` : ''}
          </div>
        </div>

        <button
          type="submit"
          className="btn btn-primary"
          style={{ width: '100%' }}
          disabled={sending || !replyText.trim()}
        >
          <Send size={14} />
          {sending ? 'Sending Reply...' : 'Send Reply'}
        </button>
      </form>
    </aside>
  );
}
