from accounts.models import Account
from django.db import transaction
from django.db.models import F

MAX_ATTEMPTS = 3


class ConcurrentUpdateError(Exception):
    """No se pudo guardar porque otros modificaron la cuenta en todos los intentos."""


@transaction.atomic
def withdraw(account_id, amount, after_read=lambda: None):
    """
    Retira `amount` de la cuenta. Devuelve True si salió, False si no alcanza el saldo.

    Versión ingenua, a propósito:
      1. leer la cuenta con get()
      2. llamar a after_read()  <- el comando `race` lo usa para forzar la carrera
      3. si el saldo no alcanza, devolver False
      4. restar en Python, guardar con save() y devolver True
    """
    
    account = Account.objects.select_for_update().get(pk=account_id)
    after_read()
    
    if account.balance < amount:
      return False
    
    account.balance -= amount
    account.save()
    return True


def withdraw_optimistic(account_id, amount, after_read=lambda: None):
    """
    Igual que withdraw, pero con lock optimista: sin select_for_update y sin save().

    Devuelve True si salió, False si no alcanza el saldo.
    Lanza ConcurrentUpdateError si perdió la carrera MAX_ATTEMPTS veces seguidas.
    """
    for _ in range(MAX_ATTEMPTS):
        # Cada vuelta es el intento completo: releer, volver a chequear y guardar
        account = Account.objects.get(pk=account_id)  # No se lockea, solo se lee
        after_read()

        if account.balance < amount:
            return False

        # Chequeo de versión y escritura en el mismo UPDATE: no queda hueco en el medio
        updated = Account.objects.filter(pk=account_id, version=account.version).update(
            balance=account.balance - amount,
            version=account.version + 1,
        )
        if updated:
            return True
        # 0 filas: otra sesión cambió la cuenta y no se guardó nada. Otra vuelta.

    raise ConcurrentUpdateError(f"Cuenta {account_id}: {MAX_ATTEMPTS} intentos sin poder guardar")


def withdraw_single_update(account_id, amount, after_read=lambda: None):
    """
    Retiro en un solo UPDATE: sin version, sin select_for_update y sin leer antes.

    Devuelve True si salió, False si no alcanza el saldo (o la cuenta no existe).
    """
    after_read()  # Acá no hay lectura: solo simula el trabajo previo en `bench`

    # F("balance") es la columna, no un valor de Python: la resta y el chequeo los hace Postgres
    updated = Account.objects.filter(pk=account_id, balance__gte=amount).update(
        balance=F("balance") - amount
    )
    return updated == 1
