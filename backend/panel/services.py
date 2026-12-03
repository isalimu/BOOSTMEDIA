from typing import Any
import requests


class SMMProviderClient:
    def __init__(self, provider: Any, timeout: int = 25):
        self.provider = provider
        self.timeout = timeout

    def _post(self, payload: dict[str, Any]) -> Any:
        api_url = str(getattr(self.provider, "api_url", "") or "").strip()
        api_key = str(getattr(self.provider, "api_key", "") or "").strip()

        if not api_url or not api_key:
            raise RuntimeError("Provider haina API URL au API Key iliyokamilika.")

        data = {"key": api_key, **payload}
        response = requests.post(api_url, data=data, timeout=self.timeout)
        response.raise_for_status()

        try:
            parsed = response.json()
        except ValueError as exc:
            raise RuntimeError(
                f"Provider imerudisha majibu yasiyo ya JSON: {response.text[:200]}"
            ) from exc

        if isinstance(parsed, dict) and parsed.get("error"):
            raise RuntimeError(str(parsed["error"]))

        return parsed

    def get_balance(self) -> dict[str, Any]:
        result = self._post({"action": "balance"})
        return result if isinstance(result, dict) else {"raw": result}

    def fetch_services(self) -> list[dict[str, Any]]:
        result = self._post({"action": "services"})
        if isinstance(result, list):
            return [item for item in result if isinstance(item, dict)]
        raise RuntimeError("Orodha ya huduma haikurudi katika mfumo wa list.")

    def place_order(self, *, service_id: str, link: str, quantity: int) -> dict[str, Any]:
        result = self._post(
            {
                "action": "add",
                "service": str(service_id).strip(),
                "link": str(link).strip(),
                "quantity": int(quantity),
            }
        )
        if not isinstance(result, dict):
            raise RuntimeError("Provider imerudisha muundo usiotarajiwa wakati wa kuweka oda.")
        if not result.get("order"):
            raise RuntimeError("Provider haikurudisha namba ya oda ('order').")
        return result

    def get_order_status(self, *, provider_order_id: str) -> dict[str, Any]:
        result = self._post(
            {
                "action": "status",
                "order": str(provider_order_id).strip(),
            }
        )
        return result if isinstance(result, dict) else {"raw": result}

    def get_multiple_order_status(self, *, provider_order_ids: list[str]) -> dict[str, Any]:
        cleaned = [str(oid).strip() for oid in provider_order_ids if str(oid).strip()]
        if not cleaned:
            return {}
        result = self._post(
            {
                "action": "status",
                "orders": ",".join(cleaned[:100]),
            }
        )
        return result if isinstance(result, dict) else {"raw": result}

    def request_refill(self, *, provider_order_id: str) -> dict[str, Any]:
        result = self._post(
            {
                "action": "refill",
                "order": str(provider_order_id).strip(),
            }
        )
        return result if isinstance(result, dict) else {"raw": result}

    def cancel_orders(self, *, provider_order_ids: list[str]) -> Any:
        cleaned = [str(oid).strip() for oid in provider_order_ids if str(oid).strip()]
        if not cleaned:
            return []
        return self._post(
            {
                "action": "cancel",
                "orders": ",".join(cleaned[:100]),
            }
        )