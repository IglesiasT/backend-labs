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

**Mi resultado:** exactamente la misma salida que en el paso 1. Hacerla atómica no cambia nada.

### Paso 3: lock pesimista

Dejar el `@transaction.atomic` y cambiar solo la lectura:

```python
account = Account.objects.select_for_update().get(pk=account_id)
```

El primero que lee bloquea la fila. El otro queda esperando en esa misma línea hasta que el primero hace commit.

Se espera: un retiro OK, el otro rechazado y ninguna corrida con plata perdida. Queda $20 si ganó A o $50 si ganó B. Tarda unos 2 segundos: el que espera el lock no llega a `after_read()`, y el otro lo aguarda ahí hasta que vence el tiempo. Es un efecto de la prueba, no del lock.

**Mi resultado:** ganó A, B esperó y fue rechazado. No se perdió plata.

```
Retiro A ($80): OK
Retiro B ($50): rechazado
Saldo final:    $20.00
Saldo esperado: $20
Corridas con plata perdida: 0/1
```

Para contestar:
1. Cuando se libera el lock, ¿qué saldo lee el segundo retiro y qué devuelve `withdraw`?
2. ¿Por qué `select_for_update()` tiene que estar dentro de `atomic()`?

### Paso 4: lock optimista

Resolverlo sin bloquear la lectura, con una columna `version` en `Account`.

La idea: A y B leen `balance=100, version=1`. El que guarda lo hace con esta condición:

```sql
UPDATE accounts_account
SET balance = <saldo nuevo>, version = version + 1
WHERE id = <cuenta> AND version = <la version que leí>;
```

Si A llega primero, `version` pasa a 2. El `UPDATE` de B busca `version = 1`, no encuentra nada y toca **0 filas**: así se entera de que leyó un saldo viejo.

¿Y si A hizo el `UPDATE` pero todavía no commiteó? B espera, porque todo `UPDATE` toma el lock de la fila. Cuando A hace commit, Postgres vuelve a evaluar el `WHERE` de B con la fila nueva y da 0 filas igual.

Escribir `withdraw_optimistic` en `accounts/services.py` y correr:

```
python manage.py migrate
python manage.py race --optimistic
```

Se espera: un retiro OK, el otro rechazado y ninguna corrida con plata perdida, sin los 2 segundos de espera del paso 3.

**Mi resultado:** ganó A, B tocó 0 filas y fue rechazado.

```
Retiro A ($80): OK
Retiro B ($50): rechazado
Saldo final:    $20.00
Saldo esperado: $20
Corridas con plata perdida: 0/1
```

**¿Y si B quisiera retirar $10?** Quedan $20, así que la plata alcanza: tocar 0 filas significa "leí un saldo viejo", no "no hay plata". Hay que volver a leer y reintentar la operación completa.

```
python manage.py race --optimistic --b 10
```

Se espera: los dos OK y saldo final $10.

**Mi resultado con reintento:** B perdió la primera vuelta, releyó y salió en la segunda.

```
Retiro A ($80): OK
Retiro B ($10): OK
Saldo final:    $10.00
Saldo esperado: $10
Corridas con plata perdida: 0/1
```

### Paso 5: medir y comparar

```
python manage.py bench
```

Lanza 8 workers con 40 retiros de $1 cada uno, con 5 ms de trabajo entre leer y guardar. Compara las estrategias en dos escenarios: todos sobre **la misma cuenta**, y cada worker en **la suya**.

"Fallidos" son los que agotaron los 3 intentos. "Intentos" muestra el trabajo repetido: 320 es una por retiro, todo lo que pase de ahí son reintentos.

**Mi resultado:** está junto con el del paso 6, en la misma corrida.

### Paso 6: un solo `UPDATE`

Para una cuenta con muchísimos retiros se puede evitar leer antes. La base resta y chequea en la misma sentencia:

```sql
UPDATE accounts_account
SET balance = balance - 50
WHERE id = <cuenta> AND balance >= 50;
```

1 fila: salió. 0 filas: no alcanza el saldo.

En Django es `withdraw_single_update`, en `accounts/services.py`: `F("balance")` hace que reste la base y no Python. Correr `python manage.py bench` para compararlo.

**Mi resultado:**

```
8 workers, 40 retiros de $1 cada uno

Escenario         Estrategia    Tiempo    OK  Fallidos  Intentos
Misma cuenta      pesimista      2.40s   320         0       320
Misma cuenta      optimista      0.98s   115       205       797
Misma cuenta      un UPDATE      0.35s   320         0       320
Cuentas distintas pesimista      0.51s   320         0       320
Cuentas distintas optimista      0.42s   320         0       320
Cuentas distintas un UPDATE      0.32s   320         0       320
```

En la misma cuenta, 205 de los 320 retiros optimistas agotaron los 3 intentos: por eso "termina antes" que el pesimista.

## Conclusiones

### Por qué `atomic()` solo no alcanza

Acá no se cae nadie: los dos retiros terminan bien y hacen commit. Son dos propiedades distintas:

- **Atomicidad:** si algo falla a mitad de camino, se deshace todo. Es lo que da `atomic()`.
- **Aislamiento:** qué ve una transacción de lo que hacen las otras al mismo tiempo. Postgres usa por defecto `READ COMMITTED`, que deja que las dos lean $100 antes de que alguna escriba. Después A guarda $20, B guarda $50 y queda el último.

> **Para la entrevista:** "atomic me protege de quedar a medias, no de que otro lea el mismo saldo que yo".

### Por qué `select_for_update()` necesita `atomic()`

El lock de fila dura **hasta que termina la transacción** (commit o rollback). `atomic()` es lo que mantiene abierta la misma transacción desde la lectura hasta el `save()`.

Sin `atomic()`, Django trabaja en autocommit: cada query es su propia transacción. El lock se soltaría apenas termina el `SELECT`, antes de guardar, y el bug volvería. Por eso Django ni lo permite: tira `TransactionManagementError`.

Cada uno hace una parte: `select_for_update()` toma el lock y `atomic()` define cuánto dura.

> **Para la entrevista:** "el lock vive lo que vive la transacción; sin transacción que abarque leer y escribir, no protege nada".

### Pesimista vs optimista: qué hace cada uno

- **Pesimista** (`select_for_update`): supone que va a haber choque. Primero bloquea, después lee y calcula. El segundo espera **antes de leer**, así que nunca calcula con un saldo viejo.
- **Optimista** (`version`): supone que no va a haber choque. Lee y calcula sin esperar, y recién **al guardar** se fija si el dato quedó viejo. Si quedó viejo, no guarda nada (0 filas).

El cálculo con el saldo viejo puede ocurrir, pero nunca llega a la base: el chequeo de `version` y la escritura van en el mismo `UPDATE`, sin hueco en el medio.

### Que la prueba pase no demuestra que el código esté bien

Mi primera versión optimista hacía `account.save()` después del `update()`. Ese `save()` escribe todas las columnas sin mirar la versión, y volvía a dejar `version` en 1. Si B leyó antes y guarda después de ese `save()`, su `WHERE version = 1` encuentra la fila y pisa a A.

`race` no lo detectó en 600 corridas, porque ese orden es poco probable. En concurrencia hay que razonar los órdenes posibles, no solo correr la prueba.

### Reintentar en el optimista: con tope

Cada reintento es la operación completa: releer, volver a chequear el saldo y hacer el `UPDATE`. Reintentar solo el `UPDATE` guardaría un saldo calculado con datos viejos.

**¿Por qué no `while True`?** No es por cobrar de más: con 0 filas no se guardó nada, y con 1 fila la función termina, así que se descuenta una sola vez. El riesgo es que, con mucha competencia por la misma cuenta, un request pierda una y otra vez y quede ocupando un worker y cargando la base sin límite.

Al agotar los intentos lanza `ConcurrentUpdateError` y no devuelve `False`, porque son cosas distintas: "no te alcanza la plata" es definitivo, "hubo mucha competencia" se puede volver a intentar.

> **Para la entrevista:** "con 0 filas releo y reintento la operación entera, con un máximo de intentos; si se agotan, devuelvo un error que se pueda reintentar".

### Pesimista vs optimista: cuándo usar cada uno

Lo que decide es la **contención**: cuántos compiten por **la misma fila** al mismo tiempo. No es cuánto tráfico total tiene el sistema: un millón de usuarios, cada uno en su cuenta, es contención baja, porque el lock es por fila.

- **Contención baja: optimista.** Casi nunca hay choque, así que casi nunca se reintenta, y nadie retiene un lock. También sirve cuando pasa mucho tiempo entre leer y guardar (un formulario abierto varios minutos), donde no se puede dejar una transacción abierta.
- **Contención alta: pesimista.** Conviene esperar el turno una vez antes que calcular, perder y repetir. El costo es que se forma una cola: hay que mantener la transacción corta y no llamar a servicios externos con el lock tomado.

Las dos son **igual de correctas**: ninguna guarda un saldo malo. Lo que cambia es cómo se paga el choque, con espera o con reintentos.

El lock tampoco traba al que solo mira el saldo: en Postgres un `SELECT` común no espera a `select_for_update()`.

> **Para la entrevista:** "depende de la contención sobre la misma fila: si es baja, optimista; si es alta, pesimista, porque los reintentos salen más caros que esperar".

### Un solo `UPDATE`: cuándo alcanza

El lost update aparece por calcular el saldo nuevo **en Python** con un dato leído antes. Con `balance = balance - 50` calcula la base, con el valor actual de la fila, y el hueco entre leer y guardar desaparece.

Dos retiros a la vez no se pisan: el segundo `UPDATE` espera el lock de la fila y, cuando el primero commitea, Postgres vuelve a evaluar `balance >= 50` con el saldo nuevo. Un depósito simultáneo (`balance = balance + 100`) funciona igual.

Alcanza cuando la regla entra en un `WHERE`. Si para decidir hay que correr lógica en Python o mirar otras tablas, hacen falta `select_for_update()` o `version`.

**¿Y acumular retiros en memoria?** Cada worker tiene su propia memoria: dos workers leerían $100 y aprobarían $80 y $50 cada uno por su lado, otro lost update. Además, si el proceso se cae, se pierden retiros ya aprobados. Agrupar funciona si un único consumidor procesa la cola de cada cuenta, a cambio de más complejidad y de responder más tarde.

> **Para la entrevista:** "si la regla entra en el `WHERE`, hago un `UPDATE` condicional y miro las filas afectadas; si no, elijo entre pesimista y optimista según la contención".

### Qué hace Python y qué hace Postgres

Las tres versiones mandan SQL y **los locks siempre los toma Postgres**. Cambia quién hace la resta y cuántas idas y vueltas a la base hay:

| Versión | Sentencias por retiro | Quién resta |
|---|---|---|
| Pesimista | 4: `BEGIN`, `SELECT ... FOR UPDATE`, `UPDATE`, `COMMIT` | Python |
| Optimista | 2: `SELECT`, `UPDATE ... WHERE version = 1` (y 2 más por cada reintento) | Python |
| Un `UPDATE` | 1: `UPDATE ... SET balance = balance - 50 WHERE balance >= 50` | Postgres |

El de un solo `UPDATE` es el que **menos** carga la base. Restar es insignificante; lo caro es cada ida y vuelta por la red y el tiempo con el lock tomado.

El lock optimista no es un lock de Postgres: es una convención nuestra, poner `version` en el `WHERE` y mirar cuántas filas se tocaron.

### Nivel de aislamiento

Postgres usa `READ COMMITTED` por defecto. `REPEATABLE READ` es el default de MySQL (InnoDB).

- En `READ COMMITTED`, el segundo `UPDATE` espera, vuelve a evaluar el `WHERE` con la fila nueva y sigue.
- En `REPEATABLE READ`, Postgres no lo deja seguir: falla con `could not serialize access due to concurrent update`, y hay que reintentar la transacción entera.

### ¿El `UPDATE` condicional es optimista o pesimista?

Ninguno de los dos. Esos nombres describen cómo proteger el hueco entre **leer en Python** y **guardar**; acá no hay hueco, porque leer, chequear y escribir es una sola sentencia. Se llama *UPDATE atómico condicional*.

Se parece a los dos: como el pesimista, toma el lock de la fila y el segundo espera (pero solo lo que dura el `UPDATE`); como el optimista, mira cuántas filas se tocaron.

**Orden para elegir:**

1. **¿La regla entra en el `WHERE`?** `UPDATE` condicional. Ejemplos: retirar saldo, descontar stock, usar un cupón una sola vez.
2. **¿Hay que leer y decidir en Python, con mucha contención?** Pesimista. Ejemplo: aprobar un retiro según el límite diario, que sale de sumar los movimientos de hoy.
3. **¿Hay que leer y decidir, con poca contención o mucho tiempo en el medio?** Optimista. Ejemplo: dos personas editan el mismo formulario durante minutos.

### Caso: límite diario (bloquear una fila que todavía no existe)

Límite de $100 por día, cuenta con $1000, llegan juntos $80 y $50. El saldo alcanza para los dos, así que `balance >= 50` no frena nada: la regla depende de **sumar los movimientos de hoy**, y el del otro retiro todavía no está insertado.

Se bloquea la fila de la **cuenta**, que sí existe y es común a los dos. El orden importa:

1. `BEGIN`
2. `SELECT ... FOR UPDATE` sobre la cuenta
3. Sumar los movimientos de hoy, **después** de tener el lock
4. Si no supera el límite, insertar el movimiento y descontar el saldo
5. `COMMIT`

Si se suma antes de tomar el lock, los dos suman $0 y vuelve el problema. Y solo funciona si **todo** el código que inserta movimientos bloquea primero la cuenta.
