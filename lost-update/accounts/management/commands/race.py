from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier, BrokenBarrierError, Event

from django.core.management.base import BaseCommand
from django.db import connection

from accounts.models import Account
from accounts.services import withdraw, withdraw_optimistic

INITIAL = Decimal("100")
AMOUNT_A = Decimal("80")
AMOUNT_B = Decimal("50")
WORKERS = 2


class Command(BaseCommand):
    help = "Lanza dos retiros a la vez (A de $80 y B de $50) sobre una cuenta con $100"

    def add_arguments(self, parser):
        parser.add_argument("--runs", type=int, default=1, help="cuántas veces repetir la carrera")
        parser.add_argument(
            "--no-barrier",
            action="store_true",
            help="no forzar la carrera: que los threads se crucen solos, o no",
        )
        parser.add_argument(
            "--optimistic",
            action="store_true",
            help="usar withdraw_optimistic en vez de withdraw",
        )
        parser.add_argument("--b", type=Decimal, default=AMOUNT_B, help="monto del retiro B")

    def handle(self, *args, runs, no_barrier, optimistic, b, **options):
        amounts = {"A": AMOUNT_A, "B": b}
        withdraw_fn = withdraw_optimistic if optimistic else withdraw
        lost_runs = 0
        for _ in range(runs):
            results, balance = self.race(withdraw_fn, amounts, force=not no_barrier)
            # Lo que debería quedar según los retiros que dijeron "salió bien"
            expected = INITIAL - sum(amounts[name] for name, ok in results.items() if ok)
            lost_runs += balance != expected
            if runs == 1:
                for name, ok in results.items():
                    self.stdout.write(f"Retiro {name} (${amounts[name]}): {'OK' if ok else 'rechazado'}")
                self.stdout.write(f"Saldo final:    ${balance}")
                self.stdout.write(f"Saldo esperado: ${expected}")
        self.stdout.write(f"Corridas con plata perdida: {lost_runs}/{runs}")

    def race(self, withdraw_fn, amounts, force):
        account = Account.objects.create(balance=INITIAL)
        start = Barrier(WORKERS)
        raced = Event()
        both_read = Barrier(WORKERS, action=raced.set)

        def after_read():
            # Solo fuerzo el cruce en la primera lectura: un reintento no tiene a quién esperar.
            if not force or raced.is_set():
                return
            try:
                both_read.wait(timeout=2)
            except BrokenBarrierError:
                # El otro thread no llegó a leer (por ejemplo, está esperando un lock): sigo.
                pass

        def worker(amount):
            # Cada thread tiene su propia conexión a Postgres, como dos requests distintas.
            try:
                connection.ensure_connection()
                start.wait(timeout=10)
                return withdraw_fn(account.pk, amount, after_read)
            finally:
                connection.close()

        with ThreadPoolExecutor(WORKERS) as pool:
            futures = {name: pool.submit(worker, amount) for name, amount in amounts.items()}
            results = {name: f.result() for name, f in futures.items()}

        account.refresh_from_db()
        balance = account.balance
        account.delete()
        return results, balance
