import type {
  Aclaracion,
  DetalleSolicitud,
  EdicionPropuesta,
  EstadoIncidencia,
  HistorialIncidencia,
  Incidencia,
  IncidenciaDetalle,
  IncidenciaManual,
  ListadoIncidencias,
  ListadoPropuestas,
  ListadoSolicitudes,
  Propuesta,
  ReciboSolicitud,
  ResolucionAlta,
  ResolucionIncidencia,
  SolicitudAlta,
  TipoTrabajo,
} from "../solicitudes/contrato";

export interface AuthUser {
  id: string;
  nombre: string;
  apellido: string;
  email: string;
}

export interface UserRole {
  rol: string;
  idOrganizacion: string;
}

export interface AuthPayload {
  usuario: AuthUser;
  roles: UserRole[];
  debeCambiarPassword: boolean;
}

export interface Project {
  id: string;
  nombre: string;
  descripcion: string | null;
}

interface ErrorPayload {
  codigo?: string;
  mensaje?: string;
  esperaSegundos?: number;
}

export const NETWORK_ERROR_MESSAGE = "No se pudo conectar. Reintentá en unos segundos.";
export const SESSION_EXPIRED_MESSAGE = "Tu sesión expiró. Iniciá sesión de nuevo.";
export const AUTH_UNAUTHORIZED_EVENT = "reqflow:auth-unauthorized";
export const AUTH_PASSWORD_CHANGE_EVENT = "reqflow:password-change-required";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string,
    readonly retryAfterSeconds?: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export class ApiNetworkError extends Error {
  constructor() {
    super(NETWORK_ERROR_MESSAGE);
    this.name = "ApiNetworkError";
  }
}

function readRetryAfter(response: Response, payload: ErrorPayload): number | undefined {
  const headerValue = response.headers.get("Retry-After");
  if (headerValue) {
    const seconds = Number(headerValue);
    if (Number.isFinite(seconds) && seconds > 0) return Math.ceil(seconds);

    const retryAt = Date.parse(headerValue);
    if (!Number.isNaN(retryAt)) {
      return Math.max(1, Math.ceil((retryAt - Date.now()) / 1000));
    }
  }

  return typeof payload.esperaSegundos === "number" && payload.esperaSegundos > 0
    ? Math.ceil(payload.esperaSegundos)
    : undefined;
}

async function request<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body !== undefined) headers.set("Content-Type", "application/json");

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers,
      credentials: "include",
    });
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ApiNetworkError();
  }

  const payload = (response.status === 204
    ? undefined
    : await response.json().catch(() => undefined)) as ErrorPayload | undefined;

  if (!response.ok) {
    const error = new ApiError(
      payload?.mensaje || "No se pudo completar la solicitud.",
      response.status,
      payload?.codigo || "ERROR_HTTP",
      readRetryAfter(response, payload ?? {}),
    );

    if (response.status === 401 && path !== "/api/auth/login") {
      window.dispatchEvent(new CustomEvent(AUTH_UNAUTHORIZED_EVENT));
    }
    if (response.status === 403 && error.code === "CAMBIO_PASSWORD_REQUERIDO") {
      window.dispatchEvent(new CustomEvent(AUTH_PASSWORD_CHANGE_EVENT));
    }
    throw error;
  }

  return payload as T;
}

export function login(email: string, password: string): Promise<AuthPayload> {
  return request<AuthPayload>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export function getMe(signal?: AbortSignal): Promise<AuthPayload> {
  return request<AuthPayload>("/api/auth/me", { signal });
}

export function logout(): Promise<void> {
  return request<void>("/api/auth/logout", { method: "POST" });
}

export function changePassword(
  nuevaPassword: string,
  confirmacion: string,
): Promise<void> {
  return request<void>("/api/auth/cambiar-password", {
    method: "POST",
    body: JSON.stringify({ nuevaPassword, confirmacion }),
  });
}

export function getProjects(soloAnalista: boolean): Promise<Project[]> {
  return request<Project[]>(soloAnalista ? "/api/proyectos?soloAnalista=true" : "/api/proyectos");
}

export function listarMisSolicitudes(signal: AbortSignal): Promise<ListadoSolicitudes> {
  return request<ListadoSolicitudes>("/api/solicitudes", { signal, cache: "no-store" });
}

export function consultarMiSolicitud(id: string, signal: AbortSignal): Promise<DetalleSolicitud> {
  return request<DetalleSolicitud>(`/api/solicitudes/${encodeURIComponent(id)}`, {
    signal,
    cache: "no-store",
  });
}

export function listarPropuestas(idSolicitud: string, signal?: AbortSignal): Promise<ListadoPropuestas> {
  return request<ListadoPropuestas>(
    `/api/solicitudes/${encodeURIComponent(idSolicitud)}/propuestas`,
    { signal, cache: "no-store" },
  );
}

export function analizarSolicitud(idSolicitud: string, clave: string): Promise<ListadoPropuestas> {
  return request<ListadoPropuestas>(`/api/solicitudes/${encodeURIComponent(idSolicitud)}/analizar`, {
    method: "POST",
    headers: { "Idempotency-Key": clave },
  });
}

export function editarPropuesta(
  idPropuesta: string,
  edicion: EdicionPropuesta,
): Promise<Propuesta> {
  return request<Propuesta>(`/api/propuestas/${encodeURIComponent(idPropuesta)}`, {
    method: "PATCH",
    body: JSON.stringify(edicion),
  });
}

export function confirmarPropuesta(
  idPropuesta: string,
  version: number,
  clave: string,
): Promise<Incidencia> {
  return request<Incidencia>(
    `/api/propuestas/${encodeURIComponent(idPropuesta)}/confirmar`,
    {
      method: "POST",
      headers: { "Idempotency-Key": clave },
      body: JSON.stringify({ version }),
    },
  );
}

export function descartarPropuesta(
  idPropuesta: string,
  version: number,
  clave: string,
): Promise<void> {
  return request<void>(
    `/api/propuestas/${encodeURIComponent(idPropuesta)}/descartar`,
    {
      method: "POST",
      headers: { "Idempotency-Key": clave },
      body: JSON.stringify({ version }),
    },
  );
}

export function listarIncidencias(idSolicitud: string, signal?: AbortSignal): Promise<Incidencia[]> {
  return request<Incidencia[]>(
    `/api/solicitudes/${encodeURIComponent(idSolicitud)}/incidencias`,
    { signal, cache: "no-store" },
  );
}

export interface FiltrosIncidencias {
  proyectoId?: string;
  estado?: EstadoIncidencia;
}

export function listarIncidenciasAccesibles(
  filtros: FiltrosIncidencias = {},
  signal?: AbortSignal,
): Promise<ListadoIncidencias> {
  const parametros = new URLSearchParams();
  if (filtros.proyectoId) parametros.set("proyectoId", filtros.proyectoId);
  if (filtros.estado) parametros.set("estado", filtros.estado);
  const query = parametros.toString();
  return request<ListadoIncidencias>(`/api/incidencias${query ? `?${query}` : ""}`, {
    signal,
    cache: "no-store",
  });
}

export function consultarIncidencia(idIncidencia: string, signal?: AbortSignal): Promise<IncidenciaDetalle> {
  return request<IncidenciaDetalle>(`/api/incidencias/${encodeURIComponent(idIncidencia)}`, {
    signal,
    cache: "no-store",
  });
}

export function listarTiposTrabajo(signal?: AbortSignal): Promise<TipoTrabajo[]> {
  return request<TipoTrabajo[]>("/api/tipos-trabajo", { signal, cache: "no-store" });
}

export function cambiarEstadoIncidencia(
  idIncidencia: string,
  estado: "En curso",
  clave: string,
): Promise<HistorialIncidencia> {
  return request<HistorialIncidencia>(
    `/api/incidencias/${encodeURIComponent(idIncidencia)}/estado`,
    {
      method: "PATCH",
      headers: { "Idempotency-Key": clave },
      body: JSON.stringify({ estado }),
    },
  );
}

export function resolverIncidencia(
  idIncidencia: string,
  datos: ResolucionAlta,
  clave: string,
): Promise<ResolucionIncidencia> {
  return request<ResolucionIncidencia>(
    `/api/incidencias/${encodeURIComponent(idIncidencia)}/resolver`,
    {
      method: "POST",
      headers: { "Idempotency-Key": clave },
      body: JSON.stringify(datos),
    },
  );
}

export function registrarIncidenciaManual(
  idSolicitud: string,
  datos: IncidenciaManual,
  clave: string,
): Promise<Incidencia> {
  return request<Incidencia>(
    `/api/solicitudes/${encodeURIComponent(idSolicitud)}/incidencias`,
    {
      method: "POST",
      headers: { "Idempotency-Key": clave },
      body: JSON.stringify(datos),
    },
  );
}

export function listarAclaraciones(idSolicitud: string, signal?: AbortSignal): Promise<Aclaracion[]> {
  return request<Aclaracion[]>(
    `/api/solicitudes/${encodeURIComponent(idSolicitud)}/aclaraciones`,
    { signal, cache: "no-store" },
  );
}

export function agregarAclaracion(idSolicitud: string, texto: string): Promise<Aclaracion> {
  return request<Aclaracion>(
    `/api/solicitudes/${encodeURIComponent(idSolicitud)}/aclaraciones`,
    { method: "POST", body: JSON.stringify({ texto }) },
  );
}

export async function crearSolicitud(datos: SolicitudAlta, clave: string): Promise<ReciboSolicitud> {
  const recibo = await request<ReciboSolicitud | undefined>("/api/solicitudes", {
    method: "POST",
    headers: { "Idempotency-Key": clave },
    body: JSON.stringify(datos),
  });
  if (
    !recibo || typeof recibo.id !== "string" || !recibo.id || recibo.idProyecto !== datos.idProyecto ||
    typeof recibo.numero !== "string" || !/^SOL[0-9]{6,}$/.test(recibo.numero) ||
    recibo.estado !== "Ingresado" || typeof recibo.fechaRegistro !== "string" ||
    !Number.isFinite(Date.parse(recibo.fechaRegistro)) || typeof recibo.incluyeDatosEnmascarados !== "boolean"
  ) {
    throw new ApiError("No se recibió el comprobante de guardado.", 502, "RECIBO_INVALIDO");
  }
  return recibo;
}
