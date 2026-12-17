import React, { useMemo, useState } from 'react';
import { ArrowRight, FileSpreadsheet, FileUp, Search, Trash2, User, Users } from 'lucide-react';

export function StepSelectRecipients({
  contactGroups = [],
  allContacts = [],
  selectedGroups = [],
  selectedContacts = [],
  rawText = '',
  uploadedCsvMeta = null,
  onToggleGroup,
  onToggleContact,
  onOpenCsvModal,
  onClearCsv,
  onNext,
}) {
  const [subTab, setSubTab] = useState('groups'); // 'groups' | 'teams' | 'contacts'
  const [search, setSearch] = useState('');

  const filteredGroups = useMemo(() => {
    const q = search.trim().toLowerCase();
    return contactGroups.filter((g) => !q || g.group_name.toLowerCase().includes(q));
  }, [contactGroups, search]);

  const filteredContacts = useMemo(() => {
    const q = search.trim().toLowerCase();
    return allContacts.filter(
      (c) =>
        !q ||
        c.full_name.toLowerCase().includes(q) ||
        c.phone_e164.toLowerCase().includes(q) ||
        c.group_name.toLowerCase().includes(q)
    );
  }, [allContacts, search]);

  const groupTotal = contactGroups
    .filter((g) => selectedGroups.includes(g.group_name))
    .reduce((sum, g) => sum + g.count, 0);
  const individualCount = selectedContacts.length;
  const csvCount = rawText.trim() ? uploadedCsvMeta?.totalValid || 1 : 0;
  const totalSelected =
    groupTotal + individualCount + (groupTotal === 0 && individualCount === 0 ? csvCount : 0);
  const hasAnySelection =
    selectedGroups.length > 0 || selectedContacts.length > 0 || rawText.trim().length > 0;

  return (
    <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      <div className="card-header" style={{ marginBottom: 0 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
          <div
            className="inbox-avatar"
            style={{ background: '#eff6ff', color: '#2563eb', width: '36px', height: '36px' }}
          >
            <Users size={18} />
          </div>
          <h2 className="card-title">Recipients</h2>
        </div>

        <button type="button" className="btn btn-secondary btn-sm" onClick={onOpenCsvModal}>
          <FileUp size={14} />
          Upload One-Time CSV
        </button>
      </div>

      <div className="campaign-step1-grid">
        {/* Left: Sub-Tabs + Search + Checkbox List */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
            <button
              type="button"
              className={`btn btn-sm ${subTab === 'groups' ? 'btn-primary' : 'btn-secondary'}`}
              onClick={() => setSubTab('groups')}
            >
              <Users size={14} />
              Groups ({contactGroups.length})
            </button>
            <button
              type="button"
              className={`btn btn-sm ${subTab === 'teams' ? 'btn-primary' : 'btn-secondary'}`}
              onClick={() => setSubTab('teams')}
            >
              <Users size={14} />
              Teams ({contactGroups.length})
            </button>
            <button
              type="button"
              className={`btn btn-sm ${subTab === 'contacts' ? 'btn-primary' : 'btn-secondary'}`}
              onClick={() => setSubTab('contacts')}
            >
              <User size={14} />
              Individual Contacts ({allContacts.length})
            </button>
          </div>

          <div style={{ position: 'relative' }}>
            <input
              className="input"
              style={{ paddingLeft: '2.05rem' }}
              placeholder={
                subTab === 'contacts' ? 'Search contact name or mobile...' : 'Search groups...'
              }
              value={search}
              onChange={(e) => setSearch(e.target.value)}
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

          <div className="campaign-recipient-list">
            {subTab !== 'contacts' ? (
              filteredGroups.length === 0 ? (
                <div
                  style={{
                    padding: '1.25rem',
                    textAlign: 'center',
                    fontSize: '0.84rem',
                    color: 'var(--text-muted)',
                  }}
                >
                  No saved groups match your search. Import contacts via Bulk Import or upload a
                  CSV.
                </div>
              ) : (
                filteredGroups.map((g) => {
                  const checked = selectedGroups.includes(g.group_name);
                  return (
                    <label
                      key={g.group_name}
                      className={`campaign-recipient-row ${checked ? 'selected' : ''}`}
                    >
                      <span style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => onToggleGroup(g.group_name)}
                        />
                        <Users size={16} color="#2563eb" />
                        <strong style={{ fontSize: '0.88rem' }}>{g.group_name}</strong>
                      </span>
                      <span
                        className="badge badge-info"
                        style={{ minWidth: '34px', justifyContent: 'center' }}
                      >
                        {g.count}
                      </span>
                    </label>
                  );
                })
              )
            ) : filteredContacts.length === 0 ? (
              <div
                style={{
                  padding: '1.25rem',
                  textAlign: 'center',
                  fontSize: '0.84rem',
                  color: 'var(--text-muted)',
                }}
              >
                No individual contacts found.
              </div>
            ) : (
              filteredContacts.map((c) => {
                const checked = selectedContacts.some((item) => item.id === c.id);
                return (
                  <label
                    key={c.id}
                    className={`campaign-recipient-row ${checked ? 'selected' : ''}`}
                  >
                    <span
                      style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', minWidth: 0 }}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => onToggleContact(c)}
                      />
                      <User size={15} color="#2563eb" />
                      <span
                        style={{
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                          whiteSpace: 'nowrap',
                        }}
                      >
                        <strong style={{ fontSize: '0.86rem' }}>{c.full_name}</strong>{' '}
                        <span
                          className="mono"
                          style={{ fontSize: '0.76rem', color: 'var(--text-secondary)' }}
                        >
                          {c.phone_e164}
                        </span>
                      </span>
                    </span>
                    <span className="badge badge-neutral">{c.group_name}</span>
                  </label>
                );
              })
            )}
          </div>

          {rawText.trim() && (
            <div
              style={{
                padding: '0.65rem 0.85rem',
                borderRadius: '8px',
                border: '1px solid #bfdbfe',
                background: '#eff6ff',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                gap: '0.5rem',
                flexWrap: 'wrap',
              }}
            >
              <span
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '0.4rem',
                  fontSize: '0.82rem',
                  fontWeight: 600,
                }}
              >
                <FileSpreadsheet size={15} color="#059669" />
                One-Time CSV: {uploadedCsvMeta?.fileName || 'Custom List'}
                {uploadedCsvMeta?.totalValid ? ` (${uploadedCsvMeta.totalValid} valid)` : ''}
              </span>
              <button type="button" className="btn btn-secondary btn-sm" onClick={onClearCsv}>
                <Trash2 size={13} />
                Remove
              </button>
            </div>
          )}
        </div>

        {/* Right: Large Recipients Selected Summary Panel */}
        <div className="campaign-count-box">
          <Users size={42} color="#3b82f6" />
          <div style={{ fontSize: '2.2rem', fontWeight: 800, color: '#0f172a', lineHeight: 1.1 }}>
            {totalSelected.toLocaleString()}
          </div>
          <div style={{ fontSize: '0.92rem', fontWeight: 600, color: 'var(--text-secondary)' }}>
            Recipients Selected
          </div>
          {selectedGroups.length > 0 && (
            <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>
              {selectedGroups.join(', ')}
            </div>
          )}
        </div>
      </div>

      <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
        <button
          type="button"
          className="btn btn-primary"
          onClick={onNext}
          disabled={!hasAnySelection}
        >
          Next: Compose Message
          <ArrowRight size={15} />
        </button>
      </div>
    </div>
  );
}
