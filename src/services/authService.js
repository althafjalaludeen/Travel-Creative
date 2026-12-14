import { API_ENDPOINTS } from '../config/api';
import { apiRequest, refreshAccessToken } from './apiClient';
import { clearTokens, setTokens } from './tokenStorage';

export const authService = {
  async login(email, password) {
    const data = await apiRequest(API_ENDPOINTS.AUTH_LOGIN, {
      method: 'POST',
      auth: false,
      retryOnAuthError: false,
      body: {
        email: email.trim().toLowerCase(),
        password,
      },
    });

    setTokens({ access: data.access, refresh: data.refresh });
    return data.user;
  },

  async refreshToken() {
    return refreshAccessToken();
  },

  async getMe() {
    return apiRequest(API_ENDPOINTS.AUTH_ME, {
      method: 'GET',
      auth: true,
    });
  },

  logout() {
    clearTokens();
  },
};
