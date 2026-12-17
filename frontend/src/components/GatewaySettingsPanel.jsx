import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowRight,
  CheckCircle2,
  GitBranch,
  RotateCcw,
  Save,
  Settings,
  Sparkles,
} from 'lucide-react';
import { extractApiError, gatewayApi } from '../services/api';
import { StatusBadge } from './StatusBadge';
import { AdvancedSettingsTab } from './phone_setup/AdvancedSettingsTab';
import { ConnectionHealthBanner } from './phone_setup/ConnectionHealthBanner';
import { RoutingConfigTab } from './phone_setup/RoutingConfigTab';
import { StepChooseMethod } from './phone_setup/StepChooseMethod';
import { StepConnectPhone } from './phone_setup/StepConnectPhone';
import { StepEssentialConfig } from './phone_setup/StepEssentialConfig';
import {
  applyMethodSelection,
  buildFormFromConfig,
  deriveConnectionDiagnostics,
  getSelectedMethod,
  isFormDirty,
  validatePhoneSetupForm,
} from './phone_setup/phoneSetupUtils';

const METHOD_LABELS = {
  ANDROID_SIM: 'Android SIM Gateway',
  TELECOM_API: 'Telecom API / DLT',
  SANDBOX: 'Sandbox / Test Mode',
};

export function GatewaySettingsPanel({
  config,
  health,
  deviceSims = null,
  pairedDevices = [],
  user = null,
  onUpdated,
  onRefreshAll,
  onProbeHealth,
  probing = false,
  onNavigate,
}) {
  const [activeSubTab, setActiveSubTab] = useState('setup');
  const [form, setForm] = useState(() => buildFormFromConfig(config));
  const [fieldErrors, setFieldErrors] = useState({});
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState(null);
  const [saveError, setSaveError] = useState('');
  const [saveSuccess, setSaveSuccess] = useState('');
  const [readyBannerVisible, setReadyBannerVisible] = useState(false);

  const prevConfigRef = useRef(config);
  const step1Ref = useRef(null);

  // Sync incoming server config into form only on initial mount or when there are no unsaved edits
  useEffect(() => {
    if (!config) return;
    if (!prevConfigRef.current || !isFormDirty(form, prevConfigRef.current)) {
      setForm(buildFormFromConfig(config));
    }
    prevConfigRef.current = config;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config]);

  const dirty = useMemo(() => isFormDirty(form, config), [form, config]);
  const selectedMethod = getSelectedMethod(form);

  const diagnostics = useMemo(
    () =>
      deriveConnectionDiagnostics({
        config,
        health,
        form,
        pairedDevices,
        deviceSims,
        testResult,
      }),
    [config, health, form, pairedDevices, deviceSims, testResult]
  );

  const handleChangeField = (key, value) => {
    setForm((prev) => ({ ...prev, [key]: value }));
    setSaveError('');
    setSaveSuccess('');
    setTestResult(null);
    setReadyBannerVisible(false);
    setFieldErrors((prev) => {
      if (!prev[key]) return prev;
      const copy = { ...prev };
      delete copy[key];
      return copy;
    });
  };

  const handleSelectMethod = (methodId) => {
    setForm((prev) => applyMethodSelection(prev, methodId));
    setFieldErrors({});
    setSaveError('');
    setSaveSuccess('');
    setTestResult(null);
    setReadyBannerVisible(false);
  };

  const handleReset = () => {
    if (!config) return;
    setForm(buildFormFromConfig(config));
    setFieldErrors({});
    setSaveError('');
    setSaveSuccess('');
    setTestResult(null);
  };

  const handleSave = async (e) => {
    if (e) e.preventDefault();
    if (saving || !dirty) return;

    const { errors, isValid } = validatePhoneSetupForm(form, config, user);
    setFieldErrors(errors);
    if (!isValid) {
      const advKeys = new Set([
        'gateway_name',
        'gateway_url',
        'timeout_seconds',
        'sandbox_latency_ms',
        'sandbox_failure_rate',
        'service_username',
        'service_password',
      ]);
      const errorKeys = Object.keys(errors);
      if (errorKeys.some((k) => advKeys.has(k))) {
        setActiveSubTab('advanced');
      } else if (errorKeys.includes('dispatch_channel')) {
        setActiveSubTab('routing');
      } else {
        setActiveSubTab('setup');
      }
      setSaveError('Please fix the highlighted configuration fields before saving.');
      return;
    }

    setSaving(true);
    setSaveError('');
    setSaveSuccess('');

    try {
      const payload = {
        gateway_name: form.gateway_name.trim(),
        gateway_url: form.gateway_url.trim(),
        username: form.username.trim(),
        sim_number: Number(form.sim_number),
        timeout_seconds: Number(form.timeout_seconds),
        is_enabled: Boolean(form.is_enabled),
        mode: form.mode,
        sandbox_latency_ms: Number(form.sandbox_latency_ms),
        sandbox_failure_rate: Number(form.sandbox_failure_rate),
        sandbox_auto_deliver: Boolean(form.sandbox_auto_deliver),
        dispatch_channel: form.dispatch_channel,
        telecom_provider_name: form.telecom_provider_name.trim(),
        telecom_api_url: form.telecom_api_url.trim(),
        telecom_sender_id: form.telecom_sender_id.trim(),
        telecom_dlt_entity_id: form.telecom_dlt_entity_id.trim(),
        telecom_dlt_template_id: form.telecom_dlt_template_id.trim(),
        service_username: form.service_username.trim(),
        cloud_api_enabled: Boolean(form.cloud_api_enabled),
        auto_start_worker: Boolean(form.auto_start_worker),
      };

      if (form.password.trim() !== '') {
        payload.password = form.password;
      }
      if (form.telecom_api_key.trim() !== '') {
        payload.telecom_api_key = form.telecom_api_key;
      }
      if (form.service_password.trim() !== '') {
        payload.service_password = form.service_password;
      }

      const updated = await gatewayApi.updateConfig(payload);
      prevConfigRef.current = updated;
      const refreshedForm = buildFormFromConfig(updated);
      setForm(refreshedForm);
      onUpdated?.(updated);
      const nextDiag = deriveConnectionDiagnostics({
        config: updated,
        health,
        form: refreshedForm,
        pairedDevices,
        deviceSims,
      });
      if (nextDiag.overallKey === 'READY_TO_SEND') {
        setSaveSuccess('Configuration saved.');
        setReadyBannerVisible(true);
      } else {
        setReadyBannerVisible(false);
        setSaveSuccess(
          'Configuration saved. Connect or verify your gateway above when ready to send.'
        );
      }
    } catch (err) {
      console.error(err);
      setSaveError(extractApiError(err, 'Failed to save configuration'));
    } finally {
      setSaving(false);
    }
  };

  const handleTestConnection = async () => {
    const { errors, isValid } = validatePhoneSetupForm(form, config, user);
    setFieldErrors(errors);

    if (!isValid) {
      setTestResult({
        ok: false,
        title: 'Configuration check failed',
        detail: 'Fix the highlighted settings below before testing the connection.',
      });
      return;
    }

    setTesting(true);
    setTestResult(null);

    try {
      if (selectedMethod === 'SANDBOX') {
        await gatewayApi.getConfig();
        setTestResult({
          ok: true,
          title: 'Sandbox Test Mode is ready',
          detail: 'Backend simulator is reachable. Outgoing SMS will be safely simulated.',
        });
        return;
      }

      if (selectedMethod === 'TELECOM_API') {
        await gatewayApi.getConfig();
        setTestResult({
          ok: true,
          title: 'Telecom API configuration validated',
          detail: dirty
            ? 'Settings look valid. Click Save Configuration to apply changes.'
            : `Ready to dispatch via ${form.telecom_provider_name} (${form.telecom_sender_id}) without sending test SMS.`,
        });
        return;
      }

      // ANDROID_SIM: probe actual backend connection
      if (onProbeHealth) {
        await onProbeHealth();
      }
      const probe = await gatewayApi.checkHealth();
      await onRefreshAll?.();

      if (probe?.available) {
        setTestResult({
          ok: true,
          title: 'Connection verified — Android phone is online',
          detail: dirty
            ? 'Live phone connection succeeded. Save pending setting changes when ready.'
            : `Ready to send via ${probe.gateway_url?.startsWith('cloud-sync://') ? 'Cloud Sync' : 'Local Bridge'}.`,
        });
      } else {
        setTestResult({
          ok: false,
          title: 'Phone connection test failed',
          detail:
            'Make sure your Android phone has internet access and the GaviSMS app is running.',
          technicalError: probe?.error || `Status: ${probe?.status || 'OFFLINE'}`,
        });
      }
    } catch (err) {
      console.error(err);
      const msg = extractApiError(err, 'Unable to reach GaviSMS backend');
      setTestResult({
        ok: false,
        title: 'Connection test failed',
        detail: 'Check your network connection or phone gateway settings and try again.',
        technicalError: msg,
      });
    } finally {
      setTesting(false);
    }
  };

  return (
    <form
      onSubmit={handleSave}
      style={{ display: 'flex', flexDirection: 'column', gap: '1.1rem' }}
      noValidate
    >
      {/* Top Sub-Navigation Tabs */}
      <div className="ps-tabs" role="tablist" aria-label="Phone Setup Sections">
        <button
          type="button"
          role="tab"
          aria-selected={activeSubTab === 'setup'}
          className={`ps-tab ${activeSubTab === 'setup' ? 'active' : ''}`}
          onClick={() => setActiveSubTab('setup')}
        >
          <Sparkles size={15} />
          Setup Guide
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeSubTab === 'routing'}
          className={`ps-tab ${activeSubTab === 'routing' ? 'active' : ''}`}
          onClick={() => setActiveSubTab('routing')}
        >
          <GitBranch size={15} />
          Routing
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeSubTab === 'advanced'}
          className={`ps-tab ${activeSubTab === 'advanced' ? 'active' : ''}`}
          onClick={() => setActiveSubTab('advanced')}
        >
          <Settings size={15} />
          Advanced Settings
        </button>
      </div>

      {/* Saved & Ready Completion State */}
      {readyBannerVisible && (
        <div className="ps-ready-banner" role="status">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            <CheckCircle2 size={22} />
            <div>
              <div style={{ fontWeight: 800, fontSize: '0.98rem' }}>Your SMS Gateway is Ready</div>
              <div
                style={{
                  fontSize: '0.82rem',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '0.5rem',
                  flexWrap: 'wrap',
                  marginTop: '0.15rem',
                }}
              >
                <span>
                  Method: <strong>{METHOD_LABELS[selectedMethod]}</strong>
                </span>
                <StatusBadge value={diagnostics.overallKey} label={diagnostics.overallLabel} />
              </div>
            </div>
          </div>

          {onNavigate && (
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => onNavigate('bulk')}
            >
              Go to Bulk Campaigns
              <ArrowRight size={14} />
            </button>
          )}
        </div>
      )}

      {/* Always-visible Connection Health & Test Connection */}
      <ConnectionHealthBanner
        diagnostics={diagnostics}
        testing={testing || probing}
        testResult={testResult}
        onTestConnection={handleTestConnection}
        onReconnect={handleTestConnection}
      />

      {saveError && (
        <div className="alert alert-error">
          <span>{saveError}</span>
        </div>
      )}

      {saveSuccess && !readyBannerVisible && (
        <div className="alert alert-success">
          <CheckCircle2 size={16} />
          <span>{saveSuccess}</span>
        </div>
      )}

      {/* Active Tab Content */}
      {activeSubTab === 'setup' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.1rem' }}>
          <div ref={step1Ref}>
            <StepConnectPhone
              devices={pairedDevices}
              selectedSim={form.sim_number}
              onRefresh={onRefreshAll}
              refreshing={testing || probing}
            />
          </div>

          <StepChooseMethod
            selectedMethod={selectedMethod}
            onSelectMethod={handleSelectMethod}
            diagnostics={diagnostics}
            form={form}
            config={config}
            user={user}
          />

          <StepEssentialConfig
            selectedMethod={selectedMethod}
            form={form}
            config={config}
            errors={fieldErrors}
            pairedDevices={pairedDevices}
            deviceSims={deviceSims}
            onChangeField={handleChangeField}
            onSwitchToConnect={() =>
              step1Ref.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
            }
          />
        </div>
      )}

      {activeSubTab === 'routing' && (
        <RoutingConfigTab
          form={form}
          diagnostics={diagnostics}
          errors={fieldErrors}
          user={user}
          onChangeField={handleChangeField}
          onNavigate={onNavigate}
        />
      )}

      {activeSubTab === 'advanced' && (
        <AdvancedSettingsTab
          form={form}
          config={config}
          errors={fieldErrors}
          pairedDevicesCount={diagnostics.pairedCount}
          onChangeField={handleChangeField}
          onRotatedConfig={(updated) => {
            prevConfigRef.current = updated;
            setForm(buildFormFromConfig(updated));
            onUpdated?.(updated);
          }}
          onNavigate={onNavigate}
        />
      )}

      {/* Sticky Save Configuration Footer */}
      <div className="ps-sticky-save">
        <div style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
          {dirty ? 'You have unsaved configuration changes.' : 'All gateway settings are saved.'}
        </div>

        <div style={{ display: 'flex', gap: '0.55rem', flexWrap: 'wrap' }}>
          {dirty && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={handleReset}
              disabled={saving}
            >
              <RotateCcw size={14} />
              Discard Changes
            </button>
          )}
          <button type="submit" className="btn btn-primary" disabled={!dirty || saving}>
            <Save size={15} />
            {saving ? 'Saving...' : 'Save Configuration'}
          </button>
        </div>
      </div>
    </form>
  );
}
