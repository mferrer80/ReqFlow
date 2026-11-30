import { Navigate, Route, Routes, useLocation } from "react-router";

import { AuthProvider, useAuth } from "./auth/AuthContext";
import { safeInternalRedirect } from "./auth/navigation";
import { AuthenticatedShell } from "./components/AuthenticatedShell";
import { LoadingScreen } from "./components/LoadingScreen";
import { LoginPage } from "./pages/LoginPage";
import { NuevaSolicitudPage } from "./pages/NuevaSolicitudPage";
import { TemporaryPasswordPage } from "./pages/TemporaryPasswordPage";
import { NUEVA_SOLICITUD_PATH } from "./solicitudes/contrato";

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
        <Route path="*" element={null} />
      </Route>
    </Routes>
  );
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
