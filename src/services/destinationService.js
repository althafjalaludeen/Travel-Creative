import { API_ENDPOINTS } from '../config/api';
import { apiRequest } from './apiClient';

function buildQuery(params = {}) {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && String(v).trim() !== '') {
      sp.set(k, String(v).trim());
    }
  });
  const qs = sp.toString();
  return qs ? `?${qs}` : '';
}

export const destinationService = {
  list(params = {}) {
    return apiRequest(`${API_ENDPOINTS.DESTINATIONS}${buildQuery(params)}`, {
      method: 'GET',
      auth: true,
    });
  },
  get(id) {
    return apiRequest(`${API_ENDPOINTS.DESTINATIONS}${id}/`, {
      method: 'GET',
      auth: true,
    });
  },
  create(payload) {
    return apiRequest(API_ENDPOINTS.DESTINATIONS, {
      method: 'POST',
      auth: true,
      body: payload,
    });
  },
  update(id, payload) {
    return apiRequest(`${API_ENDPOINTS.DESTINATIONS}${id}/`, {
      method: 'PATCH',
      auth: true,
      body: payload,
    });
  },
};
