const BASE_URL = 'http://localhost:8000/api';
const DEFAULT_TIMEOUT_MS = 4000;

export const apiState = {
  status: 'connecting',
  lastSuccessAt: null,
  lastError: null,
};

export async function fetchTelemetry(options = {}) {
  const fetchImpl = options.fetchImpl || fetch;
  const timeoutMs = options.timeoutMs || DEFAULT_TIMEOUT_MS;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const res = await fetchImpl(`${BASE_URL}/telemetry/latest`, {
      signal: controller.signal,
    });
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    const data = await res.json();
    apiState.status = 'connected';
    apiState.lastSuccessAt = new Date().toISOString();
    apiState.lastError = null;
    return { ok: true, data, apiState: { ...apiState } };
  } catch (err) {
    const isTimeout = err && err.name === 'AbortError';
    apiState.status = isTimeout ? 'degraded' : 'offline';
    apiState.lastError = isTimeout ? 'Request timed out' : (err.message || 'Network error');
    return { ok: false, error: apiState.lastError, apiState: { ...apiState } };
  } finally {
    clearTimeout(timer);
  }
}
