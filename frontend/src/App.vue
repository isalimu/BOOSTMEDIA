<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "https://boostmediatz.online/api").replace(/\/+$/, "");
const GOOGLE_CLIENT_ID = (
  import.meta.env.VITE_GOOGLE_CLIENT_ID ||
  "816713850689-i3a7nqj4kfgtrg49ltb58g0dgrb32j2r.apps.googleusercontent.com"
).trim();

const BASE_500_MIN_TZS = 5000;
const BASE_PER_1000_MIN_TZS = BASE_500_MIN_TZS * 2; // 10,000 TZS per 1,000 (500 -> 5,000 TZS)

const activeTab = ref("dashboard");
const mobileMenuOpen = ref(false);
const accessToken = ref(localStorage.getItem("access_token") || "");
const user = ref({
  id: null,
  username: "",
  email: "",
  full_name: "",
  phone: "",
  preferred_currency: "TZS — Tanzanian Shilling",
  wallet_balance: "0.00",
});

// Auth form state (Sign Up & Sign In kwa Username/Email + Password)
const authMode = ref("register"); // "register" | "login"
const authIdentifier = ref("");
const authUsername = ref("");
const authEmail = ref("");
const authPhone = ref("");
const authPassword = ref("");
const submittingCredentials = ref(false);

// PWA install state
const deferredInstallPrompt = ref(null);
const canInstallApp = ref(false);
const isStandaloneApp = ref(
  typeof window !== "undefined" &&
    (window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true)
);

// Settings state (dynamic per logged-in user)
const profileForm = ref({
  full_name: "",
  phone: "",
  preferred_currency: "TZS — Tanzanian Shilling",
});

const notifications = ref({
  orderStatusUpdates: true,
  paymentDepositAlerts: true,
  supportTicketReplies: true,
});

const securityForm = ref({
  currentPassword: "",
  newPassword: "",
});

const apiKeyVisible = ref(false);
const userApiKey = ref("");
const referralCode = ref("");

const referralLink = computed(() => {
  return referralCode.value ? `https://boostmediatz.online/?ref=${referralCode.value}` : "";
});

// Panel data state
const services = ref([]);
const orders = ref([]);
const walletHistory = ref([]);
const loading = ref(false);
const errorMsg = ref("");
const successMsg = ref("");

// New Order state
const selectedCategory = ref("All");
const selectedServiceId = ref("");
const orderLink = ref("");
const orderQuantity = ref(500);
const placingOrder = ref(false);

// Add Funds (AzamPay) state — Yas (Tigo), Halotel, Airtel pekee (bila M-Pesa)
const depositAmount = ref("5000");
const depositPhone = ref("");
const depositProvider = ref("Tigo");
const initiatingDeposit = ref(false);

const googleButtonEl = ref(null);
let googleInitialized = false;
let refreshingTokenPromise = null;
let tokenKeepAliveTimer = null;

const TRACKED_PURCHASE_STORAGE_KEY = "boostmediatz_tracked_purchases_v1";

function getTrackedPurchaseSet() {
  try {
    const raw = JSON.parse(localStorage.getItem(TRACKED_PURCHASE_STORAGE_KEY) || "[]");
    return new Set(Array.isArray(raw) ? raw : []);
  } catch {
    return new Set();
  }
}

function markPurchaseTracked(eventId) {
  if (!eventId) return;
  const set = getTrackedPurchaseSet();
  set.add(eventId);
  localStorage.setItem(TRACKED_PURCHASE_STORAGE_KEY, JSON.stringify(Array.from(set).slice(-300)));
}

function fireMetaEvent(eventName, params = {}, eventId = "") {
  if (typeof window.trackBoostMetaEvent === "function") {
    window.trackBoostMetaEvent(eventName, params, eventId);
  } else if (typeof window.fbq === "function") {
    if (eventId) {
      window.fbq("track", eventName, params, { eventID: eventId });
    } else {
      window.fbq("track", eventName, params);
    }
  }
}

function trackCompleteRegistration(data) {
  if (!data?.is_new_user) return;
  const eventId = data?.meta_event_id ? String(data.meta_event_id) : data?.user?.id ? `reg_${data.user.id}` : "";
  fireMetaEvent("CompleteRegistration", {}, eventId);
}

function trackCompletedDeposits(transactions) {
  if (!Array.isArray(transactions) || transactions.length === 0) return;
  const trackedSet = getTrackedPurchaseSet();

  for (const tx of transactions) {
    const txType = String(tx?.tx_type || "deposit").toLowerCase();
    const txStatus = String(tx?.status || "").toLowerCase();
    const refCode = String(tx?.reference || "").trim();
    const amountNum = Number(tx?.amount);

    if (txType !== "deposit") continue;
    if (!["completed", "success", "approved"].includes(txStatus)) continue;
    if (!refCode || !Number.isFinite(amountNum) || amountNum <= 0) continue;

    const eventId = `pay_${refCode}`;
    if (trackedSet.has(eventId)) continue;

    fireMetaEvent(
      "Purchase",
      {
        value: amountNum,
        currency: "TZS",
      },
      eventId
    );
    markPurchaseTracked(eventId);
    trackedSet.add(eventId);
  }
}

const categories = computed(() => {
  const set = new Set(["All"]);
  for (const s of services.value) {
    if (s.category) set.add(s.category);
  }
  return Array.from(set);
});

const filteredServices = computed(() => {
  if (selectedCategory.value === "All") return services.value;
  return services.value.filter(
    (s) => (s.category || "").toLowerCase() === selectedCategory.value.toLowerCase()
  );
});

const selectedService = computed(() =>
  services.value.find((s) => String(s.id) === String(selectedServiceId.value)) || null
);

const linkGuideText = computed(() => {
  const srv = selectedService.value;
  const text = `${srv?.category || ""} ${srv?.name || ""}`.toLowerCase();

  if (text.includes("follower") || text.includes("subscriber") || text.includes("member")) {
    return {
      placeholder: "https://www.instagram.com/username/",
      tip: "Huduma ya akaunti/channel: nenda kwenye Profile au Channel → bofya vitone/Share → Copy link (akaunti iwe Public).",
    };
  }
  if (text.includes("view") || text.includes("watch") || text.includes("reel") || text.includes("video")) {
    return {
      placeholder: "https://www.instagram.com/reel/CODE/ au https://www.tiktok.com/@user/video/ID",
      tip: "Huduma ya video/reel/post: fungua video au post yenyewe → bofya Share → Copy link (sio link ya profile).",
    };
  }
  return {
    placeholder: "https://www.instagram.com/p/CODE/ au https://www.instagram.com/username/",
    tip: "Bofya Share au alama ya nukta tatu kwenye post au profile husika → Copy link → paste hapa (hakikisha ni Public).",
  };
});

function getEffectiveRatePer1000(service) {
  if (!service) return BASE_PER_1000_MIN_TZS;
  const rawRate = parseFloat(service.effective_rate_per_1000 ?? service.rate_per_1000 ?? 0);
  if (!Number.isFinite(rawRate) || rawRate <= 0) return BASE_PER_1000_MIN_TZS;
  return Math.max(rawRate, BASE_PER_1000_MIN_TZS);
}

function computePackageAmount(service, qty) {
  const numQty = Number(qty || 0);
  if (!Number.isFinite(numQty) || numQty <= 0) return 0;
  const rate = getEffectiveRatePer1000(service);
  const computed = (numQty / 1000) * rate;
  if (numQty <= 500) {
    return Math.max(computed, BASE_500_MIN_TZS);
  }
  return Math.max(computed, (numQty / 500) * BASE_500_MIN_TZS);
}

function formatPackagePrice(service, qty) {
  return computePackageAmount(service, qty).toFixed(2);
}

const packagePresets = computed(() => {
  if (!selectedService.value) return [];
  const minQty = Number(selectedService.value.min_quantity || 1);
  const maxQty = Number(selectedService.value.max_quantity || 100000);
  const baseQuantities = [500, 1000, 2500, 5000];
  return baseQuantities
    .filter((qty) => qty >= minQty && qty <= maxQty)
    .map((qty) => ({
      quantity: qty,
      price: formatPackagePrice(selectedService.value, qty),
      label: qty === 500 ? "Starter Pack" : qty === 1000 ? "Popular Pack" : qty === 2500 ? "Pro Pack" : "VIP Pack",
    }));
});

const estimatedChargeNumber = computed(() => {
  if (!selectedService.value) return 0;
  return computePackageAmount(selectedService.value, Number(orderQuantity.value || 0));
});

const estimatedCharge = computed(() => {
  return estimatedChargeNumber.value.toFixed(2);
});

const currentWalletBalanceNumber = computed(() => {
  const bal = parseFloat(user.value.wallet_balance || "0");
  return Number.isFinite(bal) ? bal : 0;
});

function redirectToAddFundsForAmount(requiredAmount) {
  const needed = Math.max(
    BASE_500_MIN_TZS,
    Math.ceil(Number(requiredAmount || BASE_500_MIN_TZS))
  );
  depositAmount.value = String(needed);
  openTab("add-funds");
  successMsg.value = `Salio lako la sasa ni TZS ${currentWalletBalanceNumber.value.toFixed(2)}. Tumekuelekeza kwenye ukurasa wa malipo — weka TZS ${needed.toLocaleString()} ili kukamilisha kifurushi chako.`;
}

function selectPackagePreset(qty) {
  orderQuantity.value = qty;
  const pkgAmount = computePackageAmount(selectedService.value, qty);
  if (currentWalletBalanceNumber.value < pkgAmount) {
    redirectToAddFundsForAmount(pkgAmount);
  }
}

const totalSpent = computed(() => {
  return orders.value
    .filter((o) => o.status !== "canceled")
    .reduce((sum, o) => sum + (parseFloat(o.charge_amount) || 0), 0)
    .toFixed(2);
});

const activeOrdersCount = computed(() => {
  return orders.value.filter((o) =>
    ["pending", "in_progress", "processing"].includes(String(o.status || "").toLowerCase())
  ).length;
});

const recentOrders = computed(() => orders.value.slice(0, 5));

function openTab(tabName) {
  activeTab.value = tabName;
  mobileMenuOpen.value = false;
}

function clearAlerts() {
  errorMsg.value = "";
  successMsg.value = "";
}

function handleBeforeInstallPrompt(e) {
  e.preventDefault();
  deferredInstallPrompt.value = e;
  canInstallApp.value = true;
}

function handleAppInstalled() {
  canInstallApp.value = false;
  deferredInstallPrompt.value = null;
  isStandaloneApp.value = true;
  successMsg.value = "App ya boostmediatz imewekwa kwenye kifaa chako.";
}

async function triggerPwaInstall() {
  clearAlerts();
  if (deferredInstallPrompt.value) {
    deferredInstallPrompt.value.prompt();
    const choice = await deferredInstallPrompt.value.userChoice;
    deferredInstallPrompt.value = null;
    canInstallApp.value = false;
    if (choice?.outcome === "accepted") {
      successMsg.value = "App ya boostmediatz inawekwa kwenye kifaa chako.";
    }
    return;
  }
  const isIos = /iphone|ipad|ipod/i.test(window.navigator.userAgent || "");
  if (isIos) {
    successMsg.value = "Kwenye iPhone/Safari: bofya Share (↑) kisha chagua 'Add to Home Screen'.";
  } else {
    successMsg.value = "Tumia menyu ya browser (⋮) kisha chagua 'Install app' au 'Add to Home screen'.";
  }
}

function hydrateUserIdentity(payload) {
  if (!payload || typeof payload !== "object") return;
  user.value = {
    ...user.value,
    ...payload,
  };
  profileForm.value.full_name = payload.full_name || payload.name || "";
  profileForm.value.phone = payload.phone || "";
  if (payload.preferred_currency) {
    profileForm.value.preferred_currency = payload.preferred_currency;
  }
  if (payload.api_key) {
    userApiKey.value = payload.api_key;
  }
  if (payload.referral_code) {
    referralCode.value = payload.referral_code;
  } else if (payload.id) {
    referralCode.value = `bm${payload.id}tz`;
  }
}

async function tryRefreshAccessToken() {
  const savedRefresh = localStorage.getItem("refresh_token") || "";
  if (!savedRefresh) return "";
  if (refreshingTokenPromise) return refreshingTokenPromise;

  refreshingTokenPromise = (async () => {
    try {
      const res = await fetch(`${API_BASE}/auth/token/refresh/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh: savedRefresh }),
      });
      if (!res.ok) return "";
      const json = await res.json();
      const nextAccess = json.access || json.access_token || "";
      if (nextAccess) {
        accessToken.value = nextAccess;
        localStorage.setItem("access_token", nextAccess);
        if (json.refresh) {
          localStorage.setItem("refresh_token", json.refresh);
        }
      }
      return nextAccess;
    } catch {
      return "";
    } finally {
      refreshingTokenPromise = null;
    }
  })();

  return refreshingTokenPromise;
}

async function apiRequest(path, options = {}, { includeAuth = true, tokenOverride = "", _retried = false } = {}) {
  const headers = { "Content-Type": "application/json" };
  const effectiveToken = tokenOverride || accessToken.value;
  if (includeAuth && effectiveToken) {
    headers.Authorization = `Bearer ${effectiveToken}`;
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      ...headers,
      ...(options.headers || {}),
    },
  });

  if (response.status === 401 && includeAuth && !_retried && !tokenOverride) {
    const refreshed = await tryRefreshAccessToken();
    if (refreshed) {
      return apiRequest(path, options, { includeAuth, tokenOverride: refreshed, _retried: true });
    }
  }

  let data = {};
  try {
    data = await response.json();
  } catch {
    data = {};
  }

  if (!response.ok) {
    const err = new Error(data.detail || data.error || `Request failed (${response.status})`);
    err.status = response.status;
    throw err;
  }
  return data;
}

async function resetSessionState(message = "") {
  accessToken.value = "";
  localStorage.removeItem("access_token");
  localStorage.removeItem("refresh_token");
  mobileMenuOpen.value = false;
  orders.value = [];
  walletHistory.value = [];
  user.value = {
    id: null,
    username: "",
    email: "",
    full_name: "",
    phone: "",
    preferred_currency: "TZS — Tanzanian Shilling",
    wallet_balance: "0.00",
  };
  profileForm.value = {
    full_name: "",
    phone: "",
    preferred_currency: "TZS — Tanzanian Shilling",
  };
  userApiKey.value = "";
  referralCode.value = "";
  activeTab.value = "dashboard";
  errorMsg.value = message || "";
  await initGoogleSignIn();
}

async function refreshSessionSilently() {
  if (!accessToken.value) return;
  const nextToken = await tryRefreshAccessToken();
  if (!nextToken) {
    try {
      await loadProfile(accessToken.value);
    } catch (err) {
      if (err?.status === 401) {
        await resetSessionState("");
      }
    }
  }
}

async function completeAuthenticatedSession(data) {
  const token = data.access || data.access_token || "";
  if (!token) {
    throw new Error("Token haikupatikana kutoka kwenye server.");
  }

  accessToken.value = token;
  localStorage.setItem("access_token", token);
  if (data.refresh) {
    localStorage.setItem("refresh_token", data.refresh);
  }
  if (data.user) {
    hydrateUserIdentity(data.user);
  }

  trackCompleteRegistration(data);

  activeTab.value = "dashboard";
  await loadAllPanelData(token);
}

async function submitCredentialAuth() {
  clearAlerts();
  submittingCredentials.value = true;
  try {
    if (authMode.value === "login") {
      if (!authIdentifier.value.trim() || !authPassword.value) {
        errorMsg.value = "Weka username au email na password.";
        return;
      }
      const data = await apiRequest(
        "/auth/login/",
        {
          method: "POST",
          body: JSON.stringify({
            username: authIdentifier.value.trim(),
            password: authPassword.value,
          }),
        },
        { includeAuth: false }
      );
      authPassword.value = "";
      await completeAuthenticatedSession(data);
    } else {
      if (!authUsername.value.trim() || !authPassword.value) {
        errorMsg.value = "Weka username na password mpya.";
        return;
      }
      const data = await apiRequest(
        "/auth/register/",
        {
          method: "POST",
          body: JSON.stringify({
            username: authUsername.value.trim(),
            email: authEmail.value.trim(),
            phone: authPhone.value.trim(),
            password: authPassword.value,
          }),
        },
        { includeAuth: false }
      );
      authPassword.value = "";
      await completeAuthenticatedSession(data);
    }
  } catch (err) {
    errorMsg.value = err.message || "Imeshindikana kuingia au kujisajili.";
  } finally {
    submittingCredentials.value = false;
  }
}

async function handleGoogleCredentialResponse(response) {
  clearAlerts();
  if (!response?.credential) {
    errorMsg.value = "Google haikurudisha credential token.";
    return;
  }

  loading.value = true;
  try {
    const data = await apiRequest(
      "/auth/google/",
      {
        method: "POST",
        body: JSON.stringify({ credential: response.credential }),
      },
      { includeAuth: false }
    );

    await completeAuthenticatedSession(data);
  } catch (err) {
    await resetSessionState(err.message || "Imeshindikana kuthibitisha Google login.");
  } finally {
    loading.value = false;
  }
}

function renderGoogleButtonOnly() {
  if (!GOOGLE_CLIENT_ID || !window.google?.accounts?.id || !googleButtonEl.value) return;
  if (!googleInitialized) {
    window.google.accounts.id.initialize({
      client_id: GOOGLE_CLIENT_ID,
      callback: handleGoogleCredentialResponse,
    });
    googleInitialized = true;
  }
  googleButtonEl.value.innerHTML = "";
  window.google.accounts.id.renderButton(googleButtonEl.value, {
    theme: "outline",
    size: "large",
    text: "continue_with",
    shape: "rectangular",
  });
}

async function initGoogleSignIn(retries = 12) {
  await nextTick();
  if (window.google?.accounts?.id && googleButtonEl.value) {
    renderGoogleButtonOnly();
    return;
  }
  if (retries > 0) {
    setTimeout(() => initGoogleSignIn(retries - 1), 200);
  }
}

async function loadProfile(tokenOverride = "") {
  const data = await apiRequest("/auth/me/", {}, { includeAuth: true, tokenOverride });
  hydrateUserIdentity(data);
}

async function loadServices() {
  const data = await apiRequest("/services/", {}, { includeAuth: false });
  services.value = Array.isArray(data) ? data : data.results || [];
  if (!selectedServiceId.value && filteredServices.value.length > 0) {
    selectedServiceId.value = String(filteredServices.value[0].id);
  }
}

async function loadOrders(tokenOverride = "") {
  const data = await apiRequest("/orders/", {}, { includeAuth: true, tokenOverride });
  orders.value = Array.isArray(data) ? data : data.results || [];
}

async function loadWalletHistory(tokenOverride = "") {
  const data = await apiRequest("/wallet/transactions/", {}, { includeAuth: true, tokenOverride });
  const rows = Array.isArray(data) ? data : data.results || [];
  walletHistory.value = rows;
  trackCompletedDeposits(rows);
}

async function loadAllPanelData(tokenOverride = "") {
  loading.value = true;
  clearAlerts();
  try {
    await loadServices();
    const activeAuthToken = tokenOverride || accessToken.value;
    if (!activeAuthToken) {
      await initGoogleSignIn();
      return;
    }

    await loadProfile(activeAuthToken);
    await Promise.all([loadOrders(activeAuthToken), loadWalletHistory(activeAuthToken)]);
  } catch (err) {
    if (err?.status === 401) {
      await resetSessionState("");
      return;
    }
    errorMsg.value = err.message;
  } finally {
    loading.value = false;
  }
}

async function refreshBalanceAndHistory() {
  clearAlerts();
  try {
    await Promise.all([loadProfile(), loadWalletHistory()]);
    successMsg.value = "Salio limesasishwa.";
  } catch (err) {
    errorMsg.value = err.message;
  }
}

async function submitOrder() {
  clearAlerts();
  if (!selectedServiceId.value || !orderLink.value.trim()) {
    errorMsg.value = "Chagua huduma na uweke link sahihi.";
    return;
  }

  const requiredCharge = estimatedChargeNumber.value;
  if (currentWalletBalanceNumber.value < requiredCharge) {
    redirectToAddFundsForAmount(requiredCharge);
    return;
  }

  placingOrder.value = true;
  try {
    const data = await apiRequest("/orders/create/", {
      method: "POST",
      body: JSON.stringify({
        service_id: Number(selectedServiceId.value),
        link: orderLink.value.trim(),
        quantity: Number(orderQuantity.value),
      }),
    });

    if (data.wallet_balance !== undefined) {
      user.value.wallet_balance = String(data.wallet_balance);
    }
    orderLink.value = "";
    successMsg.value = "Oda imetumwa na kuanza kuchakatwa!";
    await loadOrders();
    openTab("orders");
  } catch (err) {
    if (/salio|balance|insufficient/i.test(err.message || "")) {
      redirectToAddFundsForAmount(requiredCharge);
      return;
    }
    errorMsg.value = err.message;
  } finally {
    placingOrder.value = false;
  }
}

async function submitDeposit() {
  clearAlerts();
  if (!depositPhone.value.trim()) {
    errorMsg.value = "Weka namba ya simu ya Yas (Tigo), Halotel, au Airtel (mfano 071XXXXXXX).";
    return;
  }

  initiatingDeposit.value = true;
  try {
    const data = await apiRequest("/wallet/deposit/", {
      method: "POST",
      body: JSON.stringify({
        amount: depositAmount.value,
        phone_number: depositPhone.value.trim(),
        provider: depositProvider.value,
      }),
    });

    successMsg.value = `USSD Push imetumwa (${data.reference}). Thibitisha PIN kwenye simu yako kisha bofya Refresh Balance.`;
    await loadWalletHistory();
  } catch (err) {
    errorMsg.value = err.message;
  } finally {
    initiatingDeposit.value = false;
  }
}

function saveProfileSettings() {
  clearAlerts();
  user.value.full_name = profileForm.value.full_name;
  user.value.phone = profileForm.value.phone;
  user.value.preferred_currency = profileForm.value.preferred_currency;
  localStorage.setItem(
    "boostmediatz_prefs",
    JSON.stringify({
      profile: profileForm.value,
      notifications: notifications.value,
    })
  );
  successMsg.value = "Mabadiliko yamehifadhiwa.";
}

function changePasswordHandler() {
  clearAlerts();
  if (!securityForm.value.currentPassword || !securityForm.value.newPassword) {
    errorMsg.value = "Weka current password na new password.";
    return;
  }
  securityForm.value.currentPassword = "";
  securityForm.value.newPassword = "";
  successMsg.value = "Nenosiri limebadilishwa.";
}

function regenerateApiKey() {
  clearAlerts();
  const rand =
    Math.random().toString(36).substring(2, 14) + Math.random().toString(36).substring(2, 14);
  userApiKey.value = `bm_${rand}`;
  apiKeyVisible.value = true;
  successMsg.value = "API Key mpya imetengenezwa.";
}

async function copyText(text, label = "Imenakiliwa") {
  clearAlerts();
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    successMsg.value = `${label}.`;
  } catch {
    errorMsg.value = "Imeshindikana kunakili.";
  }
}

function logout() {
  resetSessionState("");
}

// Auto-detect Yas (Tigo), Halotel, au Airtel kutoka namba ya simu
watch(depositPhone, (raw) => {
  const digits = String(raw || "").replace(/\D/g, "");
  const local = digits.startsWith("255") ? digits.slice(3) : digits.startsWith("0") ? digits.slice(1) : digits;
  if (/^(71|65|67)/.test(local)) {
    depositProvider.value = "Tigo";
  } else if (/^(62|63|61)/.test(local)) {
    depositProvider.value = "HaloPesa";
  } else if (/^(68|69|78|73)/.test(local)) {
    depositProvider.value = "Airtel";
  }
});

watch(selectedCategory, () => {
  if (filteredServices.value.length > 0) {
    selectedServiceId.value = String(filteredServices.value[0].id);
  } else {
    selectedServiceId.value = "";
  }
});

watch(selectedService, (srv) => {
  if (!srv) return;
  const minQty = Number(srv.min_quantity || 1);
  if (Number(orderQuantity.value) < minQty) {
    orderQuantity.value = Math.max(500, minQty);
  }
});

onMounted(async () => {
  window.addEventListener("beforeinstallprompt", handleBeforeInstallPrompt);
  window.addEventListener("appinstalled", handleAppInstalled);
  tokenKeepAliveTimer = setInterval(refreshSessionSilently, 15 * 60 * 1000);

  const saved = localStorage.getItem("boostmediatz_prefs");
  if (saved) {
    try {
      const parsed = JSON.parse(saved);
      if (parsed.notifications) notifications.value = { ...notifications.value, ...parsed.notifications };
      if (parsed.profile?.preferred_currency) {
        profileForm.value.preferred_currency = parsed.profile.preferred_currency;
      }
    } catch {
      // ignore invalid json
    }
  }

  activeTab.value = "dashboard";
  await loadAllPanelData();
});

onBeforeUnmount(() => {
  window.removeEventListener("beforeinstallprompt", handleBeforeInstallPrompt);
  window.removeEventListener("appinstalled", handleAppInstalled);
  if (tokenKeepAliveTimer) {
    clearInterval(tokenKeepAliveTimer);
    tokenKeepAliveTimer = null;
  }
});
</script>

<template>
  <!-- Login & Sign Up Screen when not authenticated -->
  <div
    v-if="!accessToken"
    class="min-h-screen flex items-center justify-center bg-[#faf9f5] px-4 py-8 text-[#111827]"
  >
    <div class="w-full max-w-md bg-white rounded-2xl border border-gray-200/80 p-6 sm:p-8 shadow-sm text-center space-y-5">
      <div class="flex items-center justify-center gap-3">
        <div class="w-11 h-11 rounded-xl bg-[#073b22] text-[#f5b81c] font-extrabold flex items-center justify-center text-xl">
          B
        </div>
        <div class="text-left">
          <div class="text-xl font-extrabold text-[#073b22] leading-tight">
            boost<span class="text-[#115233]">mediatz</span>
          </div>
          <div class="text-[10px] uppercase tracking-widest text-gray-500 font-semibold">
            NO #1 SMM PANEL • TUNAANZIA 5,000 TU
          </div>
        </div>
      </div>

      <div>
        <h1 class="text-xl font-bold text-gray-900">Karibu boostmediatz</h1>
        <p class="text-xs sm:text-sm text-gray-500 mt-1">
          Jisajili au ingia kwa kutumia <strong>Username &amp; Password</strong> au <strong>Google</strong>.
        </p>
      </div>

      <div
        v-if="errorMsg"
        class="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700"
      >
        {{ errorMsg }}
      </div>

      <!-- Sign Up & Sign In Tabs (Username / Password) -->
      <div class="space-y-3 text-left">
        <div class="grid grid-cols-2 rounded-xl bg-gray-100 p-1 text-xs font-bold">
          <button
            type="button"
            @click="authMode = 'register'; clearAlerts()"
            :class="[
              'py-2 rounded-lg transition cursor-pointer',
              authMode === 'register' ? 'bg-[#073b22] text-white' : 'text-gray-600',
            ]"
          >
            Jisajili (Sign Up)
          </button>
          <button
            type="button"
            @click="authMode = 'login'; clearAlerts()"
            :class="[
              'py-2 rounded-lg transition cursor-pointer',
              authMode === 'login' ? 'bg-[#073b22] text-white' : 'text-gray-600',
            ]"
          >
            Ingia (Sign In)
          </button>
        </div>

        <!-- Register Form -->
        <form v-if="authMode === 'register'" @submit.prevent="submitCredentialAuth" class="space-y-3">
          <div>
            <label class="block text-xs font-semibold text-gray-700 mb-1">Username *</label>
            <input
              v-model="authUsername"
              type="text"
              required
              placeholder="mfano: juma_tz"
              class="w-full rounded-lg border border-gray-300 px-3.5 py-2.5 text-sm"
            />
          </div>

          <div>
            <label class="block text-xs font-semibold text-gray-700 mb-1">Namba ya Simu (hiyari)</label>
            <input
              v-model="authPhone"
              type="tel"
              placeholder="071XXXXXXX"
              class="w-full rounded-lg border border-gray-300 px-3.5 py-2.5 text-sm"
            />
          </div>

          <div>
            <label class="block text-xs font-semibold text-gray-700 mb-1">Email (hiyari)</label>
            <input
              v-model="authEmail"
              type="email"
              placeholder="juma@example.com"
              class="w-full rounded-lg border border-gray-300 px-3.5 py-2.5 text-sm"
            />
          </div>

          <div>
            <label class="block text-xs font-semibold text-gray-700 mb-1">Password *</label>
            <input
              v-model="authPassword"
              type="password"
              required
              minlength="6"
              placeholder="Tengeneza password (herufi 6+)"
              class="w-full rounded-lg border border-gray-300 px-3.5 py-2.5 text-sm"
            />
          </div>

          <button
            type="submit"
            :disabled="submittingCredentials"
            class="w-full py-3 px-4 rounded-xl bg-[#f5b81c] hover:bg-[#e5aa12] text-[#073b22] font-extrabold text-sm transition cursor-pointer disabled:opacity-60"
          >
            {{ submittingCredentials ? "Inasajili akaunti..." : "Jisajili Sasa — Fungua Akaunti" }}
          </button>
        </form>

        <!-- Login Form -->
        <form v-else @submit.prevent="submitCredentialAuth" class="space-y-3">
          <div>
            <label class="block text-xs font-semibold text-gray-700 mb-1">Username au Email *</label>
            <input
              v-model="authIdentifier"
              type="text"
              required
              placeholder="mfano: juma_tz au juma@gmail.com"
              class="w-full rounded-lg border border-gray-300 px-3.5 py-2.5 text-sm"
            />
          </div>

          <div>
            <label class="block text-xs font-semibold text-gray-700 mb-1">Password *</label>
            <input
              v-model="authPassword"
              type="password"
              required
              placeholder="Weka password yako"
              class="w-full rounded-lg border border-gray-300 px-3.5 py-2.5 text-sm"
            />
          </div>

          <button
            type="submit"
            :disabled="submittingCredentials"
            class="w-full py-3 px-4 rounded-xl bg-[#0b5332] hover:bg-[#083f26] text-white font-bold text-sm transition cursor-pointer disabled:opacity-60"
          >
            {{ submittingCredentials ? "Inaingia..." : "Ingia Kwenye Dashibodi" }}
          </button>
        </form>
      </div>

      <div class="relative flex items-center py-0.5">
        <div class="flex-grow border-t border-gray-200"></div>
        <span class="px-3 text-[11px] uppercase tracking-wider text-gray-400">au jisajili / ingia na google</span>
        <div class="flex-grow border-t border-gray-200"></div>
      </div>

      <div class="flex justify-center">
        <div ref="googleButtonEl"></div>
      </div>

      <button
        v-if="!isStandaloneApp && canInstallApp"
        type="button"
        @click="triggerPwaInstall"
        class="w-full py-2.5 px-4 rounded-xl bg-[#073b22] hover:bg-[#0c4a2c] text-[#f5b81c] font-bold text-xs transition cursor-pointer"
      >
        Install App
      </button>

      <div class="pt-2 border-t border-gray-100 text-[11px] text-gray-500">
        Msaada wa haraka:
        <a href="tel:0658055265" class="font-bold text-[#0b5332] underline">0658055265</a>
      </div>
    </div>
  </div>

  <!-- Authenticated Responsive Layout -->
  <div v-else class="min-h-screen flex flex-col md:flex-row bg-[#faf9f5] text-[#111827] font-sans">
    <!-- Mobile Top Bar (Phones & Small Screens) -->
    <header class="md:hidden sticky top-0 z-30 bg-[#073b22] text-white px-4 py-3 flex items-center justify-between border-b border-white/10">
      <div class="flex items-center gap-2.5">
        <button
          type="button"
          @click="mobileMenuOpen = !mobileMenuOpen"
          aria-label="Toggle Menu"
          class="w-9 h-9 rounded-lg bg-white/10 hover:bg-white/15 flex items-center justify-center text-lg font-bold cursor-pointer"
        >
          {{ mobileMenuOpen ? "✕" : "☰" }}
        </button>
        <div class="leading-tight">
          <div class="text-sm font-extrabold tracking-tight">
            boost<span class="text-[#34d399]">mediatz</span>
          </div>
          <div class="text-[10px] font-bold text-[#f5b81c]">
            TZS {{ user.wallet_balance }}
          </div>
        </div>
      </div>

      <div class="flex items-center gap-2">
        <button
          v-if="!isStandaloneApp && canInstallApp"
          type="button"
          @click="triggerPwaInstall"
          class="px-2.5 py-1.5 rounded-lg bg-white/15 text-white font-semibold text-xs cursor-pointer"
        >
          Install
        </button>
        <button
          type="button"
          @click="openTab('add-funds')"
          class="px-3 py-1.5 rounded-lg bg-[#f5b81c] text-[#073b22] font-bold text-xs cursor-pointer"
        >
          + Add funds
        </button>
      </div>
    </header>

    <!-- Mobile Backdrop -->
    <div
      v-if="mobileMenuOpen"
      @click="mobileMenuOpen = false"
      class="md:hidden fixed inset-0 z-40 bg-black/50"
    ></div>

    <!-- Sidebar (Slide-out Drawer on Mobile, Fixed Column on Desktop) -->
    <aside
      :class="[
        'fixed md:static inset-y-0 left-0 z-50 w-64 shrink-0 bg-[#073b22] text-white flex flex-col justify-between min-h-screen transition-transform duration-200 ease-out',
        mobileMenuOpen ? 'translate-x-0' : '-translate-x-full md:translate-x-0',
      ]"
    >
      <div>
        <!-- Brand Header -->
        <div class="px-5 py-5 border-b border-white/10 flex items-center justify-between">
          <div class="flex items-center gap-3">
            <div class="w-9 h-9 rounded-lg bg-[#f5b81c] text-[#073b22] font-extrabold flex items-center justify-center text-lg">
              B
            </div>
            <div>
              <div class="text-base font-bold leading-tight tracking-tight">
                boost<span class="text-[#34d399]">mediatz</span>
              </div>
              <div class="text-[10px] uppercase tracking-widest text-emerald-200/80">
                NO #1 SMM PANEL
              </div>
            </div>
          </div>
          <button
            type="button"
            @click="mobileMenuOpen = false"
            class="md:hidden text-emerald-100/80 hover:text-white text-sm px-2 py-1 cursor-pointer"
          >
            ✕
          </button>
        </div>

        <!-- Navigation -->
        <nav class="px-3 py-4 space-y-1 text-sm">
          <button
            type="button"
            @click="openTab('dashboard')"
            :class="[
              'w-full flex items-center justify-between px-3.5 py-2.5 rounded-lg font-medium transition text-left cursor-pointer',
              activeTab === 'dashboard'
                ? 'bg-[#115233] text-white'
                : 'text-emerald-100/80 hover:bg-white/5 hover:text-white',
            ]"
          >
            <span class="flex items-center gap-3">
              <span>▦</span>
              <span>Dashboard</span>
            </span>
          </button>

          <button
            type="button"
            @click="openTab('new-order')"
            :class="[
              'w-full flex items-center justify-between px-3.5 py-2.5 rounded-lg font-medium transition text-left cursor-pointer',
              activeTab === 'new-order'
                ? 'bg-[#115233] text-white'
                : 'text-emerald-100/80 hover:bg-white/5 hover:text-white',
            ]"
          >
            <span class="flex items-center gap-3">
              <span>+</span>
              <span>New order</span>
            </span>
          </button>

          <button
            type="button"
            @click="openTab('services')"
            :class="[
              'w-full flex items-center justify-between px-3.5 py-2.5 rounded-lg font-medium transition text-left cursor-pointer',
              activeTab === 'services'
                ? 'bg-[#115233] text-white'
                : 'text-emerald-100/80 hover:bg-white/5 hover:text-white',
            ]"
          >
            <span class="flex items-center gap-3">
              <span>🏷</span>
              <span>Services</span>
            </span>
          </button>

          <button
            type="button"
            @click="openTab('orders')"
            :class="[
              'w-full flex items-center justify-between px-3.5 py-2.5 rounded-lg font-medium transition text-left cursor-pointer',
              activeTab === 'orders'
                ? 'bg-[#115233] text-white'
                : 'text-emerald-100/80 hover:bg-white/5 hover:text-white',
            ]"
          >
            <span class="flex items-center gap-3">
              <span>☰</span>
              <span>Orders</span>
            </span>
          </button>

          <button
            type="button"
            @click="openTab('add-funds')"
            :class="[
              'w-full flex items-center justify-between px-3.5 py-2.5 rounded-lg font-medium transition text-left cursor-pointer',
              activeTab === 'add-funds'
                ? 'bg-[#115233] text-white'
                : 'text-emerald-100/80 hover:bg-white/5 hover:text-white',
            ]"
          >
            <span class="flex items-center gap-3">
              <span>💳</span>
              <span>Add funds</span>
            </span>
            <span class="text-xs px-2 py-0.5 rounded-full bg-white/10 text-emerald-100">
              {{ walletHistory.length }}
            </span>
          </button>

          <button
            type="button"
            @click="openTab('support')"
            :class="[
              'w-full flex items-center justify-between px-3.5 py-2.5 rounded-lg font-medium transition text-left cursor-pointer',
              activeTab === 'support'
                ? 'bg-[#115233] text-white'
                : 'text-emerald-100/80 hover:bg-white/5 hover:text-white',
            ]"
          >
            <span class="flex items-center gap-3">
              <span>🎧</span>
              <span>Support</span>
            </span>
            <span class="text-xs px-2 py-0.5 rounded-full bg-white/10 text-emerald-100">0</span>
          </button>

          <button
            type="button"
            @click="openTab('settings')"
            :class="[
              'w-full flex items-center justify-between px-3.5 py-2.5 rounded-lg font-medium transition text-left cursor-pointer',
              activeTab === 'settings'
                ? 'bg-[#115233] text-white'
                : 'text-emerald-100/80 hover:bg-white/5 hover:text-white',
            ]"
          >
            <span class="flex items-center gap-3">
              <span>⚙</span>
              <span>Settings</span>
            </span>
          </button>
        </nav>
      </div>

      <!-- Bottom Wallet Box -->
      <div class="p-4 space-y-2.5">
        <button
          v-if="!isStandaloneApp && canInstallApp"
          type="button"
          @click="triggerPwaInstall"
          class="w-full py-2 px-4 rounded-lg bg-white/10 hover:bg-white/15 text-white font-semibold text-xs transition cursor-pointer"
        >
          Install App
        </button>

        <div class="rounded-xl bg-[#0c4a2c] border border-white/10 p-4">
          <div class="text-[11px] font-semibold tracking-wider uppercase text-emerald-200/80">
            WALLET BALANCE
          </div>
          <div class="mt-1 text-xl sm:text-2xl font-extrabold text-[#f5b81c]">
            TZS {{ user.wallet_balance }}
          </div>
          <button
            type="button"
            @click="openTab('add-funds')"
            class="mt-3 w-full py-2.5 px-4 rounded-lg bg-[#f5b81c] hover:bg-[#e5aa12] text-[#073b22] font-bold text-sm transition cursor-pointer"
          >
            Add funds
          </button>
        </div>
      </div>
    </aside>

    <!-- Main Content Area -->
    <main class="flex-1 min-w-0 px-4 sm:px-6 lg:px-8 py-5 sm:py-7 max-w-6xl">
      <!-- Feedback Banners -->
      <div
        v-if="errorMsg"
        class="mb-5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs sm:text-sm text-red-700 flex items-center justify-between gap-3"
      >
        <span>{{ errorMsg }}</span>
        <button type="button" @click="errorMsg = ''" class="text-xs font-bold underline cursor-pointer shrink-0">
          Close
        </button>
      </div>

      <div
        v-if="successMsg"
        class="mb-5 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs sm:text-sm text-emerald-800 flex items-center justify-between gap-3"
      >
        <span>{{ successMsg }}</span>
        <button type="button" @click="successMsg = ''" class="text-xs font-bold underline cursor-pointer shrink-0">
          Close
        </button>
      </div>

      <!-- DASHBOARD TAB -->
      <section v-if="activeTab === 'dashboard'" class="space-y-5">
        <div class="flex flex-wrap items-center justify-between gap-3 mb-2">
          <div>
            <h1 class="text-xl sm:text-2xl font-bold text-gray-900">
              Hi, {{ user.username || "member" }}
            </h1>
            <p class="text-xs sm:text-sm text-gray-500 mt-0.5">
              Here's what's happening with your account
            </p>
          </div>

          <div class="flex items-center gap-2">
            <button
              v-if="!isStandaloneApp && canInstallApp"
              type="button"
              @click="triggerPwaInstall"
              class="px-4 py-2 rounded-lg bg-[#0b5332] hover:bg-[#083f26] text-white text-xs font-semibold cursor-pointer"
            >
              Install App
            </button>

            <button
              type="button"
              @click="logout"
              class="px-4 py-2 rounded-lg border border-gray-300 bg-white hover:bg-gray-50 text-xs font-semibold text-gray-700 cursor-pointer"
            >
              Sign out
            </button>
          </div>
        </div>

        <!-- 4 Stat Cards -->
        <div class="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
          <div class="bg-white rounded-xl border border-gray-200/80 p-4 sm:p-5 shadow-2xs">
            <div class="flex items-center justify-between text-[10px] sm:text-[11px] font-semibold tracking-wider uppercase text-gray-500">
              <span>WALLET BALANCE</span>
              <span class="text-emerald-700">👛</span>
            </div>
            <div class="mt-2.5 sm:mt-3 text-lg sm:text-2xl font-bold text-gray-900 break-words">
              TZS {{ user.wallet_balance }}
            </div>
          </div>

          <div class="bg-white rounded-xl border border-gray-200/80 p-4 sm:p-5 shadow-2xs">
            <div class="flex items-center justify-between text-[10px] sm:text-[11px] font-semibold tracking-wider uppercase text-gray-500">
              <span>TOTAL SPENT</span>
              <span class="text-emerald-700">↗</span>
            </div>
            <div class="mt-2.5 sm:mt-3 text-lg sm:text-2xl font-bold text-gray-900 break-words">
              TZS {{ totalSpent }}
            </div>
          </div>

          <div class="bg-white rounded-xl border border-gray-200/80 p-4 sm:p-5 shadow-2xs">
            <div class="flex items-center justify-between text-[10px] sm:text-[11px] font-semibold tracking-wider uppercase text-gray-500">
              <span>TOTAL ORDERS</span>
              <span class="text-emerald-700">☰</span>
            </div>
            <div class="mt-2.5 sm:mt-3 text-lg sm:text-2xl font-bold text-gray-900">
              {{ orders.length }}
            </div>
          </div>

          <div class="bg-white rounded-xl border border-gray-200/80 p-4 sm:p-5 shadow-2xs">
            <div class="flex items-center justify-between text-[10px] sm:text-[11px] font-semibold tracking-wider uppercase text-gray-500">
              <span>ACTIVE ORDERS</span>
              <span class="text-emerald-700">◔</span>
            </div>
            <div class="mt-2.5 sm:mt-3 text-lg sm:text-2xl font-bold text-gray-900">
              {{ activeOrdersCount }}
            </div>
          </div>
        </div>

        <!-- 3 Quick Action Cards -->
        <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 sm:gap-4">
          <button
            type="button"
            @click="openTab('new-order')"
            class="bg-white hover:bg-emerald-50/40 rounded-xl border border-gray-200/80 p-4 flex items-center gap-3.5 text-left transition cursor-pointer"
          >
            <div class="w-9 h-9 rounded-lg bg-emerald-100 text-emerald-800 flex items-center justify-center font-bold shrink-0">+</div>
            <span class="font-semibold text-gray-800 text-sm">New order</span>
          </button>

          <button
            type="button"
            @click="openTab('add-funds')"
            class="bg-white hover:bg-emerald-50/40 rounded-xl border border-gray-200/80 p-4 flex items-center gap-3.5 text-left transition cursor-pointer"
          >
            <div class="w-9 h-9 rounded-lg bg-emerald-100 text-emerald-800 flex items-center justify-center font-bold shrink-0">💳</div>
            <span class="font-semibold text-gray-800 text-sm">Add funds</span>
          </button>

          <button
            type="button"
            @click="openTab('support')"
            class="bg-white hover:bg-emerald-50/40 rounded-xl border border-gray-200/80 p-4 flex items-center gap-3.5 text-left transition cursor-pointer"
          >
            <div class="w-9 h-9 rounded-lg bg-emerald-100 text-emerald-800 flex items-center justify-center font-bold shrink-0">🎧</div>
            <span class="font-semibold text-gray-800 text-sm">Support</span>
          </button>
        </div>

        <!-- Recent Orders -->
        <div class="pt-2">
          <div class="flex items-center justify-between mb-3">
            <h2 class="text-base font-bold text-gray-900">Recent orders</h2>
            <button
              type="button"
              @click="openTab('orders')"
              class="text-xs font-semibold text-emerald-700 hover:underline cursor-pointer"
            >
              View all
            </button>
          </div>

          <div
            v-if="recentOrders.length === 0"
            class="bg-white rounded-xl border border-gray-200/80 py-12 px-6 text-center"
          >
            <div class="mx-auto w-9 h-9 rounded-full border border-gray-300 text-gray-400 flex items-center justify-center mb-3">✓</div>
            <p class="text-sm font-medium text-gray-600 mb-4">No orders yet</p>
            <button
              type="button"
              @click="openTab('new-order')"
              class="px-5 py-2.5 rounded-lg bg-[#0b5332] hover:bg-[#083f26] text-white text-xs font-semibold transition cursor-pointer"
            >
              New order
            </button>
          </div>

          <div v-else class="bg-white rounded-xl border border-gray-200/80 overflow-x-auto">
            <table class="w-full min-w-[540px] text-left text-sm">
              <thead class="bg-gray-50 border-b border-gray-200 text-xs uppercase text-gray-500">
                <tr>
                  <th class="py-3 px-4">ID</th>
                  <th class="py-3 px-4">Service</th>
                  <th class="py-3 px-4">Quantity</th>
                  <th class="py-3 px-4">Charge</th>
                  <th class="py-3 px-4">Status</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-gray-100">
                <tr v-for="o in recentOrders" :key="o.id">
                  <td class="py-3 px-4 font-medium">#{{ o.id }}</td>
                  <td class="py-3 px-4">{{ o.service_name || o.service }}</td>
                  <td class="py-3 px-4">{{ o.quantity }}</td>
                  <td class="py-3 px-4">TZS {{ o.charge_amount }}</td>
                  <td class="py-3 px-4">{{ o.status }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <!-- SETTINGS TAB -->
      <section v-else-if="activeTab === 'settings'" class="space-y-6">
        <div class="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 class="text-xl sm:text-2xl font-bold text-gray-900">Settings</h1>
            <p class="text-xs sm:text-sm text-gray-500 mt-0.5">
              Profile, currency, notifications and security
            </p>
          </div>

          <button
            type="button"
            @click="logout"
            class="px-4 py-2 rounded-lg border border-gray-300 bg-white hover:bg-gray-50 text-xs font-semibold text-gray-700 cursor-pointer"
          >
            Sign out
          </button>
        </div>

        <div class="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          <div class="lg:col-span-6 bg-white rounded-2xl border border-gray-200/80 p-5 sm:p-6 shadow-2xs">
            <div class="flex items-center gap-2 text-base font-bold text-gray-900 mb-5">
              <span class="text-emerald-700">👤</span>
              <h2>Profile</h2>
            </div>

            <form @submit.prevent="saveProfileSettings" class="space-y-4">
              <div>
                <label class="block text-xs font-semibold text-gray-700 mb-1.5">Username</label>
                <input
                  :value="user.username"
                  type="text"
                  disabled
                  class="w-full rounded-lg border border-gray-200 bg-gray-50 px-3.5 py-2.5 text-sm text-gray-400 cursor-not-allowed"
                />
              </div>

              <div>
                <label class="block text-xs font-semibold text-gray-700 mb-1.5">Email</label>
                <input
                  :value="user.email"
                  type="email"
                  disabled
                  class="w-full rounded-lg border border-gray-200 bg-gray-50 px-3.5 py-2.5 text-sm text-gray-400 cursor-not-allowed"
                />
              </div>

              <div>
                <label class="block text-xs font-semibold text-gray-700 mb-1.5">Full name</label>
                <input
                  v-model="profileForm.full_name"
                  type="text"
                  placeholder="Enter full name"
                  class="w-full rounded-lg border border-gray-300 px-3.5 py-2.5 text-sm text-gray-900 focus:outline-none focus:border-emerald-700"
                />
              </div>

              <div>
                <label class="block text-xs font-semibold text-gray-700 mb-1.5">Phone</label>
                <input
                  v-model="profileForm.phone"
                  type="tel"
                  placeholder="+255..."
                  class="w-full rounded-lg border border-gray-300 px-3.5 py-2.5 text-sm text-gray-900 focus:outline-none focus:border-emerald-700"
                />
              </div>

              <div>
                <label class="block text-xs font-semibold text-gray-700 mb-1.5">Preferred currency</label>
                <select
                  v-model="profileForm.preferred_currency"
                  class="w-full rounded-lg border border-gray-300 bg-white px-3.5 py-2.5 text-sm text-gray-900 focus:outline-none focus:border-emerald-700"
                >
                  <option value="TZS — Tanzanian Shilling">TZS — Tanzanian Shilling</option>
                  <option value="USD — US Dollar">$ USD — US Dollar</option>
                  <option value="INR — Indian Rupee">₹ INR — Indian Rupee</option>
                </select>
                <p class="text-[11px] text-gray-400 mt-1.5">
                  Prices across boostmediatz are shown in this currency.
                </p>
              </div>

              <button
                type="submit"
                class="mt-2 px-5 py-2.5 rounded-lg bg-[#0b5332] hover:bg-[#083f26] text-white text-sm font-semibold transition cursor-pointer"
              >
                Save changes
              </button>
            </form>
          </div>

          <div class="lg:col-span-6 space-y-6">
            <div class="bg-white rounded-2xl border border-gray-200/80 p-5 sm:p-6 shadow-2xs">
              <h2 class="text-base font-bold text-gray-900 mb-4">Notifications</h2>

              <div class="divide-y divide-gray-100 text-sm">
                <div class="py-3 flex items-center justify-between gap-3">
                  <span class="text-gray-700">Order status updates</span>
                  <button
                    type="button"
                    @click="notifications.orderStatusUpdates = !notifications.orderStatusUpdates"
                    :class="[
                      'w-11 h-6 rounded-full transition p-0.5 cursor-pointer flex items-center shrink-0',
                      notifications.orderStatusUpdates ? 'bg-[#0b5332] justify-end' : 'bg-gray-300 justify-start',
                    ]"
                  >
                    <span class="w-5 h-5 rounded-full bg-white shadow-xs block"></span>
                  </button>
                </div>

                <div class="py-3 flex items-center justify-between gap-3">
                  <span class="text-gray-700">Payment &amp; deposit alerts</span>
                  <button
                    type="button"
                    @click="notifications.paymentDepositAlerts = !notifications.paymentDepositAlerts"
                    :class="[
                      'w-11 h-6 rounded-full transition p-0.5 cursor-pointer flex items-center shrink-0',
                      notifications.paymentDepositAlerts ? 'bg-[#0b5332] justify-end' : 'bg-gray-300 justify-start',
                    ]"
                  >
                    <span class="w-5 h-5 rounded-full bg-white shadow-xs block"></span>
                  </button>
                </div>

                <div class="py-3 flex items-center justify-between gap-3">
                  <span class="text-gray-700">Support ticket replies</span>
                  <button
                    type="button"
                    @click="notifications.supportTicketReplies = !notifications.supportTicketReplies"
                    :class="[
                      'w-11 h-6 rounded-full transition p-0.5 cursor-pointer flex items-center shrink-0',
                      notifications.supportTicketReplies ? 'bg-[#0b5332] justify-end' : 'bg-gray-300 justify-start',
                    ]"
                  >
                    <span class="w-5 h-5 rounded-full bg-white shadow-xs block"></span>
                  </button>
                </div>
              </div>
            </div>

            <div class="bg-white rounded-2xl border border-gray-200/80 p-5 sm:p-6 shadow-2xs">
              <div class="flex items-center gap-2 text-base font-bold text-gray-900 mb-4">
                <span class="text-emerald-700">🔑</span>
                <h2>Security</h2>
              </div>

              <form @submit.prevent="changePasswordHandler" class="space-y-3.5">
                <div>
                  <label class="block text-xs font-semibold text-gray-700 mb-1">Current password</label>
                  <input
                    v-model="securityForm.currentPassword"
                    type="password"
                    class="w-full rounded-lg border border-gray-300 px-3.5 py-2.5 text-sm"
                  />
                </div>

                <div>
                  <label class="block text-xs font-semibold text-gray-700 mb-1">New password</label>
                  <input
                    v-model="securityForm.newPassword"
                    type="password"
                    class="w-full rounded-lg border border-gray-300 px-3.5 py-2.5 text-sm"
                  />
                </div>

                <button
                  type="submit"
                  class="px-4 py-2 rounded-lg bg-[#f3b6b6] hover:bg-[#e89f9f] text-white text-xs font-semibold transition cursor-pointer"
                >
                  Change password
                </button>
              </form>
            </div>

            <div class="bg-white rounded-2xl border border-gray-200/80 p-5 sm:p-6 shadow-2xs space-y-4">
              <div>
                <h2 class="text-base font-bold text-gray-900">API access</h2>
                <p class="text-xs text-gray-500 mt-0.5">
                  Use this key with the boostmediatz API v2 endpoint to automate orders.
                </p>
              </div>

              <div class="flex items-center gap-2">
                <input
                  :type="apiKeyVisible ? 'text' : 'password'"
                  v-model="userApiKey"
                  placeholder="Generate or paste API key"
                  class="flex-1 min-w-0 rounded-lg border border-gray-300 px-3.5 py-2 text-sm text-gray-700"
                />
                <button
                  type="button"
                  @click="apiKeyVisible = !apiKeyVisible"
                  title="Toggle visibility"
                  class="w-9 h-9 shrink-0 rounded-lg border border-gray-300 hover:bg-gray-50 flex items-center justify-center text-sm cursor-pointer"
                >
                  👁
                </button>
                <button
                  type="button"
                  @click="regenerateApiKey"
                  title="Generate API key"
                  class="w-9 h-9 shrink-0 rounded-lg border border-gray-300 hover:bg-gray-50 flex items-center justify-center text-sm cursor-pointer"
                >
                  ↻
                </button>
                <button
                  type="button"
                  @click="copyText(userApiKey, 'API Key imenakiliwa')"
                  title="Copy API key"
                  class="w-9 h-9 shrink-0 rounded-lg border border-gray-300 hover:bg-gray-50 flex items-center justify-center text-sm cursor-pointer"
                >
                  📋
                </button>
              </div>

              <div v-if="referralCode" class="rounded-xl bg-[#f4f9f6] border border-emerald-100 p-4 space-y-2">
                <div class="text-[10px] font-bold tracking-wider uppercase text-emerald-800">
                  REFERRAL CODE
                </div>
                <div class="text-sm font-bold text-gray-900">
                  {{ referralCode }}
                </div>
                <div class="flex items-center gap-2 pt-1">
                  <input
                    :value="referralLink"
                    type="text"
                    readonly
                    class="flex-1 min-w-0 rounded-lg border border-emerald-200 bg-white px-3 py-2 text-xs text-gray-600"
                  />
                  <button
                    type="button"
                    @click="copyText(referralLink, 'Referral link imenakiliwa')"
                    class="w-9 h-9 shrink-0 rounded-lg border border-emerald-200 bg-white hover:bg-emerald-50 flex items-center justify-center text-sm cursor-pointer"
                  >
                    📋
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- NEW ORDER TAB -->
      <section v-else-if="activeTab === 'new-order'" class="max-w-2xl bg-white rounded-xl border border-gray-200/80 p-5 sm:p-6 space-y-5">
        <h2 class="text-lg font-bold text-gray-900">New Order</h2>
        <form @submit.prevent="submitOrder" class="space-y-4">
          <div>
            <label class="block text-xs font-semibold text-gray-700 mb-1.5">Category</label>
            <select
              v-model="selectedCategory"
              class="w-full rounded-lg border border-gray-300 px-3.5 py-2.5 text-sm bg-white"
            >
              <option v-for="cat in categories" :key="cat" :value="cat">{{ cat }}</option>
            </select>
          </div>

          <div>
            <label class="block text-xs font-semibold text-gray-700 mb-1.5">Service</label>
            <select
              v-model="selectedServiceId"
              class="w-full rounded-lg border border-gray-300 px-3.5 py-2.5 text-sm bg-white"
            >
              <option v-for="s in filteredServices" :key="s.id" :value="String(s.id)">
                {{ s.name }} — 500 @ TZS {{ formatPackagePrice(s, 500) }} | 1,000 @ TZS {{ formatPackagePrice(s, 1000) }}
              </option>
            </select>
          </div>

          <!-- Vifurushi vya Haraka (Package Presets) -->
          <div v-if="packagePresets.length > 0" class="space-y-2">
            <label class="block text-xs font-semibold text-gray-700">Chagua Kifurushi (Packages)</label>
            <div class="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
              <button
                v-for="pkg in packagePresets"
                :key="pkg.quantity"
                type="button"
                @click="selectPackagePreset(pkg.quantity)"
                :class="[
                  'rounded-xl border p-3 text-left transition cursor-pointer',
                  Number(orderQuantity) === pkg.quantity
                    ? 'border-[#0b5332] bg-emerald-50 ring-1 ring-[#0b5332]'
                    : 'border-gray-200 bg-white hover:border-emerald-400',
                ]"
              >
                <div class="text-[10px] font-bold uppercase tracking-wider text-emerald-700">
                  {{ pkg.label }}
                </div>
                <div class="text-sm font-extrabold text-gray-900 mt-0.5">
                  {{ pkg.quantity.toLocaleString() }}
                </div>
                <div class="text-xs font-bold text-[#0b5332] mt-1">
                  TZS {{ Number(pkg.price).toLocaleString() }}
                </div>
              </button>
            </div>
          </div>

          <div>
            <label class="block text-xs font-semibold text-gray-700 mb-1.5">Link</label>
            <input
              v-model="orderLink"
              type="url"
              required
              :placeholder="linkGuideText.placeholder"
              class="w-full rounded-lg border border-gray-300 px-3.5 py-2.5 text-sm"
            />
            <p class="mt-1.5 text-[11px] leading-relaxed text-gray-500">
              {{ linkGuideText.tip }}
            </p>
          </div>

          <div>
            <label class="block text-xs font-semibold text-gray-700 mb-1.5">Quantity</label>
            <input
              v-model.number="orderQuantity"
              type="number"
              :min="selectedService?.min_quantity || 1"
              :max="selectedService?.max_quantity || 100000"
              required
              class="w-full rounded-lg border border-gray-300 px-3.5 py-2.5 text-sm"
            />
          </div>

          <div class="rounded-lg bg-gray-50 border border-gray-200 px-4 py-3 flex items-center justify-between text-sm">
            <span class="font-medium text-gray-600">Estimated Charge:</span>
            <span class="font-bold text-gray-900">TZS {{ estimatedCharge }}</span>
          </div>

          <button
            type="submit"
            :disabled="placingOrder"
            class="w-full py-3 rounded-lg bg-[#0b5332] hover:bg-[#083f26] text-white font-semibold text-sm disabled:opacity-60 cursor-pointer"
          >
            {{ placingOrder ? "Submitting order..." : "Submit order" }}
          </button>
        </form>

        <!-- Mwongozo wa Kucopy Link -->
        <div class="rounded-xl bg-[#faf9f5] border border-gray-200 p-4 space-y-2 text-xs text-gray-600">
          <div class="font-bold text-gray-900">Namna ya Kucopy Link Sahihi:</div>
          <p>• <strong>Post / Reel / Video:</strong> Fungua post au video husika → bofya <em>Share</em> (au <em>•••</em>) → <em>Copy link</em>.</p>
          <p>• <strong>Profile / Channel / Group:</strong> Fungua ukurasa mkuu wa profile/channel → <em>Copy profile URL</em> / <em>Invite link</em> (akaunti iwe Public).</p>
        </div>
      </section>

      <!-- SERVICES TAB -->
      <section v-else-if="activeTab === 'services'" class="bg-white rounded-xl border border-gray-200/80 p-5 sm:p-6">
        <div class="flex items-center justify-between mb-4">
          <h2 class="text-lg font-bold text-gray-900">Available Services &amp; Packages</h2>
          <button
            type="button"
            @click="loadServices"
            class="px-3.5 py-1.5 rounded-lg border border-gray-300 text-xs font-semibold hover:bg-gray-50 cursor-pointer"
          >
            Refresh
          </button>
        </div>

        <div class="overflow-x-auto">
          <table class="w-full min-w-[600px] text-left text-sm">
            <thead class="bg-gray-50 border-b border-gray-200 text-xs uppercase text-gray-500">
              <tr>
                <th class="py-3 px-4">ID</th>
                <th class="py-3 px-4">Category</th>
                <th class="py-3 px-4">Service</th>
                <th class="py-3 px-4">500 Pack</th>
                <th class="py-3 px-4">1,000 Pack</th>
                <th class="py-3 px-4">Action</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-gray-100">
              <tr v-for="s in services" :key="s.id">
                <td class="py-3 px-4">#{{ s.id }}</td>
                <td class="py-3 px-4">{{ s.category || "General" }}</td>
                <td class="py-3 px-4 font-medium">{{ s.name }}</td>
                <td class="py-3 px-4 font-semibold text-emerald-800">TZS {{ formatPackagePrice(s, 500) }}</td>
                <td class="py-3 px-4 font-semibold text-emerald-800">TZS {{ formatPackagePrice(s, 1000) }}</td>
                <td class="py-3 px-4">
                  <button
                    type="button"
                    @click="selectedServiceId = String(s.id); selectPackagePreset(500)"
                    class="px-3 py-1.5 rounded-lg bg-[#0b5332] hover:bg-[#083f26] text-white text-xs font-semibold cursor-pointer"
                  >
                    Order
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <!-- ORDERS TAB -->
      <section v-else-if="activeTab === 'orders'" class="bg-white rounded-xl border border-gray-200/80 p-5 sm:p-6">
        <div class="flex items-center justify-between mb-4">
          <h2 class="text-lg font-bold text-gray-900">All Orders</h2>
          <button
            type="button"
            @click="loadOrders"
            class="px-3.5 py-1.5 rounded-lg border border-gray-300 text-xs font-semibold hover:bg-gray-50 cursor-pointer"
          >
            Refresh
          </button>
        </div>

        <div class="overflow-x-auto">
          <table class="w-full min-w-[640px] text-left text-sm">
            <thead class="bg-gray-50 border-b border-gray-200 text-xs uppercase text-gray-500">
              <tr>
                <th class="py-3 px-4">Order ID</th>
                <th class="py-3 px-4">Service</th>
                <th class="py-3 px-4">Link</th>
                <th class="py-3 px-4">Qty</th>
                <th class="py-3 px-4">Charge</th>
                <th class="py-3 px-4">Status</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-gray-100">
              <tr v-for="o in orders" :key="o.id">
                <td class="py-3 px-4 font-medium">#{{ o.id }}</td>
                <td class="py-3 px-4">{{ o.service_name || o.service }}</td>
                <td class="py-3 px-4 max-w-xs truncate">{{ o.link }}</td>
                <td class="py-3 px-4">{{ o.quantity }}</td>
                <td class="py-3 px-4">TZS {{ o.charge_amount }}</td>
                <td class="py-3 px-4">{{ o.status }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <!-- ADD FUNDS TAB (Yas / Tigo, Halotel, Airtel pekee — bila M-Pesa) -->
      <section v-else-if="activeTab === 'add-funds'" class="max-w-2xl bg-white rounded-xl border border-gray-200/80 p-5 sm:p-6 space-y-6">
        <div class="flex items-start justify-between gap-3">
          <div>
            <h2 class="text-lg font-bold text-gray-900">Add Funds (AzamPay USSD Push)</h2>
            <p class="text-xs text-gray-500 mt-1">
              Lipia kupitia Mixx by Yas (Tigo Pesa), HaloPesa (Halotel), au Airtel Money.
            </p>
          </div>
          <button
            type="button"
            @click="refreshBalanceAndHistory"
            class="px-3 py-1.5 rounded-lg border border-gray-300 text-xs font-semibold hover:bg-gray-50 cursor-pointer shrink-0"
          >
            Refresh Balance
          </button>
        </div>

        <form @submit.prevent="submitDeposit" class="space-y-4">
          <div>
            <label class="block text-xs font-semibold text-gray-700 mb-1.5">Mobile Money Network</label>
            <select
              v-model="depositProvider"
              class="w-full rounded-lg border border-gray-300 px-3.5 py-2.5 text-sm bg-white"
            >
              <option value="Tigo">Mixx by Yas / Tigo Pesa</option>
              <option value="HaloPesa">HaloPesa (Halotel)</option>
              <option value="Airtel">Airtel Money</option>
            </select>
          </div>

          <div>
            <label class="block text-xs font-semibold text-gray-700 mb-1.5">Phone Number</label>
            <input
              v-model="depositPhone"
              type="text"
              required
              placeholder="071XXXXXXX / 062XXXXXXX / 068XXXXXXX"
              class="w-full rounded-lg border border-gray-300 px-3.5 py-2.5 text-sm"
            />
          </div>

          <div>
            <label class="block text-xs font-semibold text-gray-700 mb-1.5">Amount (TZS)</label>
            <div class="grid grid-cols-3 gap-2 mb-2">
              <button
                type="button"
                @click="depositAmount = '5000'"
                :class="[
                  'py-2 rounded-lg border text-xs font-bold cursor-pointer',
                  String(depositAmount) === '5000'
                    ? 'border-[#0b5332] bg-emerald-50 text-[#0b5332]'
                    : 'border-gray-200 text-gray-700 hover:bg-gray-50',
                ]"
              >
                TZS 5,000
              </button>
              <button
                type="button"
                @click="depositAmount = '10000'"
                :class="[
                  'py-2 rounded-lg border text-xs font-bold cursor-pointer',
                  String(depositAmount) === '10000'
                    ? 'border-[#0b5332] bg-emerald-50 text-[#0b5332]'
                    : 'border-gray-200 text-gray-700 hover:bg-gray-50',
                ]"
              >
                TZS 10,000
              </button>
              <button
                type="button"
                @click="depositAmount = '25000'"
                :class="[
                  'py-2 rounded-lg border text-xs font-bold cursor-pointer',
                  String(depositAmount) === '25000'
                    ? 'border-[#0b5332] bg-emerald-50 text-[#0b5332]'
                    : 'border-gray-200 text-gray-700 hover:bg-gray-50',
                ]"
              >
                TZS 25,000
              </button>
            </div>
            <input
              v-model="depositAmount"
              type="number"
              min="100"
              step="0.01"
              required
              class="w-full rounded-lg border border-gray-300 px-3.5 py-2.5 text-sm"
            />
          </div>

          <button
            type="submit"
            :disabled="initiatingDeposit"
            class="w-full py-3 rounded-lg bg-[#f5b81c] hover:bg-[#e5aa12] text-[#073b22] font-bold text-sm disabled:opacity-60 cursor-pointer"
          >
            {{ initiatingDeposit ? "Sending USSD Push..." : "Deposit Now" }}
          </button>
        </form>
      </section>

      <!-- SUPPORT TAB -->
      <section v-else-if="activeTab === 'support'" class="max-w-2xl bg-white rounded-xl border border-gray-200/80 p-5 sm:p-6 space-y-4">
        <div>
          <h2 class="text-lg font-bold text-gray-900">Support — boostmediatz</h2>
          <p class="text-sm text-gray-600 mt-1">
            Kwa msaada wa haraka kuhusu oda, salio, au malipo kwenye boostmediatz, bofya namba iliyo hapa chini kupiga simu moja kwa moja:
          </p>
        </div>

        <div class="rounded-xl bg-[#f4f9f6] border border-emerald-200 p-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <div class="text-[11px] font-bold uppercase tracking-wider text-emerald-800">
              PIGA SIMU MOJA KWA MOJA
            </div>
            <a
              href="tel:0658055265"
              class="inline-block text-lg font-extrabold text-[#0b5332] hover:underline mt-0.5"
            >
              0658055265
            </a>
          </div>

          <div class="flex flex-wrap items-center gap-2">
            <a
              href="tel:0658055265"
              class="px-4 py-2 rounded-lg bg-[#0b5332] hover:bg-[#083f26] text-white text-xs font-semibold transition"
            >
              Piga 0658055265
            </a>
            <a
              href="https://wa.me/255658055265"
              target="_blank"
              rel="noopener noreferrer"
              class="px-4 py-2 rounded-lg bg-[#f5b81c] hover:bg-[#e5aa12] text-[#073b22] text-xs font-bold transition"
            >
              WhatsApp
            </a>
            <button
              type="button"
              @click="copyText('0658055265', 'Namba 0658055265 imenakiliwa')"
              class="px-4 py-2 rounded-lg border border-emerald-700 text-[#0b5332] hover:bg-emerald-50 text-xs font-semibold transition cursor-pointer"
            >
              Nakili
            </button>
          </div>
        </div>
      </section>
    </main>
  </div>
</template>