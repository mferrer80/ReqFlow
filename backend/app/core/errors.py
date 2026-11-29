from __future__ import annotations

from typing import Any


class APIError(Exception):
    def __init__(
        self,
        status_code: int,
        codigo: str,
        mensaje: str,
        *,
        extra: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.status_code = status_code
        self.codigo = codigo
        self.mensaje = mensaje
        self.extra = extra or {}
        self.headers = headers or {}
        super().__init__(mensaje)

    def body(self) -> dict[str, Any]:
        return {"codigo": self.codigo, "mensaje": self.mensaje, **self.extra}
