import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  Alert,
  Box,
  Button,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { AuthFrame } from "../components/AuthFrame";
import { useAuth } from "../auth/AuthContext";
import { ApiError, ApiNetworkError } from "../auth/api";

export function LoginPage() {
  const { login, notice, clearNotice } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [waitUntil, setWaitUntil] = useState<number | null>(null);
  const [remainingSeconds, setRemainingSeconds] = useState(0);
  const [waitAnnouncement, setWaitAnnouncement] = useState("");
  const errorRef = useRef<HTMLDivElement>(null);
  const initialNoticeHandled = useRef(false);

  useEffect(() => {
    if (notice && !initialNoticeHandled.current) {
      initialNoticeHandled.current = true;
      setError(notice);
      clearNotice();
    }
  }, [notice, clearNotice]);

  useEffect(() => {
    if (error) errorRef.current?.focus();
  }, [error]);

  useEffect(() => {
    if (waitUntil === null) return undefined;
    const updateCountdown = () => {
      const next = Math.max(0, Math.ceil((waitUntil - Date.now()) / 1000));
      setRemainingSeconds(next);
      if (next === 0) {
        setWaitUntil(null);
        setWaitAnnouncement("Ya podés volver a intentar.");
      }
    };
    updateCountdown();
    const timer = window.setInterval(updateCountdown, 250);
    return () => window.clearInterval(timer);
  }, [waitUntil]);

  const startWait = (seconds: number | undefined) => {
    const duration = Math.max(1, seconds ?? 1);
    setRemainingSeconds(duration);
    setWaitUntil(Date.now() + duration * 1000);
    setWaitAnnouncement("La espera comenzó. El botón se habilitará al finalizar.");
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submitting || remainingSeconds > 0) return;
    setSubmitting(true);
    setError(null);
    clearNotice();
    try {
      await login(email.trim(), password);
    } catch (caught) {
      setPassword("");
      if (caught instanceof ApiError) {
        setError(caught.message);
        if (caught.status === 429) startWait(caught.retryAfterSeconds);
      } else if (caught instanceof ApiNetworkError) {
        setError(caught.message);
      } else {
        setError("No se pudo completar la solicitud.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthFrame>
      <Typography component="h1" variant="h4" sx={{ mt: 3, mb: 1 }}>
        Iniciar sesión
      </Typography>
      <Typography color="text.secondary" sx={{ mb: 3 }}>
        Ingresá con tu cuenta de ReqFlow IA.
      </Typography>

      <Box component="form" onSubmit={handleSubmit} noValidate>
        <Stack spacing={2.5}>
          {error && (
            <Alert
              id="login-error"
              severity="error"
              role="alert"
              tabIndex={-1}
              ref={errorRef}
            >
              {error}
            </Alert>
          )}
          <TextField
            id="login-email"
            label="Email"
            type="email"
            autoComplete="username"
            required
            fullWidth
            autoFocus
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            inputProps={{
              "aria-describedby": error ? "login-error" : undefined,
              "aria-invalid": Boolean(error),
            }}
          />
          <TextField
            id="login-password"
            label="Contraseña"
            type="password"
            autoComplete="current-password"
            required
            fullWidth
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            inputProps={{
              "aria-describedby": error ? "login-error" : undefined,
              "aria-invalid": Boolean(error),
            }}
          />
          {remainingSeconds > 0 && (
            <Typography color="text.secondary" aria-live="off">
              Reintentá en {remainingSeconds} s.
            </Typography>
          )}
          <Box
            role="status"
            aria-label="Estado de la espera"
            aria-live="polite"
            aria-atomic="true"
            sx={{ position: "absolute", width: 1, height: 1, p: 0, m: -1, overflow: "hidden", clip: "rect(0, 0, 0, 0)", whiteSpace: "nowrap", border: 0 }}
          >
            {waitAnnouncement}
          </Box>
          <Button
            type="submit"
            variant="contained"
            size="large"
            fullWidth
            disabled={submitting || remainingSeconds > 0}
          >
            {submitting ? "Ingresando…" : "Iniciar sesión"}
          </Button>
        </Stack>
      </Box>

      <Typography variant="body2" color="text.secondary" sx={{ mt: 3 }}>
        Contactá al Administrador de tu organización para restablecer la contraseña.
      </Typography>
    </AuthFrame>
  );
}
