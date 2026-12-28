import json
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase
from django.utils import timezone

from payments.models import Payment

from .models import WebhookEvent
from .signature import sign


class PaymentWebhookTests(TestCase):
    def setUp(self):
        self.payment = Payment.objects.create(client_id="a", idempotency_key=uuid4(), amount=100)
        self.data = {"event_id": "evt_1", "payment_id": self.payment.pk, "status": "approved"}

    def post(self, data=None, signature=None):
        body = json.dumps(data or self.data).encode()
        return self.client.post(
            "/webhooks/pago",
            body,
            content_type="application/json",
            headers={"X-Signature": signature or sign(body)},
        )

    def claim_as_other_worker(self, age):
        event = WebhookEvent.objects.create(
            event_id="evt_1", status="in_progress", claim_token=uuid4()
        )
        # created_at es auto_now_add: para envejecerlo hace falta un update
        WebhookEvent.objects.filter(pk=event.pk).update(created_at=timezone.now() - age)

    def test_invalid_signature_is_rejected(self):
        self.assertEqual(self.post(signature="trucha").status_code, 401)
        self.assertEqual(WebhookEvent.objects.count(), 0)

    def test_missing_field_is_400(self):
        self.assertEqual(self.post({"event_id": "evt_1"}).status_code, 400)

    def test_duplicate_event_applies_effect_once(self):
        with patch("webhook.views.apply_payment_update") as effect:
            self.assertEqual([self.post().status_code for _ in range(2)], [200, 200])
        effect.assert_called_once()

    def test_approved_marks_pending_payment_as_paid(self):
        self.post()
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, "paid")

    def test_event_in_progress_is_409(self):
        self.claim_as_other_worker(age=timedelta(0))
        self.assertEqual(self.post().status_code, 409)

    def test_abandoned_event_is_reclaimed(self):
        self.claim_as_other_worker(age=timedelta(minutes=6))
        self.assertEqual(self.post().status_code, 200)

    def test_slow_worker_that_lost_the_claim_rolls_back_its_effect(self):
        def slow_effect(data):
            Payment.objects.filter(pk=data["payment_id"]).update(status="paid")
            # Mientras tanto, otro worker reclama el evento
            WebhookEvent.objects.update(claim_token=uuid4())

        with patch("webhook.views.apply_payment_update", slow_effect):
            self.assertEqual(self.post().status_code, 409)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, "pending")
        self.assertEqual(WebhookEvent.objects.get().status, "in_progress")
