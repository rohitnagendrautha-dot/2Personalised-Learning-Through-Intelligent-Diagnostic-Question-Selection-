const API_BASE = import.meta.env.VITE_API_BASE || '';

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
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
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  // Exact diagnostic endpoints backed by backend/ml/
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
      if (v) qs.set(k, v);
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request(`/api/questions${suffix}`);
  },
};
