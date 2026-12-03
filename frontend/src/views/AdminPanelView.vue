<script setup>
import { onMounted, ref } from "vue";
import http from "../api/http";

const providers = ref([]);
const name = ref("");
const apiUrl = ref("");
const apiKey = ref("");
const isActive = ref(true);
const markupPercent = ref("50.00");

const loading = ref(false);
const savingProvider = ref(false);
const syncing = ref(false);
const message = ref("");
const errorMsg = ref("");

async function loadProviders() {
  loading.value = true;
  errorMsg.value = "";
  try {
    const res = await http.get("/admin/providers/");
    providers.value = res.data || [];
  } catch (err) {
    errorMsg.value =
      err.response?.data?.detail || "Imeshindikana kuvuta providers (hakikisha akaunti ni Admin).";
  } finally {
    loading.value = false;
  }
}

async function saveProvider() {
  message.value = "";
  errorMsg.value = "";
  savingProvider.value = true;
  try {
    const res = await http.post("/admin/providers/", {
      name: name.value.trim(),
      api_url: apiUrl.value.trim(),
      api_key: apiKey.value.trim(),
      is_active: isActive.value,
    });
    message.value = `Provider "${res.data.name}" imehifadhiwa vizuri.`;
    name.value = "";
    apiUrl.value = "";
    apiKey.value = "";
    await loadProviders();
  } catch (err) {
    errorMsg.value = err.response?.data?.detail || "Imeshindikana kuhifadhi provider.";
  } finally {
    savingProvider.value = false;
  }
}

async function runSync(action) {
  message.value = "";
  errorMsg.value = "";
  syncing.value = true;
  try {
    const res = await http.post("/admin/sync/", {
      action,
      markup: markupPercent.value,
    });
    message.value = res.data.detail || "Sync imekamilika.";
  } catch (err) {
    errorMsg.value = err.response?.data?.detail || "Imeshindikana kuendesha sync.";
  } finally {
    syncing.value = false;
  }
}

onMounted(loadProviders);
</script>

<template>
  <div class="max-w-5xl mx-auto p-6 space-y-6">
    <div class="bg-white rounded-xl shadow border border-slate-200 p-6">
      <h2 class="text-xl font-bold text-slate-900 mb-1">Usimamizi wa Provider & Sync</h2>
      <p class="text-sm text-slate-500 mb-5">
        Ongeza/sasisha API ya Main Provider, weka asilimia ya markup, na vuta huduma au status za oda.
      </p>

      <div v-if="message" class="mb-4 p-3 rounded-lg bg-emerald-50 text-emerald-800 text-sm">
        {{ message }}
      </div>
      <div v-if="errorMsg" class="mb-4 p-3 rounded-lg bg-rose-50 text-rose-800 text-sm">
        {{ errorMsg }}
      </div>

      <form @submit.prevent="saveProvider" class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
        <div>
          <label class="block text-sm font-medium text-slate-700 mb-1">Jina la Provider</label>
          <input
            v-model="name"
            type="text"
            required
            placeholder="Mfano: MainProvider1"
            class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div>
          <label class="block text-sm font-medium text-slate-700 mb-1">API URL</label>
          <input
            v-model="apiUrl"
            type="url"
            required
            placeholder="https://provider-domain.com/api/v2"
            class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div>
          <label class="block text-sm font-medium text-slate-700 mb-1">API Key</label>
          <input
            v-model="apiKey"
            type="password"
            required
            placeholder="Weka API Key kutoka kwa provider"
            class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div class="flex items-end pb-2">
          <label class="inline-flex items-center gap-2 text-sm font-medium text-slate-700">
            <input v-model="isActive" type="checkbox" class="rounded border-slate-300" />
            Provider ipo Active
          </label>
        </div>

        <div class="md:col-span-2">
          <button
            type="submit"
            :disabled="savingProvider"
            class="px-5 py-2.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold disabled:opacity-50"
          >
            {{ savingProvider ? "Inahifadhi..." : "Hifadhi Provider" }}
          </button>
        </div>
      </form>

      <div class="pt-5 border-t border-slate-200 flex flex-wrap items-end gap-4">
        <div>
          <label class="block text-xs font-medium text-slate-600 mb-1">Default Markup (%)</label>
          <input
            v-model="markupPercent"
            type="number"
            step="0.01"
            class="w-36 rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <button
          type="button"
          :disabled="syncing"
          @click="runSync('services')"
          class="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold disabled:opacity-50"
        >
          {{ syncing ? "Inasawazisha..." : "Sync Services" }}
        </button>

        <button
          type="button"
          :disabled="syncing"
          @click="runSync('orders')"
          class="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-semibold disabled:opacity-50"
        >
          {{ syncing ? "Inasawazisha..." : "Sync Orders & Refunds" }}
        </button>
      </div>
    </div>

    <div class="bg-white rounded-xl shadow border border-slate-200 p-6">
      <h3 class="text-lg font-bold text-slate-900 mb-4">Providers Zilizopo</h3>
      <div class="overflow-x-auto">
        <table class="w-full text-left text-sm">
          <thead class="border-b border-slate-200 text-slate-500">
            <tr>
              <th class="py-2 pr-4">ID</th>
              <th class="py-2 pr-4">Jina</th>
              <th class="py-2 pr-4">API URL</th>
              <th class="py-2">Hali</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100">
            <tr v-for="prov in providers" :key="prov.id">
              <td class="py-2.5 pr-4">#{{ prov.id }}</td>
              <td class="py-2.5 pr-4 font-semibold">{{ prov.name }}</td>
              <td class="py-2.5 pr-4 font-mono text-xs">{{ prov.api_url }}</td>
              <td class="py-2.5">
                <span
                  class="px-2.5 py-0.5 rounded-full text-xs font-medium"
                  :class="
                    prov.is_active
                      ? 'bg-emerald-100 text-emerald-800'
                      : 'bg-slate-200 text-slate-700'
                  "
                >
                  {{ prov.is_active ? "Active" : "Inactive" }}
                </span>
              </td>
            </tr>
            <tr v-if="!loading && providers.length === 0">
              <td colspan="4" class="py-4 text-center text-slate-400">Hakuna provider iliyosajiliwa bado.</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>