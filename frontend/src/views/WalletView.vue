<script setup>
import { onMounted, ref } from "vue";
import http from "../api/http";
import { useAuthStore } from "../stores/auth";

const auth = useAuthStore();

const amount = ref(5000);
const phoneNumber = ref("");
const provider = ref("Mpesa");
const transactions = ref([]);
const loadingTx = ref(false);
const submitting = ref(false);
const message = ref("");
const errorMsg = ref("");

async function fetchTransactions() {
  loadingTx.value = true;
  try {
    const res = await http.get("/wallet/transactions/");
    transactions.value = res.data || [];
  } catch (err) {
    errorMsg.value = err.response?.data?.detail || "Imeshindikana kuvuta historia ya wallet.";
  } finally {
    loadingTx.value = false;
  }
}

async function handleDeposit() {
  message.value = "";
  errorMsg.value = "";
  submitting.value = true;

  try {
    const res = await http.post("/wallet/deposit/", {
      amount: Number(amount.value),
      phone_number: phoneNumber.value.trim(),
      provider: provider.value,
    });
    message.value = `Ombi la USSD Push limetumwa (Ref: ${res.data.reference}). Kagua simu yako na weka PIN kuthibitisha.`;
    await fetchTransactions();
  } catch (err) {
    errorMsg.value = err.response?.data?.detail || "Imeshindikana kuanzisha malipo ya AzamPay.";
  } finally {
    submitting.value = false;
  }
}

onMounted(fetchTransactions);
</script>

<template>
  <div class="max-w-4xl mx-auto p-6 space-y-6">
    <div class="bg-white rounded-xl shadow border border-slate-200 p-6">
      <div class="flex items-center justify-between mb-5">
        <div>
          <h2 class="text-xl font-bold text-slate-900">Jaza Salio (AzamPay)</h2>
          <p class="text-sm text-slate-500">Salio linaingia kiotomatiki kwenye wallet baada ya malipo kuthibitishwa.</p>
        </div>
        <div class="bg-slate-100 px-4 py-2 rounded-lg text-right">
          <span class="text-xs text-slate-500 block">Salio la Sasa</span>
          <span class="text-base font-bold text-emerald-700">TZS {{ auth.walletBalance }}</span>
        </div>
      </div>

      <div v-if="message" class="mb-4 p-3 rounded-lg bg-emerald-50 text-emerald-800 text-sm">
        {{ message }}
      </div>
      <div v-if="errorMsg" class="mb-4 p-3 rounded-lg bg-rose-50 text-rose-800 text-sm">
        {{ errorMsg }}
      </div>

      <form @submit.prevent="handleDeposit" class="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div>
          <label class="block text-sm font-medium text-slate-700 mb-1">Mtandao</label>
          <select v-model="provider" class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
            <option value="Mpesa">M-Pesa</option>
            <option value="Airtel">Airtel Money</option>
            <option value="Tigo">Mixx by Yas / Tigo</option>
            <option value="HaloPesa">HaloPesa</option>
          </select>
        </div>

        <div>
          <label class="block text-sm font-medium text-slate-700 mb-1">Namba ya Simu</label>
          <input
            v-model="phoneNumber"
            type="text"
            required
            placeholder="07XXXXXXXX"
            class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div>
          <label class="block text-sm font-medium text-slate-700 mb-1">Kiasi (TZS)</label>
          <input
            v-model.number="amount"
            type="number"
            min="100"
            required
            class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div class="md:col-span-3">
          <button
            type="submit"
            :disabled="submitting"
            class="w-full py-2.5 px-4 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-sm disabled:opacity-50"
          >
            {{ submitting ? "Inatuma USSD Push..." : "Tuma Ombi la Malipo" }}
          </button>
        </div>
      </form>
    </div>

    <div class="bg-white rounded-xl shadow border border-slate-200 p-6">
      <div class="flex items-center justify-between mb-4">
        <h3 class="text-lg font-bold text-slate-900">Historia ya Miamala ya Wallet</h3>
        <button
          type="button"
          @click="fetchTransactions"
          class="text-xs px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50"
        >
          Sasisha
        </button>
      </div>

      <div class="overflow-x-auto">
        <table class="w-full text-left text-sm">
          <thead class="border-b border-slate-200 text-slate-500">
            <tr>
              <th class="py-2 pr-4">Reference</th>
              <th class="py-2 pr-4">Aina</th>
              <th class="py-2 pr-4">Kiasi</th>
              <th class="py-2 pr-4">Salio Baadae</th>
              <th class="py-2">Status</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100">
            <tr v-for="tx in transactions" :key="tx.id">
              <td class="py-2.5 pr-4 font-mono text-xs">{{ tx.reference }}</td>
              <td class="py-2.5 pr-4">{{ tx.tx_type }}</td>
              <td class="py-2.5 pr-4 font-semibold">TZS {{ tx.amount }}</td>
              <td class="py-2.5 pr-4">TZS {{ tx.balance_after }}</td>
              <td class="py-2.5 capitalize">{{ tx.status }}</td>
            </tr>
            <tr v-if="!loadingTx && transactions.length === 0">
              <td colspan="5" class="py-4 text-center text-slate-400">Hakuna miamala bado.</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>