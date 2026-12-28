from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from . import provider
from .models import Payment, ProviderCharge

real_charge = provider.charge


def charge_and_lose_response(*args, **kwargs):
    """El proveedor cobra, pero la respuesta no llega: el caso difícil."""
    real_charge(*args, **kwargs)
    raise provider.ProviderTimeout


@patch("payments.provider.LATENCY", 0)
class CreatePaymentTests(TestCase):
    def setUp(self):
        self.body = {"client_id": "a", "idempotency_key": str(uuid4()), "amount": "100.00"}

    def post(self, **changes):
        return self.client.post("/pagos", self.body | changes, content_type="application/json")

    def expire_pending(self):
        Payment.objects.update(created_at=timezone.now() - timedelta(minutes=2))

    def test_retry_returns_same_payment_and_charges_once(self):
        first, second = self.post(), self.post()
        self.assertEqual((first.status_code, second.status_code), (201, 200))
        self.assertEqual(first.json(), second.json())
        self.assertEqual(ProviderCharge.objects.count(), 1)

    def test_same_key_from_other_client_is_another_payment(self):
        self.post()
        self.assertEqual(self.post(client_id="b").status_code, 201)
        self.assertEqual(ProviderCharge.objects.count(), 2)

    def test_same_key_with_other_amount_is_rejected(self):
        self.post()
        self.assertEqual(self.post(amount="50.00").status_code, 422)
        self.assertEqual(ProviderCharge.objects.count(), 1)

    def test_invalid_input_is_400(self):
        self.assertEqual(self.post(idempotency_key="no-es-un-uuid").status_code, 400)
        self.assertEqual(self.post(amount="-1").status_code, 400)

    def test_lost_response_leaves_pending_and_retry_does_not_charge_again(self):
        with patch("payments.provider.charge", charge_and_lose_response):
            self.assertEqual(self.post().status_code, 202)
        self.assertEqual(self.post().status_code, 409)  # pending reciente: en curso

        self.expire_pending()
        retry = self.post()
        self.assertEqual((retry.status_code, retry.json()["status"]), (200, "paid"))
        self.assertEqual(ProviderCharge.objects.count(), 1)

    def test_reconcile_finishes_abandoned_payment_without_charging_again(self):
        with patch("payments.provider.charge", charge_and_lose_response):
            self.post()
        self.expire_pending()
        call_command("reconcile_payments", verbosity=0)
        self.assertEqual(Payment.objects.get().status, "paid")
        self.assertEqual(ProviderCharge.objects.count(), 1)
