"""Proveedor de pagos simulado (lo que sería MercadoPago o Stripe)."""

import time

from .models import ProviderCharge

LATENCY = 0.2


class ProviderTimeout(Exception):
    """No hubo respuesta: el proveedor pudo haber cobrado o no."""


def charge(amount, idempotency_key=None):
    """Cobra. Si recibe una key que ya usó, no vuelve a cobrar."""
    time.sleep(LATENCY)
    if idempotency_key is None:
        return ProviderCharge.objects.create(amount=amount)
    provider_charge, _ = ProviderCharge.objects.get_or_create(
        idempotency_key=idempotency_key, defaults={"amount": amount}
    )
    return provider_charge
