from . import provider
from .models import Payment


def charge_payment(payment):
    """
    Cobra un pago pending y lo marca paid. Se puede llamar más de una vez sin cobrar dos veces:
    la key del proveedor sale del id del pago, que ya está commiteado, así que siempre es la misma.

    No va dentro de un atomic: el cobro externo no se deshace con un rollback.
    """
    provider.charge(payment.amount, idempotency_key=f"payment-{payment.pk}")
    mark_as_paid(payment.pk)
    payment.refresh_from_db()


def mark_as_paid(payment_id):
    """Solo pasa de pending a paid. Si ya estaba paid, no toca nada."""
    return Payment.objects.filter(pk=payment_id, status=Payment.Status.PENDING).update(
        status=Payment.Status.PAID
    )
