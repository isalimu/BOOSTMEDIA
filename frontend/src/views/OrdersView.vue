<script setup>
import { onMounted, ref } from "vue";
import http from "../api/http";

const orders = ref([]);
const loading = ref(false);
const errorMsg = ref("");

async function fetchOrders() {
  loading.value = true;
  errorMsg.value = "";
  try {
    const res = await http.get("/orders/");
    orders.value = res.data || [];
  } catch (err) {
    errorMsg.value = err.response?.data?.detail || "Imeshindikana kuvuta oda.";
  } finally {
    loading.value = false;
  }
}

onMounted(fetchOrders);
</script>

<template>
  <div class="max-w-5xl mx-auto p-6 bg-white rounded-xl shadow border border-slate-200">
    <div class="flex items-center justify-between mb-5">
      <div>
        <h2 class="text-xl font-bold text-slate-900">Oda Zangu</h2>
        <p class="text-sm text-slate-500">Fuatilia hali ya oda, kiasi kilichobaki (remains), na refund.</p>
      </div>
      <button
        type="button"
        @click="fetchOrders"
        class="text-xs px-3 py-2 rounded-lg border border-slate-300 hover:bg-slate-50"
      >
        Sasisha Oda
      </button>
    </div>

    <div v-if="errorMsg" class="mb-4 p-3 rounded-lg bg-rose-50 text-rose-800 text-sm">
      {{ errorMsg }}
    </div>

    <div class="overflow-x-auto">
      <table class="w-full text-left text-sm">
        <thead class="border-b border-slate-200 text-slate-500">
          <tr>
            <th class="py-2 pr-3">#ID</th>
            <th class="py-2 pr-3">Huduma</th>
            <th class="py-2 pr-3">Link</th>
            <th class="py-2 pr-3">Qty</th>
            <th class="py-2 pr-3">Remains</th>
            <th class="py-2 pr-3">Gharama</th>
            <th class="py-2 pr-3">Refund</th>
            <th class="py-2">Status</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-100">
          <tr v-for="ord in orders" :key="ord.id">
            <td class="py-2.5 pr-3 font-semibold">#{{ ord.id }}</td>
            <td class="py-2.5 pr-3">{{ ord.service_name }}</td>
            <td class="py-2.5 pr-3 max-w-xs truncate">
              <a :href="ord.link" target="_blank" rel="noopener" class="text-blue-600 underline">
                {{ ord.link }}
              </a>
            </td>
            <td class="py-2.5 pr-3">{{ ord.quantity }}</td>
            <td class="py-2.5 pr-3">{{ ord.remains }}</td>
            <td class="py-2.5 pr-3 font-semibold">TZS {{ ord.charge_amount }}</td>
            <td class="py-2.5 pr-3 text-emerald-700">TZS {{ ord.refunded_amount }}</td>
            <td class="py-2.5 capitalize font-medium">{{ ord.status }}</td>
          </tr>
          <tr v-if="!loading && orders.length === 0">
            <td colspan="8" class="py-6 text-center text-slate-400">Hujaweka oda yoyote bado.</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>