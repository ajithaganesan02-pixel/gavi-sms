import React, { useCallback, useEffect, useState } from 'react';
import { RefreshCw, Save, ShieldCheck } from 'lucide-react';
import { extractApiError, workspaceApi } from '../services/api';
import { EmptyState, ErrorState, LoadingState } from './EmptyState';
import { StatusBadge } from './StatusBadge';

const PRESET_PLANS = [
  { name: 'STARTER', label: 'Starter (500/day)', daily: 500, monthly: 15000, dlt: false },
  { name: 'BUSINESS', label: 'Business (2,000/day)', daily: 2000, monthly: 60000, dlt: true },
  { name: 'SCHOOL_PRO', label: 'School Pro (5,000/day)', daily: 5000, monthly: 150000, dlt: true },
  {
    name: 'GOVT_ENTERPRISE',
    label: 'Govt / MLA (25,000/day)',
    daily: 25000,
    monthly: 750000,
    dlt: true,
  },
];

export function PlatformOwnerPanel() {
  const [tenants, setTenants] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [editingOrg, setEditingOrg] = useState(null);
  const [savingId, setSavingId] = useState(null);

  const loadTenants = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const list = await workspaceApi.getAdminOverview();
      setTenants(list || []);
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to load tenant workspaces'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadTenants();
  }, [loadTenants]);

  const handleSavePlan = async (e) => {
    e.preventDefault();
    if (!editingOrg) return;
    setSavingId(editingOrg.id);
    setError('');
    setSuccess('');
    try {
      const updated = await workspaceApi.updateTenantPlan(editingOrg.id, {
        plan_name: editingOrg.plan_name,
        max_daily_sms: Number(editingOrg.max_daily_sms),
        max_monthly_sms: Number(editingOrg.max_monthly_sms),
        allow_telecom_dlt: Boolean(editingOrg.allow_telecom_dlt),
        is_active: Boolean(editingOrg.is_active),
      });
      setTenants((prev) => prev.map((t) => (t.id === updated.id ? updated : t)));
      setSuccess(
        `Updated plan for '${updated.name}' (${updated.plan_name}: ${updated.max_daily_sms}/day cap).`
      );
      setEditingOrg(null);
    } catch (err) {
      console.error(err);
      setError(extractApiError(err, 'Failed to update customer plan'));
    } finally {
      setSavingId(null);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">
              <ShieldCheck size={18} color="#059669" />
              Product Owner Master Console (Customer Quota Control)
            </h2>
            <p className="card-subtitle">
              Only Platform Owners can allocate hard daily/monthly SMS limits, unlock DLT
              high-volume API access, or suspend customer workspaces. Customers cannot exceed these
              caps.
            </p>
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={loadTenants}>
            <RefreshCw size={14} />
            Refresh All Workspaces
          </button>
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

        {editingOrg && (
          <form
            onSubmit={handleSavePlan}
            style={{
              padding: '1rem',
              marginBottom: '1rem',
              borderRadius: '10px',
              background: 'var(--bg-subtle)',
              border: '1px solid #2563eb',
              display: 'flex',
              flexDirection: 'column',
              gap: '0.85rem',
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap' }}>
              <strong>
                Allocate Quota for: {editingOrg.name} ({editingOrg.category})
              </strong>
              <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
                {PRESET_PLANS.map((p) => (
                  <button
                    key={p.name}
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() =>
                      setEditingOrg((prev) => ({
                        ...prev,
                        plan_name: p.name,
                        max_daily_sms: p.daily,
                        max_monthly_sms: p.monthly,
                        allow_telecom_dlt: p.dlt,
                      }))
                    }
                  >
                    {p.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="form-grid">
              <div className="form-group">
                <label className="form-label" htmlFor="po-plan-name">
                  Plan Name
                </label>
                <input
                  id="po-plan-name"
                  className="input"
                  value={editingOrg.plan_name}
                  onChange={(e) =>
                    setEditingOrg((prev) => ({ ...prev, plan_name: e.target.value }))
                  }
                  required
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="po-daily">
                  Hard Daily SMS Ceiling
                </label>
                <input
                  id="po-daily"
                  className="input"
                  type="number"
                  min={0}
                  max={1000000}
                  value={editingOrg.max_daily_sms}
                  onChange={(e) =>
                    setEditingOrg((prev) => ({ ...prev, max_daily_sms: e.target.value }))
                  }
                  required
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="po-monthly">
                  Hard Monthly SMS Ceiling
                </label>
                <input
                  id="po-monthly"
                  className="input"
                  type="number"
                  min={0}
                  max={30000000}
                  value={editingOrg.max_monthly_sms}
                  onChange={(e) =>
                    setEditingOrg((prev) => ({ ...prev, max_monthly_sms: e.target.value }))
                  }
                  required
                />
              </div>

              <div className="form-group" style={{ justifyContent: 'center', gap: '0.4rem' }}>
                <label className="checkbox-row">
                  <input
                    type="checkbox"
                    checked={Boolean(editingOrg.allow_telecom_dlt)}
                    onChange={(e) =>
                      setEditingOrg((prev) => ({ ...prev, allow_telecom_dlt: e.target.checked }))
                    }
                  />
                  Allow High-Volume Telecom / DLT API
                </label>
                <label className="checkbox-row">
                  <input
                    type="checkbox"
                    checked={Boolean(editingOrg.is_active)}
                    onChange={(e) =>
                      setEditingOrg((prev) => ({ ...prev, is_active: e.target.checked }))
                    }
                  />
                  Workspace Active (uncheck to suspend)
                </label>
              </div>
            </div>

            <div style={{ display: 'flex', gap: '0.6rem', justifyContent: 'flex-end' }}>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setEditingOrg(null)}
              >
                Cancel
              </button>
              <button
                type="submit"
                className="btn btn-primary btn-sm"
                disabled={savingId === editingOrg.id}
              >
                <Save size={14} />
                {savingId === editingOrg.id ? 'Saving Quota...' : 'Enforce Plan Quota'}
              </button>
            </div>
          </form>
        )}

        {loading ? (
          <LoadingState message="Loading registered workspaces..." />
        ) : tenants.length === 0 ? (
          <EmptyState
            title="No workspaces found"
            description="Create a workspace to manage quotas."
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>ID &amp; Workspace</th>
                  <th>Category</th>
                  <th>Plan &amp; Status</th>
                  <th>Daily Usage / Cap</th>
                  <th>Monthly Usage / Cap</th>
                  <th>Phones &amp; Contacts</th>
                  <th>Control</th>
                </tr>
              </thead>
              <tbody>
                {tenants.map((t) => {
                  const pct =
                    t.max_daily_sms > 0
                      ? Math.min(100, Math.round((t.used_today / t.max_daily_sms) * 100))
                      : 100;
                  return (
                    <tr key={t.id}>
                      <td>
                        <strong>{t.name}</strong>
                        <div
                          className="mono"
                          style={{ fontSize: '0.74rem', color: 'var(--text-secondary)' }}
                        >
                          #{t.id} · {t.slug}
                        </div>
                      </td>
                      <td>
                        <StatusBadge value="INFO" label={t.category} />
                      </td>
                      <td>
                        <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap' }}>
                          <StatusBadge value="SUCCESS" label={t.plan_name} />
                          <StatusBadge
                            value={t.is_active ? 'ACTIVE' : 'ERROR'}
                            label={t.is_active ? 'ACTIVE' : 'SUSPENDED'}
                          />
                        </div>
                        <div
                          style={{
                            fontSize: '0.73rem',
                            color: 'var(--text-secondary)',
                            marginTop: '0.25rem',
                          }}
                        >
                          DLT API: {t.allow_telecom_dlt ? 'Allowed' : 'Locked'}
                        </div>
                      </td>
                      <td style={{ minWidth: '170px' }}>
                        <div className="progress-track">
                          <div
                            className={`progress-fill ${pct >= 85 ? 'warn' : ''}`}
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                        <div className="mono" style={{ fontSize: '0.75rem', marginTop: '0.25rem' }}>
                          {t.used_today} / {t.max_daily_sms} today
                        </div>
                      </td>
                      <td className="mono" style={{ fontSize: '0.78rem' }}>
                        {t.used_month} / {t.max_monthly_sms}
                      </td>
                      <td style={{ fontSize: '0.78rem' }}>
                        {t.paired_devices_count} phones · {t.contacts_count} contacts
                      </td>
                      <td>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => setEditingOrg({ ...t })}
                        >
                          Edit Quota
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
