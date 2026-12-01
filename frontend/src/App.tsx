import { Alert } from "@mui/material";
import { Navigate, Outlet, Route, Routes, useLocation } from "react-router";

import { AuthProvider, useAuth } from "./auth/AuthContext";
import { safeInternalRedirect } from "./auth/navigation";
import { AuthenticatedShell } from "./components/AuthenticatedShell";
import { LoadingScreen } from "./components/LoadingScreen";
import { LoginPage } from "./pages/LoginPage";
import { MisSolicitudesPage } from "./pages/MisSolicitudesPage";
import { NuevaSolicitudPage } from "./pages/NuevaSolicitudPage";
import { SolicitudDetallePage } from "./pages/SolicitudDetallePage";
import { TemporaryPasswordPage } from "./pages/TemporaryPasswordPage";
import {
  DETALLE_SOLICITUD_PATH, MIS_SOLICITUDES_PATH, NUEVA_SOLICITUD_PATH,
} from "./solicitudes/contrato";

function AppRoutes() {
  const { status } = useAuth();
  const location = useLocation();

  if (status === "loading") return <LoadingScreen />;

  if (status === "anonymous") {
    return (
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route
          path="*"
          element={<Navigate to="/login" replace state={{ from: location }} />}
        />
      </Routes>
    );
  }

  if (status === "passwordChangeRequired") {
    return (
      <Routes>
        <Route path="/cambiar-password" element={<TemporaryPasswordPage />} />
        <Route path="*" element={<Navigate to="/cambiar-password" replace />} />
      </Routes>
    );
  }

  return (
    <Routes>
      <Route path="/login" element={<AuthenticatedLoginRedirect />} />
      <Route path="/cambiar-password" element={<Navigate to="/" replace />} />
      <Route element={<AuthenticatedShell />}>
        <Route path={NUEVA_SOLICITUD_PATH} element={<NuevaSolicitudPage />} />
        <Route element={<RequireAnalista />}>
          <Route path={MIS_SOLICITUDES_PATH} element={<MisSolicitudesPage />} />
          <Route path={DETALLE_SOLICITUD_PATH} element={<SolicitudDetallePage />} />
        </Route>
        <Route path="*" element={null} />
      </Route>
    </Routes>
  );
}

function RequireAnalista() {
  const { session } = useAuth();
  return session?.roles.some(({ rol }) => rol === "Analista")
    ? <Outlet />
    : <Alert severity="error">Solo un Analista puede consultar sus solicitudes.</Alert>;
}

function AuthenticatedLoginRedirect() {
  const location = useLocation();
  const state = location.state as { from?: unknown } | null;
  return <Navigate to={safeInternalRedirect(state?.from)} replace />;
}

export default function App() {
  return (
    <AuthProvider>
      <AppRoutes />
    </AuthProvider>
  );
}
