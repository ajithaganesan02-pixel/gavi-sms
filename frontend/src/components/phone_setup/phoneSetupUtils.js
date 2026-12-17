const PLACEHOLDER_URLS = new Set(['', 'http://192.168.1.100:8080', 'https://192.168.1.100:8080']);

export function isPlaceholderGatewayUrl(url) {
  return PLACEHOLDER_URLS.has(
    String(url || '')
      .trim()
      .replace(/\/+$/, '')
      .toLowerCase()
  );
}

export function canUseTelecomDlt(user) {
  if (!user) return true;
  if (user.role === 'SUPER_ADMIN') return true;
  return Boolean(user.allow_telecom_dlt);
}

export function formatPairingCode(raw) {
  const txt = String(raw || '').trim();
  return txt.length === 6 ? `${txt.slice(0, 3)} ${txt.slice(3)}` : txt;
}

export function formatRelativeOrTime(iso) {
  if (!iso) return 'Not yet';
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return 'Not yet';
  const diffSec = Math.max(0, Math.round((Date.now() - dt.getTime()) / 1000));
  if (diffSec < 60) return `${diffSec}s ago`;
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
  return dt.toLocaleString([], {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function buildFormFromConfig(config) {
  return {
    gateway_name: config?.gateway_name || 'Android Phone SMSGate',
    gateway_url: config?.gateway_url || 'http://192.168.1.100:8080',
    username: config?.username || 'sms',
    password: '',
    sim_number: config?.sim_number ?? 1,
    timeout_seconds: config?.timeout_seconds ?? 8,
    is_enabled: config ? Boolean(config.is_enabled) : true,
    mode: config?.mode || 'LIVE_ONLY',
    sandbox_latency_ms: config?.sandbox_latency_ms ?? 250,
    sandbox_failure_rate: config?.sandbox_failure_rate ?? 0,
    sandbox_auto_deliver: config ? Boolean(config.sandbox_auto_deliver) : true,
    dispatch_channel: config?.dispatch_channel || 'ANDROID_SIM',
    telecom_provider_name: config?.telecom_provider_name || 'Custom DLT HTTP',
    telecom_api_url: config?.telecom_api_url || '',
    telecom_api_key: '',
    telecom_sender_id: config?.telecom_sender_id || '',
    telecom_dlt_entity_id: config?.telecom_dlt_entity_id || '',
    telecom_dlt_template_id: config?.telecom_dlt_template_id || '',
    service_username: config?.service_username || 'gavisms',
    service_password: config?.service_password || '',
    cloud_api_enabled: config ? Boolean(config.cloud_api_enabled) : true,
    auto_start_worker: config ? Boolean(config.auto_start_worker) : true,
  };
}

export function getSelectedMethod(form) {
  if (!form) return 'ANDROID_SIM';
  if (form.mode === 'FORCE_SANDBOX') return 'SANDBOX';
  if (form.dispatch_channel === 'TELECOM_DLT') return 'TELECOM_API';
  return 'ANDROID_SIM';
}

export function applyMethodSelection(prev, methodId) {
  if (methodId === 'SANDBOX') {
    return {
      ...prev,
      mode: 'FORCE_SANDBOX',
    };
  }
  if (methodId === 'TELECOM_API') {
    return {
      ...prev,
      dispatch_channel: 'TELECOM_DLT',
      mode: prev.mode === 'FORCE_SANDBOX' ? 'LIVE_ONLY' : prev.mode,
      is_enabled: true,
    };
  }
  return {
    ...prev,
    dispatch_channel:
      prev.dispatch_channel === 'TELECOM_DLT' ? 'ANDROID_SIM' : prev.dispatch_channel,
    mode: prev.mode === 'FORCE_SANDBOX' ? 'LIVE_ONLY' : prev.mode,
    is_enabled: true,
  };
}

export function isFormDirty(form, config) {
  if (!config) return false;
  const baseline = buildFormFromConfig(config);
  const strKeys = [
    'gateway_name',
    'gateway_url',
    'username',
    'mode',
    'dispatch_channel',
    'telecom_provider_name',
    'telecom_api_url',
    'telecom_sender_id',
    'telecom_dlt_entity_id',
    'telecom_dlt_template_id',
    'service_username',
    'service_password',
  ];
  for (const k of strKeys) {
    if (String(form[k] ?? '').trim() !== String(baseline[k] ?? '').trim()) {
      return true;
    }
  }
  const numKeys = ['sim_number', 'timeout_seconds', 'sandbox_latency_ms', 'sandbox_failure_rate'];
  for (const k of numKeys) {
    if (Number(form[k]) !== Number(baseline[k])) {
      return true;
    }
  }
  const boolKeys = ['is_enabled', 'sandbox_auto_deliver', 'cloud_api_enabled', 'auto_start_worker'];
  for (const k of boolKeys) {
    if (Boolean(form[k]) !== Boolean(baseline[k])) {
      return true;
    }
  }
  if (form.password.trim() !== '' || form.telecom_api_key.trim() !== '') {
    return true;
  }
  return false;
}

function isValidHttpUrl(val) {
  const txt = String(val || '').trim();
  return /^https?:\/\/[^/\s]+/i.test(txt);
}

export function validatePhoneSetupForm(form, config, user) {
  const errors = {};
  const method = getSelectedMethod(form);
  const needsTelecom = method === 'TELECOM_API' || form.dispatch_channel === 'AUTO_OVERFLOW_DLT';

  if (needsTelecom && !canUseTelecomDlt(user)) {
    errors.dispatch_channel =
      'Telecom API / DLT is disabled on your workspace plan. Contact your administrator.';
  }

  if (
    method === 'TELECOM_API' ||
    (form.dispatch_channel === 'AUTO_OVERFLOW_DLT' && form.telecom_api_url.trim())
  ) {
    if (!form.telecom_provider_name.trim()) {
      errors.telecom_provider_name = 'Enter your telecom provider name.';
    }
    if (!isValidHttpUrl(form.telecom_api_url)) {
      errors.telecom_api_url = 'Enter a valid http:// or https:// endpoint URL.';
    }
    if (!form.telecom_sender_id.trim() || form.telecom_sender_id.trim().length < 2) {
      errors.telecom_sender_id = 'Enter your approved Sender ID (e.g. GAVISM).';
    }
    if (!form.telecom_api_key.trim() && !config?.has_telecom_api_key) {
      errors.telecom_api_key = 'Enter your telecom API key or token.';
    }
  }

  if (!form.gateway_name.trim()) {
    errors.gateway_name = 'Gateway label is required.';
  }
  if (!isValidHttpUrl(form.gateway_url)) {
    errors.gateway_url =
      'Enter a valid http:// or https:// URL (for example http://192.168.1.100:8080).';
  }
  const timeoutVal = Number(form.timeout_seconds);
  if (Number.isNaN(timeoutVal) || timeoutVal < 1 || timeoutVal > 60) {
    errors.timeout_seconds = 'Timeout must be between 1 and 60 seconds.';
  }
  const simVal = Number(form.sim_number);
  if (!Number.isInteger(simVal) || simVal < 1 || simVal > 4) {
    errors.sim_number = 'Select SIM slot 1 to 4.';
  }
  const latencyVal = Number(form.sandbox_latency_ms);
  if (Number.isNaN(latencyVal) || latencyVal < 0 || latencyVal > 5000) {
    errors.sandbox_latency_ms = 'Latency must be between 0 and 5000 ms.';
  }
  const failVal = Number(form.sandbox_failure_rate);
  if (Number.isNaN(failVal) || failVal < 0 || failVal > 1) {
    errors.sandbox_failure_rate = 'Failure rate must be between 0.0 and 1.0.';
  }
  if (!form.service_username.trim() || form.service_username.trim().length < 2) {
    errors.service_username = 'Service username must be at least 2 characters.';
  }
  if (form.service_password.trim() && form.service_password.trim().length < 4) {
    errors.service_password = 'Service password must be at least 4 characters.';
  }

  return {
    errors,
    isValid: Object.keys(errors).length === 0,
  };
}

export function classifyPairedDevices(pairedDevices = []) {
  const pending = pairedDevices.filter((d) => d.status === 'PENDING_PAIRING');
  const registered = pairedDevices.filter((d) => d.status !== 'PENDING_PAIRING');
  const online = registered.filter((d) => d.is_live_online || d.status === 'ONLINE');
  const primary = online[0] || registered[0] || null;
  return { pending, registered, online, primary };
}

export function getAvailableSimOptions(pairedDevices = [], deviceSims = null) {
  const { online, primary } = classifyPairedDevices(pairedDevices);
  const phoneSims = online[0]?.sim_cards || primary?.sim_cards || [];
  const fetchedSims = deviceSims?.sims || [];
  const source = phoneSims.length > 0 ? phoneSims : fetchedSims;

  const bySlot = new Map();
  for (const s of source) {
    const slot = Number(s.slot || s.sim_number || 1);
    if (!bySlot.has(slot)) {
      bySlot.set(slot, s.carrier || s.carrierName || s.operator || 'Detected SIM');
    }
  }
  return [1, 2, 3, 4].map((slot) => ({
    slot,
    carrier: bySlot.get(slot) || null,
    detected: bySlot.has(slot),
  }));
}

export function deriveConnectionDiagnostics({
  config,
  health,
  form,
  pairedDevices = [],
  deviceSims = null,
  testResult = null,
}) {
  const method = getSelectedMethod(form);
  const { pending, registered, online, primary } = classifyPairedDevices(pairedDevices);
  const customBridgeConfigured = !isPlaceholderGatewayUrl(form.gateway_url);
  const bridgeOnline =
    health?.available === true && String(health?.gateway_url || '').startsWith('http');
  const simOptions = getAvailableSimOptions(pairedDevices, deviceSims);
  const detectedSims = simOptions.filter((s) => s.detected);
  const selectedSimInfo = simOptions.find((s) => s.slot === Number(form.sim_number));

  const rawError = testResult?.technicalError || health?.error || config?.last_health_error || '';
  const healthStatusRaw = health?.status || config?.last_health_status || 'UNKNOWN';
  const lastCheckedAt = health?.checked_at || config?.last_health_checked_at || null;

  // Phone connection dimension
  let phoneStatusKey = 'CONFIG_REQUIRED';
  let phoneLabel = 'Not Connected';
  let phoneDetail = 'No phone paired yet';

  if (online.length > 0) {
    phoneStatusKey = 'CONNECTED';
    phoneLabel = 'Connected';
    phoneDetail = `${online[0].device_name} (Cloud Sync)`;
  } else if (bridgeOnline) {
    phoneStatusKey = 'CONNECTED';
    phoneLabel = 'Connected';
    phoneDetail = 'Connected over local Wi-Fi';
  } else if (pending.length > 0) {
    phoneStatusKey = 'CONNECTING';
    phoneLabel = 'Connecting';
    phoneDetail = `Waiting for ${pending[0].device_name}`;
  } else if (registered.length > 0) {
    phoneStatusKey = 'OFFLINE';
    phoneLabel = 'Offline';
    phoneDetail = `${primary?.device_name || 'Paired phone'} is currently offline`;
  } else if (customBridgeConfigured) {
    phoneStatusKey =
      healthStatusRaw === 'ONLINE'
        ? 'CONNECTED'
        : healthStatusRaw === 'TIMEOUT' ||
            healthStatusRaw === 'OFFLINE' ||
            healthStatusRaw === 'AUTH_FAILED'
          ? 'CONNECTION_FAILED'
          : 'OFFLINE';
    phoneLabel =
      phoneStatusKey === 'CONNECTED'
        ? 'Connected'
        : phoneStatusKey === 'CONNECTION_FAILED'
          ? 'Connection Failed'
          : 'Offline';
    phoneDetail = 'Local Wi-Fi bridge configured';
  }

  // SIM availability dimension
  let simLabel = `SIM ${form.sim_number}`;
  if (method === 'SANDBOX') {
    simLabel = 'Simulated (Test Mode)';
  } else if (method === 'TELECOM_API') {
    simLabel = 'Not needed (Telecom API)';
  } else if (detectedSims.length > 0) {
    simLabel = selectedSimInfo?.carrier
      ? `SIM ${form.sim_number} · ${selectedSimInfo.carrier}`
      : `${detectedSims.length} SIM${detectedSims.length > 1 ? 's' : ''} detected`;
  } else if (online.length > 0 || bridgeOnline) {
    simLabel = `SIM ${form.sim_number} selected`;
  } else {
    simLabel = `SIM ${form.sim_number} · Waiting for phone`;
  }

  // Gateway reachability + Overall readiness
  let gatewayLabel = 'Not Checked';
  let overallKey = 'CONFIG_REQUIRED';
  let overallLabel = 'Configuration Required';
  let issue = null;

  const telecomConfigured =
    isValidHttpUrl(form.telecom_api_url) &&
    Boolean(form.telecom_sender_id.trim()) &&
    (Boolean(form.telecom_api_key.trim()) || Boolean(config?.has_telecom_api_key));

  if (method === 'SANDBOX') {
    gatewayLabel = 'Simulator Active';
    overallKey = 'READY_TO_SEND';
    overallLabel = 'Ready to Send';
  } else if (method === 'TELECOM_API') {
    if (!form.is_enabled) {
      gatewayLabel = 'Paused';
      overallKey = 'CONFIG_REQUIRED';
      overallLabel = 'Configuration Required';
      issue = {
        title: 'SMS Sending is Paused',
        whatFailed: 'Telecom dispatch is currently paused in your workspace settings.',
        whyFailed: 'Outgoing SMS will stay in queue until sending is turned back on.',
        nextAction: 'Turn on "Enable SMS Sending" below and save your settings.',
      };
    } else if (telecomConfigured) {
      gatewayLabel = 'API Configured';
      overallKey = 'READY_TO_SEND';
      overallLabel = 'Ready to Send';
    } else {
      gatewayLabel = 'Setup Incomplete';
      overallKey = 'CONFIG_REQUIRED';
      overallLabel = 'Configuration Required';
      issue = {
        title: 'Telecom Provider Setup Incomplete',
        whatFailed: 'Telecom API credentials or endpoint details are missing.',
        whyFailed: 'GaviSMS needs your provider API URL, API key, and Sender ID before sending.',
        nextAction: 'Complete the highlighted Telecom API fields in Step 3 and save.',
      };
    }
  } else {
    // ANDROID_SIM
    if (!form.is_enabled) {
      gatewayLabel = 'Paused';
      overallKey = 'CONFIG_REQUIRED';
      overallLabel = 'Configuration Required';
      issue = {
        title: 'SMS Sending is Paused',
        whatFailed: 'Live SMS sending is currently turned off.',
        whyFailed: 'Messages added to campaigns will stay queued until sending is enabled.',
        nextAction: 'Enable SMS sending in Step 3 or via the top "SMS Sending" switch.',
      };
    } else if (online.length > 0 || bridgeOnline) {
      gatewayLabel = online.length > 0 ? 'Cloud Sync Online' : 'Local Bridge Online';
      overallKey = 'READY_TO_SEND';
      overallLabel = 'Ready to Send';
    } else if (pending.length > 0) {
      gatewayLabel = 'Waiting for Phone';
      overallKey = 'CONNECTING';
      overallLabel = 'Connecting';
    } else if (registered.length > 0 || customBridgeConfigured) {
      const authErr = healthStatusRaw === 'AUTH_FAILED' || /401|auth|credential/i.test(rawError);
      const timeoutErr = healthStatusRaw === 'TIMEOUT' || /timed? out/i.test(rawError);
      gatewayLabel = authErr ? 'Auth Failed' : 'Unreachable';
      overallKey = testResult && !testResult.ok ? 'CONNECTION_FAILED' : 'OFFLINE';
      overallLabel = overallKey === 'CONNECTION_FAILED' ? 'Connection Failed' : 'Offline';
      issue = authErr
        ? {
            title: 'Phone Login Rejected',
            whatFailed: 'Your phone gateway rejected the username or password.',
            whyFailed: 'The Local Bridge credentials do not match the GaviSMS app on your phone.',
            nextAction:
              'Update the credentials under Advanced Settings -> Local Network Bridge, or use 6-digit pairing.',
          }
        : {
            title: 'Phone Offline',
            whatFailed: 'Your Android phone is currently unavailable.',
            whyFailed: timeoutErr
              ? 'The phone did not respond before the network timeout.'
              : 'The phone may have lost internet connection, or the GaviSMS app may be closed.',
            nextAction:
              'Check that your phone has Wi-Fi or Mobile Data, open the GaviSMS app, and click Reconnect.',
          };
    } else {
      gatewayLabel = 'Not Connected';
      overallKey = 'CONFIG_REQUIRED';
      overallLabel = 'Configuration Required';
      issue = {
        title: 'Connect an Android Phone',
        whatFailed: 'No Android gateway phone is connected to this workspace yet.',
        whyFailed: 'Android SIM mode sends messages through your own connected phone.',
        nextAction:
          'Click "Connect Phone" in Step 1 to generate a 6-digit pairing code, or switch to Telecom API / Sandbox.',
      };
    }
  }

  return {
    method,
    phoneStatusKey,
    phoneLabel,
    phoneDetail,
    simLabel,
    gatewayLabel,
    overallKey,
    overallLabel,
    issue,
    rawError,
    lastCheckedAt,
    latencyMs: health?.latency_ms ?? config?.last_health_latency_ms ?? null,
    gatewayUrl: health?.gateway_url || form.gateway_url,
    pairedCount: registered.length,
    onlineCount: online.length,
  };
}
