# Caso: webhooks duplicados (Stripe, MercadoPago)

Un proveedor te manda `POST /webhooks/pago` con `{event_id, payment_id, status}`. Tu handler tarda 3 s (actualiza el pago, manda mail). El proveedor reintenta a los 2 s. Hay que garantizar que el efecto ocurra una sola vez.

## ¿Qué es un webhook?

Un webhook es una llamada HTTP que un sistema externo te hace a vos cuando pasa algo, en vez de que vos le preguntes cada tanto. Es "no me llames, yo te llamo", al revés del polling.

**Ejemplo:** cobrás con MercadoPago. Vos le pedís el cobro, pero la confirmación puede tardar (el usuario paga con transferencia, el banco demora). En vez de consultar "¿ya pagó?" cada 5 s, registrás una URL tuya, por ejemplo `POST https://tuapp.com/webhooks/pago`, y cuando el pago se acredita, MercadoPago te manda un POST con el evento:

```json
{"event_id": "evt_123", "payment_id": 42, "status": "approved"}
```

**Por qué importa para idempotencia:** el proveedor no sabe si recibiste el aviso, así que si no le respondés 2xx a tiempo, reintenta. Garantiza *at-least-once*: te puede llegar el mismo evento varias veces, y vos tenés que evitar duplicar el efecto (acreditar dos veces, mandar dos mails). De ahí sale el `event_id` UNIQUE que vimos.

## Cómo probarlo

1. Simular el handler lento: agregar temporalmente `time.sleep(3)` en `apply_payment_update` (`webhook/services.py`).
2. Levantar el server: `python manage.py runserver`.
3. Mandar el mismo evento desde 2 terminales, la segunda antes de que pasen los 3 s:

```powershell
curl.exe -X POST http://localhost:8000/webhooks/pago -H "Content-Type: application/json" -d '{\"event_id\": \"evt_123\", \"payment_id\": 42, \"status\": \"approved\"}'
```

**Resultado:** la primera responde `200 {"detail": "ok"}` y la segunda `409 {"detail": "in progress"}`. Si mandás el evento otra vez después, responde `200` con la respuesta guardada y no vuelve a ejecutar `apply_payment_update` (el `print` sale una sola vez).

Para ver el estado en la base:

```sql
SELECT event_id, status, response, created_at FROM public.webhook_webhookevent;
```

## Buenas prácticas, para la entrevista

- Responder 200 rápido y procesar en segundo plano (Celery).
- Verificar la firma del request (HMAC), porque cualquiera podría pegarle a tu URL.
- No asumir orden: los eventos pueden llegar desordenados.
