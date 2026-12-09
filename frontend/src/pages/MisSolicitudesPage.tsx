import { useEffect, useState } from "react";
import {
  Alert, Button, Link as MuiLink, Paper, Stack, Table, TableBody, TableCell,
  TableContainer, TableHead, TableRow, TableSortLabel, TextField, Typography,
} from "@mui/material";
import { generatePath, Link, useSearchParams } from "react-router";

import { listarMisSolicitudes } from "../auth/api";
import {
  DETALLE_SOLICITUD_PATH, FILTRO_PROYECTO, REVISION_PROPUESTA_PATH, formatearFechaRegistro,
  type ListadoSolicitudes,
} from "../solicitudes/contrato";

const columnas = [
  { campo: "numero", titulo: "N.º de solicitud" },
  { campo: "descripcion", titulo: "Descripción" },
  { campo: "proyecto", titulo: "Proyecto" },
  { campo: "estado", titulo: "Estado actual" },
  { campo: "totalPropuestas", titulo: "Propuestas" },
  { campo: "fechaRegistro", titulo: "Fecha de registro" },
] as const;
type Columna = (typeof columnas)[number]["campo"];
const compararTexto = new Intl.Collator("es-AR", { numeric: true, sensitivity: "base" }).compare;

export function MisSolicitudesPage() {
  const [listado, setListado] = useState<ListadoSolicitudes | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filtros, setFiltros] = useSearchParams();
  const [orden, setOrden] = useState<{ campo: Columna; direccion: "asc" | "desc" }>({
    campo: "fechaRegistro",
    direccion: "asc",
  });

  useEffect(() => {
    const controller = new AbortController();
    void listarMisSolicitudes(controller.signal)
      .then((resultado) => {
        if (!controller.signal.aborted) setListado(resultado);
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted) setError(error.message);
      });
    return () => controller.abort();
  }, []);

  const proyecto = filtros.get(FILTRO_PROYECTO) ?? "";
  const estado = filtros.get("estado") ?? "";
  const numero = filtros.get("numero") ?? "";
  const busqueda = numero.trim().toLowerCase();
  const patronNumero = busqueda.includes("%")
    ? new RegExp("^" + busqueda.replace(/[.*+?$^{}()|[\]\\]/g, "\\$&").replace(/%+/g, ".*") + "$")
    : null;
  const hayFiltros = Boolean(proyecto || estado || numero);

  function cambiarFiltro(campo: string, valor: string) {
    const siguientes = new URLSearchParams(filtros);
    if (valor) siguientes.set(campo, valor);
    else siguientes.delete(campo);
    setFiltros(siguientes, { replace: true });
  }

  function ordenarPor(campo: Columna) {
    setOrden((actual) => ({
      campo,
      direccion: actual.campo === campo && actual.direccion === "asc" ? "desc" : "asc",
    }));
  }

  const solicitudes = listado?.solicitudes.filter((solicitud) => {
    const numeroSolicitud = solicitud.numero.toLowerCase();
    return (
      (!proyecto || solicitud.idProyecto === proyecto) &&
      (!estado || solicitud.idEstado === estado) &&
      (patronNumero ? patronNumero.test(numeroSolicitud) : numeroSolicitud.includes(busqueda))
    );
  }) ?? [];
  solicitudes.sort((a, b) => {
    const { campo, direccion } = orden;
    let diferencia: number;
    if (campo === "fechaRegistro") {
      diferencia = Date.parse(a.fechaRegistro) - Date.parse(b.fechaRegistro);
    } else if (campo === "totalPropuestas") {
      diferencia = a.totalPropuestas - b.totalPropuestas;
    } else {
      diferencia = compararTexto(a[campo] ?? "", b[campo] ?? "");
    }
    return direccion === "asc" ? diferencia : -diferencia;
  });

  return (
    <Stack spacing={3}>
      <Typography variant="h4" component="h1">Mis solicitudes</Typography>
      {error && <Alert severity="error">{error}</Alert>}
      {!error && !listado && <Typography role="status">Cargando solicitudes…</Typography>}
      {listado && (
        <>
          <Stack
            direction={{ xs: "column", md: "row" }}
            spacing={2}
            alignItems={{ md: "center" }}
          >
            <TextField
              id="mis-solicitudes-proyecto"
              label="Proyecto"
              select
              slotProps={{ inputLabel: { shrink: true }, select: { native: true } }}
              value={proyecto}
              onChange={(event) => cambiarFiltro(FILTRO_PROYECTO, event.target.value)}
              size="small"
              sx={{ minWidth: 180 }}
            >
              <option value="">Todos</option>
              {listado.proyectos.map(({ id, nombre }) => <option key={id} value={id}>{nombre}</option>)}
            </TextField>
            <TextField
              id="mis-solicitudes-estado"
              label="Estado"
              select
              slotProps={{ inputLabel: { shrink: true }, select: { native: true } }}
              value={estado}
              onChange={(event) => cambiarFiltro("estado", event.target.value)}
              size="small"
              sx={{ minWidth: 190 }}
            >
              <option value="">Todos</option>
              {listado.estados.map(({ id, nombre }) => <option key={id} value={id}>{nombre}</option>)}
            </TextField>
            <TextField
              id="mis-solicitudes-numero"
              label="N.º de solicitud"
              placeholder="Ej. %005"
              slotProps={{ inputLabel: { shrink: true } }}
              type="search"
              value={numero}
              onChange={(event) => cambiarFiltro("numero", event.target.value)}
              size="small"
              sx={{ flexGrow: 1 }}
            />
            <Button disabled={!hayFiltros} onClick={() => setFiltros({}, { replace: true })}>
              Limpiar filtros
            </Button>
          </Stack>
          {solicitudes.length > 0 ? (
            <TableContainer component={Paper} variant="outlined">
              <Table aria-label="Mis solicitudes" sx={{ "& .MuiTableCell-root": { px: { xs: 1, sm: 2 } } }}>
                <TableHead>
                  <TableRow>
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
                  </TableRow>
                </TableHead>
                <TableBody>
                  {solicitudes.map((solicitud) => (
                    <TableRow key={solicitud.id} hover>
                      <TableCell component="th" scope="row" sx={{ whiteSpace: "nowrap" }}>
                        <MuiLink
                          component={Link}
                          to={{
                            pathname: generatePath(DETALLE_SOLICITUD_PATH, { idSolicitud: solicitud.id }),
                            search: filtros.toString(),
                          }}
                        >
                          {solicitud.numero}
                        </MuiLink>
                      </TableCell>
                      <TableCell sx={{ minWidth: 200, overflowWrap: "anywhere" }}>
                        {solicitud.descripcion || "—"}
                      </TableCell>
                      <TableCell>{solicitud.proyecto}</TableCell>
                      <TableCell>{solicitud.estado}</TableCell>
                      <TableCell>
                        <MuiLink
                          component={Link}
                          to={{
                            pathname: generatePath(REVISION_PROPUESTA_PATH, { idSolicitud: solicitud.id }),
                            search: filtros.toString(),
                          }}
                          state={{ desdeListado: true }}
                        >
                          Revisar propuestas
                        </MuiLink>
                        <Typography variant="body2" color="text.secondary">
                          {solicitud.totalPropuestas === 0 ? "Sin propuestas" : (
                            <>
                              {solicitud.totalPropuestas} {solicitud.totalPropuestas === 1 ? "propuesta" : "propuestas"} ·{" "}
                              {solicitud.propuestasPendientes} {solicitud.propuestasPendientes === 1 ? "pendiente" : "pendientes"}
                            </>
                          )}
                        </Typography>
                      </TableCell>
                      <TableCell>{formatearFechaRegistro(solicitud.fechaRegistro)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </TableContainer>
          ) : (
            <Paper variant="outlined" sx={{ p: 3 }}>
              <Typography role="status">
                {listado.solicitudes.length === 0
                  ? "Todavía no tenés solicitudes registradas en proyectos autorizados."
                  : "No hay solicitudes que coincidan con los filtros."}
              </Typography>
            </Paper>
          )}
        </>
      )}
    </Stack>
  );
}
