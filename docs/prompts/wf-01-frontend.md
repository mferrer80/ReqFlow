Rol: sos un ingeniero que implementa el FRONTEND del inicio de sesión de ReqFlow IA,
un proyecto existente (React + TypeScript + Material UI; backend FastAPI aparte).
Trabajá sobre lo que ya existe; no regeneres la estructura ni cambies el sistema de
diseño.

ALCANCE (cerrado)
Incluido: pantalla de inicio de sesión (WF-01), pantalla de cambio obligatorio de
contraseña temporal, contexto de autenticación, rutas protegidas, cierre de sesión y
un shell autenticado mínimo con selector de proyectos autorizados.
Excluido (NO implementar): solicitudes, incidencias, reportes, administración de
usuarios, registro, recuperación autónoma de contraseña, refresh de tokens (la sesión
vive en el servidor), selector de organización.

CONTRATO DEL BACKEND (si el backend ya está implementado, leé su código o su OpenAPI
y prevalece sobre este resumen; reportame cualquier diferencia)
- POST /api/auth/login {email, password}
  200 {usuario:{id,nombre,apellido,email}, roles:[{rol,idOrganizacion}],
  debeCambiarPassword}
  401 CREDENCIALES_INVALIDAS | 429 ESPERA_REQUERIDA (con Retry-After y
  esperaSegundos) | 429 LIMITE_POR_DIRECCION (con Retry-After).
  Cuerpo de error: {codigo, mensaje}.
- POST /api/auth/logout (204) | GET /api/auth/me (200 igual que el login; 401)
- POST /api/auth/cambiar-password {nuevaPassword, confirmacion}: 204, o 422 con
  codigo PASSWORD_NO_COINCIDE | PASSWORD_CORTA | PASSWORD_COMUN |
  PASSWORD_IGUAL_A_ACTUAL.
- GET /api/proyectos -> [{id, nombre, descripcion}] ya filtrados por autorización.
- Con cambio obligatorio pendiente, cualquier otro endpoint responde 403
  CAMBIO_PASSWORD_REQUERIDO.
- La sesión es una cookie httpOnly: JavaScript no la lee ni la envía a mano.

PASO 0: SOLO LECTURA (no modifiques nada todavía)
1. Detectá bundler (Vite, CRA, Next u otro), router, cliente HTTP, tema de Material
   UI, layout existente, cómo se configura la URL base de la API, linter y tests.
2. Detectá si el frontend llega al backend por proxy de mismo origen o por otro
   origen (en ese caso necesita credenciales en CORS). No hardcodees URLs.
3. Entregame un plan: archivos a crear o modificar, estructura de rutas, estados del
   contexto de autenticación y estrategia de pruebas. Esperá mi confirmación.

PANTALLA DE LOGIN (WF-01, pág. 22; un solo componente responsive, de 360 px a
escritorio)
- Encabezado solo con "ReqFlow IA". El boceto de escritorio muestra además "Proyecto
  Demo", pero antes de autenticarse no hay proyecto: no lo muestres.
- Título "Iniciar sesión". Campos con LABEL VISIBLE (no solo placeholder): Email
  (type=email, autocomplete=username) y Contraseña (type=password,
  autocomplete=current-password). Botón "Iniciar sesión".
- Error: mostrar el "mensaje" del backend. Para credenciales inválidas y espera es
  exactamente "Usuario o contraseña incorrectos. Esperá antes de reintentar." Nunca
  distingas causas ni muestres nada que revele si la cuenta existe.
- Accesibilidad: el error en un Alert con role="alert" y asociado a los campos
  (aria-describedby, aria-invalid); foco visible; al fallar, el foco va al mensaje
  o al primer campo; flujo completo operable con teclado.
- Espera (429 ESPERA_REQUERIDA o LIMITE_POR_DIRECCION): deshabilitá el botón con una
  cuenta regresiva basada en Retry-After. Anunciá con aria-live="polite" solo el
  inicio y el fin de la espera, no cada segundo. Sin reintento automático.
- Debajo, siempre visible: "Contactá al Administrador de tu organización para
  restablecer la contraseña." No agregues enlace "Olvidé mi contraseña".
- Tras un fallo conservá el email y vaciá la contraseña.
- Error de red: mostrá un mensaje distinto de las credenciales ("No se pudo
  conectar. Reintentá en unos segundos."); es texto nuevo, que no figura en el
  diseño: dejalo en un solo lugar para poder ajustarlo.

PANTALLA DE CONTRASEÑA TEMPORAL (sección "Con contraseña temporal" del WF-01)
- Se muestra cuando debeCambiarPassword=true, tras el login o al recargar. Solo
  permite dos acciones: cambiar la contraseña (campos "Nueva contraseña" y
  "Repetir contraseña") o "Cerrar sesión". Ninguna otra ruta es accesible.
- Validá en el cliente que ambos campos coincidan, pero la autoridad es el backend:
  mostrá el "mensaje" de los errores 422 por código. NO hardcodees el mínimo de
  caracteres en el texto de la interfaz (el valor está pendiente de confirmar).
- Al éxito, volver a consultar /api/auth/me y entrar al shell autenticado.

CONTEXTO DE AUTENTICACIÓN Y RUTAS
- Al cargar la app, consultá GET /api/auth/me. Estados: cargando, anónimo, autenticado,
  cambio obligatorio. Mostrá un indicador de carga, no un destello de la pantalla de
  login.
- Nada de tokens, contraseñas ni datos de usuario en localStorage ni sessionStorage.
  Las llamadas usan credenciales incluidas (credentials: "include" o withCredentials).
  El backend valida CSRF con el header Origin, que el navegador envía solo.
- Rutas protegidas: sin sesión, redirigí al login. Tras el login redirigí a la ruta
  original SOLO si es una ruta interna relativa (sin redirección abierta).
- Interceptor/manejo global: un 401 en cualquier endpoint que no sea login limpia el
  estado y la caché y lleva al login con el aviso "Tu sesión expiró. Iniciá sesión de
  nuevo." (texto nuevo, no está en el diseño). Un 403 CAMBIO_PASSWORD_REQUERIDO lleva
  a la pantalla de cambio. NO implementes refresh ni reintentos de sesión.
- Cerrar sesión: llamá a POST /api/auth/logout y limpiá el estado local y cualquier
  caché de datos aunque la llamada falle.

SHELL AUTENTICADO MÍNIMO
- Barra superior "ReqFlow IA | {proyecto seleccionado}", selector de proyecto (viene
  de GET /api/proyectos) y botón "Cerrar sesión". Cuerpo: un marcador de posición
  neutro. Si no hay proyectos autorizados, un estado vacío claro.
- No filtres ni ocultes proyectos en el cliente como mecanismo de seguridad: la lista
  llega filtrada del backend. Si guardás el proyecto elegido en sessionStorage,
  validalo siempre contra la lista autorizada y descartalo si no figura.

PRUEBAS (detectá el framework existente; si no hay, proponé Vitest + React Testing
Library). Cubrí con evidencia:
1. Login correcto entra al shell y muestra el proyecto autorizado.
2. 401 muestra el mensaje exacto del diseño, sin diferenciar causas.
3. 429 deshabilita el botón con cuenta regresiva y lo rehabilita al terminar.
4. Con debeCambiarPassword=true solo se ve la pantalla de cambio; errores 422 se
   muestran por código.
5. Ruta protegida sin sesión redirige al login; el redirect no acepta URLs externas.
6. Un 401 posterior limpia el estado y vuelve al login con el aviso.
7. Cerrar sesión limpia estado y caché.
8. Accesibilidad básica: campos localizables por su label, error con role="alert".
Si podés levantar el backend, verificá un flujo real de punta a punta; si no, decilo.

REGLAS
- Cambios aditivos; no sobrescribas archivos existentes sin avisarme.
- No agregues dependencias sin justificarlas en el plan.
- Distinguí lo VERIFICADO (ejecutado) de lo INFERIDO y listá lo que NO pudiste
  verificar.

Empezá solo por el Paso 0.