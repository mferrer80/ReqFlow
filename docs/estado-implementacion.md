# Estado de implementación de ReqFlow IA

Al 30 de noviembre de 2026, `develop` contiene **WF-01 Inicio de sesión** y **WF-03 Nueva solicitud**, integrados en los PR #2 (`0dde7c8`) y #3 (`00b0994`). La rama `feature/mis-solicitudes` incorpora **WF-02 Mis solicitudes**, con listado, filtros y detalle de solicitudes propias. El [manual de usuario](manual-de-usuario.md) describe el recorrido de esa rama.

Al 3 de diciembre de 2026, el checkout de `feature/wf-04` contiene implementación local de **WF-04 Revisión de propuestas** en backend y frontend, aún sin commit. Esta sección describe el código presente en el checkout, no una integración publicada.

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
| `GET /api/solicitudes/{id}/propuestas` | Lista las propuestas visibles y sus estados. Devuelve `404` para solicitud no accesible o inexistente. |
| `PATCH /api/propuestas/{id}` | Edita título, tipo, descripción o preguntas sugeridas con `version`. Un conflicto o una propuesta ya decidida devuelve `409`. |
| `POST /api/propuestas/{id}/confirmar` | Requiere `version` y `Idempotency-Key` UUID. Devuelve `201` al crear la incidencia o `200` al devolver la existente de un reintento. |
| `POST /api/propuestas/{id}/descartar` | Requiere `version` y `Idempotency-Key` UUID. Devuelve `204`; no crea incidencia. |
| `POST /api/solicitudes/{id}/incidencias` | Registra una incidencia manual con clave de idempotencia cuando no hay propuestas pendientes y el estado permite continuidad. |
| `GET /api/solicitudes/{id}/aclaraciones` | Lista las aclaraciones accesibles. |
| `POST /api/solicitudes/{id}/aclaraciones` | Agrega una aclaración atribuida a la sesión actual; devuelve `201`. |

Las operaciones requieren sesión y el rol **Analista**. El backend limita la solicitud al Analista que la registró y a los proyectos donde conserva acceso. El código actual no autoriza al Administrador en estas rutas, aunque A8 y WF-04 del PDF incluyen Analista y Administrador; hay que alinear este punto antes de afirmar conformidad completa con el PDF. La Delimitación MVP Funcional enlazada al final no se pudo volver a consultar en esta sesión.

Las migraciones aditivas `f20261202wf04_revision` y `g20261202propuesta_ia` crean el esquema y dejan la tabla como `propuesta_ia`; las incidencias y decisiones se guardan con historial en transacciones. Editar incrementa `version`; confirmar y descartar bloquean la solicitud y propuesta, y la restricción única sobre `idPropuesta` limita a una incidencia por propuesta. El backend actual usa estados de catálogo (`idEstado`) y respuestas con campo `estado`; la edición y decisión usan el contrato técnico existente de `version` e `Idempotency-Key`.

Hay diferencias de esquema y contrato que deben quedar visibles para una revisión de diseño: A5 nombra los campos `tituloPropuesto`, `tipoPropuesto`, `descripcionPropuesta` y `estadoRevision`, y pide `preguntasSugeridas` JSONB; el modelo usa `titulo`, `tipo`, `descripcion`, `idEstado` y JSON. A5 indica responsable interno obligatorio, mientras `incidencia.idResponsable` permite `NULL` en el esquema (las operaciones WF-04 actuales asignan el usuario que realiza el alta). A6 presenta rutas de propuesta/incidencia distintas de las rutas implementadas arriba. También, el estado manual explícito de P-10 no está modelado: la continuidad implementada registra directamente la incidencia y finaliza la solicitud.

La continuidad manual está disponible si la solicitud está `Ingresado`, `Análisis fallido` o `En revisión`, no quedan propuestas pendientes y la solicitud no finalizó. Al enviarla, se crea una incidencia `Registrada` con el Analista actual como responsable y la solicitud pasa a `Revisión finalizada`. La app no genera propuestas ni se conecta a un proveedor de IA. Después de confirmar, muestra el ID y el estado de la incidencia; **Abrir detalle** queda deshabilitado hasta que WF-05 aporte una ruta de detalle.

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
5. En `feature/mis-solicitudes`, abrí **Mis proyectos** y seleccioná **Mis solicitudes** en la tarjeta del proyecto donde registraste la solicitud. Buscá el número del recibo, abrí el detalle y usá **Volver a Mis solicitudes** para verificar que se conservan los filtros.

La [documentación interactiva de FastAPI](http://localhost:8001/docs) muestra el contrato de las rutas locales.

## Verificación local

```bash
docker compose exec -T frontend npm test
docker compose exec -T frontend npm run build
docker compose exec -T backend pytest -q tests/test_wf04.py
```

Ese comando usa la fixture SQLite de la suite; la prueba de concurrencia PostgreSQL se omite si `REQFLOW_TEST_POSTGRES_URL` no está configurada. Para ejecutarla, configurá esa variable en `docker compose exec` con una URL de base de datos de pruebas aislada. La fixture crea un esquema `wf04_<UUID>` y lo elimina al terminar; no uses la base de desarrollo como destino de esa prueba.

La integración de WF-01 y WF-03 en `develop` registró estos resultados.

- **Frontend con respuestas simuladas:** 18 pruebas aprobadas, 8 de WF-03. El build de TypeScript y Vite finalizó correctamente.
- **Backend:** 56 pruebas aprobadas, con PostgreSQL local para las pruebas de integración de WF-03. Cubren autorización, enmascaramiento, concurrencia, reintentos y persistencia del historial. La suite informó un aviso de deprecación de Starlette.
- **Navegador con API real:** se verificó en Chrome el login, la selección de un proyecto, el guardado de una solicitud ficticia y el recibo. Un doble clic en «Confirmar» generó un único `POST` con respuesta `201`.

En el checkout actual, la verificación del frontend de WF-04 se ejecutó con API simulada: `docker compose exec -T frontend npm test -- --reporter=dot` informó 26 pruebas aprobadas en 3 archivos, y `docker compose exec -T frontend npm run build` finalizó correctamente. Vite avisó que el bundle supera 500 kB. Estas pruebas no verifican la integración en navegador con backend y PostgreSQL reales. La suite backend WF-04 no se ejecutó en esta actualización documental.

## Pendientes del MVP

- **WF-04 Revisión de propuestas:** validar autorización para Administrador frente al PDF y a la delimitación MVP; revisar las diferencias de nombres, tipos y restricciones de A5 y rutas de A6; ejecutar las pruebas backend y la verificación de punta a punta con datos aislados. No hay generación automática de propuestas en esta implementación.
- **WF-05 Incidencias:** detalle, seguimiento, historial y resolución. Hasta entonces, **Abrir detalle** se presenta deshabilitado en el resultado de WF-04.

El [Paquete Integral de Diseño](ReqFlow_IA_Entrega_Integral.pdf) contiene los wireframes. La [Delimitación MVP Funcional](https://docs.google.com/document/d/1MRha8wcTsP_k25Wn461RadGGgFwc6xxYHWFAD0S1KFA/edit?tab=t.m5sq5hsfeyyt) fija el alcance vigente, incluida la carga exclusivamente textual para WF-03.
