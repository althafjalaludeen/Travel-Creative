import { API_BASE_URL, API_ENDPOINTS } from '../config/api';
import {
  clearTokens,
  getAccessToken,
  getRefreshToken,
  setAccessToken,
} from './tokenStorage';

let refreshPromise = null;
let authFailureHandler = null;

export function registerAuthFailureHandler(handler) {
  authFailureHandler = handler;
}

export class ApiError extends Error {
  constructor(message, status, data = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.data = data;
  }
}

function extractErrorMessage(data, fallback = 'An unexpected error occurred.') {
  if (!data) return fallback;
  if (typeof data === 'string') return data;
  if (typeof data.detail === 'string') return data.detail;
  if (Array.isArray(data.detail) && data.detail.length > 0) return String(data.detail[0]);
  const firstKey = Object.keys(data)[0];
  if (firstKey) {
    const val = data[firstKey];
    if (Array.isArray(val) && val.length > 0) return String(val[0]);
    if (typeof val === 'string') return val;
  }
  return fallback;
}

async function parseJsonSafely(response) {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}

/**
 * Single-flight token refresh so concurrent 401 responses share one refresh call.
 */
export async function refreshAccessToken() {
  if (refreshPromise) {
    return refreshPromise;
  }

  const refresh = getRefreshToken();
  if (!refresh) {
    clearTokens();
    return null;
  }

  refreshPromise = (async () => {
    try {
      const response = await fetch(`${API_BASE_URL}${API_ENDPOINTS.AUTH_REFRESH}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh }),
      });

      const data = await parseJsonSafely(response);
      if (!response.ok || !data?.access) {
        clearTokens();
        if (authFailureHandler) {
          authFailureHandler();
        }
        return null;
      }

      setAccessToken(data.access);
      return data.access;
    } catch {
      clearTokens();
      if (authFailureHandler) {
        authFailureHandler();
      }
      return null;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

export async function apiRequest(path, options = {}) {
  const {
    method = 'GET',
    body,
    headers = {},
    auth = true,
    retryOnAuthError = true,
  } = options;

  const requestHeaders = { ...headers };
  if (body !== undefined && !(body instanceof FormData)) {
    requestHeaders['Content-Type'] = 'application/json';
  }

  if (auth) {
    const token = getAccessToken();
    if (token) {
      requestHeaders.Authorization = `Bearer ${token}`;
    }
  }

  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers: requestHeaders,
      body:
        body === undefined
          ? undefined
          : body instanceof FormData
            ? body
            : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(
      'Unable to reach the server. Please check that the backend is running.',
      0
    );
  }

  if (response.status === 401 && auth && retryOnAuthError) {
    const newAccessToken = await refreshAccessToken();
    if (newAccessToken) {
      return apiRequest(path, {
        ...options,
        retryOnAuthError: false,
      });
    }
    throw new ApiError('Your session has expired. Please sign in again.', 401);
  }

  const data = await parseJsonSafely(response);
  if (!response.ok) {
    throw new ApiError(
      extractErrorMessage(data, `Request failed with status ${response.status}.`),
      response.status,
      data
    );
  }

  return data;
}
