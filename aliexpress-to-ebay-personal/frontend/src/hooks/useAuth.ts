import { create } from 'zustand';
import { User } from '@/types';
import { apiClient } from '@/api/client';

interface AuthState {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (username: string, password: string) => Promise<boolean>;
  logout: () => Promise<void>;
  checkAuth: () => Promise<void>;
}

export const useAuth = create<AuthState>((set) => ({
  user: null,
  isAuthenticated: false,
  isLoading: true,

  login: async (username: string, password: string) => {
    try {
      const response = await apiClient.login(username, password);
      if (response.success) {
        set({ user: response.user, isAuthenticated: true });
        return true;
      }
      return false;
    } catch (error) {
      return false;
    }
  },

  logout: async () => {
    try {
      await apiClient.logout();
    } finally {
      set({ user: null, isAuthenticated: false });
    }
  },

  checkAuth: async () => {
    try {
      set({ isLoading: true });
      const response = await apiClient.checkAuth();
      if (response.authenticated) {
        set({ user: response.user, isAuthenticated: true });
      } else {
        set({ user: null, isAuthenticated: false });
      }
    } catch (error) {
      set({ user: null, isAuthenticated: false });
    } finally {
      set({ isLoading: false });
    }
  },
}));