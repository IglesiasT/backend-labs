from accounts.models import Account


def withdraw(account_id, amount, after_read=lambda: None):
    """
    Retira `amount` de la cuenta. Devuelve True si salió, False si no alcanza el saldo.

    Versión ingenua, a propósito:
      1. leer la cuenta con get()
      2. llamar a after_read()  <- el comando `race` lo usa para forzar la carrera
      3. si el saldo no alcanza, devolver False
      4. restar en Python, guardar con save() y devolver True
    """
    
    account = Account.objects.get(pk=account_id)
    after_read()
    
    if account.balance < amount:
      return False
    
    account.balance -= amount
    account.save()
    return True
