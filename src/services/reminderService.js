import { API_ENDPOINTS } from '../config/api';
import { apiRequest } from './apiClient';

function buildQuery(params = {}) {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && valuePresent(v)) {
      sp.set(k, String(v).trim());
    }
  });
  const qs = sp.toString();
  return qs ? `?${qs}` : '';
}

function valuePresent(v) {
  return v !== null && String(v).trim() !== '';
}

export const reminderService = {
  list(params = {}) {
    return apiRequest(`${API_ENDPOINTS.REMINDERS}${buildQuery(params)}`, {
      method: 'GET',
      auth: true,
    });
  },
  getDueCards() {
    return apiRequest(API_ENDPOINTS.REMINDER_DUE_CARDS, {
      method: 'GET',
      auth: true,
    });
  },
  acknowledge(id) {
    return apiRequest(`${API_ENDPOINTS.REMINDERS}${id}/acknowledge/`, {
      method: 'POST',
      auth: true,
      body: {},
    });
  },
  snooze(id, minutes = 60) {
    return apiRequest(`${API_ENDPOINTS.REMINDERS}${id}/snooze/`, {
      method: 'POST',
      auth: true,
      body: { minutes },
    });
  },
  dismiss(id) {
    return apiRequest(`${API_ENDPOINTS.REMINDERS}${id}/dismiss/`, {
      method: 'POST',
      auth: true,
      body: {},
    });
  },
  getBookingRules(bookingId) {
    return apiRequest(`${API_ENDPOINTS.BOOKINGS}${bookingId}/reminder-rules/`, {
      method: 'GET',
      auth: true,
    });
  },
  updateBookingRules(bookingId, rules) {
    return apiRequest(`${API_ENDPOINTS.BOOKINGS}${bookingId}/reminder-rules/`, {
      method: 'PUT',
      auth: true,
      body: rules,
    });
  },
  getOrgSettings() {
    return apiRequest(API_ENDPOINTS.ORG_REMINDER_SETTINGS, {
      method: 'GET',
      auth: true,
    });
  },
  updateOrgSettings(payload) {
    return apiRequest(API_ENDPOINTS.ORG_REMINDER_SETTINGS, {
      method: 'PATCH',
      auth: true,
      body: payload,
    });
  },
  getUserPrefs() {
    return apiRequest(API_ENDPOINTS.USER_NOTIFICATION_PREFS, {
      method: 'GET',
      auth: true,
    });
  },
  updateUserPrefs(payload) {
    return apiRequest(API_ENDPOINTS.USER_NOTIFICATION_PREFS, {
      method: 'PATCH',
      auth: true,
      body: payload,
    });
  },
  subscribePush(subscription) {
    return apiRequest(API_ENDPOINTS.PUSH_SUBSCRIPTIONS, {
      method: 'POST',
      auth: true,
      body: subscription,
    });
  },
};

