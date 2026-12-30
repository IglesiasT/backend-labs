from collections import defaultdict
from time import perf_counter

from django.core.management.base import BaseCommand
from django.db import connection

from payments.services import list_payments


class Command(BaseCommand):
    help = "Muestra qué queries hace el listado de un comercio, agrupadas por SQL"

    def add_arguments(self, parser):
        parser.add_argument("--merchant", type=int, default=1)

    def handle(self, *args, **options):
        timings = defaultdict(list)

        def record(execute, sql, params, many, context):
            start = perf_counter()
            try:
                return execute(sql, params, many, context)
            finally:
                timings[sql].append((perf_counter() - start) * 1000)

        connection.ensure_connection()
        with connection.execute_wrapper(record):
            list_payments(options["merchant"])

        for sql, times in timings.items():
            self.stdout.write(f"{len(times)} vez/veces, {sum(times):.1f} ms en total")
            self.stdout.write(f"  {sql}\n\n")
        self.stdout.write(f"Total: {sum(map(len, timings.values()))} queries")
