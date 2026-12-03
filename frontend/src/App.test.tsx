import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "./App";
import type { AuthPayload, Project } from "./auth/api";

const authPayload: AuthPayload = {
  usuario: {
    id: "user-1",
    nombre: "Ana",
    apellido: "Analista",
    email: "ana@ejemplo.test",
  },
  roles: [{ rol: "Analista", idOrganizacion: "org-1" }],
  debeCambiarPassword: false,
};

const temporaryPayload: AuthPayload = {
  ...authPayload,
  debeCambiarPassword: true,
};

const authorizedProjects: Project[] = [
  { id: "project-1", nombre: "Proyecto autorizado", descripcion: "Acceso de prueba" },
];
const analystProjectsPath = "/api/proyectos?soloAnalista=true";

function jsonResponse(status: number, body?: unknown, headers?: Record<string, string>) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: new Headers(headers),
    json: vi.fn().mockResolvedValue(body),
  } as unknown as Response;
}

function LocationProbe() {
  const location = useLocation();
  return <output data-testid="current-location">{`${location.pathname}${location.search}`}</output>;
}

function renderApp(
  initialEntry: string | { pathname: string; state?: unknown } = "/",
) {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <App />
      <LocationProbe />
    </MemoryRouter>,
  );
}

function setFetchHandler(
  handler: (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>,
) {
  const fetchMock = vi.fn(handler);
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function loginForm(email = "ana@ejemplo.test", password = "clave-de-prueba") {
  fireEvent.change(screen.getByRole("textbox", { name: "Email" }), {
    target: { value: email },
  });
  fireEvent.change(screen.getByLabelText(/Contraseña/), {
    target: { value: password },
  });
  fireEvent.click(screen.getByRole("button", { name: "Iniciar sesión" }));
}

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn());
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("flujo de autenticación", () => {
  it("muestra los proyectos del analista y permite abrir sus solicitudes por proyecto", async () => {
    let meCalls = 0;
    const projects = [
      ...authorizedProjects,
      { id: "project-2", nombre: "Segundo proyecto", descripcion: null },
    ];
    const estado = { id: "estado-1", nombre: "Ingresado" };
    const fetchMock = setFetchHandler(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/auth/me")) {
        meCalls += 1;
        return meCalls === 1
          ? jsonResponse(401, { codigo: "AUTENTICACION_REQUERIDA", mensaje: "Iniciá sesión." })
          : jsonResponse(200, authPayload);
      }
      if (url.endsWith("/api/auth/login")) return jsonResponse(200, authPayload);
      if (url.endsWith(analystProjectsPath)) return jsonResponse(200, projects);
      if (url.endsWith("/api/solicitudes")) {
        return jsonResponse(200, {
          proyectos: projects,
          estados: [estado],
          solicitudes: projects.map(({ id, nombre }, index) => ({
            id: `request-${index}`,
            numero: `SOL00000${index + 1}`,
            idProyecto: id,
            proyecto: nombre,
            descripcion: index === 0 ? "Validar una factura" : "Actualizar los datos…",
            idEstado: estado.id,
            estado: estado.nombre,
            fechaRegistro: "2026-11-30T12:00:00Z",
            totalPropuestas: 0,
            propuestasPendientes: 0,
            tieneIncidenciaManual: false,
          })),
        });
      }
      throw new Error("Ruta inesperada en la prueba.");
    });

    renderApp("/login");
    await screen.findByRole("heading", { name: "Iniciar sesión" });
    loginForm();

    expect(await screen.findByRole("heading", { name: "Mis proyectos" })).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Proyecto" })).not.toBeInTheDocument();
    expect(screen.getAllByRole("article")).toHaveLength(2);
    expect(screen.getByText("Acceso de prueba")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: "Mis solicitudes de Segundo proyecto" }));
    expect(await screen.findByRole("link", { name: "SOL000002" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "SOL000001" })).not.toBeInTheDocument();
    const filtroProyecto = screen.getByRole("combobox", { name: "Proyecto" });
    const filtroNumero = screen.getByRole("searchbox", { name: "N.º de solicitud" });
    expect(filtroProyecto).toHaveValue("project-2");
    expect(screen.getByTestId("current-location")).toHaveTextContent("/mis-solicitudes?proyecto=project-2");
    expect(screen.getByRole("link", { name: "SOL000002" }))
      .toHaveAttribute("href", "/mis-solicitudes/request-1?proyecto=project-2");
    fireEvent.change(filtroNumero, { target: { value: "%002" } });
    fireEvent.change(filtroProyecto, { target: { value: "" } });
    expect(filtroNumero).toHaveValue("%002");
    expect(screen.getAllByRole("link", { name: /^SOL/ }).map((link) => link.textContent))
      .toEqual(["SOL000002"]);
    fireEvent.change(filtroNumero, { target: { value: "%001" } });
    expect(screen.getAllByRole("link", { name: /^SOL/ }).map((link) => link.textContent))
      .toEqual(["SOL000001"]);
    fireEvent.click(screen.getByRole("link", { name: "ReqFlow IA" }));
    expect(screen.getByRole("heading", { name: "Mis proyectos" })).toBeInTheDocument();
    expect(screen.getByTestId("current-location")).toHaveTextContent(/^\/$/);
    fireEvent.click(screen.getByRole("link", { name: "Mis solicitudes" }));
    expect(await screen.findByRole("link", { name: "SOL000001" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "SOL000002" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Actualizar los datos…" })).toBeInTheDocument();
    const encabezadoDescripcion = screen.getByRole("columnheader", { name: "Descripción" });
    const ordenarDescripcion = screen.getByRole("button", { name: "Descripción" });
    fireEvent.click(ordenarDescripcion);
    expect(encabezadoDescripcion).toHaveAttribute("aria-sort", "ascending");
    expect(screen.getAllByRole("link", { name: /^SOL/ }).map((link) => link.textContent))
      .toEqual(["SOL000002", "SOL000001"]);
    fireEvent.click(ordenarDescripcion);
    expect(encabezadoDescripcion).toHaveAttribute("aria-sort", "descending");
    expect(screen.getAllByRole("link", { name: /^SOL/ }).map((link) => link.textContent))
      .toEqual(["SOL000001", "SOL000002"]);
    expect(fetchMock.mock.calls.some(([, init]) => init?.credentials === "include")).toBe(true);
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
  });

  it.each([
    ["/solicitudes?proyecto=project-1", "/mis-solicitudes?proyecto=project-1", "Mis solicitudes"],
    [
      "/solicitudes/request-1?proyecto=project-1",
      "/mis-solicitudes/request-1?proyecto=project-1",
      "Detalle de solicitud",
    ],
  ])("redirige la URL anterior %s y conserva los filtros", async (anterior, actual, heading) => {
    setFetchHandler(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/auth/me")) return jsonResponse(200, authPayload);
      if (url.endsWith(analystProjectsPath)) return jsonResponse(200, authorizedProjects);
      if (url.endsWith("/api/solicitudes")) {
        return jsonResponse(200, { solicitudes: [], proyectos: authorizedProjects, estados: [] });
      }
      return jsonResponse(404, { mensaje: "La solicitud no existe." });
    });

    renderApp(anterior);

    expect(await screen.findByRole("heading", { name: heading })).toBeInTheDocument();
    expect(screen.getByTestId("current-location")).toHaveTextContent(actual);
  });

  it("muestra el mismo error de credenciales y conserva el email", async () => {
    const fetchMock = setFetchHandler(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/auth/me")) {
        return jsonResponse(401, { codigo: "AUTENTICACION_REQUERIDA", mensaje: "Iniciá sesión." });
      }
      if (url.endsWith("/api/auth/login")) {
        return jsonResponse(401, {
          codigo: "CREDENCIALES_INVALIDAS",
          mensaje: "Usuario o contraseña incorrectos. Esperá antes de reintentar.",
        });
      }
      throw new Error("Ruta inesperada en la prueba.");
    });

    renderApp("/login");
    await screen.findByRole("heading", { name: "Iniciar sesión" });
    loginForm("ana@ejemplo.test", "contraseña-incorrecta");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Usuario o contraseña incorrectos. Esperá antes de reintentar.");
    expect(document.activeElement).toBe(alert);
    expect(screen.getByRole("textbox", { name: "Email" })).toHaveValue("ana@ejemplo.test");
    expect(screen.getByLabelText(/Contraseña/)).toHaveValue("");
    expect(screen.getByRole("textbox", { name: "Email" })).toHaveAttribute(
      "aria-describedby",
      "login-error",
    );
    expect(fetchMock.mock.calls.some(([, init]) => init?.credentials === "include")).toBe(true);
  });

  it("muestra un mensaje separado cuando no hay conexión con la API", async () => {
    setFetchHandler(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/auth/me")) {
        return jsonResponse(401, { codigo: "AUTENTICACION_REQUERIDA", mensaje: "Iniciá sesión." });
      }
      if (url.endsWith("/api/auth/login")) throw new Error("network unavailable");
      throw new Error("Ruta inesperada en la prueba.");
    });

    renderApp("/login");
    await screen.findByRole("heading", { name: "Iniciar sesión" });
    loginForm();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "No se pudo conectar. Reintentá en unos segundos.",
    );
    expect(screen.getByRole("textbox", { name: "Email" })).toHaveValue("ana@ejemplo.test");
    expect(screen.getByLabelText(/Contraseña/)).toHaveValue("");
  });

  it("deshabilita el botón durante Retry-After y lo habilita al terminar", async () => {
    vi.useFakeTimers();
    const fetchMock = setFetchHandler(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/auth/me")) {
        return jsonResponse(401, { codigo: "AUTENTICACION_REQUERIDA", mensaje: "Iniciá sesión." });
      }
      if (url.endsWith("/api/auth/login")) {
        return jsonResponse(
          429,
          {
            codigo: "LIMITE_POR_DIRECCION",
            mensaje: "Usuario o contraseña incorrectos. Esperá antes de reintentar.",
          },
          { "Retry-After": "2" },
        );
      }
      throw new Error("Ruta inesperada en la prueba.");
    });

    renderApp("/login");
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });
    fireEvent.change(screen.getByRole("textbox", { name: "Email" }), {
      target: { value: "ana@ejemplo.test" },
    });
    fireEvent.change(screen.getByLabelText(/Contraseña/), {
      target: { value: "clave-de-prueba" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Iniciar sesión" }));
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });

    const submit = screen.getByRole("button", { name: "Iniciar sesión" });
    expect(submit).toBeDisabled();
    expect(screen.getByText("Reintentá en 2 s.")).toBeInTheDocument();
    expect(screen.getByRole("status", { name: "Estado de la espera" })).toHaveTextContent(
      "La espera comenzó.",
    );
    expect(fetchMock.mock.calls.some(([, init]) => init?.credentials === "include")).toBe(true);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(2000);
    });
    expect(submit).toBeEnabled();
    expect(screen.getByRole("status", { name: "Estado de la espera" })).toHaveTextContent(
      "Ya podés volver a intentar.",
    );
  });

  it("muestra solo el cambio obligatorio y presenta los errores 422 del backend", async () => {
    const fetchMock = setFetchHandler(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/auth/me")) return jsonResponse(200, temporaryPayload);
      if (url.endsWith("/api/auth/cambiar-password")) {
        return jsonResponse(422, {
          codigo: "PASSWORD_CORTA",
          mensaje: "La contraseña debe tener al menos 12 caracteres.",
        });
      }
      throw new Error("Ruta inesperada en la prueba.");
    });

    renderApp("/");
    expect(await screen.findByRole("heading", { name: "Cambiar contraseña" })).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Proyecto" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Cerrar sesión" })).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes("/api/proyectos"))).toBe(false);

    fireEvent.change(screen.getByLabelText(/Nueva contraseña/), {
      target: { value: "una-clave-nueva" },
    });
    fireEvent.change(screen.getByLabelText(/Repetir contraseña/), {
      target: { value: "otra-clave-nueva" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Cambiar contraseña" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Las contraseñas no coinciden.");

    fireEvent.change(screen.getByLabelText(/Nueva contraseña/), {
      target: { value: "clave-nueva-incorrectamente-corta" },
    });
    fireEvent.change(screen.getByLabelText(/Repetir contraseña/), {
      target: { value: "clave-nueva-incorrectamente-corta" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Cambiar contraseña" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "La contraseña debe tener al menos 12 caracteres.",
    );
  });

  it("tras cambiar la contraseña temporal vuelve a consultar /me y entra al shell", async () => {
    let meCalls = 0;
    const fetchMock = setFetchHandler(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/auth/me")) {
        meCalls += 1;
        return jsonResponse(200, meCalls === 1 ? temporaryPayload : authPayload);
      }
      if (url.endsWith("/api/auth/cambiar-password")) return jsonResponse(204);
      if (url.endsWith(analystProjectsPath)) return jsonResponse(200, authorizedProjects);
      throw new Error("Ruta inesperada en la prueba.");
    });

    renderApp("/");
    expect(await screen.findByRole("heading", { name: "Cambiar contraseña" })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Nueva contraseña/), {
      target: { value: "UnaClaveNueva-Distinta-456" },
    });
    fireEvent.change(screen.getByLabelText(/Repetir contraseña/), {
      target: { value: "UnaClaveNueva-Distinta-456" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Cambiar contraseña" }));

    expect(await screen.findByRole("heading", { name: "Proyecto autorizado" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Mis proyectos" })).toBeInTheDocument();
    expect(meCalls).toBe(2);
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith(analystProjectsPath))).toBe(true);
  });

  it("redirige una ruta protegida al login y vuelve a la ruta interna luego de autenticarse", async () => {
    const fetchMock = setFetchHandler(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/auth/me")) {
        return jsonResponse(401, { codigo: "AUTENTICACION_REQUERIDA", mensaje: "Iniciá sesión." });
      }
      if (url.endsWith("/api/auth/login")) return jsonResponse(200, authPayload);
      if (url.endsWith(analystProjectsPath)) return jsonResponse(200, []);
      throw new Error("Ruta inesperada en la prueba.");
    });

    renderApp("/proyectos/privado");
    await screen.findByRole("heading", { name: "Iniciar sesión" });
    expect(screen.getByTestId("current-location")).toHaveTextContent("/login");
    loginForm();

    expect(await screen.findByRole("heading", { name: "No tenés proyectos autorizados" })).toBeInTheDocument();
    await waitFor(() => expect(screen.getByTestId("current-location")).toHaveTextContent("/proyectos/privado"));
    expect(fetchMock.mock.calls.some(([, init]) => init?.credentials === "include")).toBe(true);
  });

  it("rechaza un destino externo después del login", async () => {
    setFetchHandler(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/auth/me")) {
        return jsonResponse(401, { codigo: "AUTENTICACION_REQUERIDA", mensaje: "Iniciá sesión." });
      }
      if (url.endsWith("/api/auth/login")) return jsonResponse(200, authPayload);
      if (url.endsWith(analystProjectsPath)) return jsonResponse(200, []);
      throw new Error("Ruta inesperada en la prueba.");
    });

    renderApp({
      pathname: "/login",
      state: { from: { pathname: "https://sitio-externo.example/robar-sesion" } },
    });
    await screen.findByRole("heading", { name: "Iniciar sesión" });
    loginForm();

    expect(await screen.findByRole("heading", { name: "No tenés proyectos autorizados" })).toBeInTheDocument();
    await waitFor(() => expect(screen.getByTestId("current-location")).toHaveTextContent("/"));
  });

  it("un 401 posterior borra la sesión local y muestra el aviso de expiración", async () => {
    const fetchMock = setFetchHandler(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/auth/me")) return jsonResponse(200, authPayload);
      if (url.endsWith(analystProjectsPath)) {
        return jsonResponse(401, { codigo: "SESION_VENCIDA", mensaje: "La sesión venció." });
      }
      throw new Error("Ruta inesperada en la prueba.");
    });

    renderApp("/");

    expect(await screen.findByRole("heading", { name: "Iniciar sesión" })).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Tu sesión expiró. Iniciá sesión de nuevo.",
    );
    expect(fetchMock.mock.calls.some(([, init]) => init?.credentials === "include")).toBe(true);
  });

  it("limpia autenticación y proyectos al cerrar sesión aunque falle la llamada", async () => {
    const fetchMock = setFetchHandler(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/auth/me")) return jsonResponse(200, authPayload);
      if (url.endsWith(analystProjectsPath)) return jsonResponse(200, authorizedProjects);
      if (url.endsWith("/api/auth/logout")) throw new Error("offline");
      throw new Error("Ruta inesperada en la prueba.");
    });

    renderApp("/");
    expect(await screen.findByRole("heading", { name: "Mis proyectos" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cerrar sesión" }));

    expect(await screen.findByRole("heading", { name: "Iniciar sesión" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Mis proyectos" })).not.toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/api/auth/logout"))).toBe(true);
  });
});
