import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import type { AuthPayload, Project } from "../auth/api";
import { NUEVA_SOLICITUD_PATH, type ReciboSolicitud, type SolicitudAlta } from "../solicitudes/contrato";

const auth: AuthPayload = {
  usuario: { id: "analista", nombre: "Ana", apellido: "Prueba", email: "ana@ejemplo.test" },
  roles: [{ rol: "Analista", idOrganizacion: "organizacion" }],
  debeCambiarPassword: false,
};
const proyectos: Project[] = [
  { id: "aef03140-22ae-48b4-9a2a-23eb41fe86a1", nombre: "Proyecto Uno", descripcion: null },
  { id: "baf03140-22ae-48b4-9a2a-23eb41fe86a2", nombre: "Proyecto Dos", descripcion: null },
];
const recibo: ReciboSolicitud = {
  numero: "SOL000001",
  id: "aef03140-22ae-48b4-9a2a-23eb41fe86a3",
  idProyecto: proyectos[0].id,
  estado: "Ingresado",
  fechaRegistro: "2026-11-29T18:30:00Z",
  incluyeDatosEnmascarados: false,
};

type Alta = (datos: SolicitudAlta, init: RequestInit) => Promise<Response>;
const respuesta = (status: number, cuerpo: unknown) => Response.json(cuerpo, { status });
const altaGuardada: Alta = async (datos) => respuesta(201, { ...recibo, idProyecto: datos.idProyecto });

function montar(alta: Alta = altaGuardada, lista = proyectos, path = NUEVA_SOLICITUD_PATH) {
  const enviar = vi.fn(alta);
  vi.stubGlobal("fetch", vi.fn(async (url: RequestInfo | URL, init: RequestInit = {}) => {
    switch (new URL(String(url), "http://localhost").pathname) {
      case "/api/auth/me":
        return respuesta(200, auth);
      case "/api/proyectos":
        return respuesta(200, lista);
      case "/api/solicitudes":
        return enviar(JSON.parse(String(init.body)) as SolicitudAlta, init);
      default:
        throw new Error("Ruta inesperada en la prueba.");
    }
  }));

  render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
  return enviar;
}

function completar(mensaje = "  Error al validar\nuna factura.  ") {
  fireEvent.change(screen.getByRole("textbox", { name: "Nombre del reportante" }), {
    target: { value: " Ana Prueba " },
  });
  fireEvent.change(screen.getByRole("textbox", { name: "Función del reportante" }), {
    target: { value: " Compras " },
  });
  fireEvent.change(screen.getByRole("textbox", { name: "Mensaje" }), { target: { value: mensaje } });
}

async function abrirConfirmacion() {
  fireEvent.click(screen.getByRole("button", { name: "Guardar solicitud" }));
  return screen.findByRole("dialog", { name: "Confirmar solicitud" });
}

async function confirmar() {
  const dialogo = await abrirConfirmacion();
  fireEvent.click(within(dialogo).getByRole("button", { name: "Confirmar" }));
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("Nueva solicitud", () => {
  it("abre desde el shell, toma el proyecto activo y deja elegir entre los autorizados", async () => {
    const enviar = montar(altaGuardada, proyectos, "/");
    const selectorShell = await screen.findByRole("combobox", { name: "Proyecto" });
    await userEvent.click(selectorShell);
    await userEvent.click(screen.getByRole("option", { name: "Proyecto Dos" }));
    await userEvent.click(screen.getByRole("link", { name: "Nueva solicitud" }));

    const selectorAlta = screen.getByRole("combobox", { name: "Proyecto" });
    expect(selectorAlta).toHaveValue(proyectos[1].id);
    expect(within(selectorAlta).getAllByRole("option").filter((option) => !option.hasAttribute("disabled")))
      .toHaveLength(2);
    await userEvent.selectOptions(selectorAlta, proyectos[0].id);
    expect(selectorAlta).toHaveValue(proyectos[0].id);
    expect(enviar).not.toHaveBeenCalled();
  });

  it("deshabilita el guardado si no hay proyectos", async () => {
    const enviar = montar(altaGuardada, []);
    expect(await screen.findByText("No tenés proyectos autorizados para registrar una solicitud.")).toBeVisible();
    expect(screen.getByRole("button", { name: "Guardar solicitud" })).toBeDisabled();
    expect(enviar).not.toHaveBeenCalled();
  });

  it("asocia los errores a sus campos, enfoca el primero y valida la longitud Unicode", async () => {
    const enviar = montar();
    await screen.findByRole("heading", { name: "Nueva solicitud" });
    completar("😀".repeat(8001));
    const nombre = screen.getByRole("textbox", { name: "Nombre del reportante" });
    const funcion = screen.getByRole("textbox", { name: "Función del reportante" });
    const mensaje = screen.getByRole("textbox", { name: "Mensaje" });
    fireEvent.change(nombre, { target: { value: "   " } });
    fireEvent.change(funcion, { target: { value: "a".repeat(121) } });
    fireEvent.click(screen.getByRole("button", { name: "Guardar solicitud" }));
    expect(nombre).toHaveAccessibleDescription("Completá este campo.");
    expect(nombre).toHaveFocus();
    expect(funcion).toHaveAccessibleDescription("Ingresá hasta 120 caracteres.");
    expect(mensaje).toHaveAccessibleDescription("Ingresá hasta 8000 caracteres.");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(enviar).not.toHaveBeenCalled();
  });

  it("cancela con teclado y devuelve el foco sin enviar", async () => {
    const enviar = montar();
    await screen.findByRole("heading", { name: "Nueva solicitud" });
    completar();
    const guardar = screen.getByRole("button", { name: "Guardar solicitud" });
    guardar.focus();
    await userEvent.keyboard("{Enter}");
    const dialogo = await screen.findByRole("dialog", { name: "Confirmar solicitud" });
    expect(within(dialogo).getByRole("button", { name: "Volver" })).toHaveFocus();
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(guardar).toHaveFocus();
    expect(enviar).not.toHaveBeenCalled();
  });

  it("envía exactamente el contrato una sola vez y muestra el recibo después de guardar", async () => {
    let terminar!: (response: Response) => void;
    const enviar = montar(() => new Promise<Response>((resolve) => { terminar = resolve; }));
    await screen.findByRole("heading", { name: "Nueva solicitud" });
    completar();
    const dialogo = await abrirConfirmacion();
    expect(enviar).not.toHaveBeenCalled();
    const boton = within(dialogo).getByRole("button", { name: "Confirmar" });
    within(dialogo).getByRole("button", { name: "Volver" }).focus();
    await userEvent.tab();
    expect(boton).toHaveFocus();
    await userEvent.keyboard("{Enter}");
    fireEvent.click(boton);
    expect(boton).toBeDisabled();
    expect(enviar).toHaveBeenCalledTimes(1);
    const [[datos, init]] = enviar.mock.calls;
    expect(datos).toEqual({
      idProyecto: proyectos[0].id, nombreReportante: "Ana Prueba",
      funcionReportante: "Compras", msjOriginal: "  Error al validar\nuna factura.  ",
    });
    expect(init).toMatchObject({ method: "POST", credentials: "include" });
    expect(new Headers(init.headers).get("Idempotency-Key")).toMatch(/^[0-9a-f-]{36}$/i);
    expect(screen.queryByText("Solicitud guardada")).not.toBeInTheDocument();

    await act(async () => terminar(respuesta(201, recibo)));
    expect(await screen.findByRole("heading", { name: "Solicitud guardada" })).toHaveFocus();
    expect(screen.getByText(`N.º de solicitud: ${recibo.numero}`)).toBeVisible();
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
  });

  it("conserva el borrador y reutiliza la clave al reintentar un fallo recuperable", async () => {
    const enviar = montar(vi.fn<Alta>()
      .mockResolvedValueOnce(respuesta(500, { codigo: "ERROR_INTERNO" }))
      .mockResolvedValueOnce(respuesta(200, recibo)));
    await screen.findByRole("heading", { name: "Nueva solicitud" });
    completar();
    await confirmar();

    const reintentar = await screen.findByRole("button", { name: "Reintentar" });
    expect(screen.getByRole("textbox", { name: "Nombre del reportante" })).toHaveValue(" Ana Prueba ");
    expect(screen.getByRole("textbox", { name: "Mensaje" })).toHaveValue("  Error al validar\nuna factura.  ");
    fireEvent.click(reintentar);

    expect(await screen.findByRole("heading", { name: "Solicitud guardada" })).toBeVisible();
    expect(enviar).toHaveBeenCalledTimes(2);
    expect(enviar.mock.calls[0][0]).toEqual(enviar.mock.calls[1][0]);
    expect(new Headers(enviar.mock.calls[0][1].headers).get("Idempotency-Key"))
      .toBe(new Headers(enviar.mock.calls[1][1].headers).get("Idempotency-Key"));
  });

  it("genera una clave nueva al editar y confirmar de nuevo", async () => {
    const enviar = montar(vi.fn<Alta>()
      .mockRejectedValueOnce(new Error("red"))
      .mockResolvedValueOnce(respuesta(201, recibo)));
    await screen.findByRole("heading", { name: "Nueva solicitud" });
    completar();
    await confirmar();
    await screen.findByRole("button", { name: "Reintentar" });

    fireEvent.change(screen.getByRole("textbox", { name: "Mensaje" }), { target: { value: "Mensaje editado" } });
    await confirmar();
    await screen.findByRole("heading", { name: "Solicitud guardada" });
    expect(enviar).toHaveBeenCalledTimes(2);
    expect(new Headers(enviar.mock.calls[0][1].headers).get("Idempotency-Key"))
      .not.toBe(new Headers(enviar.mock.calls[1][1].headers).get("Idempotency-Key"));
  });

  it("vuelve al login de WF-01 si vence la sesión durante el alta", async () => {
    montar(async () => respuesta(401, { codigo: "SESION_VENCIDA" }));
    await screen.findByRole("heading", { name: "Nueva solicitud" });
    completar();
    await confirmar();
    expect(await screen.findByRole("heading", { name: "Iniciar sesión" })).toBeVisible();
    expect(await screen.findByText("Tu sesión expiró. Iniciá sesión de nuevo.")).toBeVisible();
  });
});
