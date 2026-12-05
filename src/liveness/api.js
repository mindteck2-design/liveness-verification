const API_URL = import.meta.env.VITE_LIVENESS_API_URL || "http://127.0.0.1:8000";
const TOKEN_STORAGE_KEY = "verifly.access-token";
let accessToken = sessionStorage.getItem(TOKEN_STORAGE_KEY) || "";

async function fetchApi(url, options) {
  try {
    return await fetch(url, options);
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(
        `Cannot connect to the API at ${API_URL}. Start the backend and try again.`,
        { cause: error }
      );
    }
    throw error;
  }
}

export function setAccessToken(token) {
  accessToken = token || "";
  if (accessToken) {
    sessionStorage.setItem(TOKEN_STORAGE_KEY, accessToken);
  } else {
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

export function hasAccessToken() {
  return Boolean(accessToken);
}

export function getLoginInfo() {
  return fetchApi(`${API_URL}/v1/auth/login-info`).then(async (response) => {
    if (!response.ok) throw new Error(`Could not load sign-in settings (${response.status})`);
    return response.json();
  });
}

async function request(path, { method = "GET", body, headers = {} } = {}) {
  const requestHeaders = { ...headers };
  if (accessToken) {
    requestHeaders.Authorization = `Bearer ${accessToken}`;
  }
  const res = await fetchApi(`${API_URL}${path}`, {
    method,
    headers: requestHeaders,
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
  if (res.status === 204) return null;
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

export function createKycCase(details) {
  return request("/v1/kyc/cases", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(details),
  });
}

export async function login(username, password) {
  const response = await request("/v1/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  setAccessToken(response.access_token);
  return response.user;
}

export async function registerUser(username, password, passwordConfirmation) {
  const response = await request("/v1/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      username,
      password,
      password_confirmation: passwordConfirmation,
    }),
  });
  setAccessToken(response.access_token);
  return response.user;
}

export async function logout() {
  try {
    await request("/v1/auth/logout", { method: "POST" });
  } finally {
    setAccessToken("");
  }
}

export function getCurrentUser() {
  if (!hasAccessToken()) return Promise.resolve(null);
  return request("/v1/auth/me");
}

export function getKycDashboard() {
  return request("/v1/kyc/dashboard");
}

export function getKycCases({ limit = 50, offset = 0 } = {}) {
  return request(`/v1/kyc/cases?limit=${limit}&offset=${offset}`);
}

export function getKycCase(caseId) {
  return request(`/v1/kyc/cases/${caseId}`);
}

export function restartKycLiveness(caseId) {
  return request(`/v1/kyc/cases/${caseId}/restart`, { method: "POST" });
}

export function reviewKycCase(caseId, decision) {
  return request(`/v1/kyc/cases/${caseId}/review`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(decision),
  });
}

export function getHealth() {
  return fetchApi(`${API_URL}/health`).then((r) => r.json());
}

export { API_URL };
