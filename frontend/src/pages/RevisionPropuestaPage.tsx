import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  Alert,
  Box,
  Button,
  Card,
  CardActions,
  CardContent,
  Chip,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogContentText,
  DialogTitle,
  Divider,
  Paper,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { Link, useLocation, useParams } from "react-router";

import {
  agregarAclaracion,
  analizarSolicitud,
  ApiError,
  confirmarPropuesta,
  consultarMiSolicitud,
  descartarPropuesta,
  editarPropuesta,
  listarAclaraciones,
  listarIncidencias,
  listarPropuestas,
  registrarIncidenciaManual,
} from "../auth/api";
import { useAuth } from "../auth/AuthContext";
import {
  formatearFechaRegistro,
  MIS_SOLICITUDES_PATH,
  permiteContinuidadManual,
  type Aclaracion,
  type DetalleSolicitud,
  type EdicionPropuesta,
  type Incidencia,
  type Propuesta,
} from "../solicitudes/contrato";

interface DatosRevision {
  solicitud: DetalleSolicitud;
  propuestas: Propuesta[];
  incidencias: Incidencia[];
  aclaraciones: Aclaracion[];
}

interface BorradorPropuesta {
  titulo: string;
  tipo: string;
  descripcion: string;
  preguntasSugeridas: string;
}

const FALLOS_REINTENTABLES_ANALISIS = new Set([
  "IA_LIMITE_TEMPORAL",
  "IA_NO_DISPONIBLE",
  "IA_PRESUPUESTO_AGOTADO",
  "IA_RESPUESTA_INVALIDA",
  "IA_TIEMPO_AGOTADO",
  "ANALISIS_VENCIDO",
  "INTENTO_ANALISIS_FINALIZADO",
]);

function crearClaveIdempotencia(): string {
  return globalThis.crypto.randomUUID();
}

function convertirAEdicion(propuesta: Propuesta, borrador: BorradorPropuesta): EdicionPropuesta {
  const preguntas = borrador.preguntasSugeridas
    .split("\n")
    .map((pregunta) => pregunta.trim())
    .filter(Boolean);
  return {
    version: propuesta.version,
    titulo: borrador.titulo.trim(),
    tipo: borrador.tipo.trim(),
    descripcion: borrador.descripcion.trim(),
    preguntasSugeridas: preguntas.length ? preguntas : null,
  };
}

function esConflictoDeRevision(error: unknown): error is ApiError {
  return error instanceof Error && "status" in error && (error as ApiError).status === 409;
}

export function RevisionPropuestaPage() {
  const { idSolicitud } = useParams<{ idSolicitud: string }>();
  return idSolicitud ? <RevisionPropuesta key={idSolicitud} id={idSolicitud} /> : null;
}

function RevisionPropuesta({ id }: { id: string }) {
  const { session } = useAuth();
  const { search, state } = useLocation();
  const desdeListado = state?.desdeListado === true;
  const [datos, setDatos] = useState<DatosRevision | null>(null);
  const [cargando, setCargando] = useState(true);
  const [errorCarga, setErrorCarga] = useState<string | null>(null);
  const [errorAccion, setErrorAccion] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [recarga, setRecarga] = useState(0);
  const [propuestaEnEdicion, setPropuestaEnEdicion] = useState<string | null>(null);
  const [borrador, setBorrador] = useState<BorradorPropuesta | null>(null);
  const [propuestaOcupada, setPropuestaOcupada] = useState<string | null>(null);
  const [incidenciaManual, setIncidenciaManual] = useState({
    titulo: "",
    tipo: "",
    descripcion: "",
    prioridad: "Media",
  });
  const [guardandoManual, setGuardandoManual] = useState(false);
  const [textoAclaracion, setTextoAclaracion] = useState("");
  const [guardandoAclaracion, setGuardandoAclaracion] = useState(false);
  const [descartarObjetivo, setDescartarObjetivo] = useState<Propuesta | null>(null);
  const clavesOperacion = useRef(new Map<string, string>());
  const analisisEnCurso = useRef(false);
  const [analizando, setAnalizando] = useState(false);
  const [analisisBloqueado, setAnalisisBloqueado] = useState(false);
  const [esperaReintento, setEsperaReintento] = useState(0);

  const clavePara = (operacion: string) => {
    const existente = clavesOperacion.current.get(operacion);
    if (existente) return existente;
    const nueva = crearClaveIdempotencia();
    clavesOperacion.current.set(operacion, nueva);
    return nueva;
  };

  useEffect(() => {
    const controller = new AbortController();
    setCargando(true);
    setErrorCarga(null);
    void Promise.all([
      consultarMiSolicitud(id, controller.signal),
      listarPropuestas(id, controller.signal),
      listarIncidencias(id, controller.signal),
      listarAclaraciones(id, controller.signal),
    ])
      .then(([solicitud, listado, incidencias, aclaraciones]) => {
        if (controller.signal.aborted) return;
        setDatos({ solicitud, propuestas: listado.propuestas, incidencias, aclaraciones });
      })
      .catch((caught: unknown) => {
        if (!controller.signal.aborted) {
          setErrorCarga(caught instanceof Error ? caught.message : "No se pudo cargar la revisión.");
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setCargando(false);
      });
    return () => controller.abort();
  }, [id, recarga]);

  useEffect(() => {
    if (!esperaReintento) return;
    const timer = window.setTimeout(() => setEsperaReintento(0), esperaReintento * 1000);
    return () => window.clearTimeout(timer);
  }, [esperaReintento]);

  const propuestas = datos?.propuestas ?? [];
  const pendientes = useMemo(
    () => propuestas.filter((propuesta) => propuesta.estado === "Pendiente"),
    [propuestas],
  );
  const decididas = propuestas.length - pendientes.length;
  const puedeRegistrarManual = Boolean(
    datos && permiteContinuidadManual(datos.solicitud.estado, pendientes.length),
  );
  const estadoSolicitud = datos?.solicitud.estado;
  const puedeAnalizar = !analisisBloqueado && propuestas.length === 0 && (
    estadoSolicitud === "Ingresado" || estadoSolicitud === "Análisis fallido"
  );

  const analizar = async () => {
    if (!puedeAnalizar || analisisEnCurso.current || guardandoManual || esperaReintento) return;
    const operacion = `analizar:${id}`;
    analisisEnCurso.current = true;
    setAnalizando(true);
    setErrorAccion(null);
    setAviso(null);
    try {
      const { propuestas } = await analizarSolicitud(id, clavePara(operacion));
      clavesOperacion.current.delete(operacion);
      setAnalisisBloqueado(true);
      setAviso(propuestas.length > 0
        ? "El análisis finalizó. Revisá las propuestas generadas."
        : "La IA no generó propuestas. Podés continuar con el registro manual.");
      setCargando(true);
      setRecarga((actual) => actual + 1);
    } catch (caught) {
      const mensaje = caught instanceof Error ? caught.message : "No se pudo completar el análisis.";
      if (
        caught instanceof ApiError && caught.code !== "ERROR_INTERNO" &&
        !(caught.code === "ERROR_HTTP" && caught.status >= 500)
      ) {
        const enCurso = caught.code === "ANALISIS_EN_CURSO";
        const puedeReintentar = estadoSolicitud === "Ingresado" && FALLOS_REINTENTABLES_ANALISIS.has(caught.code);
        if (!enCurso) clavesOperacion.current.delete(operacion);
        setAnalisisBloqueado(!enCurso && !puedeReintentar);
        setEsperaReintento(puedeReintentar ? caught.retryAfterSeconds ?? 0 : 0);
        setCargando(true);
        setRecarga((actual) => actual + 1);
      }
      setErrorAccion(mensaje);
    } finally {
      analisisEnCurso.current = false;
      setAnalizando(false);
    }
  };

  const recargarCanonico = (mensaje: string) => {
    setPropuestaEnEdicion(null);
    setBorrador(null);
    setErrorAccion(null);
    setAviso(mensaje);
    setRecarga((actual) => actual + 1);
  };

  const guardarEdicion = async (event: FormEvent<HTMLFormElement>, propuesta: Propuesta) => {
    event.preventDefault();
    if (!borrador || propuestaEnEdicion !== propuesta.id) return;
    if (!borrador.titulo.trim() || !borrador.tipo.trim() || !borrador.descripcion.trim()) {
      setErrorAccion("Completá el título, el tipo y la descripción con texto.");
      return;
    }
    setPropuestaOcupada(propuesta.id);
    setErrorAccion(null);
    setAviso(null);
    try {
      const guardada = await editarPropuesta(
        propuesta.id,
        convertirAEdicion(propuesta, borrador),
      );
      setDatos((actual) => actual && ({
        ...actual,
        propuestas: actual.propuestas.map((item) => item.id === guardada.id ? guardada : item),
      }));
      setPropuestaEnEdicion(null);
      setBorrador(null);
      setAviso("La propuesta se guardó con la versión confirmada por el servidor.");
    } catch (caught) {
      if (esConflictoDeRevision(caught)) {
        recargarCanonico("La revisión cambió mientras editabas. La edición no se guardó; revisá los datos actuales y volvé a editar si corresponde.");
      } else {
        setErrorAccion(caught instanceof Error ? caught.message : "No se pudo guardar la propuesta.");
      }
    } finally {
      setPropuestaOcupada(null);
    }
  };

  const confirmar = async (propuesta: Propuesta) => {
    setPropuestaOcupada(propuesta.id);
    setErrorAccion(null);
    setAviso(null);
    try {
      await confirmarPropuesta(
        propuesta.id,
        propuesta.version,
        clavePara(`confirmar:${propuesta.id}:${propuesta.version}`),
      );
      clavesOperacion.current.delete(`confirmar:${propuesta.id}:${propuesta.version}`);
      setAviso("La propuesta se confirmó y el servidor registró la incidencia.");
      setRecarga((actual) => actual + 1);
    } catch (caught) {
      if (esConflictoDeRevision(caught)) {
        recargarCanonico("La revisión cambió antes de confirmar. Se cargaron los datos actuales; verificá el estado de la propuesta.");
      } else {
        setErrorAccion(caught instanceof Error ? caught.message : "No se pudo confirmar la propuesta.");
      }
    } finally {
      setPropuestaOcupada(null);
    }
  };

  const descartar = async () => {
    if (!descartarObjetivo) return;
    const objetivo = descartarObjetivo;
    setDescartarObjetivo(null);
    setPropuestaOcupada(objetivo.id);
    setErrorAccion(null);
    setAviso(null);
    try {
      await descartarPropuesta(
        objetivo.id,
        objetivo.version,
        clavePara(`descartar:${objetivo.id}:${objetivo.version}`),
      );
      clavesOperacion.current.delete(`descartar:${objetivo.id}:${objetivo.version}`);
      setAviso("La propuesta se descartó. No se creó una incidencia.");
      setRecarga((actual) => actual + 1);
    } catch (caught) {
      if (esConflictoDeRevision(caught)) {
        recargarCanonico("La revisión cambió antes de descartar. Se cargaron los datos actuales; verificá el estado de la propuesta.");
      } else {
        setErrorAccion(caught instanceof Error ? caught.message : "No se pudo descartar la propuesta.");
      }
    } finally {
      setPropuestaOcupada(null);
    }
  };

  const registrarManual = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (analisisEnCurso.current) return;
    if (!incidenciaManual.titulo.trim() || !incidenciaManual.tipo || !incidenciaManual.descripcion.trim()) {
      setErrorAccion("Completá el título y la descripción, y seleccioná un tipo.");
      return;
    }
    setGuardandoManual(true);
    setErrorAccion(null);
    setAviso(null);
    try {
      await registrarIncidenciaManual(
        id,
        {
          titulo: incidenciaManual.titulo.trim(),
          tipo: incidenciaManual.tipo,
          descripcion: incidenciaManual.descripcion.trim(),
          prioridad: incidenciaManual.prioridad,
        },
        clavePara(`incidencia-manual:${id}`),
      );
      clavesOperacion.current.delete(`incidencia-manual:${id}`);
      setAviso("La incidencia manual quedó registrada y la revisión finalizó.");
      setRecarga((actual) => actual + 1);
    } catch (caught) {
      if (esConflictoDeRevision(caught)) {
        recargarCanonico("La revisión cambió antes de registrar la incidencia. Se cargaron los datos actuales; verificá si quedan propuestas pendientes.");
      } else {
        setErrorAccion(caught instanceof Error ? caught.message : "No se pudo registrar la incidencia.");
      }
    } finally {
      setGuardandoManual(false);
    }
  };

  const guardarAclaracion = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const texto = textoAclaracion.trim();
    if (!texto) return;
    setGuardandoAclaracion(true);
    setErrorAccion(null);
    setAviso(null);
    try {
      const nueva = await agregarAclaracion(id, texto);
      setDatos((actual) => actual && ({
        ...actual,
        aclaraciones: [...actual.aclaraciones, nueva],
      }));
      setTextoAclaracion("");
      setAviso("La aclaración se registró. No se inició un nuevo análisis.");
    } catch (caught) {
      setErrorAccion(caught instanceof Error ? caught.message : "No se pudo guardar la aclaración.");
    } finally {
      setGuardandoAclaracion(false);
    }
  };

  const iniciarEdicion = (propuesta: Propuesta) => {
    setPropuestaEnEdicion(propuesta.id);
    setBorrador({
      titulo: propuesta.titulo,
      tipo: propuesta.tipo,
      descripcion: propuesta.descripcion,
      preguntasSugeridas: propuesta.preguntasSugeridas?.join("\n") ?? "",
    });
    setErrorAccion(null);
  };

  return (
    <Stack spacing={2} sx={{ alignItems: "stretch", minWidth: 0 }}>
      <Button
        component={Link}
        to={{
          pathname: desdeListado ? MIS_SOLICITUDES_PATH : `${MIS_SOLICITUDES_PATH}/${encodeURIComponent(id)}`,
          search,
        }}
        sx={{ alignSelf: "flex-start" }}
      >
        {desdeListado ? "Volver a Mis solicitudes" : "Volver al detalle de solicitud"}
      </Button>
      <Typography variant="h4" component="h1">Revisión de propuestas</Typography>
      {errorCarga && (
        <Alert
          severity="error"
          action={<Button color="inherit" onClick={() => setRecarga((actual) => actual + 1)}>Reintentar</Button>}
        >
          {errorCarga}
        </Alert>
      )}
      {errorAccion && <Alert severity="error">{errorAccion}</Alert>}
      {aviso && <Alert severity="success" role="status">{aviso}</Alert>}
      {cargando && !datos && (
        <Stack role="status" aria-live="polite" direction="row" spacing={1} alignItems="center">
          <CircularProgress size={22} aria-label="Cargando revisión" />
          <Typography>Cargando revisión…</Typography>
        </Stack>
      )}
      {!cargando && !errorCarga && datos && (
        <>
          <Paper component="section" aria-labelledby="solicitud-revision-titulo" variant="outlined" sx={{ p: { xs: 2, sm: 3 }, minWidth: 0 }}>
            <Stack spacing={2}>
              <Stack direction={{ xs: "column", sm: "row" }} justifyContent="space-between" gap={1}>
                <Box sx={{ minWidth: 0 }}>
                  <Typography id="solicitud-revision-titulo" variant="h5" component="h2" sx={{ overflowWrap: "anywhere" }}>
                    Solicitud {datos.solicitud.numero}
                  </Typography>
                  <Typography color="text.secondary">Proyecto: {datos.solicitud.proyecto}</Typography>
                </Box>
                <Chip label={datos.solicitud.estado} color={datos.solicitud.estado === "Revisión finalizada" ? "success" : "default"} />
              </Stack>
              {puedeAnalizar && (
                <Button
                  variant="contained"
                  disabled={analizando || guardandoManual || esperaReintento > 0}
                  onClick={() => void analizar()}
                  sx={{ alignSelf: "flex-start" }}
                >
                  Analizar con IA
                </Button>
              )}
              {(analizando || estadoSolicitud === "En análisis") && (
                <Typography role="status">Analizando solicitud...</Typography>
              )}
              {puedeAnalizar && esperaReintento > 0 && (
                <Typography role="status">Esperá unos segundos antes de reintentar.</Typography>
              )}
              <Typography role="status" aria-live="polite">
                {propuestas.length === 0
                  ? "No hay propuestas para decidir."
                  : `${decididas} de ${propuestas.length} propuestas decididas`}
              </Typography>
              <Divider />
              <Box>
                <Typography variant="subtitle1" component="h3" fontWeight={700}>Mensaje original</Typography>
                <Typography sx={{ mt: 0.5, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
                  {datos.solicitud.msjOriginal}
                </Typography>
                {datos.solicitud.incluyeDatosEnmascarados && (
                  <Alert severity="info" sx={{ mt: 1 }}>
                    El sistema enmascaró datos sensibles detectados en el mensaje.
                  </Alert>
                )}
              </Box>
            </Stack>
          </Paper>

          <Typography variant="h5" component="h2">Propuestas</Typography>
          {propuestas.length === 0 ? (
            <Paper variant="outlined" sx={{ p: { xs: 2, sm: 3 } }}>
              <Typography>
                No hay propuestas registradas para esta solicitud.
              </Typography>
            </Paper>
          ) : (
            <Stack spacing={2}>
              {propuestas.map((propuesta, indice) => (
                <Card
                  component="article"
                  variant="outlined"
                  key={propuesta.id}
                  aria-labelledby={`propuesta-titulo-${propuesta.id}`}
                  sx={{ minWidth: 0 }}
                >
                  <CardContent>
                    <Stack spacing={2}>
                      <Stack direction={{ xs: "column", sm: "row" }} justifyContent="space-between" gap={1}>
                        <Typography id={`propuesta-titulo-${propuesta.id}`} variant="h6" component="h3" sx={{ overflowWrap: "anywhere" }}>
                          Propuesta {indice + 1}: {propuesta.titulo}
                        </Typography>
                        <Chip
                          label={propuesta.estado}
                          color={propuesta.estado === "Confirmada" ? "success" : propuesta.estado === "Descartada" ? "default" : "warning"}
                        />
                      </Stack>
                      {propuestaEnEdicion === propuesta.id && borrador ? (
                        <Box component="form" onSubmit={(event) => void guardarEdicion(event, propuesta)}>
                          <Stack spacing={2}>
                            <TextField
                              label="Título"
                              value={borrador.titulo}
                              onChange={(event) => setBorrador({ ...borrador, titulo: event.target.value })}
                              required
                              disabled={propuestaOcupada === propuesta.id}
                              fullWidth
                            />
                            <TextField
                              label="Tipo"
                              value={borrador.tipo}
                              onChange={(event) => setBorrador({ ...borrador, tipo: event.target.value })}
                              required
                              disabled={propuestaOcupada === propuesta.id}
                              fullWidth
                            />
                            <TextField
                              label="Descripción"
                              value={borrador.descripcion}
                              onChange={(event) => setBorrador({ ...borrador, descripcion: event.target.value })}
                              required
                              multiline
                              minRows={3}
                              disabled={propuestaOcupada === propuesta.id}
                              fullWidth
                            />
                            <TextField
                              label="Preguntas sugeridas"
                              value={borrador.preguntasSugeridas}
                              onChange={(event) => setBorrador({ ...borrador, preguntasSugeridas: event.target.value })}
                              helperText="Ingresá una pregunta por renglón; es opcional."
                              multiline
                              minRows={2}
                              disabled={propuestaOcupada === propuesta.id}
                              fullWidth
                            />
                            <Stack direction={{ xs: "column", sm: "row" }} spacing={1}>
                              <Button type="submit" variant="contained" disabled={propuestaOcupada === propuesta.id}>
                                {propuestaOcupada === propuesta.id ? "Guardando…" : "Guardar cambios"}
                              </Button>
                              <Button
                                type="button"
                                disabled={propuestaOcupada === propuesta.id}
                                onClick={() => { setPropuestaEnEdicion(null); setBorrador(null); }}
                              >
                                Cancelar edición
                              </Button>
                            </Stack>
                          </Stack>
                        </Box>
                      ) : (
                        <>
                          <Typography><strong>Tipo:</strong> {propuesta.tipo}</Typography>
                          <Box>
                            <Typography fontWeight={600}>Descripción</Typography>
                            <Typography sx={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{propuesta.descripcion}</Typography>
                          </Box>
                          <Box>
                            <Typography fontWeight={600}>Faltantes / preguntas</Typography>
                            {propuesta.preguntasSugeridas?.length ? (
                              <Box component="ul" sx={{ mt: 0.5, mb: 0, pl: 3 }}>
                                {propuesta.preguntasSugeridas.map((pregunta, preguntaIndex) => (
                                  <li key={`${preguntaIndex}-${pregunta}`}>{pregunta}</li>
                                ))}
                              </Box>
                            ) : <Typography color="text.secondary">No se sugirieron preguntas.</Typography>}
                          </Box>
                        </>
                      )}
                    </Stack>
                  </CardContent>
                  {propuesta.estado === "Pendiente" && propuestaEnEdicion !== propuesta.id && (
                    <CardActions sx={{ px: 2, pb: 2, flexWrap: "wrap", gap: 1 }}>
                      <Button
                        variant="outlined"
                        disabled={propuestaOcupada !== null}
                        onClick={() => iniciarEdicion(propuesta)}
                      >
                        Editar propuesta
                      </Button>
                      <Button
                        variant="contained"
                        disabled={propuestaOcupada !== null}
                        onClick={() => void confirmar(propuesta)}
                      >
                        {propuestaOcupada === propuesta.id ? "Confirmando…" : "Confirmar propuesta"}
                      </Button>
                      <Button
                        color="error"
                        disabled={propuestaOcupada !== null}
                        onClick={() => setDescartarObjetivo(propuesta)}
                      >
                        Descartar propuesta
                      </Button>
                    </CardActions>
                  )}
                </Card>
              ))}
            </Stack>
          )}

          {puedeRegistrarManual && (
            <Paper component="section" aria-labelledby="alta-manual-titulo" variant="outlined" sx={{ p: { xs: 2, sm: 3 } }}>
              <Typography id="alta-manual-titulo" variant="h5" component="h2" gutterBottom>
                Continuidad manual
              </Typography>
              <Typography color="text.secondary" sx={{ mb: 2 }}>
                Registrá la incidencia a partir de la revisión manual. Esto finalizará la revisión de la solicitud.
              </Typography>
              <Box component="form" onSubmit={(event) => void registrarManual(event)}>
                <Stack spacing={2}>
                  <TextField
                    label="Título de la incidencia"
                    value={incidenciaManual.titulo}
                    onChange={(event) => setIncidenciaManual({ ...incidenciaManual, titulo: event.target.value })}
                    required
                    disabled={guardandoManual}
                    fullWidth
                  />
                  <TextField
                    select
                    id="tipo-incidencia-manual"
                    label="Tipo"
                    value={incidenciaManual.tipo}
                    onChange={(event) => setIncidenciaManual({ ...incidenciaManual, tipo: event.target.value })}
                    required
                    disabled={guardandoManual}
                    fullWidth
                    slotProps={{ inputLabel: { shrink: true }, select: { native: true } }}
                  >
                    <option value="" disabled>Seleccioná un tipo</option>
                    <option value="Consulta funcional">Consulta funcional</option>
                    <option value="Informe de error">Informe de error</option>
                    <option value="Solicitud de mejora">Solicitud de mejora</option>
                    <option value="Solicitud de Nueva funcionalidad">Solicitud de Nueva funcionalidad</option>
                    <option value="Cambio de configuración">Cambio de configuración</option>
                  </TextField>
                  <TextField
                    label="Descripción"
                    value={incidenciaManual.descripcion}
                    onChange={(event) => setIncidenciaManual({ ...incidenciaManual, descripcion: event.target.value })}
                    required
                    multiline
                    minRows={3}
                    disabled={guardandoManual}
                    fullWidth
                  />
                  <TextField
                    select
                    id="prioridad-incidencia-manual"
                    label="Prioridad"
                    value={incidenciaManual.prioridad}
                    onChange={(event) => setIncidenciaManual({ ...incidenciaManual, prioridad: event.target.value })}
                    disabled={guardandoManual}
                    fullWidth
                    slotProps={{ select: { native: true } }}
                  >
                    <option value="Alta">Alta</option>
                    <option value="Media">Media</option>
                    <option value="Baja">Baja</option>
                  </TextField>
                  <Button type="submit" variant="contained" disabled={guardandoManual || analizando} sx={{ alignSelf: "flex-start" }}>
                    {guardandoManual ? "Registrando…" : "Registrar incidencia manual"}
                  </Button>
                </Stack>
              </Box>
            </Paper>
          )}

          {datos.incidencias.map((incidencia) => (
            <IncidenciaConfirmada key={incidencia.id} incidencia={incidencia} />
          ))}

          <Paper component="section" aria-labelledby="aclaraciones-titulo" variant="outlined" sx={{ p: { xs: 2, sm: 3 } }}>
            <Typography id="aclaraciones-titulo" variant="h5" component="h2" gutterBottom>Aclaraciones</Typography>
            <Typography color="text.secondary" sx={{ mb: 2 }}>
              Las aclaraciones quedan asociadas a tu usuario y no disparan un nuevo análisis.
            </Typography>
            {datos.aclaraciones.length === 0 ? (
              <Typography color="text.secondary" sx={{ mb: 2 }}>Todavía no hay aclaraciones.</Typography>
            ) : (
              <Stack spacing={1.5} sx={{ mb: 2 }}>
                {datos.aclaraciones.map((aclaracion) => (
                  <Paper key={aclaracion.id} variant="outlined" sx={{ p: 1.5, minWidth: 0 }}>
                    <Typography sx={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{aclaracion.texto}</Typography>
                    <Typography variant="caption" color="text.secondary">
                      {aclaracion.idUsuario === session?.usuario.id ? "Vos" : "Analista"} · {formatearFechaRegistro(aclaracion.fechaRegistro)}
                    </Typography>
                  </Paper>
                ))}
              </Stack>
            )}
            <Box component="form" onSubmit={(event) => void guardarAclaracion(event)}>
              <Stack spacing={1.5}>
                <TextField
                  label="Nueva aclaración"
                  value={textoAclaracion}
                  onChange={(event) => setTextoAclaracion(event.target.value)}
                  required
                  multiline
                  minRows={3}
                  disabled={guardandoAclaracion}
                  fullWidth
                />
                <Button
                  type="submit"
                  variant="outlined"
                  disabled={guardandoAclaracion || !textoAclaracion.trim()}
                  sx={{ alignSelf: "flex-start" }}
                >
                  {guardandoAclaracion ? "Guardando aclaración…" : "Agregar aclaración"}
                </Button>
              </Stack>
            </Box>
          </Paper>
        </>
      )}

      <Dialog open={Boolean(descartarObjetivo)} onClose={() => setDescartarObjetivo(null)}>
        <DialogTitle>Descartar propuesta</DialogTitle>
        <DialogContent>
          <DialogContentText>
            ¿Querés descartar «{descartarObjetivo?.titulo}»? Esta decisión no creará una incidencia.
          </DialogContentText>
        </DialogContent>
        <DialogActions sx={{ flexWrap: "wrap", px: 3, pb: 2 }}>
          <Button onClick={() => setDescartarObjetivo(null)}>Cancelar</Button>
          <Button
            color="error"
            variant="contained"
            onClick={() => void descartar()}
            disabled={propuestaOcupada !== null}
          >
            Confirmar descarte
          </Button>
        </DialogActions>
      </Dialog>
    </Stack>
  );
}

function IncidenciaConfirmada({ incidencia }: { incidencia: Incidencia }) {
  const idTitulo = `incidencia-registrada-${incidencia.id}`;
  return (
    <Paper component="section" aria-labelledby={idTitulo} variant="outlined" sx={{ p: { xs: 2, sm: 3 }, borderColor: "success.main" }}>
      <Typography id={idTitulo} variant="h5" component="h2" gutterBottom>
        {incidencia.idPropuesta === null ? "Incidencia manual registrada" : "Incidencia registrada"}
      </Typography>
      <Typography variant="h6" component="h3" sx={{ overflowWrap: "anywhere" }}>{incidencia.titulo}</Typography>
      <Typography><strong>Identificador:</strong> {incidencia.id}</Typography>
      <Typography><strong>Estado:</strong> {incidencia.estado}</Typography>
      <Typography><strong>Tipo:</strong> {incidencia.tipo}</Typography>
      {incidencia.prioridad !== null && <Typography><strong>Prioridad:</strong> {incidencia.prioridad}</Typography>}
      <Button disabled aria-describedby={`detalle-incidencia-pendiente-${incidencia.id}`} sx={{ mt: 1 }}>
        Abrir detalle
      </Button>
      <Typography id={`detalle-incidencia-pendiente-${incidencia.id}`} variant="body2" color="text.secondary">
        El detalle estará disponible cuando se implemente WF-05.
      </Typography>
    </Paper>
  );
}
