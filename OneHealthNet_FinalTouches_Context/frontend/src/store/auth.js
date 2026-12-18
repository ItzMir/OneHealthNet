import { defineStore } from "pinia";
import {
  changePassword as changePasswordRequest,
  clearAccessToken,
  fetchProfile,
  fetchSettings,
  loginAccount,
  logoutAccount,
  refreshSession,
  registerAccount,
  requestPasswordReset,
  resendVerification,
  resetPassword,
  setAccessToken,
  updateProfile,
  updateSettings,
  verifyEmail,
} from "../api/client";

export const useAuthStore = defineStore("auth", {
  state: () => ({ user: null, accessToken: null, initialized: false, busy: false }),
  getters: { isAuthenticated: (state) => Boolean(state.user && state.accessToken) },
  actions: {
    acceptSession(data) {
      this.user = data.user;
      this.accessToken = data.access_token;
      setAccessToken(data.access_token);
      this.initialized = true;
    },
    clearSession() {
      this.user = null;
      this.accessToken = null;
      clearAccessToken();
      this.initialized = true;
    },
    async bootstrap() {
      if (this.initialized) return;
      try {
        const data = await refreshSession();
        this.acceptSession(data);
      } catch {
        this.clearSession();
      }
    },
    async login(payload) {
      this.busy = true;
      try {
        const data = await loginAccount(payload);
        this.acceptSession(data);
        return data;
      } finally { this.busy = false; }
    },
    async register(payload) { return registerAccount(payload); },
    async verifyEmail(token) { return verifyEmail({ token }); },
    async resendVerification(email) { return resendVerification({ email }); },
    async requestPasswordReset(email) { return requestPasswordReset({ email }); },
    async resetPassword(token, new_password) { return resetPassword({ token, new_password }); },
    async logout() {
      try { await logoutAccount(); } finally { this.clearSession(); }
    },
    async getProfile() { return fetchProfile(); },
    async saveProfile(payload) {
      const profile = await updateProfile(payload);
      if (this.user) this.user.full_name = profile.full_name;
      return profile;
    },
    async getSettings() { return fetchSettings(); },
    async saveSettings(payload) { return updateSettings(payload); },
    async changePassword(payload) { return changePasswordRequest(payload); },
  },
});
