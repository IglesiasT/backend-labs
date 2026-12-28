# Caso: varios pagos repetidos

Un pago con la misma `idempotency_key` no debería realizarse más de una vez.

## Cómo probarlo

Abrir 2 `psql`, hacer `BEGIN; INSERT ...` con la misma key en ambos sin commitear, y mirar que el segundo se cuelga hasta que hacés `COMMIT` en el primero.

**Sesión 1**

```sql
BEGIN;
INSERT INTO public.payments_payment (client_id, idempotency_key, amount, status, created_at)
VALUES ('demo', '11111111-1111-1111-1111-111111111111', 100, 'paid', now());
-- sin COMMIT
```

**Sesión 2**

```sql
BEGIN;
INSERT INTO public.payments_payment (client_id, idempotency_key, amount, status, created_at)
VALUES ('demo', '11111111-1111-1111-1111-111111111111', 100, 'paid', now());
-- se queda colgada esperando a que la sesión 1 haga COMMIT o ROLLBACK
COMMIT;
```

**Resultado:** cuando la sesión 1 hace `COMMIT`, la sesión 2 falla con `ERROR: duplicate key value violates unique constraint`. Si la sesión 1 hace `ROLLBACK`, la sesión 2 inserta sin problema.

## Serializar

Que operaciones concurrentes terminen con un resultado equivalente a haberse ejecutado una atrás de la otra, en algún orden. No significa que corran de a una, sino que el resultado final se explica como si lo hubieran hecho. Acá lo necesitamos solo para los inserts con la misma key.

## Qué pasa al declarar UNIQUE

Postgres crea un índice B-tree único sobre la columna. Cada `INSERT` tiene que insertar la entrada en ese índice, y el índice es una estructura compartida que ve todo el mundo, no un snapshot por transacción.

### Paso a paso con dos transacciones (T1 y T2) y la misma key K

1. T1 inserta la fila y la entrada K en el índice. Todavía no commitea, así que su fila está "en vuelo".
2. T2 intenta insertar K. Al ir al índice encuentra una entrada K que pertenece a T1, que no terminó. T2 no puede decidir si K existe o no: depende de si T1 commitea o aborta.
3. Entonces T2 se queda esperando a que T1 termine (internamente espera el lock de la transacción T1).
4. Si T1 commitea, T2 falla con *duplicate key* (en Django llega como `IntegrityError`). Si T1 hace rollback, T2 sigue y inserta.

### Por qué el snapshot no te salva en el SELECT pero sí acá

- En READ COMMITTED, el `SELECT` ve solo lo commiteado, por eso las dos transacciones ven "no existe".
- El chequeo de unicidad del índice, en cambio, no mira el snapshot: mira el estado real, incluidas las filas no commiteadas, y ante la duda espera.
- Es uno de los pocos puntos donde una transacción "ve" a la otra (el otro caso típico son los locks de fila en `UPDATE` / `SELECT ... FOR UPDATE`).

## Frase para la entrevista

> El check-then-act en la app tiene una ventana entre leer y escribir. La constraint mueve el chequeo adentro del INSERT, donde es atómico, y Postgres hace esperar a la segunda transacción hasta saber el resultado de la primera.
