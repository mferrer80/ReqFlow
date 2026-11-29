# ReqFlow IA

ReqFlow IA centraliza solicitudes de soporte, errores y mejoras de distintos proyectos. Su MVP inicial se enfoca en el rol Analista. Esta primera etapa prepara la estructura técnica del proyecto; todavía no incluye funcionalidades de negocio, autenticación ni integración con IA.
Para la 2da etapa queda implementar creacion de tarea en JIRA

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

La API y Alembic están en `backend/`. La conexión SQLAlchemy se configura mediante `DATABASE_URL`. No se han definido entidades de negocio ni migraciones iniciales.

Para ejecutar las pruebas de la API dentro del contenedor:

```bash
docker compose exec backend pytest
```

Para crear y aplicar migraciones cuando se agreguen modelos:

```bash
docker compose exec backend alembic revision --autogenerate -m "descripcion"
docker compose exec backend alembic upgrade head
```

## Estructura

```text
backend/      API FastAPI, acceso a datos y migraciones Alembic
frontend/     Aplicación React con TypeScript y Material UI
docs/         Documentación técnica inicial
```

La descripción funcional existente se conserva como contexto del producto; la arquitectura base está documentada en [docs/architecture.md](docs/architecture.md).
