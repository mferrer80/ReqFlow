# Plan de implementación — WF-01 frontend

## Paso 0: estado verificado

- El repositorio ya contiene la pantalla de login, el cambio obligatorio, el contexto de sesión, rutas protegidas y un shell mínimo. No se regenerará la estructura ni se reemplazará el tema existente.
- Stack: React 19, TypeScript 5.8, Vite 6, Material UI 7 y React Router 7. El cliente HTTP usa `fetch`; las pruebas usan Vitest, React Testing Library y jsdom.
- La API tiene otro origen: `VITE_API_BASE_URL=http://localhost:8001`; el frontend se publica en `http://localhost:5173`. El backend admite ese origen con credenciales en CORS. No existe proxy Vite de mismo origen.
- `package.json` define `npm run build` y `npm test`; no define un script de lint.
- El contrato se toma del código backend ejecutable: login, logout, me, cambio de contraseña y proyectos. El cliente envía `credentials: "include"` y no guarda sesión en Web Storage.

## Diferencias observadas en OpenAPI

- El OpenAPI ejecutable no documenta las respuestas personalizadas de negocio (`401`, `403`, `404`, `429`) de los routers. El frontend debe leer `codigo` y `mensaje` del cuerpo real; la implementación backend y sus pruebas determinan el comportamiento.
- La ruta de proyecto por ID se publica como `/api/proyectos/{project_id}`; el prompt la describe como `{id}`. La estructura de URL es equivalente y el shell usa la lista autorizada, no solicita proyectos por ID.
- No existe endpoint de restablecimiento por Administrador, conforme a la resolución de alcance del equipo.

## Plan por pasos y validación

1. **Cliente HTTP y contexto:** verificar errores, `Retry-After`, eventos globales de 401/403, `me` inicial, cookies incluidas y limpieza local al cerrar sesión.
2. **Login:** verificar labels, accesibilidad, error genérico, red, conservación del email, limpieza de contraseña y cuenta regresiva sin reintento automático.
3. **Cambio obligatorio:** verificar exclusividad de pantalla, validación de coincidencia, errores 422 y reconsulta de `/api/auth/me` después del cambio.
4. **Rutas protegidas:** verificar carga sin destello, redirección interna segura, destino externo rechazado y el gate de cambio obligatorio.
5. **Shell mínimo:** verificar que el selector solo muestre proyectos de `GET /api/proyectos`, cierre de sesión y estado sin proyectos.
6. **Pruebas y build:** correr `docker compose exec -T frontend npm test` y `docker compose exec -T frontend npm run build`. Agregar solo cobertura faltante; no debilitar pruebas ni sumar dependencias si no son necesarias.

No se realizarán commits, cambios al backend, edición del `.env`, ni cambios a los prompts o al PDF durante esta etapa.
