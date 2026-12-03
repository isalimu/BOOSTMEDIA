from rest_framework import serializers
from .models import Order, Service, WalletTransaction


class ServiceSerializer(serializers.ModelSerializer):
    effective_rate_per_1000 = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        read_only=True,
    )

    class Meta:
        model = Service
        fields = [
            "id",
            "name",
            "category",
            "rate_per_1000",
            "markup_percent",
            "effective_rate_per_1000",
            "min_quantity",
            "max_quantity",
            "is_active",
        ]


class CreateOrderSerializer(serializers.Serializer):
    service_id = serializers.IntegerField()
    link = serializers.URLField(max_length=500)
    quantity = serializers.IntegerField(min_value=1)


class OrderSerializer(serializers.ModelSerializer):
    service_name = serializers.CharField(source="service.name", read_only=True)

    class Meta:
        model = Order
        fields = [
            "id",
            "service",
            "service_name",
            "provider_order_id",
            "link",
            "quantity",
            "charge_amount",
            "remains",
            "status",
            "created_at",
            "updated_at",
        ]


class WalletTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = WalletTransaction
        fields = [
            "id",
            "order",
            "tx_type",
            "amount",
            "balance_after",
            "reference",
            "status",
            "note",
            "created_at",
        ]