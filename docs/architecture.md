# Arquitectura

ReqFlow IA usa un monolito modular con una aplicación web, una API FastAPI y PostgreSQL. El backend incluye autenticación por cookie de sesión, cambios obligatorios de contraseña temporal y autorización de proyectos por asignación y organización activa.

## Componentes

- `backend/app/api/routes`: health, autenticación y proyectos autorizados.
- `backend/app/auth`: hash Argon2id, validación de sesiones, protección de cambio de contraseña y límite de login por IP.
- `backend/app/models`: organización, usuario, rol, asignaciones, proyecto, sesión e intentos de acceso.
- `backend/app/db`: base declarativa y conexión SQLAlchemy mediante `DATABASE_URL`.
- `backend/migrations`: esquema versionado con Alembic.
- `backend/app/scripts/seed.py`: datos locales de demostración; requiere contraseñas en variables `SEED_*`.
- `frontend/src`: aplicación React con TypeScript y Material UI.
- `docs`: documentación técnica del proyecto.

Docker Compose conecta los tres servicios en una red local. El backend espera a que PostgreSQL esté saludable y el frontend espera a que la API responda al healthcheck.

Las rutas `POST`, `PUT`, `PATCH` y `DELETE` exigen un `Origin` o `Referer` permitido por `ALLOWED_ORIGINS`; CORS también limita sus orígenes a esa lista exacta. El rate limit por IP es de proceso único y no comparte estado entre réplicas.
