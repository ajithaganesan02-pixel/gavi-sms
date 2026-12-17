import React, { useCallback, useEffect, useState } from 'react';
import { FolderUp, Plus, Search, Send, Trash2, Users } from 'lucide-react';
import { getCategoryMeta } from '../config/categoryPacks';
import { contactsApi, extractApiError } from '../services/api';
import { CsvImportModal } from './CsvImportModal';
import { EmptyState, ErrorState, LoadingState } from './EmptyState';
import { StatusBadge } from './StatusBadge';

export function ContactsPanel({ user, onSendToGroup, onQuickSmsRecipient }) {
  const [contacts, setContacts] = useState([]);
  const [groups, setGroups] = useState([]);
  const [suggestedGroups, setSuggestedGroups] = useState(['Contacts', 'Staff']);
  const [selectedGroup, setSelectedGroup] = useState('ALL');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  // Single contact form
  const [fullName, setFullName] = useState('');
  const [phone, setPhone] = useState('');
  const [groupName, setGroupName] = useState('');
  const [notes, setNotes] = useState('');
  const [saving, setSaving] = useState(false);

  // CSV Modal & Group Delete confirmation
  const [showCsvModal, setShowCsvModal] = useState(false);
  const [confirmDeleteGroup, setConfirmDeleteGroup] = useState(false);
  const [deletingGroup, setDeletingGroup] = useState(false);

  const loadContacts = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await contactsApi.list({
        group_name: selectedGroup === 'ALL' ? undefined : selectedGroup,
        search: search || undefined,
      });
      setContacts(res.items || []);
      setGroups(res.groups || []);
      if (res.suggested_groups?.length) {
        setSuggestedGroups(res.suggested_groups);
        setGroupName((prev) => prev || res.suggested_groups[0]);
      }
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to load workspace contacts'));
    } finally {
      setLoading(false);
    }
  }, [selectedGroup, search]);

  useEffect(() => {
    loadContacts();
  }, [loadContacts]);

  useEffect(() => {
    setConfirmDeleteGroup(false);
  }, [selectedGroup]);

  const handleSaveContact = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const saved = await contactsApi.save({
        full_name: fullName,
        phone,
        group_name: groupName || suggestedGroups[0] || 'Contacts',
        notes: notes || null,
      });
      setSuccess(`Saved '${saved.full_name}' into group '${saved.group_name}'.`);
      setFullName('');
      setPhone('');
      setNotes('');
      await loadContacts();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to save contact'));
    } finally {
      setSaving(false);
    }
  };

  const handleCsvImported = async (res) => {
    const teamsLabel =
      res.groups_affected?.length > 1
        ? `${res.groups_affected.length} teams (${res.groups_affected.join(', ')})`
        : `'${res.group_name}'`;
    setSuccess(
      `Saved ${res.imported} contacts into ${teamsLabel} (${res.skipped_duplicate} duplicates, ${res.skipped_invalid} invalid skipped).`
    );
    await loadContacts();
  };

  const handleDeleteGroup = async () => {
    if (selectedGroup === 'ALL' || deletingGroup) return;
    setDeletingGroup(true);
    setError('');
    setSuccess('');
    try {
      const res = await contactsApi.removeGroup(selectedGroup);
      setSuccess(`Removed ${res.deleted_count} contacts from group '${res.group_name}'.`);
      setConfirmDeleteGroup(false);
      setSelectedGroup('ALL');
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to delete contact group'));
    } finally {
      setDeletingGroup(false);
    }
  };

  const handleDeleteContact = async (id) => {
    try {
      await contactsApi.remove(id);
      await loadContacts();
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to delete contact'));
    }
  };

  const allGroupNames = Array.from(
    new Set([...suggestedGroups, ...groups.map((g) => g.group_name)])
  );
  const groupCountMap = Object.fromEntries(groups.map((g) => [g.group_name, g.count]));

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">
              <Users size={18} color="#2563eb" />
              {user?.organization_name || 'Workspace'} — Contacts &amp; Groups
            </h2>
          </div>
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => setShowCsvModal(true)}
            >
              <FolderUp size={14} />
              Upload CSV / Template
            </button>
          </div>
        </div>

        {error && (
          <div style={{ marginBottom: '0.9rem' }}>
            <ErrorState error={error} />
          </div>
        )}
        {success && (
          <div className="alert alert-success" style={{ marginBottom: '0.9rem' }}>
            <span>{success}</span>
          </div>
        )}

        <form onSubmit={handleSaveContact} className="form-grid" style={{ marginBottom: '1rem' }}>
          <div className="form-group">
            <label className="form-label" htmlFor="contact-name">
              Contact Name
            </label>
            <input
              id="contact-name"
              className="input"
              placeholder="e.g. Karthik / Parent Meena"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              required
            />
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="contact-phone">
              Mobile Number
            </label>
            <input
              id="contact-phone"
              className="input mono"
              placeholder="9876543210 or +919876543210"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              required
            />
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="contact-group">
              Group
            </label>
            <input
              id="contact-group"
              className="input"
              list="suggested-group-options"
              placeholder={suggestedGroups[0]}
              value={groupName}
              onChange={(e) => setGroupName(e.target.value)}
              required
            />
            <datalist id="suggested-group-options">
              {allGroupNames.map((g) => (
                <option key={g} value={g} />
              ))}
            </datalist>
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="contact-notes">
              Department / Role / Class (Optional)
            </label>
            <input
              id="contact-notes"
              className="input"
              placeholder={getCategoryMeta(user?.organization_category).notesPlaceholder}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
          </div>

          <div className="form-group full">
            <button type="submit" className="btn btn-primary" disabled={saving}>
              <Plus size={16} />
              {saving ? 'Saving Contact...' : 'Add to Workspace Directory'}
            </button>
          </div>
        </form>
      </div>

      <CsvImportModal
        isOpen={showCsvModal}
        onClose={() => setShowCsvModal(false)}
        mode="contacts"
        suggestedGroups={allGroupNames}
        defaultGroup={selectedGroup !== 'ALL' ? selectedGroup : groupName || suggestedGroups[0]}
        onImported={handleCsvImported}
      />

      <div className="card">
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: '0.75rem',
            flexWrap: 'wrap',
            marginBottom: '1rem',
          }}
        >
          <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
            <button
              type="button"
              className={`btn btn-sm ${selectedGroup === 'ALL' ? 'btn-primary' : 'btn-secondary'}`}
              onClick={() => setSelectedGroup('ALL')}
            >
              All ({groups.reduce((acc, g) => acc + g.count, 0)})
            </button>
            {allGroupNames.map((g) => (
              <button
                key={g}
                type="button"
                className={`btn btn-sm ${selectedGroup === g ? 'btn-primary' : 'btn-secondary'}`}
                onClick={() => setSelectedGroup(g)}
              >
                {g} ({groupCountMap[g] || 0})
              </button>
            ))}
          </div>

          <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', flexWrap: 'wrap' }}>
            {selectedGroup !== 'ALL' && (groupCountMap[selectedGroup] || 0) > 0 && (
              <>
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => onSendToGroup?.(selectedGroup)}
                >
                  <Send size={14} />
                  Send SMS to {selectedGroup}
                </button>
                {!confirmDeleteGroup ? (
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => setConfirmDeleteGroup(true)}
                    title={`Delete all contacts in ${selectedGroup}`}
                  >
                    <Trash2 size={14} color="#dc2626" />
                    Delete Group
                  </button>
                ) : (
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                    <button
                      type="button"
                      className="btn btn-sm"
                      style={{
                        background: '#dc2626',
                        color: '#ffffff',
                        borderColor: '#dc2626',
                      }}
                      onClick={handleDeleteGroup}
                      disabled={deletingGroup}
                    >
                      {deletingGroup
                        ? 'Deleting...'
                        : `Confirm Delete (${groupCountMap[selectedGroup]})`}
                    </button>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => setConfirmDeleteGroup(false)}
                      disabled={deletingGroup}
                    >
                      Cancel
                    </button>
                  </div>
                )}
              </>
            )}
            <div style={{ position: 'relative' }}>
              <input
                className="input"
                placeholder="Search name / phone..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                style={{ paddingLeft: '2rem', width: '210px' }}
              />
              <Search
                size={14}
                style={{
                  position: 'absolute',
                  left: '0.65rem',
                  top: '50%',
                  transform: 'translateY(-50%)',
                  color: 'var(--text-secondary)',
                }}
              />
            </div>
          </div>
        </div>

        {loading ? (
          <LoadingState message="Loading workspace contacts..." />
        ) : contacts.length === 0 ? (
          <EmptyState
            title={`No contacts in ${selectedGroup === 'ALL' ? 'this workspace' : `'${selectedGroup}'`} yet`}
            description={`Add your first ${suggestedGroups[0] || 'recipient'} contact above. Only members of ${user?.organization_name || 'your workspace'} can see this directory.`}
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Mobile Number</th>
                  <th>Group</th>
                  <th>Role / Notes</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {contacts.map((c) => (
                  <tr key={c.id}>
                    <td>
                      <strong>{c.full_name}</strong>
                    </td>
                    <td className="mono">{c.phone_e164}</td>
                    <td>
                      <StatusBadge value="INFO" label={c.group_name} />
                    </td>
                    <td style={{ color: 'var(--text-secondary)' }}>{c.notes || '—'}</td>
                    <td style={{ display: 'flex', gap: '0.4rem' }}>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => onQuickSmsRecipient?.(c.phone_e164)}
                        title="Send single SMS"
                      >
                        <Send size={13} />
                        SMS
                      </button>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => handleDeleteContact(c.id)}
                        title="Delete contact"
                      >
                        <Trash2 size={13} />
                      </button>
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
