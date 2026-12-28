import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from django.core.management.base import BaseCommand

from webhook.signature import sign


class Command(BaseCommand):
    help = "Hace de proveedor: manda un webhook firmado al server local (runserver)"

    def add_arguments(self, parser):
        parser.add_argument("--event", required=True)
        parser.add_argument("--payment", type=int, required=True)
        parser.add_argument("--url", default="http://localhost:8000/webhooks/pago")

    def handle(self, *args, event, payment, url, **options):
        body = json.dumps(
            {"event_id": event, "payment_id": payment, "status": "approved"}
        ).encode()
        request = Request(
            url, data=body, headers={"Content-Type": "application/json", "X-Signature": sign(body)}
        )
        try:
            with urlopen(request) as response:
                self.stdout.write(f"{response.status} {response.read().decode()}")
        except HTTPError as error:  # urllib trata los 4xx y 5xx como excepción
            self.stdout.write(f"{error.code} {error.read().decode()}")
