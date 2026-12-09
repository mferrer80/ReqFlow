# Demo de ReqFlow en Render Free y Neon Free

La rama `feature/deploy-demo` contiene un único servicio Docker. La imagen compila React con Vite y FastAPI sirve los archivos compilados, `/health`, `/docs` y `/api` bajo el mismo origen. El contenedor escucha en `0.0.0.0:$PORT`. Render termina HTTPS y la aplicación usa `RENDER_EXTERNAL_URL` para validar el origen de las escrituras. Para un dominio personalizado, configurá `ALLOWED_ORIGINS` con los orígenes HTTPS exactos, separados por coma. El arranque de desarrollo sigue disponible con `docker compose up --build`. [Puertos y HTTPS de Render](https://render.com/docs/web-services).

## Preparar Neon y publicar

1. Creá un proyecto **Free** en Neon con una base vacía y exclusiva de demo. En **Connect**, copiá la URL de conexión directa con los parámetros TLS de Neon, incluido `sslmode=require`. La aplicación acepta el prefijo `postgresql://` que entrega Neon y usa el driver `psycopg` instalado. Usá solo datos ficticios. [Conexión desde una aplicación](https://neon.com/docs/connect/connect-from-any-app).
2. En una terminal local, creá un archivo de entorno fuera del repositorio con permisos `0600`. Guardá allí `DATABASE_URL`, `ALLOWED_ORIGINS=http://localhost:10000` y las seis variables de contraseña de la tabla. Elegí valores distintos de al menos doce caracteres. Usá el formato `NOMBRE=valor` y mantené la terminal sin trazas de shell.

   | Cuenta ficticia | Rol | Variable de contraseña |
   | --- | --- | --- |
   | `analista.a@ejemplo.test` | Analista de Proyecto 1 y 2 | `SEED_ANALISTA_A_PASSWORD` |
   | `analista.b@ejemplo.test` | Analista de Proyecto 2 y 3 | `SEED_ANALISTA_B_PASSWORD` |
   | `analista.inactivo@ejemplo.test` | Analista inactivo | `SEED_ANALISTA_INACTIVO_PASSWORD` |
   | `analista.temporal@ejemplo.test` | Analista con cambio obligatorio | `SEED_ANALISTA_TEMPORAL_PASSWORD` |
   | `administrador@ejemplo.test` | Administrador de la organización, asignado a Proyecto 1 | `SEED_ADMINISTRADOR_PASSWORD` |
   | `solicitante@ejemplo.test` | Solicitante asignado a Proyecto 1 | `SEED_SOLICITANTE_PASSWORD` |

3. Desde la raíz del repositorio, asigná a `REQFLOW_DEMO_ENV` la ruta absoluta del archivo privado y ejecutá estos comandos. Corré la migración antes del primer deploy y antes de publicar cualquier versión que agregue migraciones. Ejecutá los comandos de a uno. Render Free carece de Shell y de tareas puntuales, así que este paso se hace desde Docker local. [Limitaciones de Render Free](https://render.com/docs/free).

   ```bash
   docker build -t reqflow-demo:local .
   docker run --rm --env-file "$REQFLOW_DEMO_ENV" reqflow-demo:local alembic upgrade head
   docker run --rm --env-file "$REQFLOW_DEMO_ENV" reqflow-demo:local alembic current
   docker run --rm --env-file "$REQFLOW_DEMO_ENV" reqflow-demo:local python -m app.scripts.seed --demo
   ```

   `alembic current` debe mostrar `h20261208wf05 (head)`. Podés repetir `upgrade head` y el seed. El seed agrega filas faltantes y conserva las contraseñas y los registros existentes. Cargalo cerca de la prueba de contraseña temporal, que vence una hora después de crear la cuenta y se consume en el primer inicio de sesión. El seed conserva ese vencimiento al repetirse.

4. Publicá `feature/deploy-demo` en GitHub con `git push -u origin feature/deploy-demo`. En el Dashboard de Render elegí **New → Blueprint**, conectá el repositorio y seleccioná esa rama y `render.yaml`. Revisá que el plan cree solo `reqflow-demo` como **Web Service**, Docker, **Free**. Cargá `DATABASE_URL` en el campo secreto del Blueprint. Las contraseñas de seed se usan desde el equipo que carga la base. El Blueprint configura despliegues manuales para aplicar primero las migraciones de cada actualización. [Creación del Blueprint](https://render.com/docs/infrastructure-as-code).
5. Una vez activo, abrí la URL HTTPS que informa Render. Comprobá `/health` y usá el login para comprobar también la conexión con Neon. En una instancia fría, esperá el arranque antes de repetir la prueba. Para comprobar persistencia, guardá el número de una solicitud, usá **Manual Deploy → Restart service**, esperá que el servicio vuelva a estar activo e iniciá sesión para abrir la misma solicitud. [Reinicio de un servicio](https://render.com/docs/deploys).

Para probar la imagen con un PostgreSQL de pruebas local, poné su URL en un archivo de entorno privado y agregá `--network` con la red donde esté PostgreSQL a los comandos de migración y seed cuando corresponda. Para iniciar la imagen en HTTP local, configurá `ALLOWED_ORIGINS=http://localhost:10000` y ejecutá `docker run --rm --env-file "$REQFLOW_DEMO_ENV" --network "$REQFLOW_TEST_NETWORK" -e PORT=10000 -e SESSION_COOKIE_SECURE=false -p 127.0.0.1:10000:10000 reqflow-demo:local`. Para verificar las cookies seguras en local, usá un proxy TLS en loopback, configurá `ALLOWED_ORIGINS` con su URL HTTPS y `SESSION_COOKIE_SECURE=true`.

## Comportamiento para verificar

- **Sesión.** En HTTPS, comprobá `Secure`, `HttpOnly`, `SameSite=Lax` y `Path=/` en `reqflow_session`. Después de cerrar sesión, `/api/auth/me` debe responder `401`. La demo usa un proceso y el límite de login toma la IP del par inmediato cuando `TRUSTED_PROXIES` está vacío. Si varios usuarios llegan por el mismo proxy, pueden compartir el límite y recibir `429`.
- **Groq.** La configuración por defecto deja desactivado el envío. Para probarlo con datos ficticios, configurá `GROQ_ENABLED=true`, `GROQ_API_KEY` como secreto y, si hace falta, `GROQ_MODEL` en Render. El modelo por defecto es `openai/gpt-oss-20b`. Ejecutá el seed con `--demo --autorizar-ia-externa` sobre la base de demo para habilitar también la autorización de la organización. Ingresá un mensaje sintético con dos pedidos independientes, ejecutá **Analizar con IA** y verificá las propuestas, la confirmación individual y el descarte. Ante un rechazo de configuración o del proveedor, comprobá el aviso y la continuidad manual. Podés revocar la autorización con el seed y `--demo --no-autorizar-ia-externa`. [Structured Outputs de Groq](https://console.groq.com/docs/structured-outputs).
- **Recuperación y adjuntos.** El login remite al Administrador. El MVP implementa el cambio de contraseña temporal del seed y carece de restablecimiento por correo o desde una pantalla administrativa. WF-03 acepta un mensaje textual y WF-05 registra una solución textual. Verificá el aviso y el cambio temporal en WF-01, y la ausencia de campos de archivo en esos formularios. Render Free tiene almacenamiento efímero. [Alcance de WF-01](plan-wf-01-backend.md) · [Estado del MVP](estado-implementacion.md) · [Almacenamiento de Render Free](https://render.com/docs/free).

## Casos de verificación

Usá el [manual de usuario](manual-de-usuario.md) y los contratos y casos de [estado de implementación](estado-implementacion.md). En local, ejecutá `pytest` en el backend con `REQFLOW_TEST_POSTGRES_URL` contra una base de pruebas dedicada para incluir concurrencia, y `npm test` en el frontend con `VITE_API_BASE_URL` vacío.

| Flujo | Caso integrado |
| --- | --- |
| WF-01 | Iniciá y cerrá sesión como Analista, Administrador y Solicitante. Comprobá los proyectos de cada cuenta, el rechazo de la cuenta inactiva y el cambio obligatorio de contraseña temporal. |
| WF-02 | Filtrá por número, abrí el detalle y recargá su URL. Volvé al listado y verificá que conserve el filtro. Probá el aislamiento con Analista B y la restricción de los otros roles. |
| WF-03 | Completá el formulario, abrí la confirmación y salí con **Volver**. Navegá a **Mis solicitudes** y comprobá que el borrador no aparezca. Repetí y confirmá. Comprobá el recibo y una única solicitud nueva. El backend devuelve `403` si Administrador o Solicitante intentan enviar el formulario. |
| WF-04 | Agregá una aclaración, verificá el rechazo sin autorización de IA y registrá una incidencia manual. Con Groq habilitado, analizá otra solicitud, editá y confirmá una propuesta y descartá otra. Verificá la incidencia resultante y el estado de la solicitud. |
| WF-05 | Abrí la incidencia desde la revisión, pasala a **En curso**, registrá la resolución y verificá **Resuelta**, el historial y el filtro del listado. Comprobá el acceso desde un proyecto sin asignación. |

## Resultados locales del 8 de diciembre de 2026

La suite de backend pasó 115 casos, incluidos los de concurrencia en PostgreSQL. La suite de frontend pasó 43 casos. La imagen se construyó, se aplicaron las migraciones en una base inicial vacía y se repitieron `alembic upgrade head` y el seed. El Blueprint pasó la validación contra el esquema publicado por Render.

| Flujo | Resultado en Chrome local, imagen Docker con proxy HTTPS y PostgreSQL 16 |
| --- | --- |
| WF-01 | Aprobado. Sesiones de los tres roles, alcance de proyectos, cuenta inactiva, cambio temporal, cookies seguras, control de origen y cierre de sesión. |
| WF-02 | Aprobado. Filtro por número, navegación al detalle, recarga directa, vuelta con el filtro y denegación de acceso según rol y proyecto. |
| WF-03 | Aprobado. Cancelación y salida sin escritura, alta única al confirmar, recibo y enmascaramiento. Validado el rechazo del alta para Administrador y Solicitante. |
| WF-04 | Aprobado. Rechazo sin autorización, aclaración y continuidad manual. Con Groq real se verificaron propuestas, edición, confirmación y descarte, con una única incidencia. |
| WF-05 | Aprobado. Listado filtrado, detalle, estado **En curso**, resolución, historial y restricción por proyecto. |

La solicitud y su resolución siguieron accesibles después de reiniciar el contenedor. El entorno Compose también permitió iniciar sesión, consultar los dos detalles y cerrar sesión con frontend y backend en puertos distintos.

## Resultados en Render y Neon

La instancia publicada sirve la interfaz y la API bajo el mismo dominio HTTPS. El esquema de Neon quedó en `h20261208wf05 (head)` y se verificó la carga de seis cuentas ficticias y tres proyectos. [Demo publicada](https://reqflow-demo.onrender.com).

| Prueba | Resultado en la demo publicada |
| --- | --- |
| WF-01 | Aprobados login y cierre como Analista, Administrador y Solicitante, alcance de proyectos, control de origen, cookie `Secure`, `HttpOnly` y `SameSite=Lax`, rechazo de la cuenta inactiva y cambio de contraseña temporal. |
| WF-02 | Aprobados filtro por número, detalle, recarga directa por HTTPS, regreso con el filtro y aislamiento por rol y proyecto. |
| WF-03 | Aprobados salida desde el diálogo sin alta, registro único al confirmar, enmascaramiento y recibo ficticio `SOL000001`. Administrador y Solicitante recibieron `403` al intentar el alta. Una sesión nueva recuperó la solicitud y su incidencia resuelta tras un arranque en frío y de nuevo después de un despliegue manual de Render. |
| WF-04 | Aprobados el rechazo cuando el análisis externo estaba deshabilitado, la aclaración, la continuidad manual y la restricción por rol y proyecto. Tras autorizar la organización en Neon y aplicar las variables de Render, Groq generó propuestas para `SOL000003`. Se verificaron la edición, la confirmación individual y el descarte, con una única incidencia y la revisión finalizada. |
| WF-05 | Aprobados detalle desde la revisión, cambio a **En curso**, resolución a **Resuelta**, historial, filtro del listado y restricción de acceso por rol y proyecto. |

Al configurar Groq, guardá `GROQ_ENABLED=true` y `GROQ_API_KEY` en **Environment** del servicio. Podés aplicar las variables con **Save and deploy** o guardarlas y ejecutar **Manual Deploy → Deploy latest commit**. Esta segunda opción se usó en la verificación publicada. [Variables de entorno de Render](https://render.com/docs/configure-environment-variables) · [Despliegue manual](https://render.com/docs/deploys#manual-deploys).

Para la comprobación de persistencia del 9 de diciembre de 2026, `/robots.txt` devolvió la respuesta de Render para una instancia suspendida. El chequeo `/health` inició el servicio y confirmó que volvía a responder antes de abrir `SOL000001`. [Suspensión por inactividad en Render Free](https://render.com/docs/free#spinning-down-on-idle).
