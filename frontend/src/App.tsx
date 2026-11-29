import { AppBar, Box, Container, Paper, Toolbar, Typography } from "@mui/material";

export default function App() {
  return (
    <Box sx={{ minHeight: "100vh", bgcolor: "background.default" }}>
      <AppBar position="static" color="inherit" elevation={0}>
        <Toolbar>
          <Typography variant="h6" component="span" color="primary" fontWeight={700}>
            ReqFlow IA
          </Typography>
        </Toolbar>
      </AppBar>
      <Container maxWidth="md" sx={{ py: 8 }}>
        <Paper variant="outlined" sx={{ p: { xs: 3, sm: 5 } }}>
          <Typography variant="overline" color="primary">
            Entorno inicial
          </Typography>
          <Typography variant="h4" component="h1" gutterBottom>
            Base del proyecto lista
          </Typography>
          <Typography color="text.secondary">
            La aplicación web de ReqFlow IA está preparada para iniciar el desarrollo del
            MVP del rol Analista.
          </Typography>
        </Paper>
      </Container>
    </Box>
  );
}
