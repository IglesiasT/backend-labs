from rest_framework import serializers


class WebhookSerializer(serializers.Serializer):
    event_id = serializers.CharField(max_length=255)
    payment_id = serializers.IntegerField()
    status = serializers.CharField(max_length=20)
