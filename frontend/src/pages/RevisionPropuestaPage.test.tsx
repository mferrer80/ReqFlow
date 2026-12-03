import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import type { AuthPayload } from "../auth/api";
import type { DetalleSolicitud, Incidencia, Propuesta } from "../solicitudes/contrato";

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

function jsonResponse(status: number, body?: unknown) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: new Headers(),
    json: vi.fn().mockResolvedValue(body),
  } as unknown as Response;
}

function installApi(options: {
  solicitud?: DetalleSolicitud;
  propuestas?: Propuesta[];
  aclaraciones?: unknown[];
  onRequest?: (url: string, init?: RequestInit) => Response | Promise<Response> | undefined;
} = {}) {
  let solicitud = options.solicitud ?? solicitudBase;
  let propuestas = options.propuestas ?? [propuestaBase];
  let aclaraciones = options.aclaraciones ?? [];
  const llamadas: Array<{ url: string; method: string; headers: Headers; body?: unknown }> = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    const headers = new Headers(init?.headers);
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    llamadas.push({ url, method, headers, body });

    if (url.endsWith("/api/auth/me")) return jsonResponse(200, session);
    if (url.endsWith("/api/proyectos?soloAnalista=true")) return jsonResponse(200, []);

    const custom = await options.onRequest?.(url, init);
    if (custom) return custom;

    if (url.endsWith(`/api/solicitudes/${solicitudBase.id}`) && method === "GET") {
      return jsonResponse(200, solicitud);
    }
    if (url.endsWith(`/api/solicitudes/${solicitudBase.id}/propuestas`) && method === "GET") {
      return jsonResponse(200, { propuestas });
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
      return jsonResponse(201, incidenciaBase);
    }
    if (url.endsWith(`/api/propuestas/${propuestaBase.id}/descartar`) && method === "POST") {
      propuestas = [{ ...propuestaBase, estado: "Descartada", version: 2 }];
      solicitud = { ...solicitud, estado: "Revisión finalizada" };
      return jsonResponse(204);
    }
    if (url.endsWith(`/api/solicitudes/${solicitudBase.id}/incidencias`) && method === "POST") {
      solicitud = { ...solicitud, estado: "Revisión finalizada" };
      return jsonResponse(201, { ...incidenciaBase, ...body, id: "incident-manual", idPropuesta: null });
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
    expect(screen.getByRole("button", { name: "Abrir detalle" })).toBeDisabled();
    expect(await screen.findByText("1 de 1 propuestas decididas")).toBeInTheDocument();
    expect(screen.getByText("Revisión finalizada")).toBeInTheDocument();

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

  it("permite registrar manualmente una incidencia cuando no hay propuestas", async () => {
    const { llamadas } = installApi({
      solicitud: { ...solicitudBase, estado: "Análisis fallido" },
      propuestas: [],
    });
    renderRevision();

    expect(await screen.findByText(/No se muestran resultados generados por IA/)).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Continuidad manual" })).toBeInTheDocument();
    fireEvent.change(screen.getByRole("textbox", { name: /^Título de la incidencia/ }), { target: { value: "No valida factura" } });
    fireEvent.change(screen.getAllByRole("textbox", { name: /^Tipo/ })[0], { target: { value: "Error" } });
    fireEvent.change(screen.getAllByRole("textbox", { name: /^Descripción/ })[0], { target: { value: "El sistema devuelve un error." } });
    fireEvent.click(screen.getByRole("button", { name: "Registrar incidencia manual" }));

    expect(await screen.findByText("La incidencia manual quedó registrada y la revisión finalizó.")).toBeInTheDocument();
    expect(screen.getByText("incident-manual")).toBeInTheDocument();
    const call = llamadas.find(({ method, url }) => method === "POST" && url.endsWith("/incidencias"));
    expect(call?.body).toEqual({
      titulo: "No valida factura",
      tipo: "Error",
      descripcion: "El sistema devuelve un error.",
      prioridad: null,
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
