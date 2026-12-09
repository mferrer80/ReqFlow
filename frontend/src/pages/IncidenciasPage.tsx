import { useEffect, useMemo, useState } from "react";
import {
  Alert,
  Button,
  Chip,
  CircularProgress,
  Paper,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TableSortLabel,
  TextField,
  Typography,
} from "@mui/material";
import { generatePath, Link, useSearchParams } from "react-router";

import { getProjects, listarIncidenciasAccesibles, type Project } from "../auth/api";
import {
  DETALLE_INCIDENCIA_PATH,
  formatearFechaRegistro,
  type EstadoIncidencia,
  type IncidenciaListado,
} from "../solicitudes/contrato";

const estados: EstadoIncidencia[] = ["Registrada", "En curso", "Resuelta"];
const compararTexto = new Intl.Collator("es-AR", { numeric: true, sensitivity: "base" }).compare;
const columnas = [
  { campo: "titulo", titulo: "Incidencia" },
  { campo: "proyecto", titulo: "Proyecto" },
  { campo: "estado", titulo: "Estado" },
  { campo: "fechaRegistro", titulo: "Fecha de registro" },
] as const;
type Columna = (typeof columnas)[number]["campo"];

function colorEstado(estado: string): "default" | "info" | "success" | "warning" {
  if (estado === "Resuelta") return "success";
  if (estado === "En curso") return "info";
  if (estado === "Registrada") return "warning";
  return "default";
}

export function IncidenciasPage() {
  const [filtros, setFiltros] = useSearchParams();
  const [proyectos, setProyectos] = useState<Project[]>([]);
  const [incidencias, setIncidencias] = useState<IncidenciaListado[]>([]);
  const [cargandoProyectos, setCargandoProyectos] = useState(true);
  const [cargando, setCargando] = useState(true);
  const [errorProyectos, setErrorProyectos] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [recarga, setRecarga] = useState(0);
  const [orden, setOrden] = useState<{ campo: Columna; direccion: "asc" | "desc" }>({
    campo: "fechaRegistro",
    direccion: "desc",
  });

  const proyectoId = filtros.get("proyectoId") ?? "";
  const estadoFiltro = filtros.get("estado") ?? "";

  useEffect(() => {
    let activa = true;
    void getProjects(true)
      .then((resultado) => {
        if (activa) setProyectos(resultado);
      })
      .catch((caught: unknown) => {
        if (activa) setErrorProyectos(caught instanceof Error ? caught.message : "No se pudieron cargar los proyectos.");
      })
      .finally(() => {
        if (activa) setCargandoProyectos(false);
      });
    return () => {
      activa = false;
    };
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setCargando(true);
    setError(null);
    const estado = estados.find((item) => item === estadoFiltro);
    void listarIncidenciasAccesibles(
      { proyectoId: proyectoId || undefined, estado },
      controller.signal,
    )
      .then((resultado) => {
        if (!controller.signal.aborted) setIncidencias(resultado.incidencias);
      })
      .catch((caught: unknown) => {
        if (!controller.signal.aborted) setError(caught instanceof Error ? caught.message : "No se pudieron cargar las incidencias.");
      })
      .finally(() => {
        if (!controller.signal.aborted) setCargando(false);
      });
    return () => controller.abort();
  }, [proyectoId, estadoFiltro, recarga]);

  const incidenciasOrdenadas = useMemo(() => {
    const copia = [...incidencias];
    copia.sort((a, b) => {
      const { campo, direccion } = orden;
      const diferencia = campo === "fechaRegistro"
        ? Date.parse(a.fechaRegistro) - Date.parse(b.fechaRegistro)
        : campo === "proyecto"
          ? compararTexto(a.proyecto.nombre, b.proyecto.nombre)
          : compararTexto(a[campo], b[campo]);
      return direccion === "asc" ? diferencia : -diferencia;
    });
    return copia;
  }, [incidencias, orden]);

  const cambiarFiltro = (campo: "proyectoId" | "estado", valor: string) => {
    const siguientes = new URLSearchParams(filtros);
    if (valor) siguientes.set(campo, valor);
    else siguientes.delete(campo);
    setFiltros(siguientes, { replace: true });
  };

  const ordenarPor = (campo: Columna) => {
    setOrden((actual) => ({
      campo,
      direccion: actual.campo === campo && actual.direccion === "asc" ? "desc" : "asc",
    }));
  };

  const hayFiltros = Boolean(proyectoId || estadoFiltro);

  return (
    <Stack spacing={3} sx={{ minWidth: 0 }}>
      <Typography variant="h4" component="h1">Incidencias</Typography>
      {errorProyectos && <Alert severity="error">{errorProyectos}</Alert>}
      {error && (
        <Alert
          severity="error"
          action={<Button color="inherit" onClick={() => setRecarga((actual) => actual + 1)}>Reintentar</Button>}
        >
          {error}
        </Alert>
      )}
      <Stack direction={{ xs: "column", sm: "row" }} spacing={2} alignItems={{ sm: "center" }}>
        <TextField
          id="incidencias-proyecto"
          label="Proyecto"
          select
          slotProps={{ inputLabel: { shrink: true }, select: { native: true } }}
          value={proyectoId}
          onChange={(event) => cambiarFiltro("proyectoId", event.target.value)}
          disabled={cargandoProyectos}
          size="small"
          sx={{ minWidth: { sm: 220 } }}
        >
          <option value="">Todos</option>
          {proyectos.map(({ id, nombre }) => <option key={id} value={id}>{nombre}</option>)}
        </TextField>
        <TextField
          id="incidencias-estado"
          label="Estado"
          select
          slotProps={{ inputLabel: { shrink: true }, select: { native: true } }}
          value={estados.includes(estadoFiltro as EstadoIncidencia) ? estadoFiltro : ""}
          onChange={(event) => cambiarFiltro("estado", event.target.value)}
          size="small"
          sx={{ minWidth: { sm: 200 } }}
        >
          <option value="">Todos</option>
          {estados.map((estado) => <option key={estado} value={estado}>{estado}</option>)}
        </TextField>
        <Button
          disabled={!hayFiltros}
          onClick={() => setFiltros({}, { replace: true })}
          sx={{ alignSelf: { xs: "flex-start", sm: "center" } }}
        >
          Limpiar filtros
        </Button>
      </Stack>

      {cargando && (
        <Stack role="status" aria-live="polite" direction="row" spacing={1} alignItems="center">
          <CircularProgress size={22} aria-label="Cargando incidencias" />
          <Typography>{incidencias.length ? "Actualizando incidencias…" : "Cargando incidencias…"}</Typography>
        </Stack>
      )}
      {!cargando && !error && incidenciasOrdenadas.length > 0 && (
        <TableContainer component={Paper} variant="outlined">
          <Table aria-label="Incidencias" sx={{ "& .MuiTableCell-root": { px: { xs: 1, sm: 2 } } }}>
            <TableHead>
              <TableRow>
                <TableCell scope="col">Identificador</TableCell>
                {columnas.map(({ campo, titulo }) => {
                  const activa = orden.campo === campo;
                  return (
                    <TableCell key={campo} scope="col" sortDirection={activa ? orden.direccion : false}>
                      <TableSortLabel
                        active={activa}
                        direction={activa ? orden.direccion : "asc"}
                        onClick={() => ordenarPor(campo)}
                      >
                        {titulo}
                      </TableSortLabel>
                    </TableCell>
                  );
                })}
                <TableCell scope="col">Solicitud</TableCell>
                <TableCell scope="col">Prioridad</TableCell>
                <TableCell scope="col">Acciones</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {incidenciasOrdenadas.map((incidencia) => (
                <TableRow key={incidencia.id} hover>
                  <TableCell component="th" scope="row" sx={{ minWidth: 180, overflowWrap: "anywhere" }}>
                    {incidencia.id}
                  </TableCell>
                  <TableCell sx={{ minWidth: 200, overflowWrap: "anywhere" }}>{incidencia.titulo}</TableCell>
                  <TableCell>{incidencia.proyecto.nombre}</TableCell>
                  <TableCell><Chip label={incidencia.estado} color={colorEstado(incidencia.estado)} size="small" /></TableCell>
                  <TableCell>{formatearFechaRegistro(incidencia.fechaRegistro)}</TableCell>
                  <TableCell>{incidencia.solicitud.numero}</TableCell>
                  <TableCell>{incidencia.prioridad ?? "—"}</TableCell>
                  <TableCell>
                    <Button
                      component={Link}
                      to={{
                        pathname: generatePath(DETALLE_INCIDENCIA_PATH, { idIncidencia: incidencia.id }),
                        search: filtros.toString(),
                      }}
                      aria-label={`Abrir detalle de ${incidencia.titulo}`}
                      size="small"
                    >
                      Abrir detalle
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      )}
      {!cargando && !error && incidenciasOrdenadas.length === 0 && (
        <Paper variant="outlined" sx={{ p: { xs: 2, sm: 3 } }}>
          <Typography role="status">
            {hayFiltros ? "No hay incidencias que coincidan con los filtros." : "Todavía no hay incidencias en tus proyectos autorizados."}
          </Typography>
        </Paper>
      )}
    </Stack>
  );
}
