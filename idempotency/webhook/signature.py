import hashlib
import hmac

from django.conf import settings


def sign(body: bytes) -> str:
    return hmac.new(settings.WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()


def is_valid(body: bytes, signature: str) -> bool:
    # compare_digest tarda lo mismo acierte o no: con == se podría adivinar la firma midiendo tiempos
    return hmac.compare_digest(sign(body).encode(), signature.encode())
