from decimal import Decimal
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models, transaction


class User(AbstractUser):
    wallet_balance = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    groups = models.ManyToManyField(
        "auth.Group",
        verbose_name="groups",
        blank=True,
        help_text="The groups this user belongs to.",
        related_name="panel_user_set",
        related_query_name="panel_user",
    )
    user_permissions = models.ManyToManyField(
        "auth.Permission",
        verbose_name="user permissions",
        blank=True,
        help_text="Specific permissions for this user.",
        related_name="panel_user_set",
        related_query_name="panel_user",
    )

    def __str__(self):
        return self.username


class Provider(models.Model):
    name = models.CharField(max_length=120, unique=True)
    api_url = models.URLField()
    api_key = models.CharField(max_length=255)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Service(models.Model):
    provider = models.ForeignKey(
        Provider,
        on_delete=models.CASCADE,
        related_name="services",
    )
    provider_service_id = models.CharField(max_length=64)
    name = models.CharField(max_length=255)
    category = models.CharField(max_length=120, blank=True, default="")
    rate_per_1000 = models.DecimalField(max_digits=12, decimal_places=2)
    markup_percent = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    min_quantity = models.PositiveIntegerField(default=1)
    max_quantity = models.PositiveIntegerField(default=100000)
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("provider", "provider_service_id")

    def __str__(self):
        return f"{self.name} (#{self.provider_service_id})"

    def effective_rate_per_1000(self) -> Decimal:
        multiplier = Decimal("1.00") + (self.markup_percent / Decimal("100.00"))
        return (self.rate_per_1000 * multiplier).quantize(Decimal("0.01"))

    def calculate_charge(self, quantity: int) -> Decimal:
        if quantity < self.min_quantity or quantity > self.max_quantity:
            raise ValidationError(
                f"Quantity lazima iwe kati ya {self.min_quantity} na {self.max_quantity}."
            )
        charge = (Decimal(quantity) / Decimal("1000")) * self.effective_rate_per_1000()
        return charge.quantize(Decimal("0.01"))


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        IN_PROGRESS = "in_progress", "In Progress"
        COMPLETED = "completed", "Completed"
        PARTIAL = "partial", "Partial"
        CANCELED = "canceled", "Canceled"

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="orders",
    )
    service = models.ForeignKey(
        Service,
        on_delete=models.PROTECT,
        related_name="orders",
    )
    provider_order_id = models.CharField(max_length=128, blank=True, null=True)
    link = models.URLField(max_length=500)
    quantity = models.PositiveIntegerField()
    charge_amount = models.DecimalField(max_digits=14, decimal_places=2)
    remains = models.PositiveIntegerField(default=0)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Order #{self.id} - {self.user.username} ({self.status})"


class WalletTransaction(models.Model):
    class TxType(models.TextChoices):
        DEPOSIT = "deposit", "Deposit"
        ORDER_CHARGE = "order_charge", "Order Charge"
        REFUND = "refund", "Refund"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="wallet_transactions",
    )
    order = models.ForeignKey(
        Order,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="wallet_transactions",
    )
    tx_type = models.CharField(max_length=20, choices=TxType.choices)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    balance_after = models.DecimalField(max_digits=14, decimal_places=2)
    reference = models.CharField(max_length=100, unique=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    note = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.reference} ({self.tx_type} - {self.amount})"


def charge_wallet_for_order(
    *,
    user_id: int,
    amount: Decimal,
    reference: str,
    note: str = "",
    order: Order | None = None,
) -> WalletTransaction:
    amount = Decimal(amount).quantize(Decimal("0.01"))
    if amount <= Decimal("0.00"):
        raise ValidationError("Kiasi cha kukata lazima kiwe zaidi ya 0.00.")

    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=user_id)
        if user.wallet_balance < amount:
            raise ValidationError("Salio lako la wallet halitoshi kuweka oda hii.")

        user.wallet_balance = (user.wallet_balance - amount).quantize(Decimal("0.01"))
        user.save(update_fields=["wallet_balance"])

        return WalletTransaction.objects.create(
            user=user,
            order=order,
            tx_type=WalletTransaction.TxType.ORDER_CHARGE,
            amount=amount,
            balance_after=user.wallet_balance,
            reference=reference,
            status=WalletTransaction.Status.COMPLETED,
            note=note,
        )


def refund_wallet_for_order(
    *,
    order: Order,
    refund_amount: Decimal,
    reference: str,
    note: str = "",
) -> WalletTransaction:
    refund_amount = Decimal(refund_amount).quantize(Decimal("0.01"))
    if refund_amount <= Decimal("0.00"):
        raise ValidationError("Kiasi cha kurudisha lazima kiwe zaidi ya 0.00.")

    with transaction.atomic():
        if WalletTransaction.objects.filter(reference=reference).exists():
            return WalletTransaction.objects.get(reference=reference)

        user = User.objects.select_for_update().get(pk=order.user_id)
        user.wallet_balance = (user.wallet_balance + refund_amount).quantize(Decimal("0.01"))
        user.save(update_fields=["wallet_balance"])

        return WalletTransaction.objects.create(
            user=user,
            order=order,
            tx_type=WalletTransaction.TxType.REFUND,
            amount=refund_amount,
            balance_after=user.wallet_balance,
            reference=reference,
            status=WalletTransaction.Status.COMPLETED,
            note=note,
        )