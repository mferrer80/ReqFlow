import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import type { AuthPayload } from "../auth/api";
import type { DetalleSolicitud, Incidencia, Propuesta, SolicitudEnListado } from "../solicitudes/contrato";

const session: AuthPayload = {
  usuario: { id: "user-1", nombre: "Ana", apellido: "Analista", email: "ana@ejemplo.test" },
  roles: [{ rol: "Analista", idOrganizacion: "org-1" }],
  debeCambiarPassword: false,
};

const solicitudBase: DetalleSolicitud = {
  id: "request-1",
  numero: "SOL000001",
  idProyecto: "project-1",
  proyecto: "Proyecto de prueba",
  idEstado: "state-1",
  estado: "En revisión",
  fechaRegistro: "2026-12-01T10:00:00Z",
  nombreReportante: "Patricia",
  funcionReportante: "Contadora",
  msjOriginal: "No puedo validar la factura.",
  incluyeDatosEnmascarados: true,
};

const propuestaBase: Propuesta = {
  id: "proposal-1",
  idSolicitudInicial: solicitudBase.id,
  titulo: "Error al validar factura",
  tipo: "Error",
  descripcion: "La validación no termina.",
  preguntasSugeridas: ["¿Qué factura?", "¿Cuál es el mensaje de error?"],
  fechaAnalisis: "2026-12-01T10:05:00Z",
  estado: "Pendiente",
  version: 1,
};

const incidenciaBase: Incidencia = {
  id: "incident-1",
  idSolicitudInicial: solicitudBase.id,
  idPropuesta: propuestaBase.id,
  titulo: propuestaBase.titulo,
  tipo: propuestaBase.tipo,
  descripcion: propuestaBase.descripcion,
  estado: "Registrada",
  prioridad: null,
  idResponsable: session.usuario.id,
  fechaRegistro: "2026-12-01T10:10:00Z",
};

function jsonResponse(status: number, body?: unknown, headers?: HeadersInit) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: new Headers(headers),
    json: vi.fn().mockResolvedValue(body),
  } as unknown as Response;
}

function installApi(options: {
  sesion?: AuthPayload;
  solicitud?: DetalleSolicitud;
  solicitudes?: SolicitudEnListado[];
  propuestas?: Propuesta[];
  incidencias?: Incidencia[];
  aclaraciones?: unknown[];
  analizar?: (intento: number) => Response | Promise<Response>;
  onRequest?: (url: string, init?: RequestInit) => Response | Promise<Response> | undefined;
} = {}) {
  let solicitud = options.solicitud ?? solicitudBase;
  let propuestas = options.propuestas ?? [propuestaBase];
  let incidencias = options.incidencias ?? [];
  let aclaraciones = options.aclaraciones ?? [];
  let intentos = 0;
  const llamadas: Array<{ url: string; method: string; headers: Headers; body?: unknown }> = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    const headers = new Headers(init?.headers);
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    llamadas.push({ url, method, headers, body });

    if (url.endsWith("/api/auth/me")) return jsonResponse(200, options.sesion ?? session);
    if (url.endsWith("/api/proyectos?soloAnalista=true")) return jsonResponse(200, []);

    const custom = await options.onRequest?.(url, init);
    if (custom) return custom;

    if (url.endsWith("/api/solicitudes") && method === "GET") {
      return jsonResponse(200, { solicitudes: options.solicitudes ?? [], proyectos: [], estados: [] });
    }
    if (url.endsWith(`/api/solicitudes/${solicitudBase.id}`) && method === "GET") {
      return jsonResponse(200, solicitud);
    }
    if (url.endsWith(`/api/solicitudes/${solicitudBase.id}/propuestas`) && method === "GET") {
      return jsonResponse(200, { propuestas });
    }
    if (url.endsWith(`/api/solicitudes/${solicitudBase.id}/analizar`) && method === "POST" && options.analizar) {
      const response = await options.analizar(++intentos);
      if (response.ok) {
        solicitud = { ...solicitud, estado: "En revisión" };
        ({ propuestas } = await response.json() as { propuestas: Propuesta[] });
      } else if (response.status >= 429) {
        solicitud = { ...solicitud, estado: "Análisis fallido" };
      }
      return response;
    }
    if (url.endsWith(`/api/solicitudes/${solicitudBase.id}/incidencias`) && method === "GET") {
      return jsonResponse(200, incidencias);
    }
    if (url.endsWith(`/api/incidencias/${incidenciaBase.id}`) && method === "GET") {
      return jsonResponse(200, {
        ...incidenciaBase,
        fechaUltMod: incidenciaBase.fechaRegistro,
        solicitud: { id: solicitudBase.id, numero: solicitudBase.numero },
        proyecto: { id: solicitudBase.idProyecto, nombre: solicitudBase.proyecto },
        responsable: { id: session.usuario.id, nombre: session.usuario.nombre, apellido: session.usuario.apellido },
        resolucion: null,
        historial: [],
      });
    }
    if (url.endsWith(`/api/solicitudes/${solicitudBase.id}/aclaraciones`) && method === "GET") {
      return jsonResponse(200, aclaraciones);
    }
    if (url.endsWith(`/api/propuestas/${propuestaBase.id}`) && method === "PATCH") {
      const editada = { ...propuestaBase, ...body, estado: "Pendiente", version: 2 };
      propuestas = [editada];
      return jsonResponse(200, editada);
    }
    if (url.endsWith(`/api/propuestas/${propuestaBase.id}/confirmar`) && method === "POST") {
      propuestas = [{ ...propuestaBase, estado: "Confirmada", version: 3 }];
      solicitud = { ...solicitud, estado: "Revisión finalizada" };
      incidencias = [...incidencias, incidenciaBase];
      return jsonResponse(201, incidenciaBase);
    }
    if (url.endsWith(`/api/propuestas/${propuestaBase.id}/descartar`) && method === "POST") {
      propuestas = [{ ...propuestaBase, estado: "Descartada", version: 2 }];
      solicitud = { ...solicitud, estado: "Revisión finalizada" };
      return jsonResponse(204);
    }
    if (url.endsWith(`/api/solicitudes/${solicitudBase.id}/incidencias`) && method === "POST") {
      solicitud = { ...solicitud, estado: "Revisión finalizada" };
      const incidencia = { ...incidenciaBase, ...body, id: "incident-manual", idPropuesta: null };
      incidencias = [...incidencias, incidencia];
      return jsonResponse(201, incidencia);
    }
    if (url.endsWith(`/api/solicitudes/${solicitudBase.id}/aclaraciones`) && method === "POST") {
      const nueva = {
        id: "clarification-1",
        idSolicitudInicial: solicitudBase.id,
        idUsuario: session.usuario.id,
        texto: (body as { texto: string }).texto,
        fechaRegistro: "2026-12-01T10:15:00Z",
      };
      aclaraciones = [...aclaraciones, nueva];
      return jsonResponse(201, nueva);
    }
    throw new Error(`Ruta inesperada en prueba: ${method} ${url}`);
  });

  vi.stubGlobal("fetch", fetchMock);
  return { fetchMock, llamadas };
}

function renderRevision() {
  return render(
    <MemoryRouter initialEntries={[`/mis-solicitudes/${solicitudBase.id}/revision?proyecto=project-1`]}>
      <App />
      <LocationProbe />
    </MemoryRouter>,
  );
}

function LocationProbe() {
  const location = useLocation();
  return <output data-testid="current-location">{`${location.pathname}${location.search}`}</output>;
}

beforeEach(() => vi.stubGlobal("fetch", vi.fn()));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("revisión de propuestas WF-04", () => {
  it("analiza una sola vez, sin cuerpo, y muestra las propuestas sin crear incidencias", async () => {
    let responder!: (response: Response) => void;
    const respuestaPendiente = new Promise<Response>((resolve) => { responder = resolve; });
    const { llamadas } = installApi({
      solicitud: { ...solicitudBase, estado: "Ingresado" },
      propuestas: [],
      analizar: () => respuestaPendiente,
    });
    renderRevision();

    const analizar = await screen.findByRole("button", { name: "Analizar con IA" });
    fireEvent.click(analizar);
    fireEvent.click(analizar);
    expect(analizar).toBeDisabled();
    expect(screen.getByText("Analizando solicitud...")).toHaveAttribute("role", "status");
    expect(screen.getByRole("button", { name: "Registrar incidencia manual" })).toBeDisabled();

    responder(jsonResponse(201, { propuestas: [propuestaBase] }));
    expect(await screen.findByRole("heading", { name: /Error al validar factura/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirmar propuesta" })).toBeEnabled();
    expect(screen.queryByRole("button", { name: "Analizar con IA" })).not.toBeInTheDocument();
    expect(screen.queryByText("Analizando solicitud...")).not.toBeInTheDocument();
    const escrituras = llamadas.filter(({ method }) => method === "POST");
    expect(escrituras).toHaveLength(1);
    expect(escrituras[0]).toMatchObject({ url: "/api/solicitudes/request-1/analizar", body: undefined });
    expect(escrituras[0].headers.get("Idempotency-Key")).toMatch(/^[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}$/i);
    expect(escrituras[0].headers.has("Content-Type")).toBe(false);
  });

  it("informa un resultado vacío y conserva la continuidad manual", async () => {
    const { llamadas } = installApi({
      solicitud: { ...solicitudBase, estado: "Ingresado" },
      propuestas: [],
      analizar: () => jsonResponse(200, { propuestas: [] }),
    });
    renderRevision();

    fireEvent.click(await screen.findByRole("button", { name: "Analizar con IA" }));
    expect(await screen.findByText("La IA no generó propuestas. Podés continuar con el registro manual.")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Registrar incidencia manual" })).toBeEnabled();
    expect(screen.queryByRole("button", { name: "Analizar con IA" })).not.toBeInTheDocument();
    expect(llamadas.filter(({ method }) => method === "POST")).toHaveLength(1);
  });

  it("reutiliza la clave si se pierde la respuesta y usa otra para un fallo confirmado", async () => {
    const { llamadas } = installApi({
      solicitud: { ...solicitudBase, estado: "Ingresado" },
      propuestas: [],
      analizar: (intento) => {
        if (intento === 1) throw new Error("Conexión perdida");
        return jsonResponse(503, { codigo: "IA_NO_DISPONIBLE", mensaje: "El servicio de IA no está disponible." });
      },
    });
    renderRevision();

    fireEvent.click(await screen.findByRole("button", { name: "Analizar con IA" }));
    expect(await screen.findByText(/No se pudo conectar/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Analizar con IA" }));
    expect(await screen.findByText("Análisis fallido")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Analizar con IA" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Analizar con IA" })).not.toBeInTheDocument());
    expect(await screen.findByRole("button", { name: "Registrar incidencia manual" })).toBeEnabled();

    const claves = llamadas.filter(({ method }) => method === "POST").map(({ headers }) => headers.get("Idempotency-Key"));
    expect(claves).toHaveLength(3);
    expect(claves[0]).toBe(claves[1]);
    expect(claves[1]).not.toBe(claves[2]);
  });

  it("respeta Retry-After antes de habilitar el reintento técnico", async () => {
    const { llamadas } = installApi({
      solicitud: { ...solicitudBase, estado: "Ingresado" },
      propuestas: [],
      analizar: () => jsonResponse(429, { codigo: "IA_LIMITE_TEMPORAL", mensaje: "La IA alcanzó su límite de uso." }, { "Retry-After": "1" }),
    });
    renderRevision();

    fireEvent.click(await screen.findByRole("button", { name: "Analizar con IA" }));
    expect(await screen.findByText("Esperá unos segundos antes de reintentar.")).toBeInTheDocument();
    const boton = await screen.findByRole("button", { name: "Analizar con IA" });
    expect(boton).toBeDisabled();
    fireEvent.click(boton);
    expect(llamadas.filter(({ method }) => method === "POST")).toHaveLength(1);
    await waitFor(() => expect(boton).toBeEnabled(), { timeout: 3000 });
  });

  it("permite el registro manual después de un rechazo definitivo", async () => {
    installApi({
      solicitud: { ...solicitudBase, estado: "Ingresado" },
      propuestas: [],
      analizar: () => jsonResponse(502, { codigo: "IA_SOLICITUD_RECHAZADA", mensaje: "El proveedor rechazó el análisis." }),
    });
    renderRevision();

    fireEvent.click(await screen.findByRole("button", { name: "Analizar con IA" }));
    expect(await screen.findByText("El proveedor rechazó el análisis.")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Registrar incidencia manual" })).toBeEnabled();
    expect(screen.queryByRole("button", { name: "Analizar con IA" })).not.toBeInTheDocument();
  });

  it.each(["En análisis", "En revisión", "Revisión finalizada"])("oculta el análisis para una solicitud en estado %s", async (estado) => {
    installApi({ solicitud: { ...solicitudBase, estado }, propuestas: [] });
    renderRevision();

    expect(await screen.findByText(estado)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Analizar con IA" })).not.toBeInTheDocument();
  });

  it("restringe la revisión a la sesión de un Analista", async () => {
    const { llamadas } = installApi({ sesion: { ...session, roles: [{ rol: "Administrador", idOrganizacion: "org-1" }] } });
    renderRevision();

    expect(await screen.findByText("Solo un Analista puede consultar sus solicitudes.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Analizar con IA" })).not.toBeInTheDocument();
    expect(llamadas.some(({ url }) => url.includes("/api/solicitudes/"))).toBe(false);
  });

  it("muestra el recuento en Mis solicitudes y abre la revisión conservando los filtros", async () => {
    const primera = {
      ...solicitudBase, descripcion: "Validación de factura", totalPropuestas: 3,
      propuestasPendientes: 2, tieneIncidenciaManual: false,
    };
    const { llamadas } = installApi({
      solicitudes: [
        primera,
        { ...primera, id: "request-2", numero: "SOL000002", totalPropuestas: 1, propuestasPendientes: 1 },
        { ...primera, id: "request-3", numero: "SOL000003", estado: "Análisis fallido", totalPropuestas: 0, propuestasPendientes: 0 },
        { ...primera, id: "request-4", numero: "SOL000004", estado: "Revisión finalizada", totalPropuestas: 0, propuestasPendientes: 0 },
      ],
      propuestas: [
        propuestaBase,
        { ...propuestaBase, id: "proposal-2", titulo: "Segunda propuesta" },
        { ...propuestaBase, id: "proposal-3", titulo: "Tercera propuesta", estado: "Confirmada" },
      ],
    });
    render(
      <MemoryRouter initialEntries={["/mis-solicitudes?numero=%25"]}>
        <App />
        <LocationProbe />
      </MemoryRouter>,
    );

    const enlacesRevision = await screen.findAllByRole("link", { name: "Revisar propuestas" });
    expect(enlacesRevision.map((enlace) => enlace.getAttribute("href"))).toEqual([
      "/mis-solicitudes/request-1/revision?numero=%25",
      "/mis-solicitudes/request-2/revision?numero=%25",
      "/mis-solicitudes/request-3/revision?numero=%25",
      "/mis-solicitudes/request-4/revision?numero=%25",
    ]);
    expect(screen.getByText("3 propuestas · 2 pendientes")).toBeInTheDocument();
    expect(screen.getByText("1 propuesta · 1 pendiente")).toBeInTheDocument();
    expect(screen.getAllByText("Sin propuestas")).toHaveLength(2);
    expect(llamadas.some(({ url }) => url.endsWith("/propuestas"))).toBe(false);

    fireEvent.click(screen.getByRole("button", { name: "Propuestas" }));
    expect(screen.getAllByRole("rowheader").map((celda) => celda.textContent))
      .toEqual(["SOL000003", "SOL000004", "SOL000002", "SOL000001"]);
    fireEvent.click(within(screen.getByRole("row", { name: /SOL000001/ })).getByRole("link", { name: "Revisar propuestas" }));
    expect(await screen.findByRole("heading", { name: "Revisión de propuestas" })).toBeInTheDocument();
    expect(await screen.findByText("1 de 3 propuestas decididas")).toBeInTheDocument();
    expect(screen.getByTestId("current-location")).toHaveTextContent("/mis-solicitudes/request-1/revision?numero=%25");

    fireEvent.click(screen.getByRole("link", { name: "Volver a Mis solicitudes" }));
    expect(await screen.findByText("3 propuestas · 2 pendientes")).toBeInTheDocument();
    expect(screen.getByRole("searchbox", { name: "N.º de solicitud" })).toHaveValue("%");
  });

  it("permite volver a ver una incidencia manual desde la fila de una solicitud finalizada", async () => {
    const solicitud = { ...solicitudBase, estado: "Revisión finalizada" };
    const incidencia = { ...incidenciaBase, idPropuesta: null, titulo: "Carga manual", prioridad: "Media" };
    const { llamadas } = installApi({
      solicitud,
      solicitudes: [{
        ...solicitud, descripcion: "Validación de factura", totalPropuestas: 0,
        propuestasPendientes: 0, tieneIncidenciaManual: true,
      }],
      propuestas: [],
      incidencias: [incidencia],
    });
    render(
      <MemoryRouter initialEntries={["/mis-solicitudes"]}>
        <App />
      </MemoryRouter>,
    );

    fireEvent.click(await screen.findByRole("link", { name: "Revisar propuestas" }));
    const tarjeta = await screen.findByRole("region", { name: "Incidencia manual registrada" });
    expect(within(tarjeta).getByRole("heading", { name: "Carga manual" })).toBeInTheDocument();
    expect(tarjeta).toHaveTextContent("Prioridad: Media");
    expect(screen.queryByRole("heading", { name: "Continuidad manual" })).not.toBeInTheDocument();
    expect(llamadas.every(({ method }) => method === "GET")).toBe(true);
  });

  it("abre la revisión desde el detalle y conserva los filtros de vuelta", async () => {
    installApi();
    render(
      <MemoryRouter initialEntries={[`/mis-solicitudes/${solicitudBase.id}?proyecto=project-1`]}>
        <App />
        <LocationProbe />
      </MemoryRouter>,
    );
    await screen.findByRole("heading", { name: "Detalle de solicitud" });
    fireEvent.click(screen.getByRole("link", { name: "Revisar propuestas" }));

    expect(await screen.findByRole("heading", { name: "Revisión de propuestas" })).toBeInTheDocument();
    expect(screen.getByTestId("current-location")).toHaveTextContent(
      `/mis-solicitudes/${solicitudBase.id}/revision?proyecto=project-1`,
    );
    expect(screen.getByRole("link", { name: "Volver al detalle de solicitud" })).toHaveAttribute(
      "href",
      `/mis-solicitudes/${solicitudBase.id}?proyecto=project-1`,
    );
  });

  it("edita con la versión actual y confirma mostrando la incidencia del servidor", async () => {
    const { llamadas, fetchMock } = installApi();
    renderRevision();

    expect(await screen.findByRole("heading", { name: /Solicitud SOL000001/ })).toBeInTheDocument();
    expect(screen.getByText("El sistema enmascaró datos sensibles detectados en el mensaje.")).toBeInTheDocument();
    expect(screen.getByText("0 de 1 propuestas decididas")).toBeInTheDocument();
    expect(screen.getByText("¿Qué factura?")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Editar propuesta" }));
    fireEvent.change(screen.getByRole("textbox", { name: /^Título/ }), { target: { value: "Factura rechazada" } });
    fireEvent.click(screen.getByRole("button", { name: "Guardar cambios" }));
    await screen.findByText("La propuesta se guardó con la versión confirmada por el servidor.");

    const patchCall = llamadas.find(({ method, url }) => method === "PATCH" && url.endsWith("/api/propuestas/proposal-1"));
    expect(patchCall?.body).toMatchObject({ version: 1, titulo: "Factura rechazada", tipo: "Error" });
    expect(patchCall?.headers.get("Content-Type")).toBe("application/json");

    fireEvent.click(screen.getByRole("button", { name: "Confirmar propuesta" }));
    expect(await screen.findByRole("heading", { name: "Incidencia registrada" })).toBeInTheDocument();
    expect(screen.getByText("incident-1")).toBeInTheDocument();
    expect(screen.getByText("Registrada", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Abrir detalle" })).toHaveAttribute(
      "href",
      "/incidencias/incident-1",
    );
    expect(await screen.findByText("1 de 1 propuestas decididas")).toBeInTheDocument();
    expect(screen.getByText("Revisión finalizada")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: "Abrir detalle" }));
    expect(await screen.findByRole("heading", { name: "Detalle de incidencia" })).toBeInTheDocument();
    expect(screen.getByTestId("current-location")).toHaveTextContent("/incidencias/incident-1");

    const confirmarCall = llamadas.find(({ method, url }) => method === "POST" && url.endsWith("/api/propuestas/proposal-1/confirmar"));
    expect(confirmarCall?.body).toEqual({ version: 2 });
    expect(confirmarCall?.headers.get("Idempotency-Key")).toMatch(/^[0-9a-f-]{36}$/i);
    expect(llamadas.every(({ url }) => !url.includes("/ia/"))).toBe(true);
    expect(fetchMock.mock.calls.every(([, init]) => init?.credentials === "include")).toBe(true);
  });

  it("pide confirmación antes de descartar y no muestra incidencia creada", async () => {
    const { llamadas } = installApi();
    renderRevision();
    await screen.findByRole("heading", { name: /Solicitud SOL000001/ });

    fireEvent.click(screen.getByRole("button", { name: "Descartar propuesta" }));
    expect(screen.getByRole("dialog", { name: "Descartar propuesta" })).toBeInTheDocument();
    expect(screen.getByText(/Esta decisión no creará una incidencia/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Confirmar descarte" }));

    expect(await screen.findByText("La propuesta se descartó. No se creó una incidencia.")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Incidencia registrada" })).not.toBeInTheDocument();
    const call = llamadas.find(({ method, url }) => method === "POST" && url.endsWith("/descartar"));
    expect(call?.body).toEqual({ version: 1 });
    expect(call?.headers.get("Idempotency-Key")).toMatch(/^[0-9a-f-]{36}$/i);
  });

  it.each(["Media", "Alta", "Baja"])("registra manualmente una incidencia con prioridad %s cuando no hay propuestas", async (prioridad) => {
    const { llamadas } = installApi({
      solicitud: { ...solicitudBase, estado: "Análisis fallido" },
      propuestas: [],
    });
    renderRevision();

    expect(await screen.findByText("No hay propuestas registradas para esta solicitud.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Continuidad manual" })).toBeInTheDocument();
    const selectorPrioridad = screen.getByRole("combobox", { name: "Prioridad" });
    expect(selectorPrioridad).toHaveValue("Media");
    expect(within(selectorPrioridad).getAllByRole("option").map((option) => option.textContent))
      .toEqual(["Alta", "Media", "Baja"]);
    if (prioridad !== "Media") {
      fireEvent.change(selectorPrioridad, { target: { value: prioridad } });
    }
    fireEvent.change(screen.getByRole("textbox", { name: /^Título de la incidencia/ }), { target: { value: "No valida factura" } });
    fireEvent.change(screen.getAllByRole("textbox", { name: /^Descripción/ })[0], { target: { value: "El sistema devuelve un error." } });
    const selectorTipo = screen.getByRole("combobox", { name: /^Tipo/ });
    expect(selectorTipo).toHaveValue("");
    expect(selectorTipo).toBeRequired();
    expect(within(selectorTipo).getAllByRole<HTMLOptionElement>("option")
      .filter((opcion) => !opcion.disabled).map((opcion) => opcion.textContent))
      .toEqual([
        "Consulta funcional",
        "Informe de error",
        "Solicitud de mejora",
        "Solicitud de Nueva funcionalidad",
        "Cambio de configuración",
      ]);

    const registrar = screen.getByRole("button", { name: "Registrar incidencia manual" });
    fireEvent.click(registrar);
    expect(llamadas.some(({ method }) => method === "POST")).toBe(false);

    fireEvent.change(selectorTipo, { target: { value: "Informe de error" } });
    fireEvent.click(registrar);

    expect(await screen.findByText("La incidencia manual quedó registrada y la revisión finalizó.")).toBeInTheDocument();
    expect(await screen.findByText("incident-manual")).toBeInTheDocument();
    const call = llamadas.find(({ method, url }) => method === "POST" && url.endsWith("/incidencias"));
    expect(call?.body).toEqual({
      titulo: "No valida factura",
      tipo: "Informe de error",
      descripcion: "El sistema devuelve un error.",
      prioridad,
    });
    expect(call?.headers.get("Idempotency-Key")).toMatch(/^[0-9a-f-]{36}$/i);
  });

  it("agrega aclaraciones sin solicitar un nuevo análisis", async () => {
    const { llamadas } = installApi({ propuestas: [], solicitud: { ...solicitudBase, estado: "Análisis fallido" } });
    renderRevision();
    await screen.findByRole("heading", { name: /Solicitud SOL000001/ });

    fireEvent.change(screen.getByRole("textbox", { name: /^Nueva aclaración/ }), { target: { value: "Ocurre desde ayer." } });
    fireEvent.click(screen.getByRole("button", { name: "Agregar aclaración" }));
    expect(await screen.findByText("La aclaración se registró. No se inició un nuevo análisis.")).toBeInTheDocument();
    expect(screen.getByText("Ocurre desde ayer.")).toBeInTheDocument();
    expect(llamadas.filter(({ method, url }) => method === "GET" && url.endsWith("/propuestas"))).toHaveLength(1);
    expect(llamadas.some(({ method, url }) => method === "POST" && url.endsWith("/aclaraciones"))).toBe(true);
  });

  it("al recibir conflicto de edición recarga la versión canónica y no guarda el borrador", async () => {
    let lecturas = 0;
    const llamadas: Array<{ method: string; url: string; body?: unknown }> = [];
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      llamadas.push({ method, url, body });
      if (url.endsWith("/api/auth/me")) return jsonResponse(200, session);
      if (url.endsWith("/api/proyectos?soloAnalista=true")) return jsonResponse(200, []);
      if (url.endsWith(`/api/solicitudes/${solicitudBase.id}`)) return jsonResponse(200, solicitudBase);
      if (url.endsWith(`/api/solicitudes/${solicitudBase.id}/aclaraciones`)) return jsonResponse(200, []);
      if (url.endsWith(`/api/solicitudes/${solicitudBase.id}/incidencias`)) return jsonResponse(200, []);
      if (url.endsWith(`/api/solicitudes/${solicitudBase.id}/propuestas`)) {
        lecturas += 1;
        return jsonResponse(200, { propuestas: [{ ...propuestaBase, titulo: lecturas === 1 ? propuestaBase.titulo : "Título actualizado por otra sesión", version: lecturas }] });
      }
      if (url.endsWith(`/api/propuestas/${propuestaBase.id}`) && method === "PATCH") {
        return jsonResponse(409, { codigo: "CONFLICTO_EDICION", mensaje: "La propuesta cambió desde que la consultaste." });
      }
      throw new Error(`Ruta inesperada en prueba: ${method} ${url}`);
    }));
    renderRevision();
    await screen.findByRole("heading", { name: /Solicitud SOL000001/ });
    fireEvent.click(screen.getByRole("button", { name: "Editar propuesta" }));
    fireEvent.change(screen.getByRole("textbox", { name: /^Título/ }), { target: { value: "Mi cambio local" } });
    fireEvent.click(screen.getByRole("button", { name: "Guardar cambios" }));

    expect(await screen.findByText(/La edición no se guardó/)).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: /Título actualizado por otra sesión/ })).toBeInTheDocument();
    await waitFor(() => expect(lecturas).toBe(2));
    expect(llamadas.filter(({ method }) => method === "PATCH")).toHaveLength(1);
    expect(screen.queryByText("Mi cambio local")).not.toBeInTheDocument();
  });
});
