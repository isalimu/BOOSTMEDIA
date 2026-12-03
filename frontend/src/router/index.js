import { createRouter, createWebHistory } from "vue-router";
import NewOrderView from "../views/NewOrderView.vue";
import WalletView from "../views/WalletView.vue";
import OrdersView from "../views/OrdersView.vue";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", redirect: "/new-order" },
    { path: "/new-order", name: "new-order", component: NewOrderView },
    { path: "/wallet", name: "wallet", component: WalletView },
    { path: "/orders", name: "orders", component: OrdersView },
  ],
});

export default router;