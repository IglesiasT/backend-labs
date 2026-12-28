from datetime import timedelta
from uuid import uuid4

from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.utils import timezone
from rest_framework.decorators import api_view

from .models import WebhookEvent
from .serializers import WebhookSerializer
from .services import apply_payment_update
from .signature import is_valid

TIMEOUT = timedelta(minutes=5)


class LostClaim(Exception):
    """Otro worker reclamó el evento mientras yo lo procesaba."""


@api_view(["POST"])
def payment_webhook(request):
    # 0) Que venga del proveedor. Se firma el body crudo, tal como llegó.
    if not is_valid(request.body, request.headers.get("X-Signature", "")):
        return JsonResponse({"detail": "firma inválida"}, status=401)

    serializer = WebhookSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    event_id = data["event_id"]
    my_token = uuid4()

    # 1) Intento "ganar el derecho a procesar": el UNIQUE decide
    try:
        with transaction.atomic():
            WebhookEvent.objects.create(
                event_id=event_id, status="in_progress", claim_token=my_token
            )
    except IntegrityError:
        # 2) Ya existe: ver en qué estado está
        event = WebhookEvent.objects.get(event_id=event_id)

        if event.status == "completed":
            return JsonResponse(event.response, status=200)

        # in_progress: solo lo reclamo si venció (compare-and-swap)
        # reclamarlo significa poner mi marca y actualizar el created_at para decir
        # "yo soy el que lo está procesando ahora"
        reclamado = WebhookEvent.objects.filter(
            event_id=event_id,
            status="in_progress",
            created_at__lt=timezone.now() - TIMEOUT,
        ).update(created_at=timezone.now(), claim_token=my_token)

        # in_progress pero no vencido: otro worker lo está procesando,
        # 409 es literal lo que esta pasando, sino el proveedor sigue enviando el mismo evento
        if reclamado == 0:
            return JsonResponse({"detail": "in progress"}, status=409)
        # reclamado == 1: probablemente murió el worker que lo procesaba. Sigo y reproceso.

    # 3) Efecto + marcar completed en la MISMA transacción
    response = {"detail": "ok"}
    try:
        with transaction.atomic():
            apply_payment_update(data)  # la lógica de negocio
            # Solo lo cierro si sigue siendo mío. Si fui lento y otro lo reclamó, toca 0 filas:
            # la excepción deshace mi efecto y vale solo el del otro.
            cerrado = WebhookEvent.objects.filter(
                event_id=event_id, status="in_progress", claim_token=my_token
            ).update(status="completed", response=response)
            if cerrado == 0:
                raise LostClaim
    except LostClaim:
        return JsonResponse({"detail": "in progress"}, status=409)
    return JsonResponse(response, status=200)
