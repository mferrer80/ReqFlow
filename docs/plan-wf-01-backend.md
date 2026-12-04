# Plan de implementación — WF-01 backend

## Alcance y fuentes

Leí completos `docs/prompts/wf-01-backend.md` y `docs/prompts/wf-01-frontend.md`, además del PDF `docs/ReqFlow_IA_Entrega_Integral.pdf` (hash SHA-256 `ffad304545f7431107c84c0fcc767f16bb7828ce72899e64c025acee46aed105`, igual al archivo de diseño indicado). Revisé visualmente A5 (págs. 15–17), A6 (págs. 18–19), WF-01 (pág. 22), A8 (págs. 30–32) y CP-06 a CP-12 (pág. 81).

El alcance se limita a login/logout/me, contraseña temporal obligatoria, sesiones, limitación de intentos, autorización de proyectos y seed. No incluye administración de usuarios, restablecimiento administrativo, solicitudes, incidencias, adjuntos, IA, JIRA, MFA, recuperación por correo ni auditoría técnica.

## Estado verificado del repositorio

- El árbol de trabajo contiene FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16 y Docker Compose. El backend parte de `python:3.12-slim`, el frontend de `node:22-alpine` y la base de `postgres:16-alpine`.
- El frontend existente usa React 19, TypeScript, Vite y Material UI. Se comunica desde `localhost:5173` con la API en `localhost:8001`; la API escucha internamente en el puerto 8000.
- En el árbol de trabajo ya existen modelos, una migración, routers de autenticación y proyectos, seed y pruebas para este alcance. Esos cambios figuran sin commit en `git status`; los consideraré estado actual y no regeneraré estructura ni editaré la migración existente.
- No encontré `AGENTS.md`. La persistencia usa SQLAlchemy y Alembic. README indica aplicar migraciones con `alembic upgrade head`; Compose no ejecuta migraciones automáticamente.
- Compose define `db` → `backend` → `frontend`, con dependencias por healthcheck. PostgreSQL tiene healthcheck; el backend comprueba `/health`, que no valida conexión a la base.
- El cliente de Docker Compose está instalado (`v5.7.1`). En modo sandbox normal, `docker compose ps` recibe `permission denied` al abrir `unix:///Users/paolaritafinos/.docker/run/docker.sock`; con acceso elevado, la consulta sí funcionó. Verificó backend y Postgres `healthy` y frontend `Up`.
- Los tests existentes usan pytest, FastAPI TestClient y SQLite en memoria; el reloj de autenticación es reemplazable en tests. No encontré una lista local de contraseñas comunes.

## Esquema a conservar y completar

Mantener las convenciones observadas: tablas `organizacion`, `usuario`, `rol`, `usuarioRol`, `proyecto`, `usuarioProyecto`, `sesion` e `intentoAcceso`; UUID como identificador; nombres de columnas del diseño; SQLAlchemy 2 y migraciones Alembic. No tocar la migración `a20261129auth.py`; cualquier diferencia se agregará en una migración posterior.

| Tabla | Claves, índices y restricciones | Campos relevantes |
| --- | --- | --- |
| `organizacion` | PK `id`; `UNIQUE(nombre)` | nombre, descripción, `autorizaIAExterna=false`, activo, fechas |
| `usuario` | PK `id`; `UNIQUE(email)` global | nombre, apellido, `passwordHash`, activo, fechas de registro/acceso, cambio obligatorio, vencimiento y uso de contraseña temporal |
| `rol` | PK `id`; `UNIQUE(nombre)` | catálogo Solicitante, Analista y Administrador |
| `usuarioRol` | PK compuesta `(idUsuario,idRol,idOrganizacion)` y FK a usuario, rol y organización | asignación de rol dentro de la organización |
| `proyecto` | PK `id`; FK organización; `UNIQUE(idOrganizacion,nombre)`; índice `(idOrganizacion,activo)` | nombre, descripción, activo y fechas |
| `usuarioProyecto` | PK compuesta `(idUsuario,idProyecto)`; índice por proyecto; FKs | asignación única de proyecto |
| `sesion` | PK `id`; FK usuario; `UNIQUE(tokenHash)`; índice `(idUsuario,revocadaEn)` | hash SHA-256 del token, creación, actividad, revocación |
| `intentoAcceso` | PK `emailNormalizado`; `CHECK(fallosConsecutivos >= 0)`; índice por próximo intento | fallos, último fallo y próximo intento permitido |

**Diferencia de especificación:** A5 (pág. 17) dice que todas las entidades llevan `fechaUltMod` como último atributo. Los campos enumerados en el prompt backend no la mencionan y los modelos/migración actuales tampoco la incluyen. Lo trato como requisito adicional del documento: agregar `fechaUltMod TIMESTAMPTZ NOT NULL DEFAULT now()` a las tablas de este alcance y mapear actualización automática en SQLAlchemy, mediante una migración nueva y aditiva. El resto de los campos y restricciones observados coincide con el diseño.

## Rutas y comportamiento a verificar

| Método y ruta | Resultado esperado |
| --- | --- |
| `POST /api/auth/login` | 200 con `{usuario, roles, debeCambiarPassword}` y cookie de sesión; 401 `CREDENCIALES_INVALIDAS`; 429 `ESPERA_REQUERIDA` o `LIMITE_POR_DIRECCION`, con `Retry-After` |
| `POST /api/auth/logout` | 204, revoca sesión si existe y elimina cookie; idempotente |
| `GET /api/auth/me` | 200 con el cuerpo de login; 401 sin sesión válida |
| `POST /api/auth/cambiar-password` | 204; 403 `CAMBIO_NO_PERMITIDO` o 422 con código de validación |
| `GET /api/proyectos` | Solo proyectos activos asignados, con rol del usuario en la organización activa |
| `GET /api/proyectos/{id}` | 200 autorizado; 404 idéntico si no existe o no está autorizado |

Los errores mantienen `{codigo,mensaje}`. Usar el texto genérico exacto del diseño para credenciales y espera. La demora por email normalizado será `min(30, 2^(n-2))` desde el tercer fallo; la contraseña temporal se consume al primer login exitoso, con TTL confirmado de 1 hora. El gate de cambio obligatorio se mantiene en la dependencia compartida. Las rutas de escritura verifican `Origin` o `Referer`; CORS permite el origen exacto configurado con credenciales.

## Variables de entorno

- Requeridas por la aplicación: `DATABASE_URL`, `PASSWORD_MIN_LENGTH=12`, `SESSION_IDLE_MINUTES=30`, `SESSION_ABSOLUTE_HOURS=8`, `LOGIN_IP_LIMIT_PER_MIN=10`, `LOGIN_FALLOS_VENTANA_MIN=15`, `PASSWORD_TEMPORAL_TTL_HORAS=1`, `ALLOWED_ORIGINS`, `SESSION_COOKIE_SECURE=false`.
- `TRUSTED_PROXIES` puede quedar vacío cuando no hay proxy confiable; el cliente se toma de la conexión directa.
- Compose/frontend también usan `API_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` y `VITE_API_BASE_URL`.
- El seed requiere `SEED_ANALISTA_A_PASSWORD`, `SEED_ANALISTA_B_PASSWORD`, `SEED_ANALISTA_INACTIVO_PASSWORD` y `SEED_ANALISTA_TEMPORAL_PASSWORD`. La inspección del `.env` no imprimió valores: no faltan nombres, pero las cuatro contraseñas de seed están vacías; `TRUSTED_PROXIES` también está vacío. El TTL local no coincide con la decisión confirmada. No se modificó `.env`.
- `.env.example` todavía muestra un TTL de desarrollo pendiente de 24 horas; el plan lo actualizará a 1 hora, sin copiar ni commitear `.env`.

## Pasos, commits y pruebas

1. **Modelos y migración:** agregar los campos de última modificación mediante nueva migración aditiva; conservar la migración existente. Probar esquema/modelos, ejecutar `alembic upgrade head` y comprobar estado sin drift.
2. **Seed:** verificar idempotencia por snapshot de filas y asignaciones; comprobar tres proyectos y que A no tenga el proyecto 3. Ejecutar el seed local solo cuando estén disponibles las cuatro contraseñas entregadas por el equipo.
3. **Sesiones y login:** revisar token aleatorio de 256 bits, hash almacenado, cookie protegida, normalización, hash señuelo, contador y espera; cubrir equivalencia de errores, ventana, reloj inyectable y límite de IP.
4. **Cambio de contraseña:** cubrir temporal vencida/usada, cambio obligatorio, validaciones, rotación del token e invalidación de otras sesiones. No hay lista local confiable de contraseñas comunes en el repo; conforme al prompt, cubrir el mínimo de longitud y reportar que `PASSWORD_COMUN` no se implementa.
5. **Proyectos:** comprobar el filtro en SQL por asignación, rol y organización activa; comprobar lista y 404 idéntico para proyecto ajeno/inexistente.
6. **Pruebas finales:** ejecutar el conjunto pytest completo, revisar contrato OpenAPI y migración. Mantener un commit por cada paso y detenerse si un paso falla; excluir `.env`, `docs/prompts/`, el PDF y `.vscode/` de los commits.

La estrategia requiere Docker Compose para ejecutar pruebas/migraciones dentro del entorno y para validar PostgreSQL. El socket sigue sin acceso desde el sandbox normal; los comandos Compose necesarios se ejecutarán con acceso elevado. La suite base pasó (14 tests) y Alembic confirmó `a20261129auth (head)` antes de implementar. No se ejecutó ningún comando destructivo.
