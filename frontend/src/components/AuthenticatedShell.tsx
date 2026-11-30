import { useEffect, useMemo, useState } from "react";
import {
  Alert,
  AppBar,
  Box,
  Button,
  CircularProgress,
  Container,
  FormControl,
  InputLabel,
  MenuItem,
  Paper,
  Select,
  Toolbar,
  Typography,
} from "@mui/material";
import { Link, Outlet, useMatch, useNavigate } from "react-router";

import { useAuth } from "../auth/AuthContext";
import { ApiNetworkError, getProjects, type Project } from "../auth/api";
import { NUEVA_SOLICITUD_PATH } from "../solicitudes/contrato";

export interface ShellProjectContext {
  projects: Project[];
  selectedProjectId: string;
  setSelectedProjectId: (id: string) => void;
}

export function AuthenticatedShell() {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const isNewRequest = Boolean(useMatch(NUEVA_SOLICITUD_PATH));
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    void getProjects()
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
  }, []);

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
        <Toolbar sx={{ gap: 2, flexWrap: { xs: "wrap", sm: "nowrap" }, py: 1 }}>
          <Typography
            variant="h6"
            component="div"
            color="primary"
            fontWeight={700}
            sx={{ flexGrow: 1, minWidth: 180 }}
          >
            ReqFlow IA{selectedProject ? ` | ${selectedProject.nombre}` : ""}
          </Typography>

          {loading ? (
            <CircularProgress size={24} aria-label="Cargando proyectos" />
          ) : !isNewRequest && projects.length > 0 ? (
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
          ) : !isNewRequest ? (
            <Typography color="text.secondary" sx={{ order: { xs: 3, sm: 0 } }}>
              Sin proyectos autorizados
            </Typography>
          ) : null}

          {!isNewRequest && (
            <Button component={Link} to={NUEVA_SOLICITUD_PATH} sx={{ flexShrink: 0 }}>
              Nueva solicitud
            </Button>
          )}
          <Button color="inherit" onClick={handleLogout} sx={{ flexShrink: 0 }}>
            Cerrar sesión
          </Button>
        </Toolbar>
      </AppBar>

      <Container maxWidth="lg" sx={{ py: { xs: 4, sm: 7 } }}>
        {error && <Alert severity="error" role="alert" sx={{ mb: 3 }}>{error}</Alert>}
        {isNewRequest ? (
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
