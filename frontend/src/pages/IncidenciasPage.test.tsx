import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import type { AuthPayload, Project } from "../auth/api";
import type { IncidenciaListado } from "../solicitudes/contrato";

const session: AuthPayload = {
  usuario: { id: "analista-1", nombre: "Ana", apellido: "Analista", email: "ana@ejemplo.test" },
  roles: [{ rol: "Analista", idOrganizacion: "org-1" }],
  debeCambiarPassword: false,
};
const proyectos: Project[] = [
  { id: "project-1", nombre: "Proyecto Uno", descripcion: null },
  { id: "project-2", nombre: "Proyecto Dos", descripcion: null },
];
const incidencia: IncidenciaListado = {
  id: "incident-1",
  idSolicitudInicial: "request-1",
  idPropuesta: null,
  titulo: "No valida factura",
  tipo: "Error",
  descripcion: "La factura no se puede validar.",
  estado: "Registrada",
  prioridad: "Media",
  idResponsable: "analista-1",
  fechaRegistro: "2026-12-01T10:00:00Z",
  solicitud: { id: "request-1", numero: "SOL000001" },
  proyecto: { id: "project-1", nombre: "Proyecto Uno" },
  responsable: { id: "analista-1", nombre: "Ana", apellido: "Analista" },
};
function jsonResponse(status: number, body?: unknown) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: new Headers(),
    json: vi.fn().mockResolvedValue(body),
  } as unknown as Response;
}

function renderApp(path = "/incidencias") {
  return render(
    <MemoryRouter initialEntries={[path]}>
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

describe("listado de incidencias WF-05", () => {
  it("filtra en el backend y conserva los filtros al abrir el detalle y volver", async () => {
    const urls: string[] = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, _init?: RequestInit) => {
      const url = String(input);
      urls.push(url);
      if (url.endsWith("/api/auth/me")) return jsonResponse(200, session);
      if (url.endsWith("/api/proyectos?soloAnalista=true")) return jsonResponse(200, proyectos);
      if (url.endsWith("/api/incidencias/incident-1")) {
        return jsonResponse(200, { ...incidencia, fechaUltMod: incidencia.fechaRegistro, resolucion: null, historial: [] });
      }
      if (url.includes("/api/incidencias")) return jsonResponse(200, { incidencias: [incidencia] });
      throw new Error(`Ruta inesperada: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    renderApp();

    expect(await screen.findByRole("heading", { name: "Incidencias" })).toBeInTheDocument();
    expect(await screen.findByRole("cell", { name: "No valida factura" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "SOL000001" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Abrir detalle de No valida factura" }))
      .toHaveAttribute("href", "/incidencias/incident-1");

    fireEvent.change(screen.getByRole("combobox", { name: "Proyecto" }), {
      target: { value: "project-2" },
    });
    await waitFor(() => expect(urls).toContain("/api/incidencias?proyectoId=project-2"));
    fireEvent.change(screen.getByRole("combobox", { name: "Estado" }), {
      target: { value: "En curso" },
    });
    const consultaFiltrada = "/api/incidencias?proyectoId=project-2&estado=En+curso";
    await waitFor(() => expect(urls).toContain(consultaFiltrada));
    expect(screen.getByTestId("current-location")).toHaveTextContent("/incidencias?proyectoId=project-2&estado=En+curso");

    fireEvent.click(await screen.findByRole("link", { name: "Abrir detalle de No valida factura" }));
    expect(await screen.findByRole("heading", { name: "No valida factura" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: "Volver a incidencias" }));

    expect(await screen.findByRole("cell", { name: "No valida factura" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Proyecto" })).toHaveValue("project-2");
    expect(screen.getByRole("combobox", { name: "Estado" })).toHaveValue("En curso");
    expect(urls.filter((url) => url === consultaFiltrada)).toHaveLength(2);
    expect(fetchMock.mock.calls.every(([, init]) => init?.credentials === "include")).toBe(true);
  });

  it("muestra el estado vacío y restringe la ruta a Analista", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/auth/me")) return jsonResponse(200, session);
      if (url.endsWith("/api/proyectos?soloAnalista=true")) return jsonResponse(200, proyectos);
      if (url.endsWith("/api/incidencias")) return jsonResponse(200, { incidencias: [] });
      throw new Error(`Ruta inesperada: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    renderApp();
    expect(await screen.findByText("Todavía no hay incidencias en tus proyectos autorizados.")).toBeInTheDocument();

    const usuarioSolicitante = { ...session, roles: [{ rol: "Solicitante", idOrganizacion: "org-1" }] };
    fetchMock.mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/auth/me")) return jsonResponse(200, usuarioSolicitante);
      if (url.endsWith("/api/proyectos")) return jsonResponse(200, proyectos);
      throw new Error(`Ruta inesperada: ${url}`);
    });
    cleanup();
    fetchMock.mockClear();
    renderApp();
    expect(await screen.findByText("Solo un Analista puede consultar sus solicitudes.")).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([input]) => String(input).includes("/api/incidencias"))).toBe(false);
  });
});
