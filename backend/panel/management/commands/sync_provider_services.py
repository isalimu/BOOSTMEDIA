import os
from decimal import Decimal, InvalidOperation
from django.core.management.base import BaseCommand, CommandError
from panel.models import Provider, Service
from panel.services import SMMProviderClient


class Command(BaseCommand):
    help = "Hifadhi SMM Provider na kuvuta huduma za Instagram, TikTok, na Facebook."

    def add_arguments(self, parser):
        parser.add_argument(
            "--name",
            type=str,
            default="Primary SMM Provider",
            help="Jina la provider (mfano JAP au BoostMediaTZ Supplier)",
        )
        parser.add_argument(
            "--api-url",
            type=str,
            default=os.getenv("SMM_PROVIDER_API_URL", "").strip(),
            help="API URL ya provider (mfano https://.../api/v2)",
        )
        parser.add_argument(
            "--api-key",
            type=str,
            default=os.getenv("SMM_PROVIDER_API_KEY", "").strip(),
            help="API Key yako kutoka kwenye Account page ya provider",
        )
        parser.add_argument(
            "--usd-to-tzs",
            type=str,
            default="2650",
            help="Kiwango cha kubadilisha USD kwenda TZS (default: 2650)",
        )
        parser.add_argument(
            "--markup",
            type=str,
            default="25.00",
            help="Asilimia ya faida yako juu ya rate ya provider (default: 25.00)",
        )
        parser.add_argument(
            "--limit-per-platform",
            type=int,
            default=15,
            help="Idadi ya huduma za kuvuta kwa kila mtandao (Instagram, TikTok, Facebook)",
        )

    def handle(self, *args, **options):
        name = (options["name"] or "Primary SMM Provider").strip()
        api_url = (options["api_url"] or "").strip()
        api_key = (options["api_key"] or "").strip()

        if not api_url or not api_key:
            raise CommandError(
                "Weka --api-url=... na --api-key=... (au weka kwenye environment variables)."
            )

        try:
            usd_to_tzs = Decimal(str(options["usd_to_tzs"]))
            markup_percent = Decimal(str(options["markup"]))
        except InvalidOperation as exc:
            raise CommandError(f"Namba si sahihi: {exc}") from exc

        limit_per_platform = max(1, int(options["limit_per_platform"]))

        provider, _ = Provider.objects.update_or_create(
            name=name,
            defaults={
                "api_url": api_url,
                "api_key": api_key,
                "is_active": True,
            },
        )
        self.stdout.write(self.style.SUCCESS(f"Provider '{provider.name}' imehifadhiwa."))

        client = SMMProviderClient(provider)
        balance_info = client.get_balance()
        self.stdout.write(f"Provider Balance: {balance_info}")

        raw_services = client.fetch_services()
        if not raw_services:
            raise CommandError("Hakuna huduma zilizorudi kutoka kwa provider.")

        counts = {"Instagram": 0, "TikTok": 0, "Facebook": 0}
        saved_total = 0

        for item in raw_services:
            if not isinstance(item, dict):
                continue

            raw_cat = str(item.get("category") or "").strip()
            raw_name = str(item.get("name") or "").strip()
            combined = f"{raw_cat} {raw_name}".lower()

            if "instagram" in combined:
                platform = "Instagram"
            elif "tiktok" in combined:
                platform = "TikTok"
            elif "facebook" in combined:
                platform = "Facebook"
            else:
                continue

            if counts[platform] >= limit_per_platform:
                if all(v >= limit_per_platform for v in counts.values()):
                    break
                continue

            service_id = str(item.get("service") or "").strip()
            if not service_id or not raw_name:
                continue

            try:
                usd_rate = Decimal(str(item.get("rate") or "0"))
                if usd_rate <= Decimal("0"):
                    continue
                tzs_rate = (usd_rate * usd_to_tzs).quantize(Decimal("0.01"))
                min_qty = max(1, int(item.get("min") or 10))
                max_qty = max(min_qty, int(item.get("max") or 100000))
            except Exception:
                continue

            Service.objects.update_or_create(
                provider=provider,
                provider_service_id=service_id,
                defaults={
                    "name": raw_name[:255],
                    "category": platform,
                    "rate_per_1000": tzs_rate,
                    "markup_percent": markup_percent,
                    "min_quantity": min_qty,
                    "max_quantity": max_qty,
                    "is_active": True,
                },
            )
            counts[platform] += 1
            saved_total += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Imekamilika! Huduma {saved_total} zimehifadhiwa: "
                f"Instagram={counts['Instagram']}, TikTok={counts['TikTok']}, Facebook={counts['Facebook']}."
            )
        )