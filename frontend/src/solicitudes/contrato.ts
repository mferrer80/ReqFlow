export const NUEVA_SOLICITUD_PATH = "/solicitudes/nueva";
export const MIS_SOLICITUDES_PATH = "/mis-solicitudes";
export const FILTRO_PROYECTO = "proyecto";
export const DETALLE_SOLICITUD_PATH = `${MIS_SOLICITUDES_PATH}/:idSolicitud`;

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
}

export interface ListadoSolicitudes {
  solicitudes: SolicitudEnListado[];
  proyectos: OpcionSolicitud[];
  estados: OpcionSolicitud[];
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
