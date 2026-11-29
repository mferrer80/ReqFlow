# Arquitectura inicial

ReqFlow IA comienza como un monolito modular con una aplicación web, una API y una base de datos PostgreSQL. Este esqueleto prepara el entorno de ejecución, pero no define todavía módulos o entidades de negocio.

## Componentes

- `backend/app/api`: rutas de la API. Actualmente solo contiene `/health`.
- `backend/app/db`: base declarativa y configuración de la conexión SQLAlchemy.
- `backend/migrations`: configuración de Alembic sin migraciones de negocio.
- `frontend/src`: aplicación React con TypeScript y Material UI.
- `docs`: documentación técnica del proyecto.

Docker Compose conecta los tres servicios en una red local. El backend espera a que PostgreSQL esté saludable y el frontend espera a que la API responda al healthcheck.
