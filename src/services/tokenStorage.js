/**
 * Centralized token storage:
 * - Access token is kept strictly in memory to minimize XSS exposure.
 * - Refresh token is kept in sessionStorage for active-tab persistence across reloads.
 *   (In production, migrate refresh tokens to an HttpOnly, Secure, SameSite cookie.)
 */

const REFRESH_TOKEN_KEY = 'travelcreative_refresh_token';

let inMemoryAccessToken = null;

export function getAccessToken() {
  return inMemoryAccessToken;
}

export function setAccessToken(token) {
  inMemoryAccessToken = token || null;
}

export function getRefreshToken() {
  try {
    return sessionStorage.getItem(REFRESH_TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setRefreshToken(token) {
  try {
    if (token) {
      sessionStorage.setItem(REFRESH_TOKEN_KEY, token);
    } else {
      sessionStorage.removeItem(REFRESH_TOKEN_KEY);
    }
  } catch {
    // Ignore storage errors
  }
}

export function setTokens({ access, refresh }) {
  setAccessToken(access);
  if (refresh !== undefined) {
    setRefreshToken(refresh);
  }
}

export function clearTokens() {
  inMemoryAccessToken = null;
  try {
    sessionStorage.removeItem(REFRESH_TOKEN_KEY);
  } catch {
    // Ignore storage errors
  }
}
