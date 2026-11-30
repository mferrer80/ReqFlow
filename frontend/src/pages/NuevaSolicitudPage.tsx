import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  Alert, Box, Button, Dialog, DialogActions, DialogContent, DialogContentText, DialogTitle,
  Paper, Stack, TextField, Typography,
} from "@mui/material";
import { useOutletContext } from "react-router";

import { ApiError, crearSolicitud } from "../auth/api";
import type { ShellProjectContext } from "../components/AuthenticatedShell";
import { limitesSolicitud, type ReciboSolicitud, type SolicitudAlta } from "../solicitudes/contrato";

const camposTexto = {
  nombreReportante: "Nombre del reportante",
  funcionReportante: "Función del reportante",
  msjOriginal: "Mensaje",
} as const;

type CampoTexto = keyof typeof camposTexto;
type Errores = Partial<Record<keyof SolicitudAlta, string>>;
type Confirmacion = { datos: SolicitudAlta; clave: string };
type Fallo = { mensaje: string; reintento?: Confirmacion };

const camposOrdenados = Object.keys(camposTexto) as CampoTexto[];
const textoInicial = { nombreReportante: "", funcionReportante: "", msjOriginal: "" };
const idCampo = (campo: keyof SolicitudAlta) => `nueva-solicitud-${campo}`;

function validar(datos: SolicitudAlta): Errores {
  const errores: Errores = {};
  if (!datos.idProyecto) errores.idProyecto = "Elegí un proyecto autorizado.";
  for (const campo of camposOrdenados) {
    const valor = datos[campo];
    if (!valor.trim()) {
      errores[campo] = "Completá este campo.";
    } else if (valor.includes("\0")) {
      errores[campo] = "Quitá los caracteres nulos.";
    } else if (Array.from(valor).length > limitesSolicitud[campo]) {
      errores[campo] = `Ingresá hasta ${limitesSolicitud[campo]} caracteres.`;
    }
  }
  return errores;
}

function mismoContenido(a: SolicitudAlta, b: SolicitudAlta): boolean {
  return a.idProyecto === b.idProyecto && camposOrdenados.every((campo) => a[campo] === b[campo]);
}

function describirFallo(error: unknown, operacion: Confirmacion): Fallo {
  if (error instanceof ApiError) {
    switch (error.status) {
      case 401:
        return { mensaje: "Iniciá sesión para continuar." };
      case 403:
        return {
          mensaje: error.code === "ORIGEN_NO_PERMITIDO"
            ? "El entorno no está autorizado para guardar solicitudes."
            : "Tu sesión o rol no tiene permiso para guardar la solicitud.",
        };
      case 404:
        return { mensaje: "El proyecto ya no está disponible para el alta. Elegí otro proyecto o verificá tu acceso." };
      case 409:
        return { mensaje: "La clave ya se usó para otra operación. Revisá los datos antes de volver a confirmar." };
      case 422:
        return { mensaje: "La API rechazó el alta. Revisá el proyecto y los campos antes de volver a confirmar." };
    }
  }
  return {
    mensaje: "No se pudo confirmar el guardado. Podés reintentar el mismo envío.",
    reintento: operacion,
  };
}

export function NuevaSolicitudPage() {
  const contexto = useOutletContext<ShellProjectContext>();
  return <NuevaSolicitudForm {...contexto} guardar={crearSolicitud} />;
}

interface Props extends ShellProjectContext {
  guardar: (datos: SolicitudAlta, clave: string) => Promise<ReciboSolicitud>;
}

export function NuevaSolicitudForm({ projects, selectedProjectId, setSelectedProjectId, guardar }: Props) {
  const [texto, setTexto] = useState(textoInicial);
  const [errores, setErrores] = useState<Errores>({});
  const [porConfirmar, setPorConfirmar] = useState<SolicitudAlta | null>(null);
  const [guardando, setGuardando] = useState(false);
  const [fallo, setFallo] = useState<Fallo | null>(null);
  const [recibo, setRecibo] = useState<ReciboSolicitud | null>(null);
  const enCurso = useRef(false);
  const enfocarCampo = useRef<keyof SolicitudAlta | null>(null);
  const tituloRecibo = useRef<HTMLHeadingElement>(null);

  const proyecto = projects.find((item) => item.id === selectedProjectId);
  const datos: SolicitudAlta = {
    idProyecto: proyecto?.id ?? "",
    nombreReportante: texto.nombreReportante.trim(),
    funcionReportante: texto.funcionReportante.trim(),
    msjOriginal: texto.msjOriginal,
  };
  const reintento = fallo?.reintento && mismoContenido(datos, fallo.reintento.datos) ? fallo.reintento : undefined;

  useEffect(() => {
    if (enfocarCampo.current) {
      document.getElementById(idCampo(enfocarCampo.current))?.focus();
      enfocarCampo.current = null;
    }
  }, [errores]);

  useEffect(() => {
    if (recibo) tituloRecibo.current?.focus();
  }, [recibo]);

  function limpiarError(campo: keyof SolicitudAlta) {
    setErrores((actuales) => ({ ...actuales, [campo]: undefined }));
    setFallo((actual) => actual?.reintento ? actual : null);
  }

  async function enviar(operacion: Confirmacion) {
    if (enCurso.current) return;
    enCurso.current = true;
    setGuardando(true);
    setFallo(null);
    try {
      const resultado = await guardar(operacion.datos, operacion.clave);
      setRecibo(resultado);
      setTexto(textoInicial);
    } catch (error) {
      setFallo(describirFallo(error, operacion));
    } finally {
      enCurso.current = false;
      setGuardando(false);
      setPorConfirmar(null);
    }
  }

  function solicitarConfirmacion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (enCurso.current || porConfirmar || projects.length === 0) return;
    const nuevosErrores = validar(datos);
    const primerError = (["idProyecto", ...camposOrdenados] as const).find((campo) => nuevosErrores[campo]);
    enfocarCampo.current = primerError ?? null;
    setErrores(nuevosErrores);
    if (primerError) return;

    if (reintento) {
      void enviar(reintento);
      return;
    }
    setFallo(null);
    setPorConfirmar(datos);
  }

  if (recibo) {
    const nombreProyecto = projects.find((item) => item.id === recibo.idProyecto)?.nombre;
    return (
      <Paper variant="outlined" sx={{ maxWidth: 720, mx: "auto", p: { xs: 3, sm: 5 } }}>
        <Stack spacing={2} sx={{ alignItems: "flex-start" }}>
          <Typography variant="h4" component="h1" ref={tituloRecibo} tabIndex={-1}>
            Solicitud guardada
          </Typography>
          <Alert severity="success" role="status">
            {recibo.estado}{nombreProyecto && ` · ${nombreProyecto}`}
          </Alert>
          <Typography sx={{ overflowWrap: "anywhere" }}>Identificador: {recibo.id}</Typography>
          <Typography>
            Fecha de registro: {new Date(recibo.fechaRegistro).toLocaleString("es-AR", {
              dateStyle: "short", timeStyle: "short",
            })}
          </Typography>
          {recibo.incluyeDatosEnmascarados && (
            <Typography>El sistema enmascaró datos sensibles detectados en el mensaje.</Typography>
          )}
          <Button variant="contained" onClick={() => setRecibo(null)}>Ingresar otra solicitud</Button>
        </Stack>
      </Paper>
    );
  }

  return (
    <Paper variant="outlined" sx={{ maxWidth: 720, mx: "auto", p: { xs: 3, sm: 5 } }}>
      <Typography variant="h4" component="h1" sx={{ mb: 3 }}>Nueva solicitud</Typography>
      <Box component="form" noValidate autoComplete="off" onSubmit={solicitarConfirmacion} aria-busy={guardando}>
        <Stack spacing={2.5}>
          {projects.length === 0 && (
            <Alert severity="info">No tenés proyectos autorizados para registrar una solicitud.</Alert>
          )}
          {fallo && (!fallo.reintento || reintento) && (
            <Alert severity="error" role="alert">{fallo.mensaje}</Alert>
          )}
          <TextField
            select
            id={idCampo("idProyecto")}
            label="Proyecto"
            value={datos.idProyecto}
            onChange={(event) => {
              setSelectedProjectId(event.target.value);
              limpiarError("idProyecto");
            }}
            required
            fullWidth
            disabled={projects.length === 0 || guardando}
            error={Boolean(errores.idProyecto)}
            helperText={errores.idProyecto}
            slotProps={{ select: { native: true } }}
          >
            <option value="" disabled />
            {projects.map((item) => <option key={item.id} value={item.id}>{item.nombre}</option>)}
          </TextField>
          {camposOrdenados.map((campo) => (
            <TextField
              key={campo}
              id={idCampo(campo)}
              label={camposTexto[campo]}
              value={texto[campo]}
              onChange={(event) => {
                setTexto((actual) => ({ ...actual, [campo]: event.target.value }));
                limpiarError(campo);
              }}
              multiline={campo === "msjOriginal"}
              minRows={campo === "msjOriginal" ? 5 : undefined}
              required
              fullWidth
              disabled={guardando}
              error={Boolean(errores[campo])}
              helperText={errores[campo]}
            />
          ))}
          <Typography variant="body2" color="text.secondary">
            Revisá los datos sensibles antes de guardar. El sistema enmascara contraseñas y datos FTP que detecta.
          </Typography>
          <Button
            type="submit"
            variant="contained"
            size="large"
            disabled={projects.length === 0 || guardando}
            sx={{ alignSelf: { xs: "stretch", sm: "flex-end" } }}
          >
            {guardando ? "Guardando…" : reintento ? "Reintentar" : "Guardar solicitud"}
          </Button>
        </Stack>
      </Box>

      <Dialog
        open={porConfirmar !== null}
        onClose={() => { if (!enCurso.current) setPorConfirmar(null); }}
        disableEscapeKeyDown={guardando}
        aria-labelledby="confirmar-solicitud-titulo"
        aria-describedby="confirmar-solicitud-detalle"
      >
        <DialogTitle id="confirmar-solicitud-titulo">Confirmar solicitud</DialogTitle>
        <DialogContent>
          <DialogContentText id="confirmar-solicitud-detalle">
            ¿Querés guardar esta solicitud en {proyecto?.nombre}?
          </DialogContentText>
          {guardando && <Typography role="status">Guardando la solicitud…</Typography>}
        </DialogContent>
        <DialogActions>
          <Button autoFocus onClick={() => setPorConfirmar(null)} disabled={guardando}>Volver</Button>
          <Button
            variant="contained"
            disabled={guardando}
            onClick={() => {
              if (!porConfirmar || enCurso.current) return;
              void enviar({ datos: porConfirmar, clave: crypto.randomUUID() });
            }}
          >
            Confirmar
          </Button>
        </DialogActions>
      </Dialog>
    </Paper>
  );
}
