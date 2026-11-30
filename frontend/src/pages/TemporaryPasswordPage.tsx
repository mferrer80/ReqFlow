import { useEffect, useRef, useState, type FormEvent } from "react";
import { Alert, Box, Button, Stack, TextField, Typography } from "@mui/material";
import { useNavigate } from "react-router";

import { AuthFrame } from "../components/AuthFrame";
import { useAuth } from "../auth/AuthContext";
import { ApiError, ApiNetworkError } from "../auth/api";

export function TemporaryPasswordPage() {
  const { changePassword, logout } = useAuth();
  const navigate = useNavigate();
  const [newPassword, setNewPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const errorRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (error) errorRef.current?.focus();
  }, [error]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    if (newPassword !== confirmation) {
      setError("Las contraseñas no coinciden.");
      setNewPassword("");
      setConfirmation("");
      return;
    }

    setSubmitting(true);
    try {
      await changePassword(newPassword, confirmation);
      navigate("/", { replace: true });
    } catch (caught) {
      if (caught instanceof ApiError) {
        setError(caught.message);
      } else if (caught instanceof ApiNetworkError) {
        setError(caught.message);
      } else {
        setError("No se pudo completar la solicitud.");
      }
      setNewPassword("");
      setConfirmation("");
    } finally {
      setSubmitting(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  return (
    <AuthFrame>
      <Typography component="h1" variant="h4" sx={{ mt: 3, mb: 1 }}>
        Cambiar contraseña
      </Typography>
      <Typography color="text.secondary" sx={{ mb: 3 }}>
        Para continuar, elegí una nueva contraseña.
      </Typography>

      <Box component="form" onSubmit={handleSubmit} noValidate>
        <Stack spacing={2.5}>
          {error && (
            <Alert
              id="password-change-error"
              severity="error"
              role="alert"
              tabIndex={-1}
              ref={errorRef}
            >
              {error}
            </Alert>
          )}
          <TextField
            id="new-password"
            label="Nueva contraseña"
            type="password"
            autoComplete="new-password"
            required
            fullWidth
            value={newPassword}
            onChange={(event) => setNewPassword(event.target.value)}
            inputProps={{
              "aria-describedby": error ? "password-change-error" : undefined,
              "aria-invalid": Boolean(error),
            }}
          />
          <TextField
            id="new-password-confirmation"
            label="Repetir contraseña"
            type="password"
            autoComplete="new-password"
            required
            fullWidth
            value={confirmation}
            onChange={(event) => setConfirmation(event.target.value)}
            inputProps={{
              "aria-describedby": error ? "password-change-error" : undefined,
              "aria-invalid": Boolean(error),
            }}
          />
          <Button
            type="submit"
            variant="contained"
            size="large"
            fullWidth
            disabled={submitting}
          >
            {submitting ? "Guardando…" : "Cambiar contraseña"}
          </Button>
          <Button type="button" color="inherit" onClick={handleLogout}>
            Cerrar sesión
          </Button>
        </Stack>
      </Box>
    </AuthFrame>
  );
}
