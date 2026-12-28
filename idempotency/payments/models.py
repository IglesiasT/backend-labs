from django.db import models


class Payment(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending"  # registrado, todavía no sabemos si el proveedor cobró
        PAID = "paid"

    client_id = models.CharField(max_length=50)
    idempotency_key = models.UUIDField()
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            # Fundamental el unique. Es por cliente: dos clientes pueden mandar la misma key
            # sin que uno reciba el pago del otro.
            models.UniqueConstraint(
                fields=["client_id", "idempotency_key"], name="unique_key_per_client"
            )
        ]


class ProviderCharge(models.Model):
    """Simula la base del proveedor de pagos. En la vida real está del otro lado de la red."""

    # NULL = cobro sin key. En Postgres los NULL no chocan entre sí en un UNIQUE.
    idempotency_key = models.CharField(max_length=100, unique=True, null=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
