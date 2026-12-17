import axios from 'axios';

const TOKEN_STORAGE_KEY = 'gavisms_operator_token';
const USER_STORAGE_KEY = 'gavisms_operator_user';

export const getApiBaseUrl = () => {
  return import.meta.env.VITE_API_BASE_URL || '/api/v1';
};

export const getStoredToken = () => {
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    console.warn('Handled fallback error');
    return null;
  }
};

export const setStoredSession = (token, user) => {
  try {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
    localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(user));
  } catch {
    console.warn('Handled fallback error');
    // Ignore storage quota errors in restricted browsing modes
  }
};

export const clearStoredSession = () => {
  try {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    localStorage.removeItem(USER_STORAGE_KEY);
  } catch {
    console.warn('Handled fallback error');
    // Ignore storage errors
  }
};

export const getStoredUser = () => {
  try {
    const raw = localStorage.getItem(USER_STORAGE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    console.warn('Handled fallback error');
    return null;
  }
};

const apiClient = axios.create({
  baseURL: getApiBaseUrl(),
  timeout: 25000,
  headers: {
    'Content-Type': 'application/json',
  },
});

apiClient.interceptors.request.use(
  (config) => {
    const token = getStoredToken();
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    if (config.data instanceof FormData && config.headers) {
      if (typeof config.headers.delete === 'function') {
        config.headers.delete('Content-Type');
      } else {
        delete config.headers['Content-Type'];
      }
    }
    return config;
  },
  (error) => Promise.reject(error)
);

export const extractApiError = (err, fallback = 'Request failed') => {
  const detail = err?.response?.data?.detail;
  if (detail) {
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
      return detail.map((d) => d?.msg || JSON.stringify(d)).join('; ');
    }
    return JSON.stringify(detail);
  }
  if (err?.message) {
    return err.message;
  }
  return fallback;
};

export const authApi = {
  login: async (username, password) => {
    const { data } = await apiClient.post('/auth/login', { username, password });
    return data;
  },
  registerWorkspace: async (payload) => {
    const { data } = await apiClient.post('/auth/register', payload);
    return data;
  },
  me: async () => {
    const { data } = await apiClient.get('/auth/me');
    return data;
  },
};

export const workspaceApi = {
  getCurrent: async () => {
    const { data } = await apiClient.get('/workspaces/current');
    return data;
  },
  updateCurrent: async (payload) => {
    const { data } = await apiClient.put('/workspaces/current', payload);
    return data;
  },
  getTemplates: async () => {
    const { data } = await apiClient.get('/workspaces/templates');
    return data;
  },
  createTemplate: async (payload) => {
    const { data } = await apiClient.post('/workspaces/templates', payload);
    return data;
  },
  deleteTemplate: async (id) => {
    const { data } = await apiClient.delete(`/workspaces/templates/${id}`);
    return data;
  },
  getAdminOverview: async () => {
    const { data } = await apiClient.get('/workspaces/admin/overview');
    return data;
  },
  updateTenantPlan: async (orgId, payload) => {
    const { data } = await apiClient.put(`/workspaces/admin/${orgId}/plan`, payload);
    return data;
  },
};

export const contactsApi = {
  list: async (params = {}) => {
    const { data } = await apiClient.get('/contacts', { params });
    return data;
  },
  save: async (payload) => {
    const { data } = await apiClient.post('/contacts', payload);
    return data;
  },
  importBulk: async (payload) => {
    const { data } = await apiClient.post('/contacts/import', payload);
    return data;
  },
  downloadTemplate: async () => {
    const response = await apiClient.get('/contacts/template', { responseType: 'blob' });
    const url = window.URL.createObjectURL(
      new Blob([response.data], { type: 'text/csv;charset=utf-8;' })
    );
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', 'gavisms-contacts-template.csv');
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
  },
  remove: async (id) => {
    const { data } = await apiClient.delete(`/contacts/${id}`);
    return data;
  },
  removeGroup: async (groupName) => {
    const { data } = await apiClient.delete(`/contacts/groups/${encodeURIComponent(groupName)}`);
    return data;
  },
};

export function triggerBlobDownload(data, filename, mimeType = 'text/csv;charset=utf-8;') {
  const url = window.URL.createObjectURL(new Blob([data], { type: mimeType }));
  const link = document.createElement('a');
  link.href = url;
  link.setAttribute('download', filename);
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}

export const contactImportApi = {
  getConfig: async () => {
    const { data } = await apiClient.get('/contacts/imports/config');
    return data;
  },
  downloadTemplate: async (importType, format = 'csv') => {
    const response = await apiClient.get('/contacts/imports/template', {
      params: { import_type: importType, format },
      responseType: 'blob',
    });
    const safeType = String(importType || 'contacts')
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-|-$/g, '');
    const mime =
      format === 'xlsx'
        ? 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        : 'text/csv;charset=utf-8;';
    triggerBlobDownload(
      response.data,
      `gavisms-${safeType || 'contacts'}-template.${format}`,
      mime
    );
  },
  parseFile: async (file, importType) => {
    const formData = new FormData();
    formData.append('file', file);
    const { data } = await apiClient.post('/contacts/imports/parse', formData, {
      params: importType ? { import_type: importType } : undefined,
    });
    return data;
  },
  validateRows: async (payload) => {
    const { data } = await apiClient.post('/contacts/imports/validate', payload);
    return data;
  },
  executeImport: async (payload) => {
    const { data } = await apiClient.post('/contacts/imports/execute', payload);
    return data;
  },
  listJobs: async (limit = 25) => {
    const { data } = await apiClient.get('/contacts/imports/jobs', { params: { limit } });
    return data;
  },
  getJob: async (jobId) => {
    const { data } = await apiClient.get(`/contacts/imports/jobs/${encodeURIComponent(jobId)}`);
    return data;
  },
  downloadJobErrorReport: async (jobId) => {
    const response = await apiClient.get(
      `/contacts/imports/jobs/${encodeURIComponent(jobId)}/error-report`,
      { responseType: 'blob' }
    );
    triggerBlobDownload(response.data, `gavisms-errors-${jobId}.csv`);
  },
};

export const devicesApi = {
  list: async () => {
    const { data } = await apiClient.get('/devices');
    return data;
  },
  createPairingCode: async (deviceName = 'My Office Phone') => {
    const { data } = await apiClient.post('/devices/pairing-code', {
      device_name: deviceName,
    });
    return data;
  },
  unpair: async (deviceId) => {
    const { data } = await apiClient.delete(`/devices/${encodeURIComponent(deviceId)}`);
    return data;
  },
};

export const gatewayApi = {
  getConfig: async () => {
    const { data } = await apiClient.get('/gateway/config');
    return data;
  },
  updateConfig: async (payload) => {
    const { data } = await apiClient.put('/gateway/config', payload);
    return data;
  },
  checkHealth: async () => {
    const { data } = await apiClient.get('/gateway/health');
    return data;
  },
  getSims: async () => {
    const { data } = await apiClient.get('/gateway/sims');
    return data;
  },
  rotateServiceCredentials: async () => {
    const { data } = await apiClient.post('/gateway/rotate-service-credentials');
    return data;
  },
};

export const inboxApi = {
  list: async (params = {}) => {
    const { data } = await apiClient.get('/inbox', { params });
    return data;
  },
  syncFromPhone: async (limit = 50) => {
    const { data } = await apiClient.post('/inbox/sync', null, { params: { limit } });
    return data;
  },
  simulate: async (payload) => {
    const { data } = await apiClient.post('/inbox/simulate', payload);
    return data;
  },
  updateMessage: async (messageId, payload) => {
    const { data } = await apiClient.patch(`/inbox/${encodeURIComponent(messageId)}`, payload);
    return data;
  },
  deleteMessage: async (messageId) => {
    const { data } = await apiClient.delete(`/inbox/${encodeURIComponent(messageId)}`);
    return data;
  },
  bulkAction: async (ids, action) => {
    const { data } = await apiClient.post('/inbox/bulk-action', { ids, action });
    return data;
  },
};

export const webhooksApi = {
  list: async () => {
    const { data } = await apiClient.get('/webhooks/subscriptions');
    return data;
  },
  create: async (payload) => {
    const { data } = await apiClient.post('/webhooks/subscriptions', payload);
    return data;
  },
  test: async (id) => {
    const { data } = await apiClient.post(`/webhooks/subscriptions/${encodeURIComponent(id)}/test`);
    return data;
  },
  remove: async (id) => {
    const { data } = await apiClient.delete(`/webhooks/subscriptions/${encodeURIComponent(id)}`);
    return data;
  },
};

export const smsApi = {
  send: async (payload) => {
    const { data } = await apiClient.post('/sms/send', payload);
    return data;
  },
  getStats: async () => {
    const { data } = await apiClient.get('/sms/stats');
    return data;
  },
  listOutbox: async (params = {}) => {
    const { data } = await apiClient.get('/sms/outbox', { params });
    return data;
  },
  retryMessage: async (messageId, forceSandbox = false) => {
    const { data } = await apiClient.post(
      `/sms/outbox/${encodeURIComponent(messageId)}/retry`,
      null,
      { params: { force_sandbox: forceSandbox } }
    );
    return data;
  },
  cancelMessage: async (messageId) => {
    const { data } = await apiClient.post(`/sms/outbox/${encodeURIComponent(messageId)}/cancel`);
    return data;
  },
  processNow: async (limit = 25) => {
    const { data } = await apiClient.post('/sms/outbox/process-now', null, {
      params: { limit },
    });
    return data;
  },
  syncPhoneStatus: async (limit = 25) => {
    const { data } = await apiClient.post('/sms/outbox/sync-phone-status', null, {
      params: { limit },
    });
    return data;
  },
  simulateSandboxWebhook: async (messageId, event = 'sms:delivered', errorReason = null) => {
    const { data } = await apiClient.post('/webhooks/sandbox-simulate', {
      message_id: messageId,
      event,
      error_reason: errorReason,
    });
    return data;
  },
  getAuditReport: async (params = {}) => {
    const { data } = await apiClient.get('/sms/audit-report', {
      params: { ...params, format: 'json' },
    });
    return data;
  },
  downloadAuditCsv: async (params = {}) => {
    const res = await apiClient.get('/sms/audit-report', {
      params: { ...params, format: 'csv' },
      responseType: 'blob',
    });
    const url = window.URL.createObjectURL(
      new Blob([res.data], { type: 'text/csv;charset=utf-8;' })
    );
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', 'gavisms-delivery-audit-report.csv');
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
  },
};

export const bulkApi = {
  preview: async (payload) => {
    const { data } = await apiClient.post('/bulk/preview', payload);
    return data;
  },
  send: async (payload) => {
    const { data } = await apiClient.post('/bulk/send', payload);
    return data;
  },
  listBatches: async (limit = 25) => {
    const { data } = await apiClient.get('/bulk/batches', { params: { limit } });
    return data;
  },
};

export const rateLimitApi = {
  getStatus: async (deviceId = null) => {
    const { data } = await apiClient.get('/rate-limit/status', {
      params: deviceId ? { device_id: deviceId } : {},
    });
    return data;
  },
  updateConfig: async (payload) => {
    const { data } = await apiClient.put('/rate-limit/config', payload);
    return data;
  },
};

export const apiKeysApi = {
  list: async () => {
    const { data } = await apiClient.get('/api-keys');
    return data;
  },
  create: async (payload) => {
    const { data } = await apiClient.post('/api-keys', payload);
    return data;
  },
  revoke: async (id) => {
    const { data } = await apiClient.post(`/api-keys/${id}/revoke`);
    return data;
  },
  activate: async (id) => {
    const { data } = await apiClient.post(`/api-keys/${id}/activate`);
    return data;
  },
  remove: async (id) => {
    const { data } = await apiClient.delete(`/api-keys/${id}`);
    return data;
  },
};

export const logsApi = {
  list: async (params = {}) => {
    const { data } = await apiClient.get('/logs', { params });
    return data;
  },
  clear: async () => {
    const { data } = await apiClient.delete('/logs');
    return data;
  },
  createEventSource: () => {
    const token = getStoredToken();
    const base = getApiBaseUrl();
    const url = `${base}/logs/stream?token=${encodeURIComponent(token || '')}`;
    return new EventSource(url);
  },
};
