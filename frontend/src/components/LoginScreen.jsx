import React, { useState } from 'react';
import { Building2, Lock, ShieldCheck, Smartphone, UserPlus } from 'lucide-react';
import { authApi, extractApiError } from '../services/api';

const WORKSPACE_CATEGORIES = [
  { id: 'BUSINESS', label: 'Business / Shop', hint: 'Employees, Vendors, Customers' },
  { id: 'SCHOOL', label: 'School / College', hint: 'Parents, Teachers, Students' },
  { id: 'GOVERNMENT', label: 'Govt / MLA Office', hint: 'Govt Staffs, Field Officers' },
  { id: 'GENERAL', label: 'General Workspace', hint: 'Flexible contact groups' },
];

export function LoginScreen({ onAuthenticated }) {
  const [authMode, setAuthMode] = useState('login'); // 'login' | 'register'
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('');
  const [organizationName, setOrganizationName] = useState('');
  const [category, setCategory] = useState('BUSINESS');
  const [fullName, setFullName] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const data =
        authMode === 'login'
          ? await authApi.login(username, password)
          : await authApi.registerWorkspace({
              organization_name: organizationName,
              category,
              full_name: fullName,
              username,
              password,
            });
      onAuthenticated(data.access_token, data.user);
    } catch (err) {
      console.error(err);
      setError(
        extractApiError(
          err,
          authMode === 'login' ? 'Invalid workspace credentials' : 'Failed to create workspace'
        )
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-shell">
      <form className="login-card" onSubmit={handleSubmit} style={{ maxWidth: '460px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.85rem' }}>
          <div className="brand-icon">
            <Smartphone size={22} />
          </div>
          <div>
            <h1 className="brand-title" style={{ fontSize: '1.25rem' }}>
              GaviSMS Service Center
            </h1>
            <p className="brand-subtitle">Gavi Technologies · Multi-Tenant SMS Workspaces</p>
          </div>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.45rem' }}>
          <button
            type="button"
            className={`btn btn-sm ${authMode === 'login' ? 'btn-primary' : 'btn-secondary'}`}
            onClick={() => {
              setAuthMode('login');
              setError('');
            }}
          >
            <Lock size={14} />
            Sign In
          </button>
          <button
            type="button"
            className={`btn btn-sm ${authMode === 'register' ? 'btn-primary' : 'btn-secondary'}`}
            onClick={() => {
              setAuthMode('register');
              setUsername('');
              setPassword('');
              setError('');
            }}
          >
            <UserPlus size={14} />
            Create Workspace
          </button>
        </div>

        {error && (
          <div className="alert alert-error" role="alert">
            <span>{error}</span>
          </div>
        )}

        {authMode === 'register' && (
          <>
            <div className="form-group">
              <label className="form-label" htmlFor="reg-org-name">
                Organization / Workspace Name
              </label>
              <input
                id="reg-org-name"
                className="input"
                type="text"
                placeholder="e.g. Adhitha Supermarket, Sukanya School"
                value={organizationName}
                onChange={(e) => setOrganizationName(e.target.value)}
                required
              />
            </div>

            <div className="form-group">
              <span className="form-label">Workspace Category</span>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.45rem' }}>
                {WORKSPACE_CATEGORIES.map((cat) => (
                  <button
                    key={cat.id}
                    type="button"
                    className={`btn btn-sm ${category === cat.id ? 'btn-primary' : 'btn-secondary'}`}
                    style={{
                      flexDirection: 'column',
                      alignItems: 'flex-start',
                      padding: '0.5rem 0.65rem',
                      textAlign: 'left',
                    }}
                    onClick={() => setCategory(cat.id)}
                  >
                    <span style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                      <Building2 size={13} />
                      <strong>{cat.label}</strong>
                    </span>
                    <span style={{ fontSize: '0.7rem', opacity: 0.85, fontWeight: 400 }}>
                      {cat.hint}
                    </span>
                  </button>
                ))}
              </div>
            </div>

            <div className="form-group">
              <label className="form-label" htmlFor="reg-full-name">
                Your Name
              </label>
              <input
                id="reg-full-name"
                className="input"
                type="text"
                placeholder="Full name"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                required
              />
            </div>
          </>
        )}

        <div className="form-group">
          <label className="form-label" htmlFor="login-username">
            {authMode === 'login' ? 'Operator Username' : 'Choose Username'}
          </label>
          <input
            id="login-username"
            className="input"
            type="text"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            required
            autoComplete="username"
          />
        </div>

        <div className="form-group">
          <label className="form-label" htmlFor="login-password">
            Password
          </label>
          <input
            id="login-password"
            className="input"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder={authMode === 'login' ? 'Enter password' : 'Minimum 6 characters'}
            required
            autoComplete={authMode === 'login' ? 'current-password' : 'new-password'}
          />
        </div>

        <button className="btn btn-primary" type="submit" disabled={loading}>
          {authMode === 'login' ? <Lock size={16} /> : <UserPlus size={16} />}
          {loading
            ? authMode === 'login'
              ? 'Signing in...'
              : 'Creating Workspace...'
            : authMode === 'login'
              ? 'Sign In to Workspace'
              : 'Create Isolated Workspace & Sign In'}
        </button>

        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '0.5rem',
            fontSize: '0.78rem',
            color: 'var(--text-secondary)',
          }}
        >
          <ShieldCheck size={15} color="#059669" />
          <span>Isolated Contacts, History, Phone Bridge &amp; Quota per Organization</span>
        </div>
      </form>
    </div>
  );
}
