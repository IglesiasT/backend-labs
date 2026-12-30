# Lab 3: load test

## El problema

`GET /comercios/<id>/pagos` devuelve los últimos 50 pagos de un comercio, con el nombre del cliente y cuánto se devolvió de cada pago. Con pocos datos y un solo usuario anda bien.

Ahora hay 1.000.000 de pagos y 20 personas usándolo a la vez, y los comercios se quejan de que tarda. El comercio 1 es el más grande: tiene el 30% de los pagos.

El objetivo es **encontrar la causa midiendo**, no adivinando: medir, cambiar una sola cosa y volver a medir.

## Dónde mirar en el código

- `payments/services.py`: `latest_payments` y `payment_to_dict`. Es lo que se modifica.
- `payments/models.py`: también se modifica, más adelante.
- `locustfile.py`: qué hace cada usuario simulado. La mitad de los pedidos va al comercio 1 y la otra mitad a comercios chicos.
- `config/middleware.py`: agrega a cada respuesta los headers `X-Query-Count`, `X-DB-Ms` y `X-Total-Ms`.

## Cómo correrlo

Desde `backend-labs/load-test`, con el venv activado:

```
pip install -r requirements.txt
copy ..\lost-update\.env .env
python manage.py create_db
python manage.py migrate
python manage.py seed
```

`seed` puede tardar un minuto y siempre genera los mismos datos.

Hacen falta dos terminales. En una, el servidor (reiniciarlo después de cada cambio de código):

```
waitress-serve --listen=127.0.0.1:8000 --threads=8 config.wsgi:application
```

En la otra, la carga: 20 usuarios durante 30 segundos.

```
locust --headless --only-summary -u 20 -r 20 -t 30s --host http://127.0.0.1:8000
```

**¿Por qué no `runserver`?** Es para desarrollo y crea un thread por conexión. Waitress atiende con una cantidad fija de threads, como en producción, y anda en Windows (Gunicorn no). Si avisa `Task queue depth is N`, hay N requests esperando un thread libre: no es un error, es un síntoma.

## Cómo leer el resultado

- **req/s**: cuántos pedidos por segundo respondió.
- **50%** (p50): la mitad de los pedidos tardó eso o menos.
- **95%** (p95): 95 de cada 100 tardaron eso o menos. Es el número a mirar: el promedio esconde a los que la pasan mal.

En *Arquitectura de Software* ya hiciste esto con Artillery ([TP](https://app.notion.com/p/27fc060daece8067b8c1cb65a1f01bd9)). Ahí la mejora fue pasar a 3 instancias; acá se busca qué está haciendo de más una sola.

## Pasos

### Paso 1: medir antes de tocar nada

Correr la carga y anotar. Después abrir http://127.0.0.1:8000/comercios/1/pagos en el navegador y mirar los tres headers en la pestaña Network, sin carga.

**Mi resultado:**

| | req/s | p50 | p95 |
|---|---|---|---|
| comercio grande | 11,05 | 900 ms | 1100 ms |
| comercio chico | 11,02 | 680 ms | 850 ms |

Para contestar antes de seguir:
1. Sin carga, ¿qué parte del total se va en la base?
2. ¿El comercio grande tarda mucho más que uno chico bajo carga? ¿Qué sugiere eso sobre la causa?

### Paso 2: ver qué queries hace

```
python manage.py queries
```

Agrupa las queries del listado por SQL: cuántas veces se ejecutó cada una y cuánto sumó.

Para contestar:
1. ¿Cuántas queries hace para mostrar 50 pagos? ¿Y si la página fuera de 200?
2. ¿Qué línea de `services.py` dispara cada una de las que se repiten?

**Mi respuesta:** _pendiente_

### Paso 3: primer arreglo

Modificar **solo `latest_payments`** para que el listado haga 2 queries en total. El JSON tiene que quedar igual.

<details>
<summary>Pista</summary>

El cliente es una FK: cada pago tiene uno solo. Las devoluciones van al revés: cada pago puede tener varias. Django tiene un método distinto para cada caso.

</details>

Comprobarlo con `queries`, reiniciar el servidor y repetir la carga.

**Mi resultado:**

| | req/s | p50 | p95 |
|---|---|---|---|
| comercio grande | | | |
| comercio chico | | | |

Para contestar: ¿por qué ahora los dos comercios ya no tardan lo mismo?

### Paso 4: mirar el plan

```
python manage.py explain --merchant 1
python manage.py explain --merchant 7
```

Se lee de adentro hacia afuera, igual que en *Bases de datos* ([Procesamiento y optimización de consultas](https://app.notion.com/p/3fec060daece80ada360f20523ca5850)). Ahí era MySQL; en Postgres cambian los nombres:

| MySQL | Postgres |
|---|---|
| `type = ALL` | `Seq Scan` |
| `Using filesort` | `Sort` |
| páginas pedidas al buffer pool | `Buffers: shared hit` (en memoria) y `read` (las que no estaban) |

Las filas reales de un nodo son `rows` × `loops`.

Para contestar:
1. ¿Cuántas filas lee y ordena el comercio 1 para devolver 50?
2. Django ya creó un índice sobre `merchant_id`, por ser FK. ¿Quién lo usa y quién no? ¿Por qué?
3. Aun usándolo, ¿qué trabajo no se ahorra el comercio 7?

**Mi respuesta:** _pendiente_

### Paso 5: segundo arreglo

Definir en `Payment` (`payments/models.py`) un índice que le permita a Postgres leer solo las filas que necesita, ya ordenadas. Después `makemigrations`, `migrate` y volver a mirar el plan **antes** de repetir la carga.

<details>
<summary>Pista</summary>

`class Meta` con `indexes`. Pensar qué columnas usa la query, y cuál va primero: la que se compara por igualdad o la que ordena.

</details>

**Mi resultado:**

| | req/s | p50 | p95 |
|---|---|---|---|
| comercio grande | | | |
| comercio chico | | | |

### Paso 6: ¿y si solo hubiera agregado el índice?

Antes de probarlo, escribir qué esperás. Después volver `latest_payments` a la versión original, dejar el índice, y repetir la carga.

**Mi predicción:** _pendiente_

**Mi resultado:** _pendiente_

Al terminar, restaurar el arreglo del paso 3.

## Conclusiones

_Se completan a medida que avanzan los pasos._
