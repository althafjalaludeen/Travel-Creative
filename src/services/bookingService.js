import { API_ENDPOINTS } from '../config/api';
import { apiRequest } from './apiClient';

function buildQuery(params = {}) {
  const searchParams = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && String(value).trim() !== '') {
      searchParams.set(key, String(value).trim());
    }
  });
  const qs = searchParams.toString();
  return qs ? `?${qs}` : '';
}

export const bookingService = {
  async list(params = {}) {
    return apiRequest(`${API_ENDPOINTS.BOOKINGS}${buildQuery(params)}`, {
      method: 'GET',
      auth: true,
    });
  },

  async get(id) {
    return apiRequest(`${API_ENDPOINTS.BOOKINGS}${id}/`, {
      method: 'GET',
      auth: true,
    });
  },

  async create(payload) {
    return apiRequest(API_ENDPOINTS.BOOKINGS, {
      method: 'POST',
      auth: true,
      body: payload,
    });
  },

  async update(id, payload) {
    return apiRequest(`${API_ENDPOINTS.BOOKINGS}${id}/`, {
      method: 'PATCH',
      auth: true,
      body: payload,
    });
  },

  async remove(id) {
    return apiRequest(`${API_ENDPOINTS.BOOKINGS}${id}/`, {
      method: 'DELETE',
      auth: true,
    });
  },

  async getStats() {
    return apiRequest(API_ENDPOINTS.BOOKING_STATS, {
      method: 'GET',
      auth: true,
    });
  },
};
