import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from itertools import count
from threading import Barrier

from django.core.management.base import BaseCommand
from django.db import connection

from accounts.models import Account
from accounts.services import (
    ConcurrentUpdateError,
    withdraw,
    withdraw_optimistic,
    withdraw_single_update,
)

WORKERS = 8
REQUESTS = 40  # por worker
INITIAL = Decimal("1000")  # alcanza de sobra: ningún retiro se rechaza por saldo
WORK = 0.005  # 5 ms de "lógica de negocio" antes de guardar
STRATEGIES = (
    ("pesimista", withdraw),
    ("optimista", withdraw_optimistic),
    ("un UPDATE", withdraw_single_update),
)


class Command(BaseCommand):
    help = "Compara las estrategias de retiro: todos sobre la misma cuenta, o cada uno en la suya"

    def handle(self, *args, **options):
        self.stdout.write(f"{WORKERS} workers, {REQUESTS} retiros de $1 cada uno\n\n")
        self.stdout.write(f"{'Escenario':<18}{'Estrategia':<12}{'Tiempo':>8}{'OK':>6}{'Fallidos':>10}{'Intentos':>10}")
        for scenario, n_accounts in (("Misma cuenta", 1), ("Cuentas distintas", WORKERS)):
            for name, fn in STRATEGIES:
                try:
                    elapsed, ok, failed, reads = self.bench(fn, n_accounts)
                except NotImplementedError:
                    self.stdout.write(f"{scenario:<18}{name:<12}  (sin escribir)")
                    continue
                self.stdout.write(f"{scenario:<18}{name:<12}{elapsed:>7.2f}s{ok:>6}{failed:>10}{reads:>10}")

    def bench(self, withdraw_fn, n_accounts):
        accounts = [Account.objects.create(balance=INITIAL) for _ in range(n_accounts)]
        start = Barrier(WORKERS + 1)
        reads = count()

        def after_read():
            next(reads)
            time.sleep(WORK)

        def worker(i):
            ok = 0
            try:
                connection.ensure_connection()
                start.wait(timeout=10)
                for _ in range(REQUESTS):
                    try:
                        ok += withdraw_fn(accounts[i % n_accounts].pk, Decimal("1"), after_read)
                    except ConcurrentUpdateError:
                        pass
                return ok
            finally:
                connection.close()

        with ThreadPoolExecutor(WORKERS) as pool:
            futures = [pool.submit(worker, i) for i in range(WORKERS)]
            start.wait(timeout=10)
            t0 = time.perf_counter()
            ok = sum(f.result() for f in futures)
            elapsed = time.perf_counter() - t0

        # Lo que falta en las cuentas tiene que ser exactamente lo que dijo "salió bien"
        missing = 0
        for account in accounts:
            account.refresh_from_db()
            missing += INITIAL - account.balance
            account.delete()
        assert missing == ok, f"Se perdió plata: salieron {ok} retiros y faltan ${missing}"
        return elapsed, ok, WORKERS * REQUESTS - ok, next(reads)
