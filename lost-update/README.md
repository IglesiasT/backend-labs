# Lab 2: lost update

## El problema

Una cuenta tiene **$100**. Llegan **dos retiros al mismo tiempo: A de $80 y B de $50**. Solo uno debería salir bien, porque la plata no alcanza para los dos (80 + 50 = 130).

Con el código ingenuo pasa esto:

| Momento | Retiro A | Retiro B | Saldo en la base |
|---|---|---|---|
| 1 | lee $100 | | $100 |
| 2 | | lee $100 | $100 |
| 3 | 100 alcanza, guarda 100 - 80 = $20 | | $20 |
| 4 | | 100 alcanza, guarda 100 - 50 = $50 | $50 |

Los dos dicen "salió bien". Se entregaron **$130** y la base solo registra $50 menos: la escritura de B pisó la de A, y el retiro de $80 desapareció. Eso es un *lost update*.

Si A guarda último pasa al revés: queda $20 y el que desaparece es el retiro de $50.

El error está en decidir y calcular con un saldo leído antes, que ya puede estar viejo al momento de guardar.

## Dónde mirar en el código

- `accounts/services.py`: `withdraw`, **lo único que se modifica** en los pasos 1 a 3.
- `accounts/management/commands/race.py`: lanza los dos retiros en dos threads, cada uno con su conexión, como si fueran dos requests.
- `after_read()`: el punto entre leer y guardar. `race` lo usa para que ninguno guarde hasta que los dos hayan leído, y así el bug sale siempre.

## Cómo correrlo

```
python manage.py create_db
python manage.py migrate
python manage.py race
```

`race` compara el saldo final con el esperado (100 menos los retiros que dijeron "salió bien"). Si no coinciden, se perdió plata.

## Pasos

### Paso 1: reproducir el bug

`withdraw` como está ahora: leer con `get()`, chequear, restar y `save()`.

Se espera: A y B dan OK, y el saldo esperado es $-30. El saldo final es $50 o $20, según cuál guarde último.

**Mi resultado:** guardó último B, así que se perdió el retiro de $80.

```
Retiro A ($80): OK
Retiro B ($50): OK
Saldo final:    $50.00
Saldo esperado: $-30
Corridas con plata perdida: 1/1
```

### Paso 2: probar solo con `atomic`

Agregar `@transaction.atomic` arriba de `withdraw` (`from django.db import transaction`), sin tocar nada más.

Se espera: **lo mismo que en el paso 1**. Sigue perdiendo plata; el porqué está en "Conclusiones".

**Mi resultado:** _(pegar la salida)_

### Paso 3: lock pesimista

Dejar el `@transaction.atomic` y cambiar solo la lectura:

```python
account = Account.objects.select_for_update().get(pk=account_id)
```

El primero que lee bloquea la fila. El otro queda esperando en esa misma línea hasta que el primero hace commit.

Se espera: un retiro OK, el otro rechazado y ninguna corrida con plata perdida. Queda $20 si ganó A o $50 si ganó B. Tarda unos 2 segundos: el que espera el lock no llega a `after_read()`, y el otro lo aguarda ahí hasta que vence el tiempo. Es un efecto de la prueba, no del lock.

**Mi resultado:** _(pegar la salida)_

Para contestar:
1. Cuando se libera el lock, ¿qué saldo lee el segundo retiro y qué devuelve `withdraw`?
2. ¿Por qué `select_for_update()` tiene que estar dentro de `atomic()`?

### Paso 4: lock optimista

Resolverlo sin bloquear la lectura, con una columna `version` en `Account`.

Para pensar antes de escribirlo: ¿cómo queda el `UPDATE` y cómo se entera el segundo retiro de que perdió?

### Paso 5: medir y comparar

`python manage.py race --runs 200 --no-barrier` con cada versión: repite la carrera sin forzar el cruce.

## Conclusiones

### Por qué `atomic()` solo no alcanza

Acá no se cae nadie: los dos retiros terminan bien y hacen commit. Son dos propiedades distintas:

- **Atomicidad:** si algo falla a mitad de camino, se deshace todo. Es lo que da `atomic()`.
- **Aislamiento:** qué ve una transacción de lo que hacen las otras al mismo tiempo. Postgres usa por defecto `READ COMMITTED`, que deja que las dos lean $100 antes de que alguna escriba. Después A guarda $20, B guarda $50 y queda el último.

> **Para la entrevista:** "atomic me protege de quedar a medias, no de que otro lea el mismo saldo que yo".

### Pesimista vs optimista: cuándo usar cada uno

_(completar después de los pasos 3 y 4)_
