import logging
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from django.core.management.base import BaseCommand
from django.db import connection
from django.test import Client

from payments.models import ProviderCharge

WORKERS = 5


class Command(BaseCommand):
    help = "Manda el mismo pago 5 veces a la vez y cuenta cuántas veces cobró el proveedor"

    def handle(self, *args, **options):
        logging.disable(logging.CRITICAL)  # sin los tracebacks de los 500, que acá son esperados
        for path in ("/pagos-ingenuo", "/pagos"):
            body = {"client_id": "tienda-1", "idempotency_key": str(uuid4()), "amount": "100.00"}
            before = ProviderCharge.objects.count()
            statuses = self.race(path, body)
            charges = ProviderCharge.objects.count() - before

            summary = ", ".join(f"{n} x {code}" for code, n in sorted(Counter(statuses).items()))
            self.stdout.write(f"POST {path}, {WORKERS} veces la misma key")
            self.stdout.write(f"  Respuestas:           {summary}")
            self.stdout.write(f"  Cobros del proveedor: {charges}")
            self.stdout.write(f"  Reintento posterior:  {self.post(path, body)}\n\n")

    def race(self, path, body):
        start = Barrier(WORKERS)

        def worker(_):
            # Cada thread tiene su propia conexión a Postgres, como dos requests distintas.
            try:
                connection.ensure_connection()
                start.wait(timeout=10)
                return self.post(path, body)
            finally:
                connection.close()

        with ThreadPoolExecutor(WORKERS) as pool:
            return list(pool.map(worker, range(WORKERS)))

    def post(self, path, body):
        # raise_request_exception=False: un error de la vista vuelve como 500, igual que en un server
        client = Client(raise_request_exception=False, SERVER_NAME="localhost")
        return client.post(path, body, content_type="application/json").status_code
