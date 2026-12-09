import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import type { AuthPayload, Project } from "../auth/api";
import type { HistorialIncidencia, IncidenciaDetalle, ResolucionIncidencia, TipoTrabajo } from "../solicitudes/contrato";

const session: AuthPayload = {
  usuario: { id: "analista-1", nombre: "Ana", apellido: "Analista", email: "ana@ejemplo.test" },
  roles: [{ rol: "Analista", idOrganizacion: "org-1" }],
  debeCambiarPassword: false,
};
const proyectos: Project[] = [{ id: "project-1", nombre: "Proyecto Uno", descripcion: null }];
const actor = { id: "analista-1", nombre: "Ana", apellido: "Analista" };
const tipo: TipoTrabajo = { id: "tipo-fix", nombre: "fix", descripcion: "Corrección de errores" };
const registrada: IncidenciaDetalle = {
  id: "incident-1",
  idSolicitudInicial: "request-1",
  idPropuesta: null,
  titulo: "No valida factura",
  tipo: "Error",
  descripcion: "La factura no se puede validar.",
  estado: "Registrada",
  prioridad: "Media",
  idResponsable: actor.id,
  fechaRegistro: "2026-12-01T10:00:00Z",
  fechaUltMod: "2026-12-01T10:00:00Z",
  solicitud: { id: "request-1", numero: "SOL000001" },
  proyecto: { id: "project-1", nombre: "Proyecto Uno" },
  responsable: actor,
  resolucion: null,
  historial: [{
    id: "history-1",
    actor,
    fechaAccion: "2026-12-01T10:00:00Z",
    tipoAccion: "Incidencia manual registrada",
    estadoAnterior: null,
    estadoNuevo: "Registrada",
  }],
};

function jsonResponse(status: number, body?: unknown) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: new Headers(),
    json: vi.fn().mockResolvedValue(body),
  } as unknown as Response;
}

function renderDetail() {
  return render(
    <MemoryRouter initialEntries={["/incidencias/incident-1"]}>
      <App />
    </MemoryRouter>,
  );
}

beforeEach(() => vi.stubGlobal("fetch", vi.fn()));
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("detalle de incidencia WF-05", () => {
  it("cambia a En curso, registra resolución y muestra el historial canónico", async () => {
    let actual: IncidenciaDetalle = structuredClone(registrada);
    const llamadas: Array<{ url: string; method: string; headers: Headers; body?: unknown }> = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      const headers = new Headers(init?.headers);
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      llamadas.push({ url, method, headers, body });
      if (url.endsWith("/api/auth/me")) return jsonResponse(200, session);
      if (url.endsWith("/api/proyectos?soloAnalista=true")) return jsonResponse(200, proyectos);
      if (url.endsWith("/api/incidencias/incident-1") && method === "GET") return jsonResponse(200, actual);
      if (url.endsWith("/api/incidencias/incident-1/estado") && method === "PATCH") {
        const evento: HistorialIncidencia = {
          id: "history-2",
          actor,
          fechaAccion: "2026-12-01T10:05:00Z",
          tipoAccion: "Incidencia pasó a En curso",
          estadoAnterior: "Registrada",
          estadoNuevo: "En curso",
        };
        actual = { ...actual, estado: "En curso", historial: [...actual.historial, evento] };
        return jsonResponse(200, evento);
      }
      if (url.endsWith("/api/tipos-trabajo")) return jsonResponse(200, [tipo]);
      if (url.endsWith("/api/incidencias/incident-1/resolver") && method === "POST") {
        const resolucion: ResolucionIncidencia = {
          id: "resolution-1",
          idIncidencia: actual.id,
          idUsuario: actor.id,
          actor,
          solucionAplicada: (body as { solucionAplicada: string }).solucionAplicada,
          idTipoTrabajo: tipo.id,
          tipoTrabajo: tipo,
          fechaResolucion: "2026-12-01T10:10:00Z",
        };
        const evento: HistorialIncidencia = {
          id: "history-3",
          actor,
          fechaAccion: "2026-12-01T10:10:00Z",
          tipoAccion: "Incidencia resuelta",
          estadoAnterior: "En curso",
          estadoNuevo: "Resuelta",
        };
        actual = { ...actual, estado: "Resuelta", resolucion, historial: [...actual.historial, evento] };
        return jsonResponse(201, resolucion);
      }
      throw new Error(`Ruta inesperada: ${method} ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    renderDetail();

    expect(await screen.findByRole("heading", { name: "No valida factura" })).toBeInTheDocument();
    expect(screen.getByText("SOL000001")).toBeInTheDocument();
    expect(screen.getByText("Ana Analista")).toBeInTheDocument();
    expect(screen.getByText("Incidencia manual registrada")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cambiar a En curso" }));
    expect(await screen.findByText("La incidencia pasó a En curso.")).toBeInTheDocument();
    expect(await screen.findByText("En curso")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Registrar resolución" }));
    const dialog = await screen.findByRole("dialog", { name: "Registrar resolución" });
    fireEvent.change(screen.getByRole("textbox", { name: "Solución aplicada" }), {
      target: { value: "  Se corrigió la validación.  " },
    });
    fireEvent.change(screen.getByRole("combobox", { name: "Tipo de trabajo" }), {
      target: { value: tipo.id },
    });
    fireEvent.click(withinDialogButton(dialog, "Guardar resolución"));

    expect(await screen.findByText("La resolución quedó registrada.")).toBeInTheDocument();
    expect(await screen.findByText("Se corrigió la validación.")).toBeInTheDocument();
    expect(screen.getByText("Incidencia resuelta; no se permiten reaperturas.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Registrar resolución" })).not.toBeInTheDocument();
    const patch = llamadas.find(({ method }) => method === "PATCH");
    const post = llamadas.find(({ method }) => method === "POST");
    expect(patch?.headers.get("Idempotency-Key")).toMatch(/^[0-9a-f-]{36}$/i);
    expect(post?.headers.get("Idempotency-Key")).toMatch(/^[0-9a-f-]{36}$/i);
    expect(post?.body).toEqual({ solucionAplicada: "Se corrigió la validación.", idTipoTrabajo: tipo.id });
    expect(fetchMock.mock.calls.every(([, init]) => init?.credentials === "include")).toBe(true);
  });

  it("recarga el estado canónico después de una transición en conflicto", async () => {
    let actual: IncidenciaDetalle = structuredClone(registrada);
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/auth/me")) return jsonResponse(200, session);
      if (url.endsWith("/api/proyectos?soloAnalista=true")) return jsonResponse(200, proyectos);
      if (url.endsWith("/api/incidencias/incident-1") && (init?.method ?? "GET") === "GET") {
        return jsonResponse(200, actual);
      }
      if (url.endsWith("/api/incidencias/incident-1/estado")) {
        actual = { ...actual, estado: "En curso" };
        return jsonResponse(409, { codigo: "TRANSICION_ESTADO_INVALIDA", mensaje: "La transición ya no está disponible." });
      }
      throw new Error(`Ruta inesperada: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    renderDetail();

    expect(await screen.findByRole("button", { name: "Cambiar a En curso" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cambiar a En curso" }));
    expect(await screen.findByText("La incidencia cambió antes de guardar. Se cargó el estado actual.")).toBeInTheDocument();
    expect(await screen.findByText("En curso")).toBeInTheDocument();
    await waitFor(() => expect(fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/api/incidencias/incident-1"))).toHaveLength(2));
  });
});

function withinDialogButton(dialog: HTMLElement, name: string) {
  return dialog.querySelector<HTMLButtonElement>(`button[type="submit"]`)
    ?? screen.getByRole("button", { name });
}
