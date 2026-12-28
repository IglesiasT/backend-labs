from django.db import models


class Account(models.Model):
    balance = models.DecimalField(max_digits=10, decimal_places=2)
    version = models.PositiveIntegerField(default=1)
