# Barbershop Booking API

[![CI](https://github.com/daniifdz/barbershop-booking-api/actions/workflows/ci.yml/badge.svg)](https://github.com/daniifdz/barbershop-booking-api/actions/workflows/ci.yml)

🇬🇧 [English](README.md)

API REST para la reserva de citas en una barbería. Construida con FastAPI y PostgreSQL, contenerizada con Docker, probada con pytest y verificada en cada push con GitHub Actions.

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

## Resumen de la API

| Método | Ruta                         | Acceso                    | Descripción                               |
| ------ | ---------------------------- | ------------------------- | ----------------------------------------- |
| POST   | `/auth/register`             | público                   | Crear una cuenta                          |
| POST   | `/auth/login`                | público                   | Obtener un token de acceso                |
| GET    | `/auth/me`                   | con sesión                | Usuario actual                            |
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
- **Códigos de estado.** `404` para recursos que no existen, `422` para valores que rompen reglas fijas (fechas pasadas, fuera del horario, ids fuera de rango), `409` para conflictos con el estado actual (hueco ocupado, ya cancelada).
- **Autorización a nivel de objeto.** Cada usuario solo accede a sus propias citas. Una cita que no existe y una que no es tuya devuelven el mismo `404`, así que no se pueden sondear ids.
- **Errores y trazabilidad.** Cada respuesta lleva una cabecera `X-Request-ID` que también aparece en cada línea de log. Los errores inesperados devuelven un `500` genérico con ese id y guardan el detalle en los logs.
- **Lógica de negocio pura.** Los cálculos de horario y de huecos son funciones simples, probadas con tests unitarios sin base de datos.

## Ejecutar los tests

Los tests de integración usan un PostgreSQL real. `docker compose` crea una base de datos `barbershop_test` en el primer arranque. Apunta los tests a ella y ejecuta pytest:

```powershell
$env:TEST_DATABASE_URL = "postgresql+psycopg://USUARIO:CONTRASEÑA@localhost:5433/barbershop_test"
pytest
```

La misma suite se ejecuta en GitHub Actions contra un servicio PostgreSQL.

## Limitaciones

- Un barbero tiene un único bloque de trabajo por día de la semana (sin turnos partidos). Los días de la semana se numeran desde `0` (lunes).
- Una sola zona horaria (`Europe/Madrid`). Los días con cambio de hora no se tratan de forma especial.
- Sin limitación de peticiones (rate limiting).
- Las citas no se pueden reprogramar, y una cita que ya ha empezado no se puede cancelar.

## Stack técnico

Python, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL, Docker, pytest, GitHub Actions
