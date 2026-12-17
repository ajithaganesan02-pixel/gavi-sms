import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Building2,
  CloudUpload,
  Code2,
  Gauge,
  Inbox,
  KeyRound,
  Layers,
  ListOrdered,
  LogOut,
  Moon,
  Power,
  Radio,
  RefreshCw,
  ShieldCheck,
  Smartphone,
  Sun,
  Users,
  Webhook,
} from 'lucide-react';
import { ApiKeysPanel } from './components/ApiKeysPanel';
import { BulkSmsPanel } from './components/BulkSmsPanel';
import { BulkImportWizard } from './components/bulk_import/BulkImportWizard';
import { ContactsPanel } from './components/ContactsPanel';
import { ErrorState } from './components/EmptyState';
import { GatewaySettingsPanel } from './components/GatewaySettingsPanel';
import { InboxPanel } from './components/InboxPanel';
import InstallAppButton from './components/InstallAppButton';
import { LiveLogsPanel } from './components/LiveLogsPanel';
import { LoginScreen } from './components/LoginScreen';
import { OutboxQueuePanel } from './components/OutboxQueuePanel';
import { OverviewStats } from './components/OverviewStats';
import { PlatformOwnerPanel } from './components/PlatformOwnerPanel';
import { RateLimiterPanel } from './components/RateLimiterPanel';
import { StatusBadge } from './components/StatusBadge';
import { WebhooksPanel } from './components/WebhooksPanel';
import {
  authApi,
  clearStoredSession,
  devicesApi,
  extractApiError,
  gatewayApi,
  getStoredToken,
  getStoredUser,
  rateLimitApi,
  setStoredSession,
  smsApi,
} from './services/api';

const SIMPLE_NAV_GROUPS = [
  {
    section: 'Workspace Console',
    items: [
      { id: 'overview', label: 'Home & Quick Send', icon: Activity },
      { id: 'contacts', label: 'Contacts & Groups', icon: Users },
      { id: 'bulk_import', label: 'Bulk Import', icon: CloudUpload },
      { id: 'bulk', label: 'Bulk Campaigns', icon: Layers },
      { id: 'outbox', label: 'Sent History', icon: ListOrdered },
      { id: 'inbox', label: 'Incoming Replies', icon: Inbox },
    ],
  },
  {
    section: 'Phone & Limits',
    items: [
      { id: 'gateway', label: 'Phone Setup', icon: Smartphone },
      { id: 'ratelimit', label: 'Sending Limits', icon: Gauge },
    ],
  },
];

const DEVELOPER_NAV_GROUPS = [
  {
    section: 'Gateway Console',
    items: [
      { id: 'overview', label: 'Home & Quick Send', icon: Activity },
      { id: 'contacts', label: 'Contacts & Groups', icon: Users },
      { id: 'bulk_import', label: 'Bulk Import', icon: CloudUpload },
      { id: 'outbox', label: 'Messages (Outbox)', icon: ListOrdered },
      { id: 'inbox', label: 'Incoming Inbox', icon: Inbox },
      { id: 'bulk', label: 'Bulk Campaigns', icon: Layers },
    ],
  },
  {
    section: 'Configuration & API',
    items: [
      { id: 'gateway', label: 'Server & Sandbox', icon: Smartphone },
      { id: 'webhooks', label: 'Webhooks', icon: Webhook },
      { id: 'ratelimit', label: 'Limits & Delays', icon: Gauge },
      { id: 'apikeys', label: 'API Keys', icon: KeyRound },
      { id: 'logs', label: 'Live Logs', icon: Radio },
    ],
  },
];

const VIEW_MODE_KEY = 'gavisms_view_mode';

export default function App() {
  const [token, setToken] = useState(() => getStoredToken());
  const [user, setUser] = useState(() => getStoredUser());
  const [activeTab, setActiveTab] = useState('overview');
  const [theme, setTheme] = useState('light');
  const [viewMode, setViewMode] = useState(() => {
    try {
      return localStorage.getItem(VIEW_MODE_KEY) || 'simple';
    } catch {
      console.warn('Handled fallback error');
      return 'simple';
    }
  });

  const [preselectedGroup, setPreselectedGroup] = useState('');
  const [prefillRecipient, setPrefillRecipient] = useState('');

  const [stats, setStats] = useState(null);
  const [gatewayConfig, setGatewayConfig] = useState(null);
  const [gatewayHealth, setGatewayHealth] = useState(null);
  const [deviceSims, setDeviceSims] = useState(null);
  const [pairedDevices, setPairedDevices] = useState([]);
  const [rateStatus, setRateStatus] = useState(null);
  const [probingHealth, setProbingHealth] = useState(false);
  const [togglingSending, setTogglingSending] = useState(false);
  const [globalError, setGlobalError] = useState('');

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
  }, [theme]);

  const toggleViewMode = () => {
    setViewMode((prev) => {
      const next = prev === 'simple' ? 'developer' : 'simple';
      try {
        localStorage.setItem(VIEW_MODE_KEY, next);
      } catch {
        console.warn('Handled fallback error');
        // Ignore storage errors
      }
      if (next === 'simple' && ['webhooks', 'apikeys', 'logs'].includes(activeTab)) {
        setActiveTab('overview');
      }
      return next;
    });
  };

  const handleLogout = useCallback(() => {
    clearStoredSession();
    setToken(null);
    setUser(null);
  }, []);

  const refreshTelemetry = useCallback(async () => {
    if (!token) return;
    try {
      const [statsRes, gwCfgRes, rlRes, simsRes, devicesRes] = await Promise.all([
        smsApi.getStats(),
        gatewayApi.getConfig(),
        rateLimitApi.getStatus(),
        gatewayApi.getSims(),
        devicesApi.list().catch(() => []),
      ]);
      setStats(statsRes);
      setGatewayConfig(gwCfgRes);
      setRateStatus(rlRes);
      setDeviceSims(simsRes);
      setPairedDevices(devicesRes || []);
      setGlobalError('');
    } catch (err) {
      console.error(err);
      if (err?.response?.status === 401) {
        handleLogout();
        return;
      }
      setGlobalError(extractApiError(err, 'Failed to sync platform telemetry'));
    }
  }, [token, handleLogout]);

  useEffect(() => {
    if (!token) return undefined;
    authApi
      .me()
      .then(setUser)
      .catch(() => handleLogout());
    refreshTelemetry();
    const timer = setInterval(refreshTelemetry, 10000);
    return () => clearInterval(timer);
  }, [token, refreshTelemetry, handleLogout]);

  const handleProbeHealth = async () => {
    setProbingHealth(true);
    try {
      const res = await gatewayApi.checkHealth();
      setGatewayHealth(res);
      await refreshTelemetry();
    } catch (err) {
      console.error(err);
      setGlobalError(extractApiError(err, 'Gateway health probe failed'));
    } finally {
      setProbingHealth(false);
    }
  };

  const handleToggleSmsSending = async () => {
    if (!gatewayConfig || togglingSending) return;
    setTogglingSending(true);
    try {
      await gatewayApi.updateConfig({ is_enabled: !gatewayConfig.is_enabled });
      await refreshTelemetry();
    } catch (err) {
      console.error(err);
      setGlobalError(extractApiError(err, 'Failed to toggle SMS sending'));
    } finally {
      setTogglingSending(false);
    }
  };

  const handleAuthenticated = (newToken, newUser) => {
    setStoredSession(newToken, newUser);
    setToken(newToken);
    setUser(newUser);
    setActiveTab('overview');
  };

  const navGroups = useMemo(() => {
    const base = viewMode === 'developer' ? DEVELOPER_NAV_GROUPS : SIMPLE_NAV_GROUPS;
    if (user?.role === 'SUPER_ADMIN') {
      return [
        ...base,
        {
          section: 'Platform Owner',
          items: [{ id: 'owner', label: 'Owner Quota Control', icon: ShieldCheck }],
        },
      ];
    }
    return base;
  }, [viewMode, user?.role]);
  const allNavItems = useMemo(() => navGroups.flatMap((g) => g.items), [navGroups]);

  if (!token) {
    return <LoginScreen onAuthenticated={handleAuthenticated} />;
  }

  const currentNav = allNavItems.find((n) => n.id === activeTab) || allNavItems[0];
  const hasPairedDevices = pairedDevices.some((d) => d.status === 'PAIRED');
  const hasPairedOnline = pairedDevices.some((d) => d.is_live_online);
  const phoneStatus = hasPairedOnline
    ? 'ONLINE'
    : hasPairedDevices
      ? 'OFFLINE'
      : gatewayHealth?.status || gatewayConfig?.last_health_status || 'UNKNOWN';

  return (
    <div className="app-shell">
      <aside className="sidebar" aria-label="Primary Navigation">
        <div className="brand-header">
          <div className="brand-icon">
            <Smartphone size={20} />
          </div>
          <div>
            <div className="brand-title">GaviSMS Gateway</div>
            <div className="brand-subtitle">by Gavi Technologies</div>
          </div>
        </div>

        <div
          style={{
            padding: '0.6rem 0.75rem',
            marginBottom: '0.75rem',
            borderRadius: '8px',
            background: 'var(--bg-subtle)',
            border: '1px solid var(--border-color)',
          }}
        >
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '0.4rem',
              fontSize: '0.82rem',
              fontWeight: 600,
            }}
          >
            <Building2 size={14} color="#2563eb" />
            <span>{user?.organization_name || 'GaviSMS Workspace'}</span>
          </div>
          <div style={{ marginTop: '0.3rem', display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
            <StatusBadge value="INFO" label={user?.organization_category || 'GENERAL'} />
          </div>
        </div>

        <nav className="nav-list">
          {navGroups.map((group) => (
            <div key={group.section} style={{ marginBottom: '0.4rem' }}>
              <div className="nav-section-label">{group.section}</div>
              {group.items.map((item) => {
                const Icon = item.icon;
                const badgeCount = item.id === 'outbox' && stats?.queued ? stats.queued : null;
                return (
                  <button
                    key={item.id}
                    type="button"
                    className={`nav-item ${activeTab === item.id ? 'active' : ''}`}
                    onClick={() => setActiveTab(item.id)}
                  >
                    <span className="nav-item-left">
                      <Icon size={17} />
                      {item.label}
                    </span>
                    {badgeCount !== null && <span className="nav-count">{badgeCount}</span>}
                  </button>
                );
              })}
            </div>
          ))}
        </nav>

        <div
          style={{
            borderTop: '1px solid var(--border-color)',
            paddingTop: '0.85rem',
            display: 'flex',
            flexDirection: 'column',
            gap: '0.55rem',
          }}
        >
          <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
            Signed in: <strong>{user?.full_name || user?.username || 'admin'}</strong>
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={handleLogout}>
            <LogOut size={14} />
            Sign Out
          </button>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <h1 className="topbar-title">{currentNav.label}</h1>
            {phoneStatus === 'OFFLINE' && <StatusBadge value="OFFLINE" label="Phone: OFFLINE" />}
            {viewMode === 'developer' && gatewayConfig && (
              <StatusBadge value={gatewayConfig.mode} />
            )}
          </div>

          <div className="topbar-actions">
            <InstallAppButton />
            {gatewayConfig && (
              <button
                type="button"
                className={`switch-btn ${gatewayConfig.is_enabled ? 'on' : 'off'}`}
                onClick={handleToggleSmsSending}
                disabled={togglingSending}
                title={
                  gatewayConfig.is_enabled
                    ? 'SMS Sending is active. Click to pause all outgoing SMS.'
                    : 'SMS Sending is PAUSED. Click to resume outgoing SMS.'
                }
              >
                <Power size={13} />
                {gatewayConfig.is_enabled ? 'SMS Sending: ON' : 'SMS Sending: PAUSED'}
              </button>
            )}
            <button
              type="button"
              className={`btn btn-sm ${viewMode === 'developer' ? 'btn-primary' : 'btn-secondary'}`}
              onClick={toggleViewMode}
              title="Switch between clean Customer View and Developer API View"
            >
              <Code2 size={14} />
              {viewMode === 'developer' ? 'Developer View' : 'Customer View'}
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={refreshTelemetry}
              title="Refresh dashboard telemetry"
            >
              <RefreshCw size={14} />
              Sync
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setTheme((prev) => (prev === 'light' ? 'dark' : 'light'))}
              title="Toggle light/dark theme"
            >
              {theme === 'light' ? <Moon size={14} /> : <Sun size={14} />}
            </button>
          </div>
        </header>

        <main className="content-body">
          {globalError && <ErrorState error={globalError} onRetry={refreshTelemetry} />}
          {gatewayConfig && !gatewayConfig.is_enabled && (
            <div className="status-banner danger" style={{ marginBottom: '1rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
                <AlertTriangle size={18} />
                <span>
                  SMS Sending is currently <strong>PAUSED</strong> — new messages will stay in queue
                  until resumed.
                </span>
              </div>
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={handleToggleSmsSending}
                disabled={togglingSending}
              >
                <Power size={14} />
                Resume Sending
              </button>
            </div>
          )}

          {activeTab === 'overview' && (
            <OverviewStats
              stats={stats}
              gatewayConfig={gatewayConfig}
              gatewayHealth={gatewayHealth}
              deviceSims={deviceSims}
              pairedDevices={pairedDevices}
              rateStatus={rateStatus}
              onProbeHealth={handleProbeHealth}
              onRefreshAll={refreshTelemetry}
              onNavigate={setActiveTab}
              probingHealth={probingHealth}
              viewMode={viewMode}
              user={user}
              prefillRecipient={prefillRecipient}
            />
          )}

          {activeTab === 'contacts' && (
            <ContactsPanel
              user={user}
              onSendToGroup={(group) => {
                setPreselectedGroup(group);
                setActiveTab('bulk');
              }}
              onQuickSmsRecipient={(phone) => {
                setPrefillRecipient(phone);
                setActiveTab('overview');
              }}
            />
          )}

          {activeTab === 'outbox' && (
            <OutboxQueuePanel onStatsChanged={refreshTelemetry} viewMode={viewMode} />
          )}

          {activeTab === 'inbox' && (
            <InboxPanel
              user={user}
              gatewayConfig={gatewayConfig}
              phoneStatus={phoneStatus}
              onStatsChanged={refreshTelemetry}
            />
          )}

          {activeTab === 'bulk_import' && (
            <BulkImportWizard
              user={user}
              onStatsChanged={refreshTelemetry}
              onViewContacts={() => {
                refreshTelemetry();
                setActiveTab('contacts');
              }}
              onCreateCampaign={(group) => {
                refreshTelemetry();
                if (group) setPreselectedGroup(group);
                setActiveTab('bulk');
              }}
            />
          )}

          {activeTab === 'bulk' && (
            <BulkSmsPanel
              onStatsChanged={refreshTelemetry}
              preselectedGroup={preselectedGroup}
              pairedDevices={pairedDevices}
              gatewayConfig={gatewayConfig}
              phoneStatus={phoneStatus}
            />
          )}

          {activeTab === 'gateway' && (
            <GatewaySettingsPanel
              config={gatewayConfig}
              health={gatewayHealth}
              deviceSims={deviceSims}
              pairedDevices={pairedDevices}
              user={user}
              onUpdated={(updated) => {
                setGatewayConfig(updated);
                refreshTelemetry();
              }}
              onRefreshAll={refreshTelemetry}
              onProbeHealth={handleProbeHealth}
              probing={probingHealth}
              onNavigate={setActiveTab}
            />
          )}

          {activeTab === 'webhooks' && <WebhooksPanel />}

          {activeTab === 'ratelimit' && (
            <RateLimiterPanel
              pairedDevices={pairedDevices}
              onUpdated={(updated) => setRateStatus(updated)}
            />
          )}

          {activeTab === 'apikeys' && <ApiKeysPanel />}

          {activeTab === 'logs' && <LiveLogsPanel />}

          {activeTab === 'owner' && user?.role === 'SUPER_ADMIN' && <PlatformOwnerPanel />}
        </main>
      </div>
    </div>
  );
}
