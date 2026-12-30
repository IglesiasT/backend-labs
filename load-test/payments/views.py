from django.http import JsonResponse

from .services import list_payments


def merchant_payments(request, merchant_id):
    return JsonResponse({"payments": list_payments(merchant_id)})
