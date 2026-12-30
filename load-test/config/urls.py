from django.urls import path

from payments.views import merchant_payments

urlpatterns = [
    path("comercios/<int:merchant_id>/pagos", merchant_payments),
]
