# Manual de usuario de ReqFlow IA

Esta versión está dirigida a Analistas y describe las pantallas disponibles en el checkout que incorpora **Mis solicitudes**, **WF-04 Revisión de propuestas** y **WF-05 Incidencias**. Para usar el sistema, necesitás la dirección de ReqFlow IA, una cuenta habilitada y acceso al proyecto en el que vas a trabajar.

## Iniciar sesión

1. Abrí la dirección de ReqFlow IA en tu navegador.
2. Completá **Email** y **Contraseña** con los datos de tu cuenta.
3. Seleccioná **Iniciar sesión**.
4. Si se abre **Cambiar contraseña**, completá **Nueva contraseña** y **Repetir contraseña** con la misma contraseña nueva. Seleccioná **Cambiar contraseña** para continuar.

## Ver tus proyectos

**Mis proyectos** muestra los proyectos a los que tenés acceso como Analista. Desde la tarjeta de un proyecto, podés seleccionar **Mis solicitudes** para abrir el listado con ese proyecto ya seleccionado en el filtro. El botón **Mis solicitudes** de la barra superior abre el listado de todos tus proyectos autorizados.

## Registrar una solicitud

1. Seleccioná **Nueva solicitud** en la barra superior.
2. Verificá el **Proyecto** seleccionado. Podés elegir otro entre los proyectos autorizados.
3. Completá los campos obligatorios.

   | Campo | Qué ingresar |
   | --- | --- |
   | **Nombre del reportante** | Nombre de la persona que informó la solicitud. Hasta 160 caracteres. |
   | **Función del reportante** | Rol o función de esa persona. Hasta 120 caracteres. |
   | **Mensaje** | El texto de la solicitud. Hasta 8.000 caracteres. |

4. Revisá el contenido y quitá las credenciales u otros datos sensibles antes de enviarlo. El formulario admite texto. El sistema enmascara las contraseñas y los datos FTP que detecta.
5. Seleccioná **Guardar solicitud**. Verificá el proyecto en el cuadro de diálogo y elegí **Confirmar**. Si necesitás corregir algo, elegí **Volver**.
6. Cuando aparezca **Solicitud guardada**, anotá el **N.º de solicitud**, por ejemplo, `SOL000005`. El recibo también muestra el proyecto, el estado inicial **Ingresado** y la fecha de registro. Para registrar otra, seleccioná **Ingresar otra solicitud**.

## Buscar y consultar tus solicitudes

1. Abrí **Mis solicitudes**. Vas a ver las solicitudes que registraste en proyectos a los que todavía tenés acceso como Analista.
2. Combiná los filtros **Proyecto**, **Estado** y **N.º de solicitud** según necesites. En el número podés escribir un fragmento, como `000005`, o usar `%` como comodín. Por ejemplo, `%005` encuentra los números que terminan en `005`. **Limpiar filtros** vuelve a mostrar todas tus solicitudes visibles.
3. Seleccioná el encabezado de una columna para ordenar el listado. Al abrirlo, las solicitudes aparecen de la más antigua a la más reciente.
4. Seleccioná el número de una solicitud para ver el proyecto, la fecha de registro, el estado actual, los datos de la persona que la reportó y el mensaje guardado. Si se enmascararon datos en el mensaje, vas a ver un aviso en el detalle.
5. Usá **Volver a Mis solicitudes** para regresar al listado con los mismos filtros.
6. En la columna **Propuestas**, seleccioná **Revisar propuestas** para ir directamente a la revisión de esa solicitud. Debajo del enlace figuran el total de propuestas y cuántas siguen pendientes, o **Sin propuestas**.

## Revisar propuestas

1. Seleccioná **Revisar propuestas** desde **Mis solicitudes** o desde el detalle de la solicitud. La pantalla muestra el número y estado de la solicitud, el mensaje original —que no se puede editar aquí—, el aviso de datos enmascarados cuando corresponda y las propuestas en tarjetas individuales.
2. Revisá el título, tipo, descripción y preguntas/faltantes de cada propuesta. Solo las que estén **Pendiente** permiten edición. Seleccioná **Editar propuesta**, guardá los cambios y verificá que el estado y el contenido reflejen la respuesta del servidor.
3. Para decidir una propuesta, usá **Confirmar propuesta** o **Descartar propuesta** en esa tarjeta. El descarte pide confirmación y no crea una incidencia. Las demás propuestas pendientes permanecen disponibles para revisión.
4. Al confirmar, la pantalla muestra el identificador y estado de la incidencia creada. Seleccioná **Abrir detalle** para consultar la incidencia en WF-05.
5. El progreso indica cuántas propuestas se decidieron. Mientras queden propuestas pendientes, la solicitud sigue **En revisión**; después de decidirlas todas, el backend devuelve **Revisión finalizada**.
6. Si no hay propuestas pendientes y la solicitud está **Ingresado**, **Análisis fallido** o **En revisión**, completá el título y la descripción, y elegí un **Tipo** del desplegable. En **Prioridad**, podés dejar **Media**, que viene seleccionada, o elegir **Alta** o **Baja**. **Registrar incidencia manual** crea una incidencia **Registrada** y finaliza la revisión. Esta opción también aparece cuando no se registraron propuestas y el estado de la solicitud permite continuar; la aplicación no presenta resultados inventados ni genera propuestas automáticamente.
7. En **Aclaraciones**, agregá una aclaración para guardar texto, usuario y fecha. Esto no cambia el estado ni vuelve a ejecutar un análisis.
8. Si otra sesión cambió una propuesta antes de que guardaras o decidieras, la pantalla recarga el estado del servidor y explica que la revisión cambió. Revisá los datos actuales antes de volver a editar; el cambio obsoleto no se aplica automáticamente.

El acceso actual de WF-04 está limitado por el backend al Analista que registró la solicitud y conserva acceso al proyecto. Aunque el PDF contempla también al Administrador, ese rol no está autorizado por la implementación actual.

## Consultar y dar seguimiento a incidencias

1. Seleccioná **Incidencias** en la barra superior. El listado muestra las incidencias de los proyectos a los que tenés acceso como Analista. Podés filtrar por **Proyecto** y **Estado**, ordenar las columnas y usar **Limpiar filtros** para volver al listado completo.
2. Seleccioná **Abrir detalle** desde una fila. También podés abrirlo desde el resultado de una propuesta confirmada en WF-04. El detalle muestra el identificador, título, tipo, estado, prioridad, responsable inicial, proyecto, solicitud de origen, descripción, resolución e historial cuando existan.
3. Si la incidencia está **Registrada**, podés elegir **Cambiar a En curso** o **Registrar resolución** directamente. Si ya está **En curso**, seleccioná **Registrar resolución**.
4. En **Registrar resolución**, escribí la solución aplicada, elegí el **Tipo de trabajo** y seleccioná **Guardar resolución**. La incidencia pasa a **Resuelta** y el detalle muestra la solución, quién la registró, cuándo y el evento en el historial.
5. Una incidencia **Resuelta** no se puede reabrir desde la aplicación. Si cambió mientras estabas trabajando, la pantalla informa el conflicto y vuelve a cargar los datos actuales.

El listado y el detalle están disponibles solo para Analistas y respetan el acceso a cada proyecto. Si una incidencia no existe o no está dentro de tu acceso, la aplicación no muestra el detalle.

## Resolver problemas frecuentes

| Si pasa esto | Qué hacer |
| --- | --- |
| Olvidaste la contraseña o venció la temporal. | Contactá al Administrador de tu organización. |
| El inicio de sesión muestra una cuenta regresiva. | Esperá a que termine y volvé a intentar. |
| Falta un proyecto o aparece «No tenés proyectos autorizados». | Pedile al Administrador que revise tu acceso al proyecto. |
| El listado no muestra coincidencias. | Seleccioná **Limpiar filtros**. Si sigue vacío, verificá que hayas registrado la solicitud con esa cuenta y que todavía tengas acceso al proyecto. |
| El guardado ofrece **Reintentar**. | Seleccionalo sin cambiar los datos para repetir el mismo envío con el formulario abierto. |
| No encontrás una incidencia. | Revisá los filtros de proyecto y estado y confirmá que conserves acceso al proyecto. |
| No se puede cambiar el estado o guardar una resolución. | Volvé al listado y abrí de nuevo el detalle para ver el estado actualizado. Una incidencia resuelta no admite reapertura. |
| La sesión venció. | Volvé a iniciar sesión. Si estabas guardando una solicitud, consultá **Mis solicitudes** para comprobar si quedó registrada antes de volver a cargarla. |

Cuando termines, seleccioná **Cerrar sesión** en la barra superior.
