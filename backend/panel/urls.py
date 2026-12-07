from django.urls import path
from .views import (
    CreateOrderView,
    OrderListView,
    ServiceListView,
    WalletHistoryView,
    azampay_webhook,
    credential_login,
    current_user_profile,
    google_login,
    initiate_wallet_deposit,
    register_user,
)

urlpatterns = [
    path("auth/login/", credential_login, name="credential-login"),
    path("auth/register/", register_user, name="register-user"),
    path("auth/google/", google_login, name="google-login"),
    path("auth/me/", current_user_profile, name="current-user-profile"),
    path("services/", ServiceListView.as_view(), name="service-list"),
    path("orders/", OrderListView.as_view(), name="order-list"),
    path("orders/create/", CreateOrderView.as_view(), name="create-order"),
    path("wallet/transactions/", WalletHistoryView.as_view(), name="wallet-transactions"),
    path("wallet/deposit/", initiate_wallet_deposit, name="wallet-deposit"),
    path("webhooks/azampay/", azampay_webhook, name="azampay-webhook"),
]