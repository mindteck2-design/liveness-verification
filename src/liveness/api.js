const API_URL = import.meta.env.VITE_LIVENESS_API_URL || "http://127.0.0.1:8000";
const API_KEY = import.meta.env.VITE_LIVENESS_API_KEY || "change-me-in-production";

async function request(path, { method = "GET", body, headers = {} } = {}) {
  const res = await fetch(`${API_URL}${path}`, {
    method,
    headers: {
      "X-API-Key": API_KEY,
      ...headers,
    },
    body,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      detail = data?.error?.message || data?.detail || detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail || `Request failed (${res.status})`);
  }
  return res.json();
}

export function createSession() {
  return request("/v1/sessions", { method: "POST" });
}

export function getSession(sessionId) {
  return request(`/v1/sessions/${sessionId}`);
}

export function retryChallenge(sessionId) {
  return request(`/v1/sessions/${sessionId}/retry`, { method: "POST" });
}

export function postFrameJson(sessionId, imageBase64, clientTsMs) {
  return request(`/v1/sessions/${sessionId}/frames/json`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      image_base64: imageBase64,
      client_ts_ms: clientTsMs,
    }),
  });
}

export function capturePortrait(sessionId, imageBase64) {
  return request(`/v1/sessions/${sessionId}/capture`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ image_base64: imageBase64 }),
  });
}

export function confirmPortrait(sessionId) {
  return request(`/v1/sessions/${sessionId}/confirm`, { method: "POST" });
}

export function getResult(sessionId) {
  return request(`/v1/sessions/${sessionId}/result`);
}

export function getHealth() {
  return fetch(`${API_URL}/health`).then((r) => r.json());
}

export { API_URL };
