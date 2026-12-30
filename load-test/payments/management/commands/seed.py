from django.core.management.base import BaseCommand
from django.db import connection, transaction

MERCHANTS = 500
CUSTOMERS = 50_000
PAYMENTS = 1_000_000

# Se genera todo dentro de Postgres: insertar un millón de filas desde Python tardaría mucho más.
STATEMENTS = [
    "TRUNCATE payments_refund, payments_payment, payments_customer, payments_merchant RESTART IDENTITY",
    # Semilla fija: todas las corridas usan los mismos datos.
    "SELECT setseed(0.42)",
    f"INSERT INTO payments_merchant (name) SELECT 'Comercio ' || n FROM generate_series(1, {MERCHANTS}) n",
    f"INSERT INTO payments_customer (name) SELECT 'Cliente ' || n FROM generate_series(1, {CUSTOMERS}) n",
    # El comercio 1 concentra el 30% de los pagos; el resto se reparte entre los demás.
    f"""
    INSERT INTO payments_payment (merchant_id, customer_id, amount, created_at)
    SELECT CASE WHEN random() < 0.3 THEN 1 ELSE 2 + floor(random() * {MERCHANTS - 1})::int END,
           1 + floor(random() * {CUSTOMERS})::int,
           (100 + random() * 50000)::numeric(10, 2),
           timestamptz '2026-01-01 00:00+00' + random() * interval '365 days'
    FROM generate_series(1, {PAYMENTS})
    """,
    # Se devuelve la mitad de uno de cada diez pagos.
    """
    INSERT INTO payments_refund (payment_id, amount)
    SELECT id, (amount / 2)::numeric(10, 2) FROM payments_payment WHERE id % 10 = 0
    """,
]


class Command(BaseCommand):
    help = "Carga los datos del lab (borra los que hubiera)"

    def handle(self, *args, **options):
        with connection.cursor() as cursor:
            with transaction.atomic():
                for statement in STATEMENTS:
                    cursor.execute(statement)
            # Actualiza las estadísticas que usa el planner. VACUUM no puede correr en una transacción.
            cursor.execute("VACUUM ANALYZE")
        self.stdout.write(f"{MERCHANTS} comercios, {CUSTOMERS} clientes y {PAYMENTS} pagos cargados")
