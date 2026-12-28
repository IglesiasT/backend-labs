from decimal import Decimal

from rest_framework import serializers


class CreatePaymentSerializer(serializers.Serializer):
    # En un sistema real, client_id sale de la autenticación y no del body.
    client_id = serializers.CharField(max_length=50)
    idempotency_key = serializers.UUIDField()
    amount = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.01"))
