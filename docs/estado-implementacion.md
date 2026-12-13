# Estado de implementación de ReqFlow IA

Actualizado el 13 de diciembre de 2026 tras revisar el checkout de la rama `main`, commit `a25f3ea` (`Merge branch 'develop'`). La lectura de Git previa a esta actualización documental mostró el árbol limpio y `main` sincronizada con `origin/main`. El historial contiene el commit de WF-05 `0efd753` y su integración posterior; por tanto, las referencias históricas a `feature/wf-05` describen el checkout de una verificación anterior, no el estado de la rama actual.

**WF-01 a WF-05 están presentes en el código del checkout actual.** WF-05 incluye rutas, modelos, servicios, migración, pruebas backend, pantallas y pruebas frontend. Este documento separa la comprobación ejecutada ahora, los resultados históricos de `despliegue-demo.md` del 8 y 9 de diciembre y el último informe QA disponible en `ReqFlow_IA.pdf` (pp. 322–324). No se modificó código ni se aplicó ninguna migración durante esta revisión.

## WF-01 Inicio de sesión y proyectos

- El login abre una sesión con cookie `HttpOnly`. La API guarda el hash del token de sesión y usa Argon2id para las contraseñas. La sesión vence por inactividad o por duración máxima, y el cierre de sesión la revoca.
- Si la cuenta tiene una contraseña temporal, la app exige cambiarla antes de acceder a las pantallas protegidas. Un `401` durante el uso de la app devuelve al login con un aviso de sesión vencida.
- El shell carga `GET /api/proyectos` y muestra los proyectos activos asignados al usuario en organizaciones activas donde tiene un rol. Para la vista **Mis proyectos** solicita `?soloAnalista=true`, que exige el rol Analista en la organización de cada proyecto. Si la cuenta carece de proyectos autorizados, la aplicación muestra un estado vacío.

Las rutas de sesión son `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/cambiar-password` y `POST /api/auth/logout`. El acceso por ID está disponible en `GET /api/proyectos/{project_id}`.

## WF-02 Mis solicitudes

El listado está en `/mis-solicitudes` y el detalle en `/mis-solicitudes/:idSolicitud`. Los enlaces anteriores al listado y al detalle redirigen a estas rutas y conservan los filtros.

| Ruta | Resultado |
| --- | --- |
| `GET /api/solicitudes` | Solicitudes visibles y opciones para los filtros de proyecto y estado. La descripción resume el mensaje guardado en hasta 120 caracteres. |
| `GET /api/solicitudes/{id_solicitud}` | Detalle por UUID con los datos del reportante, el mensaje guardado y el indicador de enmascaramiento. Devuelve `404` si la solicitud queda fuera del acceso efectivo o no existe. |

Ambas rutas requieren una sesión con el cambio obligatorio de contraseña completado, cuando corresponda. La API limita los resultados al Analista que registró la solicitud y a los proyectos donde conserva acceso con ese rol. El frontend aplica los filtros por proyecto, estado y número, y permite ordenar la tabla. El detalle conserva los filtros al volver al listado.

La migración `d20261130estados_solicitud` amplía el catálogo de estados con **En análisis**, **En revisión**, **Revisión finalizada** y **Análisis fallido**. El flujo de cambio de estado está pendiente. La migración `e20261130numero_solicitud` asigna números a los registros existentes por fecha y UUID, y configura la numeración de los nuevos. La API presenta el número con el prefijo `SOL` y al menos seis dígitos, por ejemplo, `SOL000005`.

## WF-03 Nueva solicitud

La pantalla `/solicitudes/nueva` se abre desde el shell autenticado. Toma el proyecto activo como valor inicial y permite elegir otro de la lista autorizada. El guardado requiere cuatro campos válidos y una confirmación explícita. El mensaje se carga en un campo multilínea. El formulario conserva el borrador en memoria ante un error recuperable y muestra el recibo cuando la API confirma el alta.

`POST /api/solicitudes` requiere una sesión válida, el rol Analista en la organización del proyecto y un UUID en `Idempotency-Key`. La API identifica al registrador a partir de la sesión.

| Campo | Validación |
| --- | --- |
| `idProyecto` | UUID de un proyecto activo asignado al Analista |
| `nombreReportante` | Entre 1 y 160 caracteres después de recortar espacios |
| `funcionReportante` | Entre 1 y 120 caracteres después de recortar espacios |
| `msjOriginal` | Entre 1 y 8.000 caracteres, con contenido y espacios conservados |

El alta crea la solicitud en estado `Ingresado` y su entrada de historial en una misma transacción. La API enmascara las contraseñas y los datos FTP que detecta en el mensaje antes de guardarlo. El recibo incluye `id`, `numero`, `idProyecto`, `estado`, `fechaRegistro` e `incluyeDatosEnmascarados`. La pantalla muestra el número que también aparece en **Mis solicitudes**.

| Respuesta | Comportamiento |
| --- | --- |
| `201` | Alta confirmada y recibo nuevo |
| `200` | Recibo de la misma operación reintentada con el mismo UUID |
| `401` o `403` | Sesión inválida o acceso denegado según origen, rol o cambio obligatorio |
| `404` | Proyecto inexistente o fuera del acceso efectivo |
| `409` | UUID reutilizado para otra operación |
| `422` | Entrada o encabezado inválido |
| `500` | Error interno. El usuario puede reintentar con la misma clave |

La migración `c20261129solicitud` crea las tablas de solicitud, estado e historial, e inicializa el estado `Ingresado`. El [parche de integración](wf03-integracion-wf01.patch) queda como referencia histórica. En `develop`, la ruta y la migración ya forman parte del código.

## WF-04 Revisión de propuestas

La pantalla está en `/mis-solicitudes/:idSolicitud/revision` y se abre desde el detalle de solicitud mediante **Revisar propuestas**. Mantiene los filtros al volver al detalle. Muestra el mensaje original en modo de lectura, el aviso de datos enmascarados, el estado de la solicitud, las propuestas en tarjetas y el avance de decisiones. Cada propuesta pendiente se puede editar con su versión actual, confirmar individualmente o descartar tras confirmación explícita. Las aclaraciones se agregan manualmente con el usuario y la fecha que devuelve la API; agregarlas no inicia un nuevo análisis.

El backend expone estas operaciones:

| Método y ruta | Comportamiento y respuestas relevantes |
| --- | --- |
| `POST /api/solicitudes/{id}/analizar` | Solicita el análisis con IA mediante `Idempotency-Key` UUID y sin cuerpo. Devuelve `201` con las propuestas pendientes, o `200` si el resultado es vacío o se repite la clave de un análisis exitoso. |
| `GET /api/solicitudes/{id}/propuestas` | Lista las propuestas visibles y sus estados. Devuelve `404` para solicitud no accesible o inexistente. |
| `PATCH /api/propuestas/{id}` | Edita título, tipo, descripción o preguntas sugeridas con `version`. Un conflicto o una propuesta ya decidida devuelve `409`. |
| `POST /api/propuestas/{id}/confirmar` | Requiere `version` y `Idempotency-Key` UUID. Devuelve `201` al crear la incidencia o `200` al devolver la existente de un reintento. |
| `POST /api/propuestas/{id}/descartar` | Requiere `version` y `Idempotency-Key` UUID. Devuelve `204`; no crea incidencia. |
| `POST /api/solicitudes/{id}/incidencias` | Registra una incidencia manual con clave de idempotencia cuando no hay propuestas pendientes y el estado permite continuidad. |
| `GET /api/solicitudes/{id}/aclaraciones` | Lista las aclaraciones accesibles. |
| `POST /api/solicitudes/{id}/aclaraciones` | Agrega una aclaración atribuida a la sesión actual; devuelve `201`. |

Las operaciones requieren sesión y el rol **Analista**. El backend limita el acceso al Analista que registró la solicitud y conserva acceso al proyecto, de acuerdo con la delimitación vigente del MVP.

Las migraciones aditivas `f20261202wf04_revision` y `g20261202propuesta_ia` crean el esquema y dejan la tabla como `propuesta_ia`; las incidencias y decisiones se guardan con historial en transacciones. Editar incrementa `version`; confirmar y descartar bloquean la solicitud y propuesta, y la restricción única sobre `idPropuesta` limita a una incidencia por propuesta. El backend actual usa estados de catálogo (`idEstado`) y respuestas con campo `estado`; la edición y decisión usan el contrato técnico existente de `version` e `Idempotency-Key`.

Hay diferencias de esquema y contrato que deben quedar visibles para una revisión de diseño: A5 nombra los campos `tituloPropuesto`, `tipoPropuesto`, `descripcionPropuesta` y `estadoRevision`, y pide `preguntasSugeridas` JSONB; el modelo usa `titulo`, `tipo`, `descripcion`, `idEstado` y JSON. A5 indica responsable interno obligatorio, mientras `incidencia.idResponsable` permite `NULL` en el esquema (las operaciones WF-04 actuales asignan el usuario que realiza el alta). A6 presenta rutas de propuesta/incidencia distintas de las rutas implementadas arriba. También, el estado manual explícito de P-10 no está modelado: la continuidad implementada registra directamente la incidencia y finaliza la solicitud.

El análisis está deshabilitado por defecto. En un entorno autorizado para pruebas con datos ficticios, configurá `GROQ_ENABLED=true` y la clave de Groq en el entorno del backend. Esta variable habilita el envío técnico. La autorización de la organización sigue siendo necesaria para usar datos reales. Desde **Revisión de propuestas**, el botón **Analizar con IA** inicia el análisis mediante la API autenticada. El backend envía a Groq el texto enmascarado y el prompt, y valida el lote completo con el esquema estricto antes de guardarlo. La pantalla lista las propuestas pendientes que devuelve el backend.

Una solicitud pasa a `En análisis` cuando se reserva el intento, y a `En revisión` cuando hay un resultado válido, incluso si está vacío. Se admite un análisis exitoso por solicitud. Después de un fallo recuperable se permite un reintento explícito con una clave nueva. El timeout deja la solicitud en `Análisis fallido`. El próximo pedido de análisis o alta manual también puede recuperar un intento que quedó vencido.

La continuidad manual está disponible si la solicitud está `Ingresado`, `Análisis fallido` o `En revisión`, y no quedan propuestas pendientes. Al enviarla, se crea una incidencia `Registrada` con el Analista actual como responsable y la solicitud pasa a `Revisión finalizada`. Después de confirmar, la pantalla muestra el ID y el estado de la incidencia. **Abrir detalle** navega a WF-05 usando el ID devuelto por el backend.

## WF-05 Incidencias

El área está disponible en `/incidencias` y `/incidencias/{idIncidencia}`. La barra de navegación y las rutas están restringidas a Analistas. El backend limita las consultas a incidencias de proyectos activos a los que el Analista tiene acceso; el control se aplica en la consulta de datos. Una incidencia inexistente y una fuera del acceso efectivo devuelven el mismo `404`.

El listado muestra identificador, título, proyecto, estado, fecha de registro, número de solicitud y prioridad. Permite filtrar por proyecto y estado (`Registrada`, `En curso`, `Resuelta`) y ordenar las columnas disponibles. El detalle muestra la solicitud y proyecto de origen, descripción, responsable inicial, prioridad, resolución y el historial cronológico con actor, fecha y estados.

| Método y ruta | Contrato y comportamiento |
| --- | --- |
| `GET /api/incidencias?proyectoId={uuid}&estado={estado}` | Los filtros son opcionales. Devuelve `{ incidencias: [...] }` con las incidencias accesibles al Analista. |
| `GET /api/incidencias/{id}` | Devuelve detalle, resolución opcional e historial. Responde `404` si no existe o no está autorizado. |
| `GET /api/tipos-trabajo` | Devuelve los tipos de trabajo activos para registrar una resolución. |
| `PATCH /api/incidencias/{id}/estado` | Acepta `{"estado":"En curso"}` y requiere `Idempotency-Key` UUID. Solo permite la transición `Registrada` → `En curso`; registra el evento de historial. Una transición no permitida o una clave incompatible devuelve `409`. |
| `POST /api/incidencias/{id}/resolver` | Acepta `{"solucionAplicada":"…","idTipoTrabajo":"…"}` y requiere `Idempotency-Key` UUID. Desde `Registrada` o `En curso` crea la resolución, cambia a `Resuelta` y registra el historial en la misma transacción. Devuelve `201` al crearla y `200` al repetir la misma operación. Una transición o clave en conflicto devuelve `409`; entrada o tipo de trabajo inválido devuelve `422`. |

La resolución es única por incidencia. Las escrituras se serializan sobre la fila de incidencia; las claves de idempotencia permiten repetir la misma operación sin duplicar el evento ni la resolución. Una incidencia `Resuelta` no se puede reabrir. La interfaz permite resolver directamente desde `Registrada` o primero cambiarla a `En curso`. No se incluyen edición de título/tipo/descripción, adjuntos, derivación, JIRA ni reapertura.

La migración aditiva `h20261208wf05` agrega los estados de incidencia `En curso` y `Resuelta`, el catálogo `tipoTrabajo`, la tabla `resolucion` y referencias de estado en el historial. En la comprobación de esta actualización, `alembic current` informó `h20261208wf05 (head)` en PostgreSQL. No se ejecutaron `upgrade`, seed ni escrituras manuales durante esta actualización documental.

## Cómo probar el recorrido local

1. Con Docker Desktop abierto, creá `.env` desde `.env.example` si todavía no existe. Completá `SEED_ANALISTA_A_PASSWORD`, `SEED_ANALISTA_B_PASSWORD`, `SEED_ANALISTA_INACTIVO_PASSWORD` y `SEED_ANALISTA_TEMPORAL_PASSWORD` con valores que cumplan `PASSWORD_MIN_LENGTH`.
2. Desde la raíz del repositorio, levantá los servicios, aplicá las migraciones y cargá los datos de demostración.

   ```bash
   docker compose up -d --build --wait
   docker compose exec -T backend alembic upgrade head
   docker compose exec -T backend python -m app.scripts.seed
   ```

3. Abrí [ReqFlow IA](http://localhost:5173) e iniciá sesión como `analista.a@ejemplo.test` con `SEED_ANALISTA_A_PASSWORD`. La cuenta tiene acceso a Proyecto 1 y Proyecto 2. El seed conserva las contraseñas de cuentas que ya existen.
4. Abrí **Nueva solicitud**, elegí un proyecto, completá los campos con datos ficticios y confirmá. En la misma pantalla debe aparecer **Solicitud guardada** con el número, el estado y la fecha.
5. Abrí **Mis proyectos** y seleccioná **Mis solicitudes** en la tarjeta del proyecto donde registraste la solicitud. Buscá el número del recibo, abrí el detalle y usá **Volver a Mis solicitudes** para verificar que se conservan los filtros.

La [documentación interactiva de FastAPI](http://localhost:8001/docs) muestra el contrato de las rutas locales.

## Verificación local

```bash
docker compose exec -T -e VITE_API_BASE_URL= frontend npm test
docker compose exec -T -e VITE_API_BASE_URL= frontend npm run build
docker compose exec -T backend pytest -q tests/test_wf04.py
docker compose exec -T backend pytest -q tests/test_wf05.py
```

Las pruebas funcionales usan una base SQLite temporal. Las pruebas de concurrencia PostgreSQL de WF-04 y WF-05 se omiten si `REQFLOW_TEST_POSTGRES_URL` no está configurada. Para ejecutarlas, configurá esa variable con una URL de base de datos de pruebas aislada: las fixtures crean los esquemas `wf04_<UUID>` y `wf05_<UUID>` y los eliminan al terminar. No uses la base de desarrollo como destino de esas pruebas.

### Comprobación de WF-05 en el checkout actual — 13 de diciembre de 2026

La inspección de código confirmó el router de incidencias, el servicio transaccional, los esquemas y modelos de resolución, la migración `h20261208wf05`, las pantallas de listado y detalle, y sus pruebas. El OpenAPI servido por el backend local expone `GET /api/incidencias`, `GET /api/incidencias/{id_incidencia}`, `GET /api/tipos-trabajo`, `PATCH /api/incidencias/{id_incidencia}/estado` y `POST /api/incidencias/{id_incidencia}/resolver`. La autorización de Analista y proyecto se aplica en backend; los cambios de estado/resolución registran historial y usan claves de idempotencia.

| Comprobación ejecutada | Resultado |
| --- | --- |
| `docker compose ps` | Backend y PostgreSQL `Up (healthy)`; frontend `Up` en `:5173` (sin healthcheck configurado). |
| `docker compose exec -T backend alembic current` | `h20261208wf05 (head)`. Solo lectura del estado de migración. |
| `docker compose exec -T -e REQFLOW_TEST_POSTGRES_URL= backend pytest -q -p no:cacheprovider tests/test_wf05.py -rs` | **6 passed, 1 skipped, 1 warning**. Las pruebas funcionales corrieron con SQLite en memoria; la prueba de concurrencia PostgreSQL se omitió al forzar vacía la URL de pruebas. Warning: deprecación de `anyio.abc.BlockingPortal` reportada por Starlette. |
| `docker compose exec -T -e VITE_API_BASE_URL= frontend npm test -- src/pages/IncidenciasPage.test.tsx src/pages/IncidenciaDetallePage.test.tsx` | **4 passed**, en 2 archivos: listado/filtros/navegación y detalle, transición, resolución e historial. |
| Consulta de `/openapi.json` desde el contenedor backend | Confirmó que las cinco rutas anteriores están registradas en la API en ejecución. |

Estas pruebas funcionales no sustituyen la concurrencia sobre PostgreSQL ni un recorrido E2E en navegador. En esta revisión no se aplicaron migraciones ni seed, no se alteraron datos PostgreSQL y no se ejecutó la suite completa.

### Reconciliación con los registros de demo y QA

Los documentos registran cortes de ejecución diferentes; sus conteos no deben sumarse ni presentarse como una sola corrida:

| Fuente y corte | Resultado documentado | Alcance / límite |
| --- | --- | --- |
| `despliegue-demo.md`, 8–9 de diciembre de 2026 | **115** pruebas backend y **43** frontend; build; pruebas locales con Chrome/Docker/PostgreSQL 16 y pruebas publicadas Render/Neon para WF-01 a WF-05. Para WF-05 registra listado, detalle, filtros, cambio a `En curso`, resolución a `Resuelta`, historial y acceso por proyecto. | Es evidencia histórica de esos recorridos; no confirma disponibilidad actual de Render/Neon. |
| Último informe QA localizado en `ReqFlow_IA.pdf`, pp. 322–324 (el registro no indica fecha de ejecución) | **95 passed, 20 skipped, 1 warning** en backend; **43 passed** en frontend; build completado con advertencia de bundle de **544.97 kB**. WF-05 funcional: PASS. | 16 skips de WF-03, 3 de WF-04 y 1 de WF-05 requieren una URL PostgreSQL de pruebas aislada. El informe marcó E2E navegador y concurrencia PostgreSQL como bloqueados. |
| Esta comprobación, 13 de diciembre de 2026 | WF-05: **6 passed, 1 skipped** en backend; **4 passed** en los tests específicos de frontend; servicios locales arriba y Alembic en `h20261208wf05 (head)`. | El único skip actual es la concurrencia PostgreSQL. No se repitió E2E de navegador, suite completa, build ni prueba en Render/Neon. |

La diferencia entre los **115** casos aprobados de la guía de despliegue y los **95 aprobados + 20 omitidos** del QA corresponde a configuraciones/coberturas distintas: el QA no ejecutó los casos PostgreSQL que se omiten sin la URL aislada. Son cortes de prueba distintos; el bloqueo de navegador del QA significa que ese registro no repitió el E2E, mientras que `despliegue-demo.md` conserva un resultado histórico local y publicado. La disponibilidad actual de la demo permanece sin comprobar en este corte.

El 8 de diciembre de 2026, la suite frontend pasó con **43 pruebas aprobadas** y el build de producción terminó correctamente. Vitest usó respuestas HTTP simuladas; esto no equivale a una prueba de navegador contra backend y PostgreSQL reales. Vite informó que el bundle minificado supera 500 kB.

La integración de WF-01 y WF-03 en `develop` registró estos resultados.

- **Frontend con respuestas simuladas:** 18 pruebas aprobadas, 8 de WF-03. El build de TypeScript y Vite finalizó correctamente.
- **Backend:** 56 pruebas aprobadas, con PostgreSQL local para las pruebas de integración de WF-03. Cubren autorización, enmascaramiento, concurrencia, reintentos y persistencia del historial. La suite informó un aviso de deprecación de Starlette.
- **Navegador con API real:** se verificó en Chrome el login, la selección de un proyecto, el guardado de una solicitud ficticia y el recibo. Un doble clic en «Confirmar» generó un único `POST` con respuesta `201`.

La verificación previa del frontend de WF-04 con API simulada registró 26 pruebas aprobadas y un build exitoso. Vite avisó que el bundle supera 500 kB.

Un corte anterior de integración de WF-04 registró 108 pruebas backend aprobadas con PostgreSQL aislado y seis solicitudes ficticias a Groq. Es un resultado histórico distinto de los cortes posteriores de 115 aprobadas o 95 aprobadas + 20 omitidas; no se toma como conteo vigente ni se combina con ellos.

### Prueba integral de WF-04 del 3 de diciembre de 2026

Se ejecutó desde la interfaz de ReqFlow con Chromium y Playwright, FastAPI, PostgreSQL 16.16 y Groq real con `openai/gpt-oss-20b`. La instancia de prueba usó un volumen PostgreSQL independiente, una cuenta de Analista ficticia y Proyecto 2 de los datos de demostración. El backend confirmó que la API key estaba presente sin exponer su valor. Los recorridos con IA se ejecutaron con `GROQ_ENABLED=true`. Para el recorrido manual se recreó únicamente el backend de prueba con `GROQ_ENABLED=false`, sobre la misma base aislada.

| Caso | Resultado | Evidencia |
| --- | --- | --- |
| 1. Iniciar sesión como Analista | Aprobado. FastAPI devolvió `200` y la interfaz abrió **Mis proyectos**. | [Sesión iniciada](evidencias/wf04-2026-12-03/01-analista-proyectos.png) |
| 2. Seleccionar un proyecto asignado | Aprobado. Se seleccionó Proyecto 2. PostgreSQL confirmó la asignación y el rol del registrador. | [Proyecto en el recibo](evidencias/wf04-2026-12-03/02-solicitud-guardada.png) |
| 3. Registrar y confirmar una solicitud simple | Aprobado. La interfaz mostró el recibo de `SOL000001` en estado **Ingresado** y el alta devolvió `201`. | [Recibo de alta](evidencias/wf04-2026-12-03/02-solicitud-guardada.png) |
| 4. Abrir Revisión de propuestas y analizar | Aprobado. Desde el detalle se abrió **Revisión de propuestas** y **Analizar con IA** devolvió `201`. | [Acción de análisis](evidencias/wf04-2026-12-03/03-revision-antes-de-analizar.png) |
| 5. Verificar una propuesta pendiente | Aprobado. Groq produjo una propuesta de tipo **Error** por el botón Imprimir. Quedó **Pendiente** y la solicitud pasó a **En revisión**. | [Propuesta pendiente](evidencias/wf04-2026-12-03/04-simple-propuesta-pendiente.png) |
| 6. Editar y confirmar la propuesta | Aprobado. Se guardaron título y descripción (`200`, versión 2) y se confirmó la propuesta (`201`, versión 3). | [Edición guardada](evidencias/wf04-2026-12-03/05-simple-propuesta-editada.png), [confirmación](evidencias/wf04-2026-12-03/06-simple-confirmada-incidencia.png) |
| 7. Verificar una única incidencia vinculada | Aprobado. Se persistió una incidencia **Registrada** con el contenido editado y los vínculos a `SOL000001` y su propuesta. | [Incidencia registrada](evidencias/wf04-2026-12-03/06-simple-confirmada-incidencia.png), [PostgreSQL](evidencias/wf04-2026-12-03/postgresql.json) |
| 8. Repetir con pedidos independientes | Aprobado. Para `SOL000002`, Groq separó el error al guardar un proveedor y la mejora de filtro de facturas en dos propuestas **Pendientes** (`201`). | [Dos propuestas pendientes](evidencias/wf04-2026-12-03/07-multiple-propuestas-pendientes.png) |
| 9. Confirmar una propuesta y descartar otra | Aprobado. Se confirmó el error (`201`) y la solicitud siguió **En revisión** con una propuesta pendiente. El descarte de la mejora (`204`) finalizó la revisión. La solicitud quedó con una sola incidencia. | [Estado intermedio](evidencias/wf04-2026-12-03/08-multiple-confirmada-y-pendiente.png), [decisiones finales](evidencias/wf04-2026-12-03/09-multiple-confirmada-y-descartada.png) |
| 10. Verificar estados finales, relaciones e historial | Aprobado. La consulta de solo lectura correlacionó los identificadores de la API con las filas de solicitud, propuesta, incidencia e historial. | [PostgreSQL](evidencias/wf04-2026-12-03/postgresql.json) |
| 11. Continuidad manual con Groq deshabilitado | Aprobado. `SOL000003` quedó **Ingresado** tras el `403 IA_DESHABILITADA`. El alta manual devolvió `201`, registró una incidencia de prioridad **Baja** sin propuesta y finalizó la revisión. | [Aviso y formulario manual](evidencias/wf04-2026-12-03/10-ia-deshabilitada-continuidad-manual.png), [incidencia manual](evidencias/wf04-2026-12-03/11-incidencia-manual-registrada.png) |

PostgreSQL confirmó **3 solicitudes, 3 propuestas, 3 incidencias y 10 entradas de historial**. Las tres solicitudes terminaron en **Revisión finalizada** y las tres incidencias en **Registrada**. El Analista que registró cada solicitud figura como responsable de su incidencia y actor del historial.

| Solicitud | Propuestas finales | Incidencia | Historial en orden |
| --- | --- | --- | --- |
| `SOL000001` | 1 confirmada | 1 vinculada a la propuesta editada | Ingreso → Análisis completado → Propuesta editada → Propuesta confirmada |
| `SOL000002` | 1 confirmada, 1 descartada | 1 vinculada a la propuesta confirmada | Ingreso → Análisis completado → Propuesta confirmada → Propuesta descartada |
| `SOL000003` | 0 | 1 manual con `idPropuesta` nulo | Ingreso → Incidencia manual registrada |

La restricción única de `incidencia.idPropuesta` quedó verificada en el esquema. El historial del descarte apunta a la propuesta descartada y tiene `idIncidencia` nulo. La incidencia manual figura en el historial con su identificador y sin propuesta asociada. El intento con IA deshabilitada no dejó una entrada de análisis. [Resultado de la consulta](evidencias/wf04-2026-12-03/postgresql.json)

**Observación de interfaz.** Con `GROQ_ENABLED=false`, el botón **Analizar con IA** se muestra inicialmente. Tras el rechazo del backend, la interfaz oculta el botón, muestra el aviso y permite el alta manual. El recorrido se completó sin errores funcionales y la prueba solo agregó evidencia y documentación al checkout.

## Pendientes de verificación del MVP

- **WF-04 Revisión de propuestas.** El flujo y una prueba integral del 3 de diciembre están documentados. El último QA localizado cubrió reglas funcionales, pero dejó bloqueadas la matriz completa de permisos en PostgreSQL, la concurrencia real y algunas verificaciones de seguridad/UI listadas en `ReqFlow_IA.pdf`.
- **WF-05 Incidencias.** La implementación está integrada y comprobada por código, OpenAPI, migración vigente y pruebas funcionales backend/frontend. `despliegue-demo.md` conserva evidencia de E2E local y publicada del 8–9 de diciembre. El último QA localizado no pudo ejecutar E2E en navegador y omitió la prueba concurrente PostgreSQL; la corrida actual repitió pruebas funcionales y encontró el mismo límite de concurrencia. Para un cierre actual reproducible, falta ejecutar esa prueba en una base dedicada cuyo nombre incluya `test` y repetir el E2E con navegador disponible.
- **Demo publicada.** Los resultados de Render/Neon son históricos; su disponibilidad en línea no se comprobó en esta actualización.
- **Git.** Antes de editar este documento, `main` estaba sincronizada con `origin/main` en `a25f3ea` y sin cambios. La única modificación solicitada es este archivo documental; no se hizo commit.

El [Paquete Integral de Diseño](ReqFlow_IA_Entrega_Integral.pdf) contiene los wireframes. La [Delimitación MVP Funcional](https://docs.google.com/document/d/1MRha8wcTsP_k25Wn461RadGGgFwc6xxYHWFAD0S1KFA/edit?tab=t.m5sq5hsfeyyt) fija el alcance vigente, incluida la carga exclusivamente textual para WF-03.
