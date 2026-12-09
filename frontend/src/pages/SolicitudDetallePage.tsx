import { useEffect, useState } from "react";
import { Alert, Button, Paper, Stack, Typography } from "@mui/material";
import { Link, useLocation, useParams } from "react-router";

import { consultarMiSolicitud } from "../auth/api";
import {
  formatearFechaRegistro, MIS_SOLICITUDES_PATH, REVISION_PROPUESTA_PATH,
  type DetalleSolicitud,
} from "../solicitudes/contrato";

export function SolicitudDetallePage() {
  const { idSolicitud } = useParams<{ idSolicitud: string }>();
  return idSolicitud ? <SolicitudDetalle key={idSolicitud} id={idSolicitud} /> : null;
}

function SolicitudDetalle({ id }: { id: string }) {
  const { search } = useLocation();
  const [solicitud, setSolicitud] = useState<DetalleSolicitud | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    void consultarMiSolicitud(id, controller.signal)
      .then((resultado) => {
        if (!controller.signal.aborted) setSolicitud(resultado);
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted) setError(error.message);
      });
    return () => controller.abort();
  }, [id]);

  return (
    <Stack spacing={2} sx={{ alignItems: "flex-start" }}>
      <Button component={Link} to={{ pathname: MIS_SOLICITUDES_PATH, search }}>
        Volver a Mis solicitudes
      </Button>
      <Button
        component={Link}
        to={{
          pathname: REVISION_PROPUESTA_PATH.replace(":idSolicitud", encodeURIComponent(id)),
          search,
        }}
        variant="contained"
      >
        Revisar propuestas
      </Button>
      <Typography variant="h4" component="h1">Detalle de solicitud</Typography>
      {error && <Alert severity="error">{error}</Alert>}
      {!error && !solicitud && <Typography role="status">Cargando solicitud…</Typography>}
      {solicitud && (
        <Paper variant="outlined" sx={{ p: { xs: 3, sm: 4 }, width: "100%" }}>
          <Stack component="dl" spacing={2} sx={{ m: 0 }}>
            {[
              ["N.º de solicitud", solicitud.numero],
              ["Proyecto", solicitud.proyecto],
              ["Fecha de registro", formatearFechaRegistro(solicitud.fechaRegistro)],
              ["Estado actual", solicitud.estado],
              ["Nombre del reportante", solicitud.nombreReportante],
              ["Función del reportante", solicitud.funcionReportante],
              ["Mensaje", solicitud.msjOriginal],
            ].map(([etiqueta, valor]) => (
              <div key={etiqueta}>
                <Typography component="dt" fontWeight={600}>{etiqueta}</Typography>
                <Typography component="dd" sx={{ m: 0, overflowWrap: "anywhere", whiteSpace: "pre-wrap" }}>
                  {valor}
                </Typography>
              </div>
            ))}
          </Stack>
          {solicitud.incluyeDatosEnmascarados && (
            <Alert severity="info" sx={{ mt: 2 }}>
              El sistema enmascaró datos sensibles detectados en el mensaje.
            </Alert>
          )}
        </Paper>
      )}
    </Stack>
  );
}
