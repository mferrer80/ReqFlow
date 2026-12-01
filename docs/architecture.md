# Arquitectura

ReqFlow IA usa un monolito modular con una aplicación web, una API FastAPI y PostgreSQL. WF-01 aporta autenticación por cookie de sesión, cambio obligatorio de contraseña temporal y autorización de proyectos. WF-03 reutiliza esa sesión para registrar solicitudes textuales y devolver un recibo. WF-02 permite que cada Analista consulte las solicitudes que registró en proyectos donde mantiene acceso. El [estado de implementación](estado-implementacion.md) detalla el alcance, el arranque local y las pruebas.

## Componentes

- `backend/app/api/routes` publica el estado de la API, la autenticación, los proyectos autorizados y las operaciones de alta y consulta de solicitudes.
- `backend/app/auth`: hash Argon2id, validación de sesiones, protección de cambio de contraseña y límite de login por IP.
- `backend/app/models` define las entidades de autenticación, proyectos, solicitudes, estados e historial.
- `backend/app/services` protege el mensaje y registra la solicitud y su historial en una transacción con control de idempotencia.
- `backend/app/db`: base declarativa y conexión SQLAlchemy mediante `DATABASE_URL`.
- `backend/migrations`: esquema versionado con Alembic.
- `backend/app/scripts/seed.py`: datos locales de demostración; requiere contraseñas en variables `SEED_*`.
- `frontend/src` contiene la aplicación React con TypeScript y Material UI, el shell autenticado, el formulario de alta y las pantallas de consulta.
- `docs` contiene la documentación técnica y el manual de usuario.

Docker Compose conecta los tres servicios en una red local. El backend espera a que PostgreSQL esté saludable y el frontend espera a que la API responda al healthcheck.

Las rutas `POST`, `PUT`, `PATCH` y `DELETE` exigen un `Origin` o `Referer` permitido por `ALLOWED_ORIGINS`; CORS también limita sus orígenes a esa lista exacta. El rate limit por IP es de proceso único y no comparte estado entre réplicas.

La API valida asignación al proyecto, rol en la organización y vigencia del proyecto y de la organización. Para consultar una solicitud, también verifica que el Analista sea quien la registró. El listado devuelve solo las solicitudes visibles y el frontend aplica los filtros y el ordenamiento sobre ese conjunto.
