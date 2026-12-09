import { Box, CircularProgress, Typography } from "@mui/material";

export function LoadingScreen() {
  return (
    <Box
      role="status"
      aria-live="polite"
      sx={{
        minHeight: "100vh",
        display: "flex",
        flexDirection: "column",
        gap: 2,
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      <CircularProgress aria-label="Cargando sesión" />
      <Typography color="text.secondary">Verificando tu sesión…</Typography>
    </Box>
  );
}
