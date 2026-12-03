<script setup>
import { computed, onMounted, ref, watch } from "vue";
import http from "../api/http";
import { useAuthStore } from "../stores/auth";

const auth = useAuthStore();

const services = ref([]);
const selectedCategory = ref("");
const selectedServiceId = ref("");
const link = ref("");
const quantity = ref(100);
const loadingServices = ref(false);
const submitting = ref(false);
const message = ref("");
const errorMsg = ref("");

const categories = computed(() => {
  const unique = new Set(services.value.map((s) => s.category));
  return Array.from(unique);
});

const filteredServices = computed(() => {
  if (!selectedCategory.value) return services.value;
  return services.value.filter((s) => s.category === selectedCategory.value);
});

const selectedService = computed(() =>
  services.value.find((s) => String(s.id) === String(selectedServiceId.value)) || null
);

const estimatedCharge = computed(() => {
  if (!selectedService.value || !quantity.value || quantity.value <= 0) {
    return "0.00";
  }
  const rate = parseFloat(selectedService.value.rate_per_1000 || 0);
  const total = (Number(quantity.value) / 1000) * rate;
  return total.toFixed(2);
});

watch(filteredServices, (list) => {
  if (!list.length) {
    selectedServiceId.value = "";
    return;
  }
  const exists = list.some((s) => String(s.id) === String(selectedServiceId.value));
  if (!exists) {
    selectedServiceId.value = list[0].id;
    quantity.value = list[0].min_qty || 10;
  }
});

async function fetchServices() {
  loadingServices.value = true;
  errorMsg.value = "";
  try {
    const res = await http.get("/services/");
    services.value = res.data || [];
    if (services.value.length > 0) {
      selectedServiceId.value = services.value[0].id;
      quantity.value = services.value[0].min_qty || 10;
    }
  } catch (err) {
    errorMsg.value = err.response?.data?.detail || "Imeshindikana kuvuta huduma.";
  } finally {
    loadingServices.value = false;
  }
}

async function submitOrder() {
  message.value = "";
  errorMsg.value = "";

  if (!selectedService.value) {
    errorMsg.value = "Chagua huduma kwanza.";
    return;
  }

  submitting.value = true;
  try {
    const res = await http.post("/orders/create/", {
      service_id: selectedService.value.id,
      link: link.value.trim(),
      quantity: Number(quantity.value),
    });

    if (res.data.wallet_balance !== undefined) {
      auth.setWalletBalance(res.data.wallet_balance);
    }
    message.value = `Oda #${res.data.order.id} imetumwa! Status: ${res.data.order.status}`;
    link.value = "";
  } catch (err) {
    if (err.response?.data?.wallet_balance !== undefined) {
      auth.setWalletBalance(err.response.data.wallet_balance);
    }
    errorMsg.value = err.response?.data?.detail || "Imeshindikana kuweka oda.";
  } finally {
    submitting.value = false;
  }
}

onMounted(fetchServices);
</script>

<template>
  <div class="max-w-3xl mx-auto p-6 bg-white rounded-xl shadow border border-slate-200">
    <div class="flex items-center justify-between mb-6">
      <div>
        <h2 class="text-xl font-bold text-slate-900">Weka Oda Mpya</h2>
        <p class="text-sm text-slate-500">Chagua huduma, weka link, na thibitisha oda papo hapo.</p>
      </div>
      <div class="text-right bg-slate-100 px-4 py-2 rounded-lg">
        <span class="text-xs text-slate-500 block">Salio la Wallet</span>
        <span class="text-base font-bold text-emerald-700">TZS {{ auth.walletBalance }}</span>
      </div>
    </div>

    <div v-if="message" class="mb-4 p-3 rounded-lg bg-emerald-50 text-emerald-800 text-sm">
      {{ message }}
    </div>
    <div v-if="errorMsg" class="mb-4 p-3 rounded-lg bg-rose-50 text-rose-800 text-sm">
      {{ errorMsg }}
    </div>

    <form @submit.prevent="submitOrder" class="space-y-4">
      <div>
        <label class="block text-sm font-medium text-slate-700 mb-1">Kundi / Mtandao</label>
        <select
          v-model="selectedCategory"
          class="w-full rounded-lg border-slate-300 border px-3 py-2 text-sm"
        >
          <option value="">Makundi Yote</option>
          <option v-for="cat in categories" :key="cat" :value="cat">
            {{ cat }}
          </option>
        </select>
      </div>

      <div>
        <label class="block text-sm font-medium text-slate-700 mb-1">Huduma</label>
        <select
          v-model="selectedServiceId"
          :disabled="loadingServices"
          class="w-full rounded-lg border-slate-300 border px-3 py-2 text-sm"
        >
          <option v-for="srv in filteredServices" :key="srv.id" :value="srv.id">
            #{{ srv.id }} - {{ srv.name }} (TZS {{ srv.rate_per_1000 }} / 1000)
          </option>
        </select>
        <p v-if="selectedService" class="mt-1 text-xs text-slate-500">
          Min: {{ selectedService.min_qty }} | Max: {{ selectedService.max_qty }} |
          Refill: {{ selectedService.has_refill ? "Ndiyo" : "Hapana" }}
        </p>
      </div>

      <div>
        <label class="block text-sm font-medium text-slate-700 mb-1">Link ya Akaunti / Chapisho</label>
        <input
          v-model="link"
          type="url"
          required
          placeholder="https://www.instagram.com/..."
          class="w-full rounded-lg border-slate-300 border px-3 py-2 text-sm"
        />
      </div>

      <div>
        <label class="block text-sm font-medium text-slate-700 mb-1">Quantity</label>
        <input
          v-model.number="quantity"
          type="number"
          required
          :min="selectedService?.min_qty || 1"
          :max="selectedService?.max_qty || 1000000"
          class="w-full rounded-lg border-slate-300 border px-3 py-2 text-sm"
        />
      </div>

      <div class="p-4 rounded-lg bg-slate-50 border border-slate-200 flex items-center justify-between">
        <span class="text-sm font-medium text-slate-700">Gharama ya Oda:</span>
        <span class="text-lg font-bold text-slate-900">TZS {{ estimatedCharge }}</span>
      </div>

      <button
        type="submit"
        :disabled="submitting || loadingServices"
        class="w-full py-2.5 px-4 rounded-lg bg-slate-900 hover:bg-slate-800 text-white font-semibold text-sm disabled:opacity-50"
      >
        {{ submitting ? "Inatuma Oda..." : "Weka Oda Sasa" }}
      </button>
    </form>
  </div>
</template>