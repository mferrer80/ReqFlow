import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  Alert,
  Box,
  Button,
  Chip,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  List,
  ListItem,
  ListItemText,
  Paper,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { Link, useLocation, useParams } from "react-router";

import {
  cambiarEstadoIncidencia,
  consultarIncidencia,
  listarTiposTrabajo,
  resolverIncidencia,
  ApiError,
} from "../auth/api";
import {
  formatearFechaRegistro,
  INCIDENCIAS_PATH,
  type IncidenciaDetalle,
  type ResolucionAlta,
  type TipoTrabajo,
} from "../solicitudes/contrato";

type AccionIncidencia = "estado" | "resolucion" | null;

type OperacionPendiente = { firma: string; clave: string };

function crearClaveIdempotencia(): string {
  return globalThis.crypto.randomUUID();
}

function colorEstado(estado: string): "default" | "info" | "success" | "warning" {
  if (estado === "Resuelta") return "success";
  if (estado === "En curso") return "info";
  if (estado === "Registrada") return "warning";
  return "default";
}

export function IncidenciaDetallePage() {
  const { idIncidencia } = useParams<{ idIncidencia: string }>();
  return idIncidencia ? <DetalleIncidencia key={idIncidencia} id={idIncidencia} /> : null;
}

function DetalleIncidencia({ id }: { id: string }) {
  const { search } = useLocation();
  const [incidencia, setIncidencia] = useState<IncidenciaDetalle | null>(null);
  const [tipos, setTipos] = useState<TipoTrabajo[]>([]);
  const [tiposCargados, setTiposCargados] = useState(false);
  const [cargandoTipos, setCargandoTipos] = useState(false);
  const [cargando, setCargando] = useState(true);
  const [errorCarga, setErrorCarga] = useState<string | null>(null);
  const [errorTipos, setErrorTipos] = useState<string | null>(null);
  const [errorAccion, setErrorAccion] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [accion, setAccion] = useState<AccionIncidencia>(null);
  const [recarga, setRecarga] = useState(0);
  const [dialogoResolucion, setDialogoResolucion] = useState(false);
  const [solucion, setSolucion] = useState("");
  const [idTipoTrabajo, setIdTipoTrabajo] = useState("");
  const clavesEstado = useRef(new Map<string, string>());
  const operacionResolucion = useRef<OperacionPendiente | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setCargando(true);
    setErrorCarga(null);
    void consultarIncidencia(id, controller.signal)
      .then((resultado) => {
        if (!controller.signal.aborted) setIncidencia(resultado);
      })
      .catch((caught: unknown) => {
        if (!controller.signal.aborted) setErrorCarga(caught instanceof Error ? caught.message : "No se pudo cargar la incidencia.");
      })
      .finally(() => {
        if (!controller.signal.aborted) setCargando(false);
      });
    return () => controller.abort();
  }, [id, recarga]);

  const recargarCanonico = (mensaje: string) => {
    setErrorAccion(null);
    setAviso(mensaje);
    setCargando(true);
    setRecarga((actual) => actual + 1);
  };

  const claveEstado = () => {
    const existente = clavesEstado.current.get(id);
    if (existente) return existente;
    const nueva = crearClaveIdempotencia();
    clavesEstado.current.set(id, nueva);
    return nueva;
  };

  const cambiarAEnCurso = async () => {
    setAccion("estado");
    setErrorAccion(null);
    setAviso(null);
    try {
      await cambiarEstadoIncidencia(id, "En curso", claveEstado());
      clavesEstado.current.delete(id);
      recargarCanonico("La incidencia pasó a En curso.");
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 409) {
        clavesEstado.current.delete(id);
        recargarCanonico("La incidencia cambió antes de guardar. Se cargó el estado actual.");
      } else {
        setErrorAccion(caught instanceof Error ? caught.message : "No se pudo cambiar el estado.");
      }
    } finally {
      setAccion(null);
    }
  };

  const cargarTipos = async () => {
    setCargandoTipos(true);
    setErrorTipos(null);
    try {
      setTipos(await listarTiposTrabajo());
      setTiposCargados(true);
    } catch (caught) {
      setErrorTipos(caught instanceof Error ? caught.message : "No se pudo cargar el catálogo de tipos de trabajo.");
    } finally {
      setCargandoTipos(false);
    }
  };

  const abrirDialogoResolucion = () => {
    setDialogoResolucion(true);
    if (!tiposCargados && !cargandoTipos) void cargarTipos();
  };

  const guardarResolucion = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const datos: ResolucionAlta = {
      solucionAplicada: solucion.trim(),
      idTipoTrabajo,
    };
    if (!datos.solucionAplicada || !datos.idTipoTrabajo) return;
    setAccion("resolucion");
    setErrorAccion(null);
    setAviso(null);
    const firma = JSON.stringify(datos);
    if (!operacionResolucion.current || operacionResolucion.current.firma !== firma) {
      operacionResolucion.current = { firma, clave: crearClaveIdempotencia() };
    }
    try {
      await resolverIncidencia(id, datos, operacionResolucion.current.clave);
      operacionResolucion.current = null;
      setDialogoResolucion(false);
      setSolucion("");
      setIdTipoTrabajo("");
      recargarCanonico("La resolución quedó registrada.");
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 409) {
        operacionResolucion.current = null;
        setDialogoResolucion(false);
        recargarCanonico("La incidencia cambió antes de guardar. Se cargó el estado actual.");
      } else {
        setErrorAccion(caught instanceof Error ? caught.message : "No se pudo registrar la resolución.");
      }
    } finally {
      setAccion(null);
    }
  };

  const cerrarDialogo = () => {
    if (accion === "resolucion") return;
    setDialogoResolucion(false);
    setErrorAccion(null);
  };

  return (
    <Stack spacing={3} sx={{ minWidth: 0 }}>
      <Button component={Link} to={{ pathname: INCIDENCIAS_PATH, search }} sx={{ alignSelf: "flex-start" }}>
        Volver a incidencias
      </Button>
      <Typography variant="h4" component="h1">Detalle de incidencia</Typography>
      {errorCarga && (
        <Alert
          severity="error"
          action={<Button color="inherit" onClick={() => setRecarga((actual) => actual + 1)}>Reintentar</Button>}
        >
          {errorCarga}
        </Alert>
      )}
      {errorAccion && <Alert severity="error" role="alert">{errorAccion}</Alert>}
      {aviso && <Alert severity="success" role="status">{aviso}</Alert>}
      {cargando && (
        <Stack role="status" aria-live="polite" direction="row" spacing={1} alignItems="center">
          <CircularProgress size={22} aria-label="Cargando incidencia" />
          <Typography>{incidencia ? "Actualizando incidencia…" : "Cargando incidencia…"}</Typography>
        </Stack>
      )}
      {!errorCarga && incidencia && (
        <>
          <Paper component="section" variant="outlined" sx={{ p: { xs: 2, sm: 3 }, minWidth: 0 }}>
            <Stack spacing={2}>
              <Stack direction={{ xs: "column", sm: "row" }} justifyContent="space-between" gap={1}>
                <Box sx={{ minWidth: 0 }}>
                  <Typography variant="overline" color="text.secondary">Identificador</Typography>
                  <Typography variant="body1" sx={{ overflowWrap: "anywhere" }}>{incidencia.id}</Typography>
                  <Typography variant="h5" component="h2" sx={{ mt: 1, overflowWrap: "anywhere" }}>{incidencia.titulo}</Typography>
                </Box>
                <Chip label={incidencia.estado} color={colorEstado(incidencia.estado)} />
              </Stack>
              <Divider />
              <Stack direction={{ xs: "column", sm: "row" }} spacing={{ xs: 1, sm: 4 }}>
                <Typography><strong>Tipo:</strong> {incidencia.tipo}</Typography>
                <Typography><strong>Prioridad:</strong> {incidencia.prioridad ?? "No informada"}</Typography>
                <Typography>
                  <strong>Responsable inicial:</strong>{" "}
                  {incidencia.responsable
                    ? `${incidencia.responsable.nombre} ${incidencia.responsable.apellido}`
                    : "Sin responsable asignado"}
                </Typography>
              </Stack>
              <Typography><strong>Proyecto:</strong> {incidencia.proyecto.nombre}</Typography>
              <Typography>
                <strong>Solicitud de origen:</strong> {incidencia.solicitud.numero}{" "}
                <Typography component="span" variant="body2" color="text.secondary" sx={{ overflowWrap: "anywhere" }}>
                  ({incidencia.solicitud.id})
                </Typography>
              </Typography>
              <Typography><strong>Fecha de registro:</strong> {formatearFechaRegistro(incidencia.fechaRegistro)}</Typography>
              <Divider />
              <Box>
                <Typography variant="subtitle1" component="h3" fontWeight={700}>Descripción</Typography>
                <Typography sx={{ mt: 0.5, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{incidencia.descripcion}</Typography>
              </Box>
              {!cargando && incidencia.estado === "Registrada" && (
                <Stack direction={{ xs: "column", sm: "row" }} spacing={1}>
                  <Button variant="outlined" onClick={() => void cambiarAEnCurso()} disabled={accion !== null}>
                    {accion === "estado" ? "Guardando…" : "Cambiar a En curso"}
                  </Button>
                  <Button variant="contained" onClick={abrirDialogoResolucion} disabled={accion !== null}>
                    Registrar resolución
                  </Button>
                </Stack>
              )}
              {!cargando && incidencia.estado === "En curso" && (
                <Button variant="contained" onClick={abrirDialogoResolucion} disabled={accion !== null} sx={{ alignSelf: "flex-start" }}>
                  Registrar resolución
                </Button>
              )}
              {incidencia.estado === "Resuelta" && (
                <Typography color="text.secondary" role="status">Incidencia resuelta; no se permiten reaperturas.</Typography>
              )}
            </Stack>
          </Paper>

          <Paper component="section" aria-labelledby="resolucion-titulo" variant="outlined" sx={{ p: { xs: 2, sm: 3 }, minWidth: 0 }}>
            <Typography id="resolucion-titulo" variant="h5" component="h2" gutterBottom>Resolución</Typography>
            {incidencia.resolucion ? (
              <Stack spacing={1}>
                <Typography sx={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
                  {incidencia.resolucion.solucionAplicada}
                </Typography>
                <Typography><strong>Tipo de trabajo:</strong> {incidencia.resolucion.tipoTrabajo.nombre}</Typography>
                {incidencia.resolucion.tipoTrabajo.descripcion && (
                  <Typography color="text.secondary">{incidencia.resolucion.tipoTrabajo.descripcion}</Typography>
                )}
                <Typography color="text.secondary">
                  Registrada por {incidencia.resolucion.actor.nombre} {incidencia.resolucion.actor.apellido} · {formatearFechaRegistro(incidencia.resolucion.fechaResolucion)}
                </Typography>
              </Stack>
            ) : (
              <Typography color="text.secondary">Todavía no se registró una solución aplicada.</Typography>
            )}
          </Paper>

          <Paper component="section" aria-labelledby="historial-incidencia-titulo" variant="outlined" sx={{ p: { xs: 2, sm: 3 }, minWidth: 0 }}>
            <Typography id="historial-incidencia-titulo" variant="h5" component="h2" gutterBottom>Historial</Typography>
            {incidencia.historial.length === 0 ? (
              <Typography color="text.secondary" role="status">Todavía no hay eventos registrados.</Typography>
            ) : (
              <List component="ol" disablePadding aria-label="Historial cronológico de la incidencia">
                {incidencia.historial.map((evento) => (
                  <ListItem key={evento.id} component="li" alignItems="flex-start" divider sx={{ px: 0 }}>
                    <ListItemText
                      primary={evento.tipoAccion}
                      secondary={(
                        <>
                          {evento.actor.nombre} {evento.actor.apellido} · {formatearFechaRegistro(evento.fechaAccion)}
                          {(evento.estadoAnterior || evento.estadoNuevo) && (
                            <span> · {evento.estadoAnterior ?? "—"} → {evento.estadoNuevo ?? "—"}</span>
                          )}
                        </>
                      )}
                    />
                  </ListItem>
                ))}
              </List>
            )}
          </Paper>
        </>
      )}

      <Dialog open={dialogoResolucion} onClose={cerrarDialogo} fullWidth maxWidth="sm" aria-labelledby="dialogo-resolucion-titulo">
        <DialogTitle id="dialogo-resolucion-titulo">Registrar resolución</DialogTitle>
        <Box component="form" id="formulario-resolucion" onSubmit={(event) => void guardarResolucion(event)}>
          <DialogContent>
            <Stack spacing={2}>
              <Typography color="text.secondary">Completá la solución aplicada y el tipo de trabajo realizado.</Typography>
              {errorTipos && (
                <Alert
                  severity="error"
                  action={<Button color="inherit" onClick={() => void cargarTipos()}>Reintentar</Button>}
                >
                  {errorTipos}
                </Alert>
              )}
              {cargandoTipos && <Typography role="status">Cargando tipos de trabajo…</Typography>}
              <TextField
                label="Solución aplicada"
                value={solucion}
                onChange={(event) => setSolucion(event.target.value)}
                required
                multiline
                minRows={3}
                fullWidth
                disabled={accion === "resolucion"}
              />
              <TextField
                id="tipo-trabajo-resolucion"
                label="Tipo de trabajo"
                select
                slotProps={{ inputLabel: { shrink: true }, select: { native: true } }}
                value={idTipoTrabajo}
                onChange={(event) => setIdTipoTrabajo(event.target.value)}
                required
                fullWidth
                disabled={cargandoTipos || tipos.length === 0 || accion === "resolucion"}
              >
                <option value="">Seleccioná un tipo</option>
                {tipos.map((tipo) => <option key={tipo.id} value={tipo.id}>{tipo.nombre}</option>)}
              </TextField>
            </Stack>
          </DialogContent>
          <DialogActions sx={{ flexWrap: "wrap", px: 3, pb: 2 }}>
            <Button onClick={cerrarDialogo} disabled={accion === "resolucion"}>Cancelar</Button>
            <Button
              type="submit"
              form="formulario-resolucion"
              variant="contained"
              disabled={accion === "resolucion" || cargandoTipos || tipos.length === 0}
            >
              {accion === "resolucion" ? "Guardando…" : "Guardar resolución"}
            </Button>
          </DialogActions>
        </Box>
      </Dialog>
    </Stack>
  );
}
