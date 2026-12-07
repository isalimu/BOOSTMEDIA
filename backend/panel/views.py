import logging
import os
import re
import uuid
from decimal import Decimal

from django.contrib.auth import authenticate
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from rest_framework import generics, status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .capi import extract_phone_from_note, send_meta_capi_event
from .models import (
    Order,
    Service,
    User,
    WalletTransaction,
    charge_wallet_for_order,
    refund_wallet_for_order,
)
from .payments import AzamPayClient
from .serializers import (
    CreateOrderSerializer,
    OrderSerializer,
    ServiceSerializer,
    WalletTransactionSerializer,
)
from .services import SMMProviderClient

logger = logging.getLogger(__name__)


def _get_client_ip(request) -> str | None:
    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def _generate_unique_username(email: str) -> str:
    base = re.sub(r"[^a-zA-Z0-9_]", "_", (email.split("@")[0] or "user").lower()).strip("_")
    base = (base or "user")[:20]
    candidate = base
    counter = 1
    while User.objects.filter(username=candidate).exists():
        candidate = f"{base[:16]}_{counter}"
        counter += 1
    return candidate


def _build_auth_response(
    user,
    is_new_user: bool = False,
    meta_event_id: str | None = None,
    http_status=status.HTTP_200_OK,
):
    refresh = RefreshToken.for_user(user)
    resolved_full_name = f"{user.first_name} {user.last_name}".strip()
    return Response(
        {
            "access": str(refresh.access_token),
            "refresh": str(refresh),
            "is_new_user": is_new_user,
            "meta_event_id": meta_event_id,
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "full_name": resolved_full_name,
                "phone": getattr(user, "phone", "") or "",
                "wallet_balance": str(user.wallet_balance),
            },
        },
        status=http_status,
    )


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def register_user(request):
    raw_username = str(request.data.get("username") or "").strip()
    email = str(request.data.get("email") or "").strip().lower()
    phone = str(request.data.get("phone") or "").strip()
    password = str(request.data.get("password") or "")

    if not raw_username:
        return Response({"detail": "Username inahitajika."}, status=status.HTTP_400_BAD_REQUEST)
    if len(password) < 6:
        return Response({"detail": "Password iwe na herufi angalau 6."}, status=status.HTTP_400_BAD_REQUEST)

    if User.objects.filter(username__iexact=raw_username).exists():
        return Response(
            {"detail": "Username tayari inatumika. Chagua nyingine."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if email and User.objects.filter(email__iexact=email).exists():
        return Response(
            {"detail": "Email tayari imesajiliwa. Tumia Ingia (Sign In)."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    with transaction.atomic():
        user = User.objects.create_user(
            username=raw_username,
            email=email,
            password=password,
        )
        if phone and hasattr(user, "phone"):
            user.phone = phone
            user.save(update_fields=["phone"])

    registration_event_id = f"reg_{user.id}"
    send_meta_capi_event(
        event_name="CompleteRegistration",
        event_id=registration_event_id,
        email=user.email or None,
        phone=getattr(user, "phone", None) or phone or None,
        client_ip=_get_client_ip(request),
        user_agent=request.META.get("HTTP_USER_AGENT"),
        fbp=request.COOKIES.get("_fbp"),
        fbc=request.COOKIES.get("_fbc"),
    )

    return _build_auth_response(
        user=user,
        is_new_user=True,
        meta_event_id=registration_event_id,
        http_status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def credential_login(request):
    identifier = str(request.data.get("username") or request.data.get("email") or "").strip()
    password = str(request.data.get("password") or "")

    if not identifier or not password:
        return Response(
            {"detail": "Weka username/email na password."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = None
    if "@" in identifier:
        matched = User.objects.filter(email__iexact=identifier).first()
        if matched:
            user = authenticate(request, username=matched.username, password=password)
    else:
        matched = User.objects.filter(username__iexact=identifier).first()
        lookup_username = matched.username if matched else identifier
        user = authenticate(request, username=lookup_username, password=password)

    if user is None:
        return Response(
            {"detail": "Username/email au password si sahihi."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    if not user.is_active:
        return Response({"detail": "Akaunti hii imefungwa."}, status=status.HTTP_403_FORBIDDEN)

    return _build_auth_response(
        user=user,
        is_new_user=False,
        meta_event_id=None,
        http_status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def google_login(request):
    credential = str(request.data.get("credential") or request.data.get("id_token") or "").strip()
    if not credential:
        return Response({"detail": "Google credential inahitajika."}, status=status.HTTP_400_BAD_REQUEST)

    google_client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    if not google_client_id:
        return Response(
            {"detail": "GOOGLE_CLIENT_ID haijawekwa kwenye server."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    try:
        idinfo = google_id_token.verify_oauth2_token(
            credential,
            google_requests.Request(),
            audience=google_client_id,
        )
    except Exception as exc:
        logger.warning("Invalid Google ID token: %s", exc)
        return Response(
            {"detail": "Token ya Google si sahihi au imeisha muda."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    issuer = str(idinfo.get("iss") or "").strip()
    if issuer not in {"accounts.google.com", "https://accounts.google.com"}:
        return Response(
            {"detail": "Issuer ya token ya Google si sahihi."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    email = str(idinfo.get("email") or "").strip().lower()
    email_verified = bool(idinfo.get("email_verified", False))
    if not email or not email_verified:
        return Response(
            {"detail": "Akaunti ya Google lazima iwe na barua pepe iliyothibitishwa."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    full_name = str(idinfo.get("name") or "").strip()
    name_parts = full_name.split(" ", 1) if full_name else []
    first_name = name_parts[0][:150] if name_parts else ""
    last_name = name_parts[1][:150] if len(name_parts) > 1 else ""

    is_new_user = False
    with transaction.atomic():
        user = User.objects.select_for_update().filter(email__iexact=email).first()
        if user is None:
            username = _generate_unique_username(email)
            user = User.objects.create_user(
                username=username,
                email=email,
                first_name=first_name,
                last_name=last_name,
            )
            user.set_unusable_password()
            user.save(update_fields=["password"])
            is_new_user = True
        else:
            updated_fields = []
            if first_name and not user.first_name:
                user.first_name = first_name
                updated_fields.append("first_name")
            if last_name and not user.last_name:
                user.last_name = last_name
                updated_fields.append("last_name")
            if updated_fields:
                user.save(update_fields=updated_fields)

    registration_event_id = None
    if is_new_user:
        registration_event_id = f"reg_{user.id}"
        send_meta_capi_event(
            event_name="CompleteRegistration",
            event_id=registration_event_id,
            email=user.email,
            phone=getattr(user, "phone", None),
            client_ip=_get_client_ip(request),
            user_agent=request.META.get("HTTP_USER_AGENT"),
            fbp=request.COOKIES.get("_fbp"),
            fbc=request.COOKIES.get("_fbc"),
        )

    return _build_auth_response(
        user=user,
        is_new_user=is_new_user,
        meta_event_id=registration_event_id,
        http_status=status.HTTP_200_OK,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def current_user_profile(request):
    full_name = f"{request.user.first_name} {request.user.last_name}".strip()
    return Response(
        {
            "id": request.user.id,
            "username": request.user.username,
            "email": request.user.email,
            "full_name": full_name,
            "phone": getattr(request.user, "phone", "") or "",
            "wallet_balance": str(request.user.wallet_balance),
        },
        status=status.HTTP_200_OK,
    )


class ServiceListView(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = ServiceSerializer

    def get_queryset(self):
        qs = Service.objects.filter(is_active=True, provider__is_active=True).select_related("provider")
        category = self.request.query_params.get("category")
        if category:
            qs = qs.filter(category__iexact=category)
        return qs.order_by("category", "id")


class CreateOrderView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = CreateOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        service = get_object_or_404(
            Service.objects.select_related("provider"),
            pk=serializer.validated_data["service_id"],
            is_active=True,
            provider__is_active=True,
        )
        link = serializer.validated_data["link"]
        quantity = serializer.validated_data["quantity"]

        try:
            charge_amount = service.calculate_charge(quantity)
        except DjangoValidationError as exc:
            return Response({"detail": "; ".join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)

        tx_ref = f"ORD-{uuid.uuid4().hex[:14].upper()}"

        try:
            charge_wallet_for_order(
                user_id=request.user.id,
                amount=charge_amount,
                reference=tx_ref,
                note=f"Order service #{service.id} ({quantity})"[:250],
            )
        except DjangoValidationError as exc:
            return Response({"detail": "; ".join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)

        order = Order.objects.create(
            user=request.user,
            service=service,
            link=link,
            quantity=quantity,
            charge_amount=charge_amount,
            remains=quantity,
            status=Order.Status.PENDING,
        )

        try:
            client = SMMProviderClient(service.provider)
            provider_res = client.place_order(
                service_id=service.provider_service_id,
                link=link,
                quantity=quantity,
            )
            provider_order_id = provider_res.get("order")
            if not provider_order_id:
                raise RuntimeError(provider_res.get("error") or "Provider hakurudisha order ID.")

            order.provider_order_id = str(provider_order_id)
            order.status = Order.Status.IN_PROGRESS
            order.save(update_fields=["provider_order_id", "status", "updated_at"])
        except Exception as exc:
            logger.exception("Failed placing order #%s with provider: %s", order.id, exc)
            order.status = Order.Status.CANCELED
            order.save(update_fields=["status", "updated_at"])
            refund_note = f"Auto-refund: provider error on Order #{order.id} ({exc})"[:250]
            refund_wallet_for_order(
                order=order,
                refund_amount=charge_amount,
                reference=f"REF-{order.id}-{uuid.uuid4().hex[:8].upper()}",
                note=refund_note,
            )
            request.user.refresh_from_db(fields=["wallet_balance"])
            short_exc = str(exc)[:180]
            return Response(
                {
                    "detail": f"Oda haikuweza kutumwa kwa provider ({short_exc}) na salio limerudishwa kwenye wallet.",
                    "wallet_balance": str(request.user.wallet_balance),
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

        request.user.refresh_from_db(fields=["wallet_balance"])
        return Response(
            {
                "order": OrderSerializer(order).data,
                "wallet_balance": str(request.user.wallet_balance),
            },
            status=status.HTTP_201_CREATED,
        )


class OrderListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = OrderSerializer

    def get_queryset(self):
        return Order.objects.filter(user=self.request.user).select_related("service").order_by("-created_at")


class WalletHistoryView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = WalletTransactionSerializer

    def get_queryset(self):
        return WalletTransaction.objects.filter(user=self.request.user).order_by("-created_at")


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def initiate_wallet_deposit(request):
    try:
        amount = Decimal(str(request.data.get("amount", "0"))).quantize(Decimal("0.01"))
    except Exception:
        return Response({"detail": "Kiasi si sahihi."}, status=status.HTTP_400_BAD_REQUEST)

    phone = str(request.data.get("phone_number", "")).strip()
    provider = str(request.data.get("provider", "Tigo")).strip()

    if amount < Decimal("100.00"):
        return Response({"detail": "Kiasi cha chini ni TZS 100."}, status=status.HTTP_400_BAD_REQUEST)
    if not phone:
        return Response({"detail": "Namba ya simu inahitajika."}, status=status.HTTP_400_BAD_REQUEST)

    try:
        normalized_provider = AzamPayClient._normalize_provider(provider)
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    reference = f"BOOST-{uuid.uuid4().hex[:14].upper()}"

    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=request.user.pk)
        tx = WalletTransaction.objects.create(
            user=user,
            tx_type=WalletTransaction.TxType.DEPOSIT,
            amount=amount,
            balance_after=user.wallet_balance,
            reference=reference,
            status=WalletTransaction.Status.PENDING,
            note=f"AzamPay {normalized_provider} ({phone})"[:250],
        )

    try:
        client = AzamPayClient()
        gateway_res = client.initiate_mno_checkout(
            account_number=phone,
            amount=amount,
            external_id=reference,
            provider=normalized_provider,
        )
    except Exception as exc:
        logger.exception("AzamPay deposit initiation failed for ref %s: %s", reference, exc)
        tx.status = WalletTransaction.Status.FAILED
        tx.save(update_fields=["status"])
        return Response(
            {"detail": f"Imeshindikana kuanzisha USSD Push: {str(exc)[:180]}"},
            status=status.HTTP_502_BAD_GATEWAY,
        )

    return Response(
        {
            "reference": reference,
            "status": tx.status,
            "gateway_response": gateway_res,
        },
        status=status.HTTP_200_OK,
    )


@csrf_exempt
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def azampay_webhook(request):
    expected_secret = os.getenv("AZAMPAY_WEBHOOK_SECRET", "").strip()
    if expected_secret:
        provided_secret = (
            request.headers.get("X-Azampay-Secret", "").strip()
            or request.query_params.get("secret", "").strip()
        )
        if provided_secret != expected_secret:
            return Response({"detail": "Unauthorized webhook"}, status=status.HTTP_401_UNAUTHORIZED)

    payload = request.data or {}
    reference = str(
        payload.get("utilityref")
        or payload.get("externalId")
        or payload.get("reference")
        or ""
    ).strip()
    tx_status = str(payload.get("transactionstatus") or payload.get("status") or "").strip().lower()

    if not reference:
        return Response({"detail": "Missing reference"}, status=status.HTTP_400_BAD_REQUEST)

    if tx_status not in {"success", "completed", "approved"}:
        return Response({"detail": "Ignored non-success status"}, status=status.HTTP_200_OK)

    purchase_payload = None
    with transaction.atomic():
        try:
            tx = WalletTransaction.objects.select_for_update().get(
                reference=reference,
                tx_type=WalletTransaction.TxType.DEPOSIT,
            )
        except WalletTransaction.DoesNotExist:
            return Response({"detail": "Transaction not found"}, status=status.HTTP_404_NOT_FOUND)

        if tx.status == WalletTransaction.Status.COMPLETED:
            return Response({"detail": "Already credited"}, status=status.HTTP_200_OK)

        user = User.objects.select_for_update().get(pk=tx.user_id)
        user.wallet_balance = (user.wallet_balance + tx.amount).quantize(Decimal("0.01"))
        user.save(update_fields=["wallet_balance"])

        tx.balance_after = user.wallet_balance
        tx.status = WalletTransaction.Status.COMPLETED
        tx.save(update_fields=["balance_after", "status"])

        purchase_payload = {
            "event_id": f"pay_{tx.reference}",
            "email": user.email,
            "phone": getattr(user, "phone", None) or extract_phone_from_note(tx.note),
            "value": tx.amount,
        }

    if purchase_payload:
        send_meta_capi_event(
            event_name="Purchase",
            event_id=purchase_payload["event_id"],
            email=purchase_payload["email"],
            phone=purchase_payload["phone"],
            value=purchase_payload["value"],
            currency="TZS",
        )

    return Response({"detail": "Wallet credited successfully"}, status=status.HTTP_200_OK)