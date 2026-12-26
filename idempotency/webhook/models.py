from django.db import models


class WebhookEvent(models.Model):
    # El event es lo que seria la idempotency key
    event_id = models.CharField(max_length=255, unique=True)
    status = models.CharField(max_length=20)
    response = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
