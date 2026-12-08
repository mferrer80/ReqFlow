import { useEffect, useMemo, useState } from "react";
import {
  Alert,
  AppBar,
  Box,
  Button,
  Card,
  CardActions,
  CardContent,
  CircularProgress,
  Container,
  FormControl,
  InputLabel,
  Link as MuiLink,
  MenuItem,
  Paper,
  Select,
  Toolbar,
  Typography,
} from "@mui/material";
import { Link, Outlet, useMatch, useNavigate } from "react-router";

import { useAuth } from "../auth/AuthContext";
import { ApiNetworkError, getProjects, type Project } from "../auth/api";
import {
  DETALLE_INCIDENCIA_PATH, DETALLE_SOLICITUD_PATH, FILTRO_PROYECTO,
  INCIDENCIAS_PATH, MIS_SOLICITUDES_PATH, NUEVA_SOLICITUD_PATH, REVISION_PROPUESTA_PATH,
} from "../solicitudes/contrato";

export interface ShellProjectContext {
  projects: Project[];
  selectedProjectId: string;
  setSelectedProjectId: (id: string) => void;
}

export function AuthenticatedShell() {
  const { logout, session } = useAuth();
  const navigate = useNavigate();
  const isNewRequest = Boolean(useMatch(NUEVA_SOLICITUD_PATH));
  const isRequestList = Boolean(useMatch(MIS_SOLICITUDES_PATH));
  const isRequestDetail = Boolean(useMatch(DETALLE_SOLICITUD_PATH));
  const isProposalReview = Boolean(useMatch(REVISION_PROPUESTA_PATH));
  const isIncidenceList = Boolean(useMatch(INCIDENCIAS_PATH));
  const isIncidenceDetail = Boolean(useMatch(DETALLE_INCIDENCIA_PATH));
  const isMyRequests = isRequestList || isRequestDetail || isProposalReview;
  const isIncidenceArea = isIncidenceList || isIncidenceDetail;
  const isAnalystArea = isMyRequests || isIncidenceArea;
  const isProjectOverview = !isNewRequest && !isAnalystArea;
  const isAnalyst = session?.roles.some(({ rol }) => rol === "Analista") ?? false;
  const showProjectSelector = isProjectOverview && !isAnalyst;
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    void getProjects(isAnalyst)
      .then((result) => {
        if (!active) return;
        setProjects(result);
        setSelectedProjectId(result[0]?.id ?? "");
      })
      .catch((caught: unknown) => {
        if (!active) return;
        setError(
          caught instanceof Error
            ? caught.message
            : new ApiNetworkError().message,
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [isAnalyst]);

  const selectedProject = useMemo(
    () => projects.find((project) => project.id === selectedProjectId),
    [projects, selectedProjectId],
  );

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  return (
    <Box sx={{ minHeight: "100vh", bgcolor: "background.default" }}>
      <AppBar position="static" color="inherit" elevation={0}>
        <Toolbar sx={{ gap: 2, flexWrap: { xs: "wrap", lg: "nowrap" }, py: 1 }}>
          <Typography
            variant="h6"
            component="div"
            color="primary"
            fontWeight={700}
            sx={{ flexGrow: 1, minWidth: 180 }}
          >
            <MuiLink component={Link} to="/" color="inherit" underline="hover">
              ReqFlow IA
            </MuiLink>
            {selectedProject && !isAnalystArea && !(isAnalyst && isProjectOverview)
              ? ` | ${selectedProject.nombre}`
              : ""}
          </Typography>

          {!isAnalystArea && (loading ? (
            <CircularProgress size={24} aria-label="Cargando proyectos" />
          ) : showProjectSelector && projects.length > 0 ? (
            <FormControl size="small" sx={{ minWidth: { xs: "100%", sm: 220 }, order: { xs: 3, sm: 0 } }}>
              <InputLabel id="project-select-label">Proyecto</InputLabel>
              <Select
                labelId="project-select-label"
                id="project-select"
                value={selectedProjectId}
                label="Proyecto"
                onChange={(event) => setSelectedProjectId(event.target.value)}
              >
                {projects.map((project) => (
                  <MenuItem key={project.id} value={project.id}>
                    {project.nombre}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
          ) : showProjectSelector ? (
            <Typography color="text.secondary" sx={{ order: { xs: 3, sm: 0 } }}>
              Sin proyectos autorizados
            </Typography>
          ) : null)}

          {isAnalyst && (
            <Button
              component={Link}
              to="/"
              aria-current={isProjectOverview ? "page" : undefined}
              variant={isProjectOverview ? "outlined" : "text"}
              sx={{ flexShrink: 0 }}
            >
              Mis proyectos
            </Button>
          )}
          {!isNewRequest && (
            <Button component={Link} to={NUEVA_SOLICITUD_PATH} sx={{ flexShrink: 0 }}>
              Nueva solicitud
            </Button>
          )}
          {isAnalyst && (
            <Button
              component={Link}
              to={MIS_SOLICITUDES_PATH}
              aria-current={isRequestList ? "page" : undefined}
              variant={isMyRequests ? "outlined" : "text"}
              sx={{ flexShrink: 0 }}
            >
              Mis solicitudes
            </Button>
          )}
          {isAnalyst && (
            <Button
              component={Link}
              to={INCIDENCIAS_PATH}
              aria-current={isIncidenceArea ? "page" : undefined}
              variant={isIncidenceArea ? "outlined" : "text"}
              sx={{ flexShrink: 0 }}
            >
              Incidencias
            </Button>
          )}
          <Button color="inherit" onClick={handleLogout} sx={{ flexShrink: 0 }}>
            Cerrar sesión
          </Button>
        </Toolbar>
      </AppBar>

      <Container maxWidth="lg" sx={{ py: { xs: 4, sm: 7 } }}>
        {error && !isAnalystArea && <Alert severity="error" role="alert" sx={{ mb: 3 }}>{error}</Alert>}
        {isAnalystArea ? <Outlet /> : isNewRequest ? (
          !loading && !error && (
            <Outlet context={{ projects, selectedProjectId, setSelectedProjectId } satisfies ShellProjectContext} />
          )
        ) : !loading && !error && projects.length === 0 ? (
          <Paper variant="outlined" sx={{ p: { xs: 3, sm: 5 } }}>
            <Typography variant="h5" component="h1" gutterBottom>
              No tenés proyectos autorizados
            </Typography>
            <Typography color="text.secondary">
              Contactá al Administrador de tu organización si necesitás acceso a un proyecto.
            </Typography>
          </Paper>
        ) : isAnalyst ? (
          !error && !loading && (
            <>
              <Typography variant="h4" component="h1" sx={{ mb: 3 }}>
                Mis proyectos
              </Typography>
              <Box sx={{
                display: "grid",
                gridTemplateColumns: { xs: "1fr", sm: "repeat(2, 1fr)", md: "repeat(3, 1fr)" },
                gap: 3,
              }}>
                {projects.map(({ id, nombre, descripcion }) => (
                  <Card
                    key={id}
                    component="article"
                    variant="outlined"
                    sx={{ display: "flex", flexDirection: "column", minWidth: 0 }}
                  >
                    <CardContent sx={{ flexGrow: 1, overflowWrap: "anywhere" }}>
                      <Typography variant="h6" component="h2">
                        {nombre}
                      </Typography>
                      {descripcion && (
                        <Typography color="text.secondary" sx={{ mt: 1 }}>
                          {descripcion}
                        </Typography>
                      )}
                    </CardContent>
                    <CardActions>
                      <Button
                        component={Link}
                        to={{
                          pathname: MIS_SOLICITUDES_PATH,
                          search: new URLSearchParams({ [FILTRO_PROYECTO]: id }).toString(),
                        }}
                        aria-label={`Mis solicitudes de ${nombre}`}
                      >
                        Mis solicitudes
                      </Button>
                    </CardActions>
                  </Card>
                ))}
              </Box>
            </>
          )
        ) : (
          !error && !loading && (
            <Paper variant="outlined" sx={{ p: { xs: 3, sm: 5 } }}>
              <Typography variant="overline" color="primary">
                Espacio de trabajo
              </Typography>
              <Typography variant="h4" component="h1" gutterBottom>
                {selectedProject ? selectedProject.nombre : "Cargando proyectos"}
              </Typography>
              <Typography color="text.secondary">
                El espacio del proyecto aparecerá aquí.
              </Typography>
            </Paper>
          )
        )}
      </Container>
    </Box>
  );
}
