from django.core.management.base import BaseCommand
from django.utils import timezone

from payments.models import Payment
from payments.provider import ProviderTimeout
from payments.services import charge_payment
from payments.views import PENDING_TIMEOUT


class Command(BaseCommand):
    help = "Termina los pagos que quedaron pending. En producción correría con Celery Beat"

    def handle(self, *args, **options):
        abandoned = Payment.objects.filter(
            status=Payment.Status.PENDING, created_at__lt=timezone.now() - PENDING_TIMEOUT
        )
        for payment in abandoned:
            try:
                charge_payment(payment)
                self.stdout.write(f"Pago {payment.pk}: {payment.status}")
            except ProviderTimeout:
                self.stdout.write(f"Pago {payment.pk}: sigue pending, el proveedor no contesta")
