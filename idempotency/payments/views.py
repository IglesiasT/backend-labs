from datetime import timedelta

from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.utils import timezone
from rest_framework.decorators import api_view

from . import provider
from .models import Payment
from .serializers import CreatePaymentSerializer
from .services import charge_payment

# Un pending más viejo que esto se considera abandonado (murió el worker o no contestó el proveedor)
PENDING_TIMEOUT = timedelta(minutes=1)


def payment_response(payment, status):
    return JsonResponse(
        {
            "id": payment.id,
            "idempotency_key": str(payment.idempotency_key),
            "amount": str(payment.amount),
            "status": payment.status,
        },
        status=status,
    )


@api_view(["POST"])
def create_payment(request):
    serializer = CreatePaymentSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data

    # 1) Registrar el pago como pending ANTES de cobrar. El UNIQUE decide quién lo crea.
    #    No hago un SELECT antes: tendría la race de check-then-act.
    #    El atomic termina acá: el pending queda commiteado aunque después se caiga el proceso.
    try:
        with transaction.atomic():
            payment = Payment.objects.create(**data)
        status_code = 201
    except IntegrityError:
        # Otra request con la misma key ya lo creó
        payment = Payment.objects.get(
            client_id=data["client_id"], idempotency_key=data["idempotency_key"]
        )
        status_code = 200

        if payment.amount != data["amount"]:
            return JsonResponse({"detail": "esa key ya se usó con otro monto"}, status=422)
        if payment.status == Payment.Status.PAID:
            return payment_response(payment, 200)
        if payment.created_at > timezone.now() - PENDING_TIMEOUT:
            return JsonResponse({"detail": "in progress"}, status=409)
        # pending viejo: sigo y lo retomo, con la misma key hacia el proveedor

    # 2) Cobrar y marcar paid, fuera de toda transacción
    try:
        charge_payment(payment)
    except provider.ProviderTimeout:
        # No sé si cobró: queda pending y se resuelve reintentando, por webhook o reconciliando
        return payment_response(payment, 202)
    return payment_response(payment, status_code)


@api_view(["POST"])
def create_payment_naive(request):
    """Versión con el bug, para la demo: consulta si existe, cobra sin key y después guarda."""
    serializer = CreatePaymentSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data

    payment = Payment.objects.filter(
        client_id=data["client_id"], idempotency_key=data["idempotency_key"]
    ).first()
    if payment:
        return payment_response(payment, 200)

    provider.charge(data["amount"])
    # El UNIQUE evita la fila duplicada, pero llega tarde: ya se cobró
    payment = Payment.objects.create(**data, status=Payment.Status.PAID)
    return payment_response(payment, 201)
