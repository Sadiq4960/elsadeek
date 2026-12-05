"""Paystack checkout and verified payment callbacks.

Only verifies and records merchant payments. It intentionally does not claim to
credit a wallet or fulfil airtime/bills; those require a wallet ledger and a
separate VTpass/vendor integration.
"""
import hashlib
import hmac
import json
import os
import urllib.error
import urllib.request
import uuid
from decimal import Decimal, InvalidOperation

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.decorators import method_decorator
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from django.views.decorators.csrf import csrf_exempt

from .models import Transaction


PAYSTACK_API = "https://api.paystack.co"


def _secret_key():
    key = os.getenv("PAYSTACK_SECRET_KEY", "").strip()
    # Live transactions stay disabled unless explicitly enabled in deployment.
    if key.startswith("sk_live_") and os.getenv("PAYSTACK_LIVE_ENABLED", "").lower() != "true":
        return ""
    if not (key.startswith("sk_test_") or key.startswith("sk_live_")):
        return ""
    return key


def _paystack_request(path, payload=None):
    key = _secret_key()
    if not key:
        raise RuntimeError("Paystack is not configured for this environment.")
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        PAYSTACK_API + path,
        data=data,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST" if data is not None else "GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            result = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise RuntimeError("Could not reach Paystack. Please try again.") from exc
    if not result.get("status"):
        raise RuntimeError("Paystack could not process this payment.")
    return result.get("data") or {}


def _mark_verified_success(reference):
    """Verify server-to-server before recording success; safe for repeated callbacks."""
    data = _paystack_request("/transaction/verify/" + urllib.parse.quote(reference, safe=""))
    tx = Transaction.objects.filter(reference=reference).first()
    if not tx:
        return False
    expected_kobo = int(tx.amount * 100)
    if (data.get("status") != "success"
            or data.get("currency") != "NGN"
            or int(data.get("amount", -1)) != expected_kobo
            or data.get("reference") != reference):
        return False
    with transaction.atomic():
        locked = Transaction.objects.select_for_update().filter(pk=tx.pk).first()
        if not locked or locked.status == "refunded":
            return False
        if locked.status != "success":
            locked.status = "success"
            locked.external_ref = reference
            locked.save(update_fields=["status", "external_ref", "updated_at"])
    return True


class PaystackInitializeView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not _secret_key():
            return Response({"detail": "Paystack test keys are not configured yet."},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        try:
            amount = Decimal(str(request.data.get("amount", "")).strip())
        except (InvalidOperation, AttributeError):
            return Response({"detail": "Enter a valid amount in naira."},
                            status=status.HTTP_400_BAD_REQUEST)
        if not amount.is_finite() or amount < Decimal("50.00") or amount > Decimal("500000.00"):
            return Response({"detail": "Amount must be between ₦50 and ₦500,000."},
                            status=status.HTTP_400_BAD_REQUEST)
        if amount.as_tuple().exponent < -2:
            return Response({"detail": "Amount can have at most two decimal places."},
                            status=status.HTTP_400_BAD_REQUEST)

        email = (request.user.email or "").strip()
        if not email:
            return Response({"detail": "Add an email address to your account before paying."},
                            status=status.HTTP_400_BAD_REQUEST)

        reference = "PAY-" + uuid.uuid4().hex[:16].upper()
        tx = Transaction(
            reference=reference,
            user=request.user,
            service="other",
            network="none",
            amount=amount,
            status="pending",
            description="Paystack payment",
        )
        tx.save()
        callback_url = request.build_absolute_uri(reverse("paystack-return"))
        try:
            result = _paystack_request("/transaction/initialize", {
                "email": email,
                "amount": int(amount * 100),
                "currency": "NGN",
                "reference": reference,
                "callback_url": callback_url,
                "metadata": {"transaction_reference": reference, "user_id": request.user.pk},
            })
        except RuntimeError as exc:
            tx.status = "failed"
            tx.save(update_fields=["status", "updated_at"])
            return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
        if not result.get("authorization_url") or result.get("reference") != reference:
            tx.status = "failed"
            tx.save(update_fields=["status", "updated_at"])
            return Response({"detail": "Paystack returned an invalid checkout response."},
                            status=status.HTTP_502_BAD_GATEWAY)
        return Response({"authorization_url": result["authorization_url"], "reference": reference})


@method_decorator(csrf_exempt, name="dispatch")
class PaystackWebhookView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        key = _secret_key()
        signature = request.headers.get("x-paystack-signature", "")
        expected = hmac.new(key.encode(), request.body, hashlib.sha512).hexdigest() if key else ""
        if not expected or not hmac.compare_digest(signature, expected):
            return Response({"detail": "Invalid signature."}, status=status.HTTP_401_UNAUTHORIZED)
        try:
            event = json.loads(request.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return HttpResponseBadRequest("Invalid JSON")
        if event.get("event") != "charge.success":
            return Response({"received": True})
        reference = (event.get("data") or {}).get("reference", "")
        if not reference or not Transaction.objects.filter(reference=reference).exists():
            return Response({"detail": "Unknown reference."}, status=status.HTTP_404_NOT_FOUND)
        try:
            verified = _mark_verified_success(reference)
        except RuntimeError:
            return Response({"detail": "Verification temporarily unavailable."},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        if not verified:
            return Response({"detail": "Payment verification did not match."},
                            status=status.HTTP_400_BAD_REQUEST)
        return Response({"received": True})


@login_required(login_url="/login/")
def paystack_return(request):
    reference = request.GET.get("reference", "")
    paid = False
    tx = Transaction.objects.filter(reference=reference, user=request.user).first()
    if tx and tx.status != "refunded":
        try:
            paid = _mark_verified_success(reference)
        except RuntimeError:
            paid = False
    return redirect("/profile/?payment=" + ("success" if paid else "pending"))
