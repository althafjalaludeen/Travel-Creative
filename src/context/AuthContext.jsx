import { useCallback, useEffect, useState } from 'react';
import { AuthContext } from './useAuth';
import { authService } from '../services/authService';
import { organizationService } from '../services/organizationService';
import { registerAuthFailureHandler } from '../services/apiClient';
import { clearTokens, getRefreshToken } from '../services/tokenStorage';

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [organization, setOrganization] = useState(null);
  const [isLoading, setIsLoading] = useState(true);

  const clearAuthState = useCallback(() => {
    clearTokens();
    setUser(null);
    setOrganization(null);
  }, []);

  const loadOrganizationIfPresent = useCallback(async (profile) => {
    if (!profile?.organization) {
      setOrganization(null);
      return null;
    }
    try {
      const orgData = await organizationService.getOrganization();
      setOrganization(orgData);
      return orgData;
    } catch {
      // Fallback to summary attached on user profile if detail endpoint fails
      setOrganization(profile.organization);
      return profile.organization;
    }
  }, []);

  const refreshProfile = useCallback(async () => {
    const profile = await authService.getMe();
    setUser(profile);
    await loadOrganizationIfPresent(profile);
    return profile;
  }, [loadOrganizationIfPresent]);

  useEffect(() => {
    registerAuthFailureHandler(clearAuthState);
    return () => registerAuthFailureHandler(null);
  }, [clearAuthState]);

  useEffect(() => {
    let active = true;

    async function bootstrapSession() {
      const refresh = getRefreshToken();
      if (!refresh) {
        if (active) setIsLoading(false);
        return;
      }

      try {
        const access = await authService.refreshToken();
        if (!access) {
          if (active) {
            clearAuthState();
            setIsLoading(false);
          }
          return;
        }

        const profile = await authService.getMe();
        if (!active) return;
        setUser(profile);
        await loadOrganizationIfPresent(profile);
      } catch {
        if (active) {
          clearAuthState();
        }
      } finally {
        if (active) {
          setIsLoading(false);
        }
      }
    }

    bootstrapSession();
    return () => {
      active = false;
    };
  }, [clearAuthState, loadOrganizationIfPresent]);

  const login = useCallback(
    async (email, password) => {
      const profile = await authService.login(email, password);
      setUser(profile);
      await loadOrganizationIfPresent(profile);
      return profile;
    },
    [loadOrganizationIfPresent]
  );

  const logout = useCallback(() => {
    authService.logout();
    setUser(null);
    setOrganization(null);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        organization,
        isAuthenticated: Boolean(user),
        isLoading,
        login,
        logout,
        refreshProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}
