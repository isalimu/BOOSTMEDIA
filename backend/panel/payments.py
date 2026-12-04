import os
from decimal import Decimal
import requests


ALLOWED_MNO_MAPPING = {
    "tigopesa": "Tigo",
    "tigo": "Tigo",
    "yas": "Tigo",
    "airtelmoney": "Airtel",
    "airtel": "Airtel",
    "halopesa": "HaloPesa",
    "halotel": "HaloPesa",
}


class AzamPayClient:
    def __init__(self, timeout: int = 25):
        self.timeout = timeout
        self.base_url = os.getenv(
            "AZAMPAY_BASE_URL",
            "https://sandbox.azampay.co.tz",
        ).rstrip("/")
        self.auth_url = os.getenv(
            "AZAMPAY_AUTH_URL",
            "https://authenticator-sandbox.azampay.co.tz",
        ).rstrip("/")
        self.app_name = os.getenv("AZAMPAY_APP_NAME", "").strip()
        self.client_id = os.getenv("AZAMPAY_CLIENT_ID", "").strip()
        self.client_secret = os.getenv("AZAMPAY_CLIENT_SECRET", "").strip()
        self.currency = os.getenv("AZAMPAY_CURRENCY", "TZS").strip()

    def _get_access_token(self) -> str:
        if not self.client_id or not self.client_secret or not self.app_name:
            raise RuntimeError(
                "Kamilisha AZAMPAY_APP_NAME, AZAMPAY_CLIENT_ID, na AZAMPAY_CLIENT_SECRET kwenye .env."
            )

        url = f"{self.auth_url}/AppRegistration/GenerateToken"
        payload = {
            "appName": self.app_name,
            "clientId": self.client_id,
            "clientSecret": self.client_secret,
        }
        response = requests.post(url, json=payload, timeout=self.timeout)
        response.raise_for_status()
        data = response.json()

        token = (
            data.get("data", {}).get("accessToken")
            if isinstance(data.get("data"), dict)
            else data.get("accessToken")
        )
        if not token:
            raise RuntimeError(f"AzamPay haikurudisha accessToken: {data}")
        return str(token)

    @staticmethod
    def _normalize_provider(provider: str) -> str:
        cleaned = (provider or "").strip().lower().replace("-", "").replace(" ", "")
        if cleaned not in ALLOWED_MNO_MAPPING:
            raise ValueError("Mitandao inayokubaliwa ni Yas (Tigo), Halotel, na Airtel pekee.")
        return ALLOWED_MNO_MAPPING[cleaned]

    def initiate_mno_checkout(
        self,
        *,
        account_number: str,
        amount: Decimal,
        external_id: str,
        provider: str = "Tigo",
    ) -> dict:
        normalized_provider = self._normalize_provider(provider)
        token = self._get_access_token()
        url = f"{self.base_url}/azampay/mno/checkout"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        payload = {
            "accountNumber": str(account_number).strip(),
            "amount": str(Decimal(amount).quantize(Decimal("0.01"))),
            "currency": self.currency,
            "externalId": str(external_id).strip(),
            "provider": normalized_provider,
        }
        response = requests.post(url, json=payload, headers=headers, timeout=self.timeout)
        response.raise_for_status()
        try:
            body = response.json()
        except ValueError as exc:
            raise RuntimeError(f"AzamPay returned non-JSON response: {response.text[:200]}") from exc

        return body if isinstance(body, dict) else {"raw": body}