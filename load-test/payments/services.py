from .models import Payment

PAGE_SIZE = 50


def latest_payments(merchant_id):
    """
    Los últimos pagos de un comercio, del más nuevo al más viejo.
    Un queryset es lazy: [:PAGE_SIZE] no trae todo para cortar en Python, sino que Django lo agrega al SQL.
    Python recibe solo 50 filas
    """
    return Payment.objects.filter(merchant_id=merchant_id).order_by("-created_at")[:PAGE_SIZE]


def payment_to_dict(payment):
    return {
        "id": payment.id,
        "customer": payment.customer.name,
        "amount": str(payment.amount),
        "refunded": str(sum(refund.amount for refund in payment.refunds.all())),
        "created_at": payment.created_at.isoformat(),
    }


def list_payments(merchant_id):
    return [payment_to_dict(payment) for payment in latest_payments(merchant_id)]
