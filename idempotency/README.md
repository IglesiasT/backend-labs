# Lab 1: idempotencia

## El problema

Un cliente manda `POST /pagos`, se le corta la red y reintenta. O hace doble clic. Llegan **varias requests por el mismo pago, a la vez**, y hay que cobrar **una sola vez**.

La versión ingenua (`/pagos-ingenuo`) hace esto:

1. Consulta si ya existe un pago con esa key.
2. Si no existe, cobra.
3. Guarda el pago.

Si llegan dos juntas, las dos consultan antes de que alguna guarde, las dos ven "no existe" y **las dos cobran**.

Fijate que la tabla ya tiene un `UNIQUE` y no alcanza: evita la fila duplicada, pero salta en el paso 3, cuando la plata ya se cobró. **El orden importa: primero registrar, después cobrar.**

## Dónde mirar en el código

- `payments/views.py`: `create_payment_naive` (con el bug) y `create_payment` (arreglada).
- `payments/services.py`: `charge_payment`, el cobro con la misma key hacia el proveedor.
- `payments/provider.py`: el proveedor simulado. No vuelve a cobrar una key que ya usó.
- `payments/management/commands/race.py`: manda el mismo pago 5 veces a la vez.
- `webhook/views.py`: el aviso del proveedor, que también puede llegar repetido.

## Cómo correrlo

Crear la base `labs_idempotency` en Postgres, copiar `.env.example` a `.env` y completarlo.

```
python manage.py migrate
python manage.py race
python manage.py test
```

## Resultado

```
POST /pagos-ingenuo, 5 veces la misma key
  Respuestas:           1 x 201, 4 x 500
  Cobros del proveedor: 5
  Reintento posterior:  200

POST /pagos, 5 veces la misma key
  Respuestas:           1 x 201, 4 x 409
  Cobros del proveedor: 1
  Reintento posterior:  200
```

La ingenua cobró **5 veces** y encima guardó un solo pago: la base no muestra el problema.

## Cómo funciona el arreglo

1. **Insertar el pago como `pending` y commitear.** El `UNIQUE (client_id, idempotency_key)` decide quién gana.
2. **Cobrar, fuera de la transacción**, mandándole al proveedor una key propia (`payment-<id>`).
3. **Marcar `paid`**, solo si seguía `pending`.

El que pierde en el paso 1 mira cómo está el pago que ya existe:

| Estado del pago | Respuesta |
|---|---|
| `paid` | 200 con el mismo pago |
| `pending` reciente | 409: otro lo está procesando, probá de nuevo |
| `pending` de más de 1 minuto | se retoma con la misma key hacia el proveedor |
| misma key con otro monto | 422: es un error del cliente |

## Conclusiones

### "Todo o nada" no cubre el cobro externo

Un rollback deshace lo que hiciste en **tu** base, no lo que hizo el proveedor. Si el cobro va dentro de `atomic()` y después algo falla, tu base queda como si nada y al cliente ya le cobraron, sin ningún registro.

Por eso el `pending` se commitea antes: si el proceso muere en cualquier punto, queda anotado que hay un cobro por averiguar.

### Si el proveedor no contesta, no se sabe si cobró

Un timeout no significa "falló". El pago queda `pending` y se resuelve por cualquiera de estos caminos, sin cobrar de nuevo:

- El cliente reintenta.
- Llega el webhook del proveedor.
- Corre `python manage.py reconcile_payments` (en producción, con Celery Beat).

Es seguro porque la key hacia el proveedor es siempre la misma. Si se generara una nueva en cada intento, cobraría otra vez.

### Por qué la key es única por cliente

Con un `UNIQUE` solo sobre la key, si dos clientes mandan la misma, uno recibiría los datos del pago del otro. En un sistema real, `client_id` sale de la autenticación y no del body.

### Webhook: el worker lento

Un worker reclama un evento, tarda más de 5 minutos y otro lo da por muerto y lo reclama. Después el primero revive: sin cuidado, los dos aplican el efecto.

Cada uno guarda su marca (`claim_token`) al reclamar. Al cerrar, el `UPDATE` exige que la marca siga siendo la suya. Si toca **0 filas**, lanza una excepción **dentro del mismo `atomic()`** y se deshace su efecto.

Esto cubre los efectos en nuestra base. Si el efecto fuera externo, como mandar un mail, el rollback no lo deshace: haría falta una key hacia ese servicio o un outbox (Lab 4).

### Webhook: la firma

La URL es pública, así que cualquiera podría mandar "este pago se aprobó". El proveedor firma el body con un secreto compartido (HMAC) y nosotros recalculamos la firma y la comparamos. Falta para producción: incluir un timestamp en la firma y rechazar los viejos.

### Trade-offs

- **409 en vez de esperar:** la segunda request contesta enseguida y no ocupa un worker, a cambio de que el cliente tenga que reintentar.
- **Guardar las keys** ocupa espacio. En producción se borran después de un tiempo (por ejemplo, 24 horas), y pasado ese plazo un reintento contaría como un pago nuevo.
- **El `pending` de 1 minuto** es una apuesta: muy corto genera trabajo repetido, muy largo demora la recuperación. Equivocarse no cobra de más, gracias a la key del proveedor.

### Idempotencia vs lost update

La idempotencia evita repetir **la misma** operación. El Lab 2 evita que se pisen **dos operaciones distintas**. Un sistema de pagos necesita las dos.

> **Para la entrevista:** "registro el pago como pending con un UNIQUE sobre la key, commiteo, y recién ahí cobro mandándole la misma key al proveedor; si no me contesta, reconcilio".

## Más detalle

- [Varios pagos con la misma key](doc/caso-varios-pagos.md): por qué el `UNIQUE` hace esperar a la segunda transacción.
- [Webhooks duplicados](doc/caso-reintento-proveedor.md): qué es un webhook y cómo probarlo a mano.
