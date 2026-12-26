from datetime import timedelta
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.utils import timezone
from rest_framework.decorators import api_view
from .models import WebhookEvent
from .services import apply_payment_update

TIMEOUT = timedelta(minutes=5)

@api_view(["POST"])
def payment_webhook(request):
    event_id = request.data["event_id"]

    # 1) Intento "ganar el derecho a procesar": el UNIQUE decide
    try:
        event = WebhookEvent.objects.create(event_id=event_id, status="in_progress")
    except IntegrityError:
        # 2) Ya existe: ver en qué estado está
        event = WebhookEvent.objects.get(event_id=event_id)

        if event.status == "completed":
            return JsonResponse(event.response, status=200)

        # in_progress: solo lo reclamo si venció (compare-and-swap)
        # reclamarlo significa actualizar el created_at para decir
        # "yo soy el que lo está procesando ahora"
        reclamado = WebhookEvent.objects.filter(
            event_id=event_id,
            status="in_progress",
            created_at__lt=timezone.now() - TIMEOUT,
        ).update(created_at=timezone.now())

        # in_progress pero no vencido: otro worker lo está procesando, 
        # 409 es literal lo que esta pasando, sino el proveedor sigue enviando el mismo evento
        if reclamado == 0:
            return JsonResponse({"detail": "in progress"}, status=409)
        elif reclamado == 1:
            # Probablemente me colgue porque murio el worker que estaba procesando el evento
            pass # seguir y reprocesar

    # 3) Efecto + marcar completed en la MISMA transacción
    with transaction.atomic():
        apply_payment_update(request.data)          # la lógica de negocio
        response = {"detail": "ok"}
        WebhookEvent.objects.filter(event_id=event_id).update(
            status="completed", response=response
        )
    return JsonResponse(response, status=200)