Rol: sos un ingeniero que implementa el BACKEND del inicio de sesión de ReqFlow IA,
un proyecto existente (Python + FastAPI, PostgreSQL, docker compose; el frontend es
React + TypeScript + Material UI y se implementa aparte). Trabajá sobre lo que ya
existe; no regeneres la estructura del proyecto.

ALCANCE (cerrado)
Incluido: login, logout, GET /api/auth/me, cambio obligatorio de contraseña
temporal, sesiones en servidor, demora creciente ante fallos, límite por dirección,
autorización de proyectos y script de seed.
Excluido (NO implementar): alta/edición de usuarios, restablecimiento de contraseña
por el Administrador (solo existe el estado que ese flujo dejaría: bandera de cambio
obligatorio), CRUD de organizaciones, solicitudes, incidencias, adjuntos, IA, JIRA,
MFA, recuperación por correo, auditoría técnica de accesos.
Contexto: UNA organización precargada, varios proyectos y usuarios con rol Analista
cargados solo por seed. Se conserva el modelo completo del diseño (organización,
roles, asignaciones) sin lógica multi-organización ni selector de organización.

REGLAS DEL DISEÑO (si el documento ReqFlow_IA_Entrega_Integral.pdf está en el repo,
por ejemplo en /docs, leelo y prevalece sobre este resumen; avisame de diferencias)
- Mismo error exista o no la cuenta, texto exacto:
  "Usuario o contraseña incorrectos. Esperá antes de reintentar."
- 3 intentos fallidos sin demora; luego esperas de 2, 4 y 8 s hasta un máximo de 30 s.
  Interpretación a aplicar: tras el fallo n consecutivo (n >= 3), la espera es
  min(30, 2^(n-2)) segundos (2, 4, 8, 16, 30...).
- Sin bloqueo de cuenta y sin recuperación autónoma por correo.
- Contraseña temporal: un solo uso, con vencimiento, cambio obligatorio. Con temporal
  el usuario solo puede cambiar la contraseña o cerrar sesión.
- Autenticación propia, sin MFA. Hash seguro. Sesiones protegidas. Secretos fuera de
  Git; no registrar contraseñas ni tokens en logs.
- Autorizar cada recurso en el backend por organización, rol y proyecto; cambiar un
  identificador o un filtro no amplía permisos.

PARÁMETROS PENDIENTES (propuestas del documento, NO definitivos): todos por variable
de entorno, con estos valores de desarrollo en .env.example
- PASSWORD_MIN_LENGTH=12
- SESSION_IDLE_MINUTES=30 y SESSION_ABSOLUTE_HOURS=8
- LOGIN_IP_LIMIT_PER_MIN=10
- LOGIN_FALLOS_VENTANA_MIN=15: reinicia el contador tras ese tiempo sin fallos (el
  documento no lo define; es una propuesta de este prompt)
- PASSWORD_TEMPORAL_TTL_HORAS: SIN valor por defecto en el código (el documento no lo
  define). En .env.example dejá un valor de desarrollo con el comentario "PENDIENTE
  DE DECISIÓN DEL EQUIPO".
- ALLOWED_ORIGINS, TRUSTED_PROXIES, SESSION_COOKIE_SECURE.

PASO 0: SOLO LECTURA (no modifiques nada todavía)
1. Leé modelos, migraciones, ORM (el documento nombra SQLAlchemy y Alembic como
   candidatas: usá lo que exista), routers, configuración, docker-compose,
   .env.example y tests.
2. Detectá qué entidades existen (organizacion, usuario, rol, usuarioRol, proyecto,
   usuarioProyecto) y cuáles faltan. Creá solo las faltantes, respetando los nombres
   y la convención del repo.
3. Entregame un plan: esquema (tablas, claves, índices, restricciones), endpoints,
   variables de entorno y estrategia de pruebas. Esperá mi confirmación antes de
   modificar archivos.

MODELO (campos del diseño)
- organizacion: id, nombre único, descripcion opcional, autorizaIAExterna=false,
  activo, fechaRegistro.
- usuario: id, nombre, apellido, email ÚNICO (global), passwordHash, activo,
  fechaRegistro, fechaUltAcceso, debeCambiarPassword, passwordTemporalVence opcional.
  Columna adicional que agregás: passwordTemporalUsadaEn (nullable).
- rol (catálogo de 3: Solicitante, Analista, Administrador) y usuarioRol
  (idUsuario, idRol, idOrganizacion), UNIQUE(usuario, rol, organización).
- proyecto: id, nombre (único por organización), descripcion, activo, fechaRegistro,
  idOrganizacion. usuarioProyecto: idUsuario, idProyecto, asignación única.
- Tablas nuevas de soporte: sesion (id, idUsuario, tokenHash, creadaEn,
  ultimaActividad, revocadaEn nullable) e intentoAcceso (clave: email normalizado;
  fallosConsecutivos, ultimoFallo, proximoIntentoPermitido).
- passwordHash con argon2id (librería estándar; nada casero). Nunca texto plano.

SESIÓN
- Token opaco aleatorio de al menos 256 bits en cookie httpOnly, SameSite=Lax,
  Path=/, Secure configurable (SESSION_COOKIE_SECURE; en local sin HTTPS va en false
  con comentario en .env.example). En la base se guarda solo el hash SHA-256.
- Es válida si no está revocada, ahora - ultimaActividad < SESSION_IDLE_MINUTES y
  ahora - creadaEn < SESSION_ABSOLUTE_HOURS. Actualizá ultimaActividad en cada
  request autenticado (como mucho una vez por minuto).
- Cada login exitoso emite un token NUEVO y actualiza fechaUltAcceso.
- CSRF: en POST/PUT/PATCH/DELETE verificá que Origin (o Referer si falta Origin)
  esté en ALLOWED_ORIGINS; si no, 403.
- CORS: solo si el frontend corre en otro origen; con credenciales y orígenes
  exactos de ALLOWED_ORIGINS, nunca "*". Si el repo usa proxy de mismo origen en
  desarrollo, mantenelo.
- Dirección del cliente: solo desde un proxy confiable (TRUSTED_PROXIES); no confíes
  a ciegas en X-Forwarded-For.

ENDPOINTS (cuerpos de error siempre {codigo, mensaje})
POST /api/auth/login  {email, password}
  Orden: 1) límite por dirección; 2) normalizar email (trim, minúsculas);
  3) consultar intentoAcceso por email, exista o no la cuenta; 4) buscar usuario, y
  si no existe ejecutar una verificación argon2 contra un hash señuelo para igualar
  tiempos; 5) validar.
  - Límite por dirección superado: 429 LIMITE_POR_DIRECCION con Retry-After. No
    modifica contadores de cuenta ni bloquea la cuenta.
  - Dentro de una espera vigente: 429 ESPERA_REQUERIDA, Retry-After y esperaSegundos,
    sin evaluar la contraseña, con el mensaje único del diseño.
  - Falla: 401 CREDENCIALES_INVALIDAS, mismo cuerpo y mismo mensaje para: cuenta
    inexistente, contraseña incorrecta, usuario inactivo, sin rol en una organización
    activa, temporal vencida o ya usada. Todo fallo suma al contador, también el de
    emails inexistentes, para que el comportamiento observable sea idéntico.
  - Éxito: reiniciar el contador, crear sesión, 200 con
    {usuario:{id,nombre,apellido,email}, roles:[{rol,idOrganizacion}],
    debeCambiarPassword}. Si el login fue con temporal, marcar
    passwordTemporalUsadaEn (lectura estricta de "un solo uso").
POST /api/auth/logout: revoca la sesión y borra la cookie. Idempotente, 204.
GET /api/auth/me: mismo cuerpo que el login exitoso; 401 sin sesión válida.
POST /api/auth/cambiar-password  {nuevaPassword, confirmacion}
  - Solo permitido si debeCambiarPassword=true; si no, 403 CAMBIO_NO_PERMITIDO.
  - Valida: coinciden (PASSWORD_NO_COINCIDE), largo mínimo (PASSWORD_CORTA), no es
    una contraseña muy común usando una lista LOCAL, sin consultar servicios externos
    (PASSWORD_COMUN; si no conseguís una lista confiable, implementá solo el largo y
    avisame), distinta de la actual (PASSWORD_IGUAL_A_ACTUAL). Errores 422.
  - Éxito: nuevo hash, debeCambiarPassword=false, limpiar passwordTemporalVence y
    passwordTemporalUsadaEn, revocar TODAS las demás sesiones del usuario, rotar el
    token de la actual. 204.
Estado de cambio obligatorio: mientras debeCambiarPassword=true, cualquier endpoint
autenticado salvo me, cambiar-password y logout responde 403
CAMBIO_PASSWORD_REQUERIDO. Implementalo en la dependencia compartida, no endpoint
por endpoint.
GET /api/proyectos
  Devuelve [{id, nombre, descripcion}] solo de proyectos activos tales que existe
  usuarioProyecto del usuario Y el usuario tiene un rol en la organización del
  proyecto Y la organización está activa. El filtro va en la consulta SQL, no en
  Python.
GET /api/proyectos/{id}
  Extra a este prompt (no figura en el contrato del documento): proyecto no
  autorizado y proyecto inexistente responden 404 idénticos.

SEED (idempotente: correrlo dos veces no duplica ni falla)
- Una organización activa, los 3 roles, al menos 3 proyectos y estos usuarios con
  emails @ejemplo.test: analista A (proyectos 1 y 2), analista B (proyecto 2 y
  proyecto 3), un analista inactivo, y un analista con debeCambiarPassword=true y
  temporal vigente. El proyecto 3 NO debe estar asignado a A: sin eso, la prueba de
  autorización pasa trivialmente.
- Contraseñas desde variables de entorno (SEED_*), nunca hardcodeadas en el código.
- Documentá cómo correrlo dentro de docker compose.

CRITERIOS DE ACEPTACIÓN (con tests automatizados y evidencia; casos CP del documento)
1. Login válido: cookie httpOnly, y /api/auth/me devuelve usuario y roles.
2. Cuenta inexistente, contraseña incorrecta e inactivo: respuestas idénticas
   (mismo código, cuerpo y mensaje). CP-08.
3. Tras 3 fallos, las esperas siguen 2, 4, 8, 16, 30 s; un intento dentro de la
   espera da 429 sin evaluar la contraseña; la cuenta nunca queda bloqueada. Usá un
   reloj inyectable, sin dormir en los tests.
4. Más de LOGIN_IP_LIMIT_PER_MIN intentos desde una dirección: 429 de límite, sin
   afectar la cuenta. CP-09.
5. Sesión vencida por inactividad y por duración absoluta: 401.
6. Contraseña temporal vencida o ya usada: rechazada con el error único. CP-12.
7. Con temporal: solo me, cambiar-password y logout; el resto da 403. Contraseña
   corta o muy común: rechazada (CP-10). Tras el cambio, las otras sesiones del
   usuario quedan inválidas.
8. A lista solo sus proyectos; pedir por ID el proyecto 3 devuelve 404. CP-06.
9. POST con Origin no permitido: 403.
10. El seed corrido dos veces deja la base idéntica.
Los tests no deben imprimir contraseñas ni tokens.

REGLAS
- Cambios aditivos; no sobrescribas archivos existentes sin avisarme.
- Nada destructivo (down -v, DROP, reset de volúmenes) sin mi confirmación.
- Distinguí lo VERIFICADO (ejecutado) de lo INFERIDO. Si no podés ejecutar algo
  (por ejemplo, sin acceso a Docker), decilo y detenete.
- Al terminar, entregame el contrato final (rutas, códigos, cuerpos) para pasárselo
  al prompt de frontend, y la lista de lo que NO verificaste.

Empezá solo por el Paso 0.