export const NUEVA_SOLICITUD_PATH = "/solicitudes/nueva";
export const MIS_SOLICITUDES_PATH = "/mis-solicitudes";
export const FILTRO_PROYECTO = "proyecto";
export const DETALLE_SOLICITUD_PATH = `${MIS_SOLICITUDES_PATH}/:idSolicitud`;
export const REVISION_PROPUESTA_PATH = `${DETALLE_SOLICITUD_PATH}/revision`;

export interface SolicitudAlta {
  idProyecto: string;
  nombreReportante: string;
  funcionReportante: string;
  msjOriginal: string;
}

export interface ReciboSolicitud {
  id: string;
  numero: string;
  idProyecto: string;
  estado: "Ingresado";
  fechaRegistro: string;
  incluyeDatosEnmascarados: boolean;
}

export interface ResumenSolicitud {
  id: string;
  numero: string;
  idProyecto: string;
  proyecto: string;
  idEstado: string;
  estado: string;
  fechaRegistro: string;
}

export interface DetalleSolicitud extends ResumenSolicitud, Omit<SolicitudAlta, "idProyecto"> {
  incluyeDatosEnmascarados: boolean;
}

export interface OpcionSolicitud {
  id: string;
  nombre: string;
}

export interface SolicitudEnListado extends ResumenSolicitud {
  descripcion: string;
  totalPropuestas: number;
  propuestasPendientes: number;
  tieneIncidenciaManual: boolean;
}

export interface ListadoSolicitudes {
  solicitudes: SolicitudEnListado[];
  proyectos: OpcionSolicitud[];
  estados: OpcionSolicitud[];
}

export type EstadoPropuesta = "Pendiente" | "Confirmada" | "Descartada";

const ESTADOS_CONTINUIDAD_MANUAL = new Set(["Ingresado", "Análisis fallido", "En revisión"]);

export function permiteContinuidadManual(estado: string, propuestasPendientes: number): boolean {
  return propuestasPendientes === 0 && ESTADOS_CONTINUIDAD_MANUAL.has(estado);
}

export interface Propuesta {
  id: string;
  idSolicitudInicial: string;
  titulo: string;
  tipo: string;
  descripcion: string;
  preguntasSugeridas: string[] | null;
  fechaAnalisis: string;
  estado: EstadoPropuesta | string;
  version: number;
}

export interface ListadoPropuestas {
  propuestas: Propuesta[];
}

export interface EdicionPropuesta {
  version: number;
  titulo?: string;
  tipo?: string;
  descripcion?: string;
  preguntasSugeridas?: string[] | null;
}

export interface Incidencia {
  id: string;
  idSolicitudInicial: string;
  idPropuesta: string | null;
  titulo: string;
  tipo: string;
  descripcion: string;
  estado: string;
  prioridad: string | null;
  idResponsable: string | null;
  fechaRegistro: string;
}

export interface IncidenciaManual {
  titulo: string;
  tipo: string;
  descripcion: string;
  prioridad?: string | null;
}

export interface Aclaracion {
  id: string;
  idSolicitudInicial: string;
  idUsuario: string;
  texto: string;
  fechaRegistro: string;
}

export function formatearFechaRegistro(fecha: string): string {
  return new Date(fecha).toLocaleString("es-AR", {
    dateStyle: "short",
    timeStyle: "short",
  });
}

export const limitesSolicitud = {
  nombreReportante: 160,
  funcionReportante: 120,
  msjOriginal: 8000,
};
