const API_BASE = (import.meta.env.VITE_API_BASE || '').replace(/\/+$/, '');
const TOKEN_KEY = 'diagnostiq_token';

export function getAuthToken() {
  try {
    return localStorage.getItem(TOKEN_KEY) || '';
  } catch {
    return '';
  }
}

export function setAuthToken(token) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    // ignore storage errors
  }
}

async function request(path, options = {}) {
  const token = getAuthToken();
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers || {}),
    },
    ...options,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      detail = data.detail || detail;
    } catch {
      // ignore non-JSON error body
    }
    const err = new Error(detail);
    err.status = res.status;
    throw err;
  }
  return res.json();
}

export const api = {
  // Authentication endpoints
  register: (payload) =>
    request('/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  login: (payload) =>
    request('/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getMe: () => request('/auth/me'),

  // Admin dashboard endpoints (requires admin Bearer token)
  getAdminOverview: () => request('/admin/overview'),
  getAdminUsers: () => request('/admin/users'),
  getAdminUserInsights: (userId) => request(`/admin/users/${encodeURIComponent(userId)}/insights`),

  // Custom question endpoint
  addCustomQuestion: (payload) =>
    request('/questions/custom', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Diagnostic endpoints backed by backend/ml/
  health: () => request('/health'),
  getConcepts: () => request('/concepts'),
  startSession: (payload) =>
    request('/sessions/start', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  submitAnswer: (sessionId, payload) =>
    request(`/sessions/${sessionId}/answer`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getReport: (sessionId) => request(`/sessions/${sessionId}/report`),
  runBenchmark: (payload = {}) =>
    request('/evaluate/benchmark', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Optional cohort analytics & searchable question bank
  getOverview: () => request('/api/analytics/overview'),
  getQuestions: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v && v !== 'All Tracks' && v !== 'All Subjects') qs.set(k, v);
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request(`/api/questions${suffix}`);
  },
};
