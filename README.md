# ReqFlow IA

ReqFlow IA centraliza solicitudes de soporte, errores y mejoras de distintos proyectos. Los Analistas pueden registrar solicitudes textuales, consultar sus registros, revisar propuestas generadas con IA y gestionar incidencias dentro de sus proyectos autorizados. La creación de tareas en Jira está prevista para una segunda etapa.

Consultá el [manual de usuario](docs/manual-de-usuario.md) y el [índice de documentación](docs/README.md).

Para publicar la demo de los cinco flujos, seguí la [guía de despliegue y verificación en Render y Neon](docs/despliegue-demo.md).

## Stack inicial

- Backend: Python 3.12, FastAPI, SQLAlchemy 2 y Alembic.
- Frontend: React 19, TypeScript 5, Vite 6 y Material UI 7.
- Base de datos: PostgreSQL 16.
- Entorno local: Docker Compose.

## Requisitos

- Docker y Docker Compose v2.
- Git.

No es necesario instalar Python, Node.js ni PostgreSQL en el equipo para ejecutar el entorno.

## Inicio rápido

```bash
cp .env.example .env
docker compose up --build
```

La primera ejecución construye las imágenes e instala las dependencias dentro de los contenedores. Para detener los servicios, usar `Ctrl+C` y luego:

```bash
docker compose down
```

Los datos de PostgreSQL se conservan en un volumen de Docker. Para eliminarlos junto con los contenedores, ejecutar `docker compose down -v`.

## URLs locales

- Frontend: <http://localhost:5173>
- API: <http://localhost:8001>
- Documentación interactiva de la API: <http://localhost:8001/docs>
- Estado de la API: <http://localhost:8001/health>
- PostgreSQL: `localhost:5432`

El endpoint `/health` confirma que la API está disponible; no realiza todavía una comprobación de la base de datos.

## Backend

La API y Alembic están en `backend/`. SQLAlchemy 2 usa PostgreSQL y Alembic gestiona el esquema de autenticación, proyectos, solicitudes e historial.

Para ejecutar las pruebas de la API dentro del contenedor:

```bash
docker compose exec backend pytest
```

Para aplicar las migraciones:

```bash
docker compose exec backend alembic upgrade head
```

Para generar migraciones futuras luego de cambiar los modelos:

```bash
docker compose exec backend alembic revision --autogenerate -m "descripcion"
docker compose exec backend alembic upgrade head
```

El seed crea una organización local, los tres roles, tres proyectos y cuatro cuentas de Analista. Antes de ejecutarlo, definí en tu `.env` las variables `SEED_ANALISTA_A_PASSWORD`, `SEED_ANALISTA_B_PASSWORD`, `SEED_ANALISTA_INACTIVO_PASSWORD` y `SEED_ANALISTA_TEMPORAL_PASSWORD` con valores propios que cumplan `PASSWORD_MIN_LENGTH`. No se incluyen contraseñas de seed en el repositorio.

```bash
docker compose exec backend python -m app.scripts.seed
```

El seed es idempotente: crea datos faltantes y conserva filas existentes. No restablece contraseñas de cuentas que ya existan.

El límite por dirección IP vive en memoria del proceso y está pensado para la instancia local única de Compose. Para varias réplicas hace falta un almacenamiento compartido.

## Estructura

```text
backend/      API FastAPI, acceso a datos y migraciones Alembic
frontend/     Aplicación React con TypeScript y Material UI
docs/         Documentación técnica y manual de usuario
```
