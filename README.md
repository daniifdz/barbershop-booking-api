# Barbershop Booking API

[![CI](https://github.com/daniifdz/barbershop-booking-api/actions/workflows/ci.yml/badge.svg)](https://github.com/daniifdz/barbershop-booking-api/actions/workflows/ci.yml)

API REST para la reserva de citas en una barbería. Construida con FastAPI y PostgreSQL, contenerizada con Docker, probada con pytest y verificada en cada push con GitHub Actions.

## Demo en vivo

**Documentación de la API (Swagger UI):** https://barbershop-booking-api-3ogu.onrender.com/docs

Prueba el flujo completo de reserva en un par de minutos:

1. `POST /auth/register`: crea un cliente de demo (con un email inventado).
2. `POST /auth/login`: copia el `access_token`.
3. Pulsa **Authorize** y pega el token.
4. `GET /services`: consulta los servicios disponibles.
5. `GET /barbers/1/availability`: usa `service_id=1` y una fecha futura de lunes a viernes, dentro de los próximos 90 días, como `date`.
6. `POST /appointments`: reserva uno de los huecos devueltos.

Notas:

- **Arranque en frío:** corre en planes gratuitos (Render + Neon). Tras 15 minutos sin uso se duerme, así que la primera petición puede tardar hasta un minuto.
- **Las horas están en UTC.** El barbero de demo trabaja de lunes a viernes de 10:00 a 20:00 (hora de Madrid), así que en invierno los huecos empiezan a las `09:00Z`.
- La cuenta de administrador es privada. Cualquiera puede registrarse, pero los usuarios registrados son siempre clientes.
- Solo datos de demo. Por favor, no introduzcas información personal real.

## Funcionalidades

- Registro e inicio de sesión con autenticación JWT. Tres roles: `client`, `barber` y `admin`.
- Los administradores gestionan servicios y barberos. Los barberos definen su horario semanal.
- Los clientes consultan los servicios, ven los huecos libres de un barbero para un día, y reservan, consultan y cancelan sus citas.
- No puede haber dobles reservas: la base de datos rechaza las citas que se solapan.

## Arranque rápido

1. Copia la plantilla de variables de entorno y pon tus propios valores:

   ```bash
   cp .env.example .env
   ```

   En Windows PowerShell: `Copy-Item .env.example .env`

   Sustituye el valor de `JWT_SECRET_KEY` antes de arrancar (ver [Configuración](#configuración)).

2. Arranca la API y la base de datos:

   ```bash
   docker compose up --build
   ```

   Las migraciones y un seed de demostración (un usuario administrador y servicios de ejemplo) se ejecutan automáticamente.

3. Abre:
   - Comprobación de estado: http://127.0.0.1:8000/health
   - Documentación interactiva: http://127.0.0.1:8000/docs

PostgreSQL se expone en el puerto `5433` de tu máquina.

El seed crea un administrador con los valores `ADMIN_EMAIL` y `ADMIN_PASSWORD` de tu `.env`. Estas credenciales son solo para demostraciones locales: no las reutilices en ningún otro sitio.

### Pruébalo en `/docs`

1. `GET /services` para ver los servicios disponibles.
2. `POST /auth/register` y `POST /auth/login`, y usa el token devuelto en **Authorize**.
3. `GET /barbers` y `GET /barbers/{id}/availability` para encontrar un hueco libre.
4. `POST /appointments` para reservarlo, `GET /appointments/me` para verlo y `POST /appointments/{id}/cancel` para cancelarlo.

## Configuración

`JWT_SECRET_KEY` es la clave con la que se firman los tokens y es obligatoria. Debe tener al menos 32 caracteres y no puede ser el valor de la plantilla (`change-me`); si no se cumple, la API no arranca. Genera una distinta para cada entorno y no la subas al repositorio:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

El único algoritmo admitido en `JWT_ALGORITHM` es `HS256` (el valor por defecto).

La API se configura con variables de entorno (plantilla en `.env.example`). `CORS_ORIGINS` es una lista de orígenes separados por comas que pueden llamar a la API desde un navegador. Por defecto: `http://localhost:5173,http://localhost:4173` (desarrollo). Nunca se admite `*`. Solo se permiten los métodos `GET`, `POST` y `OPTIONS`, las cabeceras `Authorization` y `Content-Type`, y no se envían credenciales (la autenticación es por token Bearer). Las cabeceras `X-Request-ID` y `Retry-After` quedan expuestas al navegador.

```bash
CORS_ORIGINS=https://mi-frontend.example.com,http://localhost:5173
```

## Límites de entrada

| Campo | Límite |
|---|---|
| `email` | 254 caracteres |
| `password` en el registro | entre 8 y 128 caracteres |
| `password` en el inicio de sesión | 128 caracteres |
| `full_name`, `name`, `display_name` | entre 1 y 100 caracteres |
| `phone` | 30 caracteres antes de normalizar (formato en [Decisiones de diseño](#decisiones-de-diseño)) |
| `duration_minutes` | entre 1 y 480 |
| `days` (horario semanal) | 7 elementos |
| Cuerpo de la petición | 16 384 bytes |

Las fechas aceptadas van del `2000-01-01` al `2100-12-31`, ambos incluidos, tanto en `date` de la disponibilidad (día en la hora de la barbería) como en `starts_at` de las citas (comparado en UTC).

Además, solo se reserva con una antelación máxima de `BOOKING_HORIZON_DAYS` días (entero entre `1` y `365`; por defecto `90`), contados desde el momento de la petición. El límite es inclusivo: una cita que empieza justo en ahora + `BOOKING_HORIZON_DAYS` se acepta, y un segundo después `POST /appointments` devuelve `422` con `{"detail": "appointment is too far in the future"}`. La disponibilidad sigue el mismo criterio: un día que empieza (en la hora de la barbería) después del horizonte devuelve `422` con `{"detail": "date is too far in the future"}`, y en el último día no se listan los huecos posteriores al horizonte. Con un valor no válido (por ejemplo `0`, `366`, vacío o texto) la API no arranca.

Un campo fuera de rango devuelve `422`. Las respuestas `422` de validación incluyen `type`, `loc` y `msg` por cada error y, si aplica, un `ctx` que solo lleva límites numéricos del esquema (`min_length`, `max_length`, `gt`, `ge`, `lt`, `le`): no se devuelven `input` ni el resto de `ctx`, que podían repetir lo enviado (contraseñas incluidas), aunque `msg` puede citar caracteres o parte del dominio de un email no válido y `loc` el nombre de un campo desconocido. El límite de la contraseña evita que Argon2 gaste CPU y memoria con entradas enormes.

Un cuerpo demasiado grande devuelve `413` con `{"detail": "request body too large"}`, tanto si lo declara `Content-Length` como si llega por trozos. El máximo se cambia con `MAX_REQUEST_BODY_BYTES` (entero positivo, en bytes; por defecto `16384`). Este límite no cubre las cabeceras ni protege de clientes que envían muy despacio.

El seed no comprueba la longitud de `ADMIN_PASSWORD`: usa como máximo 128 caracteres. Con una más larga se crea el administrador, pero no podrá iniciar sesión. Como el seed no modifica un usuario que ya existe, cambiar después `.env` no actualiza su contraseña.

## Límite de peticiones

Solo se limitan los endpoints de autenticación:

| Qué se cuenta | Límite | Se cuenta por |
|---|---|---|
| Inicios de sesión, todos los intentos | 10 por minuto | IP |
| Inicios de sesión fallidos | 5 en 15 minutos | email e IP |
| Inicios de sesión fallidos, techo global | 50 en 1 hora | email |
| Registros | 10 por hora | IP |
| Bajas de cuenta, todos los intentos | 10 por minuto | IP |
| Bajas de cuenta con contraseña incorrecta | 5 en 15 minutos | usuario |
| Cambios de contraseña, todos los intentos | 10 por minuto | IP |
| Cambios de contraseña con la actual incorrecta | 5 en 15 minutos | usuario |

Al superar un límite la API responde `429` con `{"detail": "too many requests"}` y la cabecera `Retry-After` (segundos).

- Las peticiones rechazadas con `429` no cuentan, así que todo bloqueo caduca solo.
- Un inicio de sesión correcto no cuenta como fallo y pone a cero los de ese email e IP.
- Los fallos se cuentan por email e IP para que quien ataque una cuenta no deje fuera a su dueño. El techo global frena ataques repartidos entre muchas IPs; a cambio, con 10 IPs o más se puede bloquear una cuenta mientras dure el ataque.
- Quienes comparten wifi comparten los límites por IP.
- Los registros con datos inválidos (`422`) no cuentan.

### Cómo se identifica al cliente

Con `CLIENT_IP_HEADER` vacía (local y Docker) se usa la IP de la conexión. Con un nombre de cabecera se usa su valor; si falta o no es una IP, la de la conexión. En IPv6 se agrupa por prefijo `/64`. Al arrancar, el log indica qué origen se usa.

Indica solo una cabecera que tu proxy sobrescriba siempre; si no, el cliente puede falsificarla y saltarse el límite. En Render (con Cloudflare delante) es `CF-Connecting-IP`. No uses `X-Forwarded-For`: el cliente puede escribir en ella.

`uvicorn`, por su parte, sí acepta `X-Forwarded-For` en las conexiones que llegan desde `127.0.0.1`. No definas `FORWARDED_ALLOW_IPS=*`: aceptaría la de cualquiera.

### Memoria

Los contadores viven en la memoria del proceso. Se pierden al reiniciar (despliegue, caída o suspensión) y cada instancia o worker cuenta por separado: con varias haría falta un almacén compartido, como Redis.

Se guardan como máximo 10 000 claves. Al llenarse se eliminan primero las caducadas; si no basta, se descartan las que llevan más tiempo sin contar un intento (una décima parte de una vez) y se escribe un aviso en el log, sin IPs ni emails. Una clave descartada vuelve a empezar de cero, así que quien genere muchísimas claves podría reiniciar contadores.

### Lista de comprobación al desplegar

1. En Render, en **Environment**, añade `CLIENT_IP_HEADER` con el valor `CF-Connecting-IP` y vuelve a desplegar.
2. En los logs, comprueba que aparece `rate limiting reads the client IP from the header CF-Connecting-IP`.
3. Desde una red (A), lanza 11 intentos seguidos (Git Bash, Linux o macOS). Deben salir diez `401` y un `429`:

   ```bash
   URL=https://barbershop-booking-api-3ogu.onrender.com
   curl -s -o /dev/null "$URL/health"
   try() {
     curl -s -o /dev/null -w "%{http_code}\n" "$URL/auth/login" \
       -H "Content-Type: application/json" "$@" \
       -d "{\"email\":\"check$RANDOM@example.com\",\"password\":\"wrong-password\"}"
   }
   for i in $(seq 11); do try; done
   ```

4. Antes de un minuto, ejecuta `try` una vez desde otra red (B), por ejemplo los datos del móvil. Debe dar `401`. Si da `429`, las dos redes comparten límite: la IP no se está leyendo bien.
5. De nuevo desde A, con el límite agotado (repite el paso 3 si ha pasado el minuto), intenta falsificar la IP. Debe seguir dando `429`:

   ```bash
   try -H "X-Forwarded-For: 192.0.2.1" -H "True-Client-IP: 192.0.2.1"
   ```

6. Haz lo mismo con `try -H "CF-Connecting-IP: 192.0.2.1"`. Vale un `403` de Cloudflare o un `429`. Un `401` significa que la cabecera se puede falsificar y el límite por IP no protege.

## Resumen de la API

| Método | Ruta                         | Acceso                    | Descripción                               |
| ------ | ---------------------------- | ------------------------- | ----------------------------------------- |
| POST   | `/auth/register`             | público                   | Crear una cuenta                          |
| POST   | `/auth/login`                | público                   | Obtener un token de acceso                |
| GET    | `/auth/me`                   | con sesión                | Usuario actual                            |
| POST   | `/auth/me/delete`            | cliente (la suya)         | Borrar la cuenta propia                   |
| POST   | `/auth/me/password`          | con sesión                | Cambiar la contraseña propia              |
| GET    | `/services`                  | público                   | Listar los servicios activos              |
| POST   | `/services`                  | admin                     | Crear un servicio                         |
| GET    | `/barbers`                   | público                   | Listar barberos                           |
| POST   | `/barbers`                   | admin                     | Crear un barbero                          |
| GET    | `/barbers/{id}/schedule`     | público                   | Horario semanal                           |
| PUT    | `/barbers/{id}/schedule`     | barbero (el suyo) o admin | Reemplazar el horario semanal             |
| GET    | `/barbers/{id}/availability` | público                   | Huecos libres para un día y un servicio   |
| POST   | `/appointments`              | con sesión                | Reservar una cita                         |
| GET    | `/appointments/me`           | con sesión                | Mis citas                                 |
| POST   | `/appointments/{id}/cancel`  | titular, barbero o admin  | Cancelar una cita                         |
| GET    | `/health`, `/health/ready`   | público                   | Estado del servicio y de la base de datos |

## Decisiones de diseño

- **Tiempo.** Las fechas se guardan y se devuelven en UTC (`timestamptz`). Se rechazan las fechas sin zona horaria. Los horarios se interpretan en la zona horaria de la barbería, `Europe/Madrid`.
- **Códigos de estado.** `404` para recursos que no existen, `422` para valores que rompen reglas fijas (fechas pasadas, fuera del horario, ids fuera de rango), `409` para conflictos con el estado actual (hueco ocupado, ya cancelada), `413` para cuerpos demasiado grandes, `429` al superar el límite de peticiones.
- **Autorización a nivel de objeto.** Cada usuario solo accede a sus propias citas. Una cita que no existe y una que no es tuya devuelven el mismo `404`, así que no se pueden sondear ids.
- **Enumeración de emails (decisión documentada).** El registro responde `409` cuando el email ya existe, así que se puede comprobar si una dirección tiene cuenta. Se acepta a cambio de dar un mensaje claro al usuario, y el límite de peticiones frena el sondeo masivo. El login devuelve el mismo `401` y el mismo mensaje tanto si el email no existe como si la contraseña es incorrecta, y cuando el usuario no existe verifica contra un hash de relleno para que el tiempo de respuesta no delate si el email existe. Evitar la enumeración también en el registro exigiría responder siempre igual y confirmar el email por correo.
- **Cabeceras de seguridad.** Todas las respuestas llevan `X-Content-Type-Options: nosniff` y `Strict-Transport-Security: max-age=15552000` (sin `includeSubDomains` ni `preload`), y las de `/auth/*` o de peticiones con `Authorization` llevan además `Cache-Control: no-store`; HSTS lo envía la API porque en producción comprobamos que el borde no lo hace.
- **Parámetros SQL.** Los parámetros SQL no se registran: SQLAlchemy los oculta en sus logs y excepciones (`hide_parameters=True`). No cubre el texto que escribe el propio PostgreSQL, que puede incluir un valor (por ejemplo en la línea `DETAIL`) y llega a los logs si el error no se controla.
- **Errores y trazabilidad.** Cada respuesta lleva una cabecera `X-Request-ID` que también aparece en cada línea de log. Los errores inesperados devuelven un `500` genérico con ese id y guardan el detalle en los logs.
- **Teléfono.** Se guarda normalizado: `+` seguido solo de dígitos. Se ignoran los espacios al principio y al final. Como separadores solo se admiten un espacio, un guion (`-`) o un punto (`.`) entre dígitos, que se eliminan: no puede haber dos seguidos ni separadores al principio o al final, y el `+` solo puede ir al principio (`+ 34…` tampoco vale). Los paréntesis no se aceptan. Un `00` inicial se convierte en `+`, y un número de 9 dígitos que empieza por `6`, `7`, `8` o `9` se guarda como `+34XXXXXXXXX` (`612 34 56 78` → `+34612345678`). Después de esas conversiones, todo número que empieza por `+34` debe tener exactamente 9 dígitos más y el primero debe ser `6`, `7`, `8` o `9`, así que `0034512345678` se rechaza. Los de otros países llevan entre 8 y 15 dígitos tras el `+`, el primero distinto de `0` (`0044 20 7946 0958` → `+442079460958`). Solo se aceptan dígitos ASCII. Cualquier otra entrada (letras, emojis, caracteres de control, otros espacios) devuelve `422` con `"msg": "invalid phone number"`, sin repetir el valor recibido; más de 30 caracteres (contando los espacios exteriores) devuelve `string_too_long` sin llegar a procesarse. No se comprueba que el número exista ni el plan de numeración de otros países. Los teléfonos guardados antes de esta regla no se han modificado.
- **Carácter NUL.** PostgreSQL no admite el carácter NUL (`\u0000`) en texto, así que todo texto de entrada que lo contenga devuelve `422` con `"msg": "must not contain NUL characters"`, sin repetir el valor (el email ya lo rechaza `EmailStr`; la contraseña del login no se valida, para que una cuenta antigua siga recibiendo `401`).
- **Usuarios desactivados.** Un usuario se desactiva desde la base de datos (`users.active = false`): eso le impide entrar y usar la API, porque `active` se comprueba en cada petición autenticada y su token deja de valer al momento con el mismo `401` que un token no válido, el login le responde el mismo `401` que a una contraseña incorrecta y no se le puede hacer barbero (`409`); sus citas se conservan. Para que un barbero deje de recibir reservas hay que poner también `barbers.active = false`. Un endpoint de administración para esto queda como mejora futura.
- **Borrar la cuenta (RGPD).** `POST /auth/me/delete` con `{"password": "..."}` anonimiza la fila en lugar de borrarla, para conservar el historial de citas y las claves foráneas: email `deleted-<id>@deleted.invalid` (dominio reservado que `EmailStr` rechaza), nombre `Deleted user`, teléfono vacío, contraseña sustituida por el hash de un secreto descartado y `active = false`; se conservan `id`, `role` y `created_at`, y el email original queda libre para registrarse de nuevo. En la misma transacción se cancelan sus citas `confirmed` futuras (las pasadas y la que ya ha empezado se conservan). Responde `204`; `403` `"incorrect password"` si la contraseña no coincide (no `401`, para que el cliente no dé la sesión por caducada) y `409` si es barbero o admin, que no pueden borrarse con este endpoint. La baja y cada reserva bloquean la fila del usuario (`SELECT … FOR UPDATE`) y vuelven a comprobar que está activo, así que no se puede reservar a nombre de una cuenta que se está borrando; se prueba de forma determinista, sin un test de concurrencia real.
- **Límites de la baja (aviso de privacidad).** Los datos originales siguen en las copias de seguridad y en el WAL de PostgreSQL hasta que rotan; al restaurar una copia hay que volver a aplicar las bajas posteriores, así que convendrá guardar los ids borrados. El email puede seguir hasta 1 hora en la memoria del límite de peticiones (como clave de fallos de login). Los logs del hosting y del proxy (IP y ruta) no se tocan.
- **Cambiar la contraseña.** `POST /auth/me/password` con `{"current_password": "...", "new_password": "..."}` cambia la contraseña de quien tiene la sesión, sea cliente, barbero o admin. Responde `204`; `403` `"incorrect password"` si la actual no coincide (no `401`, para que el cliente no cierre la sesión) y `422` si la nueva incumple las reglas del registro (entre 8 y 128 caracteres, sin NUL) o es igual a la actual. Se admiten 5 fallos por usuario en 15 minutos y 10 intentos por minuto por IP; un intento con la contraseña actual correcta se descuenta de los fallos del usuario, pero no de los de la IP. Limitación conocida: los tokens ya emitidos siguen siendo válidos hasta que caducan (30 minutos), también en otros dispositivos; revocarlos es el issue [#51](https://github.com/daniifdz/barbershop-booking-api/issues/51).
- **Lógica de negocio pura.** Los cálculos de horario y de huecos son funciones simples, probadas con tests unitarios sin base de datos.

## Operación

### Restablecer una contraseña olvidada

No hay envío de correos: cuando alguien olvida su contraseña, el administrador le pone una temporal desde su PC con un script y se la pasa por un canal privado (por ejemplo, WhatsApp). Sirve para cualquier cuenta activa, sea cliente, barbero o admin.

Desde la raíz del repositorio, con el entorno virtual activado y las dependencias instaladas, pega este bloque en PowerShell con el email de la cuenta:

```powershell
try {
  $env:DATABASE_URL = [Net.NetworkCredential]::new("", (Read-Host "DATABASE_URL" -AsSecureString)).Password
  python -m app.reset_password cliente@example.com
} finally {
  Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
}
```

1. Cuando pida `DATABASE_URL`, pega la cadena de conexión de la instancia (`postgresql://USUARIO:CONTRASEÑA@SERVIDOR/BASE`). La URL que da Neon vale tal cual, con sus parámetros finales (`?sslmode=require...`); copia solo la URL, sin el comando `psql` ni comillas. También vale `postgresql+psycopg://`, pero no `postgres://`: en ese caso cambia el principio por `postgresql://`. Se escribe oculta, no queda en el historial y la variable se borra al terminar. Si `Ctrl+V` no funciona, pega con el botón derecho.
2. El script muestra el servidor, la base de datos y el id y el nombre de la cuenta. Comprueba que son los correctos.
3. Escribe otra vez el email para confirmar. Con cualquier otra respuesta no cambia nada.
4. La contraseña temporal aparece una sola vez. Si la pierdes, vuelve a ejecutar el script: genera otra y la anterior deja de valer.

Si el email no existe o la cuenta está inactiva o borrada, el script da un error, no cambia nada y termina con un código distinto de 0.

- **Nunca pegues la cadena de conexión en un chat, un issue o un commit**, ni la escribas directamente en un comando: da acceso a toda la base de datos. El script solo la lee de `DATABASE_URL`, no del archivo `.env`, y no necesita `JWT_SECRET_KEY`.
- **Comprueba la identidad** de quien pide el cambio antes de darle la contraseña.
- **El cliente debe cambiar la temporal en cuanto entre**, con `POST /auth/me/password`. La API no puede obligarle, y hasta entonces cualquiera que lea el chat puede entrar en la cuenta.
- **Los tokens antiguos siguen valiendo** hasta que caducan (30 minutos como máximo), también en otros dispositivos; revocarlos es el issue [#51](https://github.com/daniifdz/barbershop-booking-api/issues/51). Si alguien ha entrado en la cuenta sin permiso, restablecer la contraseña no lo expulsa al momento.
- Si el cliente falló varias veces antes de pedir ayuda, el login puede responderle `429` durante unos 15 minutos aunque la temporal sea correcta (ver [Límite de peticiones](#límite-de-peticiones)).

## Ejecutar los tests

Los tests de integración usan un PostgreSQL real. `docker compose` crea una base de datos `barbershop_test` en el primer arranque. Apunta los tests a ella y ejecuta pytest:

```powershell
$env:TEST_DATABASE_URL = "postgresql+psycopg://USUARIO:CONTRASEÑA@localhost:5433/barbershop_test"
pytest
```

La misma suite se ejecuta en GitHub Actions contra un servicio PostgreSQL. Ese workflow también ejecuta `pip-audit` sobre las dependencias y falla si alguna tiene vulnerabilidades conocidas.

## Limitaciones

- Un barbero tiene un único bloque de trabajo por día de la semana (sin turnos partidos). Los días de la semana se numeran desde `0` (lunes).
- Una sola zona horaria (`Europe/Madrid`). Los días con cambio de hora no se tratan de forma especial.
- El límite de peticiones es en memoria y por instancia, y solo cubre la autenticación (ver [Límite de peticiones](#límite-de-peticiones)).
- Las citas no se pueden reprogramar, y una cita que ya ha empezado no se puede cancelar.

## Stack técnico

Python, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL, Docker, pytest, GitHub Actions
