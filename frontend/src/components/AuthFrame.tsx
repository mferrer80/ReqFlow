import { Box, Container, Paper, Typography } from "@mui/material";
import type { ReactNode } from "react";

export function AuthFrame({ children }: { children: ReactNode }) {
  return (
    <Box
      sx={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        px: 2,
        py: { xs: 3, sm: 6 },
      }}
    >
      <Container maxWidth="sm" disableGutters>
        <Paper
          component="section"
          variant="outlined"
          sx={{
            width: "100%",
            maxWidth: 440,
            mx: "auto",
            p: { xs: 3, sm: 5 },
            borderColor: "divider",
            boxShadow: { xs: 1, sm: 2 },
          }}
        >
          <Typography variant="h6" component="p" color="primary" fontWeight={700}>
            ReqFlow IA
          </Typography>
          {children}
        </Paper>
      </Container>
    </Box>
  );
}
