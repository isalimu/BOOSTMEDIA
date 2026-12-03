import { defineStore } from "pinia";
import http from "../api/http";

export const useAuthStore = defineStore("auth", {
  state: () => ({
    token: localStorage.getItem("smm_access_token") || "",
    username: localStorage.getItem("smm_username") || "",
    walletBalance: localStorage.getItem("smm_wallet_balance") || "0.00",
    loading: false,
    error: "",
  }),

  getters: {
    isAuthenticated: (state) => Boolean(state.token),
  },

  actions: {
    async fetchProfile() {
      if (!this.token) return false;
      try {
        const res = await http.get("/auth/me/");
        this.username = res.data.username || res.data.email || this.username;
        this.walletBalance = String(res.data.wallet_balance ?? "0.00");
        localStorage.setItem("smm_username", this.username);
        localStorage.setItem("smm_wallet_balance", this.walletBalance);
        return true;
      } catch (err) {
        if (err?.response?.status === 401) {
          this.logout();
        }
        return false;
      }
    },

    async loginWithGoogle(credential) {
      this.loading = true;
      this.error = "";
      try {
        const res = await http.post("/auth/google/", { credential });
        const accessToken = res.data.access;
        if (!accessToken) {
          throw new Error("Token haikupatikana kutoka kwenye server.");
        }
        this.token = accessToken;
        this.username = res.data.user?.username || res.data.user?.email || "";
        this.walletBalance = String(res.data.user?.wallet_balance ?? "0.00");
        localStorage.setItem("smm_access_token", accessToken);
        localStorage.setItem("smm_username", this.username);
        localStorage.setItem("smm_wallet_balance", this.walletBalance);
        return true;
      } catch (err) {
        this.logout();
        this.error =
          err.response?.data?.detail ||
          err.message ||
          "Imeshindikana kuingia na Google.";
        return false;
      } finally {
        this.loading = false;
      }
    },

    setWalletBalance(newBalance) {
      this.walletBalance = String(newBalance);
      localStorage.setItem("smm_wallet_balance", this.walletBalance);
    },

    logout() {
      this.token = "";
      this.username = "";
      this.walletBalance = "0.00";
      localStorage.removeItem("smm_access_token");
      localStorage.removeItem("smm_username");
      localStorage.removeItem("smm_wallet_balance");
    },
  },
});