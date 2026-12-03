import uuid
from decimal import Decimal
from django.core.management.base import BaseCommand
from panel.models import Order, refund_wallet_for_order
from panel.services import SMMProviderClient


STATUS_MAP = {
    "pending": Order.Status.PENDING,
    "in progress": Order.Status.IN_PROGRESS,
    "processing": Order.Status.IN_PROGRESS,
    "completed": Order.Status.COMPLETED,
    "partial": Order.Status.PARTIAL,
    "canceled": Order.Status.CANCELED,
    "cancelled": Order.Status.CANCELED,
}


class Command(BaseCommand):
    help = "Sync active SMM orders with provider status and process partial/canceled refunds"

    def handle(self, *args, **options):
        active_statuses = [Order.Status.PENDING, Order.Status.IN_PROGRESS, Order.Status.PARTIAL]
        orders = (
            Order.objects.filter(status__in=active_statuses)
            .exclude(provider_order_id__isnull=True)
            .exclude(provider_order_id="")
            .select_related("service", "service__provider")
        )

        for order in orders:
            try:
                client = SMMProviderClient(order.service.provider)
                data = client.get_order_status(provider_order_id=order.provider_order_id)
                raw_status = str(data.get("status", "")).strip().lower()
                mapped_status = STATUS_MAP.get(raw_status)
                remains = max(int(data.get("remains") or 0), 0)

                order.remains = remains
                if mapped_status:
                    order.status = mapped_status
                order.save(update_fields=["remains", "status", "updated_at"])

                if order.status == Order.Status.CANCELED:
                    refund_wallet_for_order(
                        order=order,
                        refund_amount=order.charge_amount,
                        reference=f"REF-CAN-{order.id}-{uuid.uuid4().hex[:8].upper()}",
                        note=f"Refund for canceled Order #{order.id}",
                    )
                elif order.status == Order.Status.PARTIAL and order.quantity > 0:
                    partial_refund = (
                        (Decimal(remains) / Decimal(order.quantity)) * order.charge_amount
                    ).quantize(Decimal("0.01"))
                    refund_wallet_for_order(
                        order=order,
                        refund_amount=partial_refund,
                        reference=f"REF-PAR-{order.id}-{uuid.uuid4().hex[:8].upper()}",
                        note=f"Partial refund ({remains} remains) for Order #{order.id}",
                    )
            except Exception as exc:
                self.stderr.write(f"Order #{order.id} sync failed: {exc}")