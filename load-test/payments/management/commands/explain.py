from django.core.management.base import BaseCommand

from payments.services import latest_payments


class Command(BaseCommand):
    help = "EXPLAIN ANALYZE de la query que busca los pagos de un comercio"

    def add_arguments(self, parser):
        parser.add_argument("--merchant", type=int, default=1)

    def handle(self, *args, **options):
        queryset = latest_payments(options["merchant"])
        self.stdout.write(f"{queryset.query}\n\n")
        self.stdout.write(queryset.explain(analyze=True, buffers=True))
