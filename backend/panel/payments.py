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


def resolve_tz_mno_from_phone(phone_number: str) -> tuple[str, str]:
    digits = "".join(ch for ch in str(phone_number or "") if ch.isdigit())
    if digits.startswith("0"):
        digits = "255" + digits[1:]
    if not digits.startswith("255") or len(digits) != 12:
        raise ValueError(
            "Weka namba sahihi ya simu ya Tanzania (mfano 071XXXXXXX, 062XXXXXXX, au 068XXXXXXX)."
        )

    local = digits[3:]
    if local.startswith(("71", "65", "67")):
        return digits, "Tigo"
    if local.startswith(("62", "61")):
        return digits, "HaloPesa"
    if local.startswith(("68", "69", "78", "73")):
        return digits, "Airtel"
    raise ValueError(
        "Mitandao inayokubaliwa ni Yas (Tigo), Halotel, na Airtel pekee. M-Pesa haipokelewi."
    )


class AzamPayClient:
    def __init__(self, timeout: int = 25):
        self.timeout = timeout
        self.relay_url = os.getenv(
            "AZAMPAY_RELAY_URL",
            "https://music.kedeshlimited.com/api/azampay/relay-push/",
        ).strip()
        self.relay_secret = os.getenv("AZAMPAY_RELAY_SECRET", "").strip()
        self.currency = os.getenv("AZAMPAY_CURRENCY", "TZS").strip()

    @staticmethod
    def _normalize_provider(provider: str) -> str:
        cleaned = (provider or "").strip().lower().replace("-", "").replace(" ", "")
        if cleaned not in ALLOWED_MNO_MAPPING:
            raise ValueError(
                "Mitandao inayokubaliwa ni Yas (Tigo), Halotel, na Airtel pekee."
            )
        return ALLOWED_MNO_MAPPING[cleaned]

    def initiate_mno_checkout(
        self,
        *,
        account_number: str,
        amount: Decimal,
        external_id: str,
        provider: str = "Tigo",
    ) -> dict:
        formatted_phone, detected_provider = resolve_tz_mno_from_phone(account_number)
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if self.relay_secret:
            headers["X-Relay-Secret"] = self.relay_secret

        payload = {
            "accountNumber": formatted_phone,
            "amount": str(int(Decimal(amount))),
            "currency": self.currency,
            "externalId": str(external_id).strip(),
            "provider": detected_provider,
        }
        response = requests.post(
            self.relay_url,
            json=payload,
            headers=headers,
            timeout=self.timeout,
        )
        response.raise_for_status()
        try:
            body = response.json()
        except ValueError as exc:
            raise RuntimeError(
                f"Gateway returned non-JSON response: {response.text[:200]}"
            ) from exc

        return body if isinstance(body, dict) else {"raw": body}