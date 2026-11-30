export const NUEVA_SOLICITUD_PATH = "/solicitudes/nueva";

export interface SolicitudAlta {
  idProyecto: string;
  nombreReportante: string;
  funcionReportante: string;
  msjOriginal: string;
}

export interface ReciboSolicitud {
  id: string;
  idProyecto: string;
  estado: "Ingresado";
  fechaRegistro: string;
  incluyeDatosEnmascarados: boolean;
}

export const limitesSolicitud = {
  nombreReportante: 160,
  funcionReportante: 120,
  msjOriginal: 8000,
};
