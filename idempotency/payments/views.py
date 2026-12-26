from django.db import IntegrityError
from django.http import JsonResponse
from rest_framework.decorators import api_view
from .models import Payment


@api_view(["POST"])
def create_payment(request):
    idempotency_key = request.data["idempotency_key"]

    # El UNIQUE de idempotency_key decide quién crea el pago.
    # No hago un SELECT antes: tendría la race de check-then-act.
    try:
        payment = Payment.objects.create(
            idempotency_key=idempotency_key,
            amount=request.data["amount"],
            status="paid",
        )
        status_code = 201
    except IntegrityError:
        # Otra request con la misma key ya lo creó: devuelvo ese pago
        payment = Payment.objects.get(idempotency_key=idempotency_key)
        status_code = 200

    return JsonResponse(
        {
            "id": payment.id,
            "idempotency_key": str(payment.idempotency_key),
            "amount": str(payment.amount),
            "status": payment.status,
        },
        status=status_code,
    )
