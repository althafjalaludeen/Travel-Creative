const rawBaseUrl = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';

export const API_BASE_URL = rawBaseUrl.replace(/\/+$/, '');

export const API_ENDPOINTS = {
  AUTH_LOGIN: '/api/auth/login/',
  AUTH_REFRESH: '/api/auth/token/refresh/',
  AUTH_ME: '/api/auth/me/',
  ORGANIZATION: '/api/organization/',
  BOOKINGS: '/api/bookings/',
  BOOKING_STATS: '/api/bookings/stats/',
  DESTINATIONS: '/api/destinations/',
  HOTELS: '/api/hotels/',
  REMINDERS: '/api/reminders/',
  REMINDER_DUE_CARDS: '/api/reminders/due-cards/',
  ORG_REMINDER_SETTINGS: '/api/settings/reminders/',
  USER_NOTIFICATION_PREFS: '/api/settings/notifications/',
  PUSH_SUBSCRIPTIONS: '/api/push-subscriptions/',
};
