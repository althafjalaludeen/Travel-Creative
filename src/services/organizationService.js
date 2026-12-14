import { API_ENDPOINTS } from '../config/api';
import { apiRequest } from './apiClient';

export const organizationService = {
  async getOrganization() {
    return apiRequest(API_ENDPOINTS.ORGANIZATION, {
      method: 'GET',
      auth: true,
    });
  },
};
