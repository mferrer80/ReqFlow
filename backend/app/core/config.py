from __future__ import annotations

import ipaddress
import os
from dataclasses import dataclass, field
from ipaddress import IPv4Network, IPv6Network
from urllib.parse import urlsplit


DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"


def _required(name: str) -> str:
    value = os.getenv(name)
    if value is None or not value.strip():
        raise RuntimeError(f"Falta configurar la variable de entorno {name}.")
    return value.strip()


def _integer(name: str, minimum: int = 1) -> int:
    try:
        value = int(_required(name))
    except ValueError as exc:
        raise RuntimeError(f"{name} debe ser un entero.") from exc
    if value < minimum:
        raise RuntimeError(f"{name} debe ser mayor o igual a {minimum}.")
    return value


def normalize_origin(value: str) -> str:
    parsed = urlsplit(value.strip())
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise RuntimeError(f"Origen inválido en ALLOWED_ORIGINS: {value!r}.")

    host = parsed.hostname.lower()
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    port = parsed.port
    default_port = (parsed.scheme == "http" and port == 80) or (
        parsed.scheme == "https" and port == 443
    )
    authority = host if port is None or default_port else f"{host}:{port}"
    return f"{parsed.scheme.lower()}://{authority}"


@dataclass(frozen=True)
class Settings:
    password_min_length: int
    session_idle_minutes: int
    session_absolute_hours: int
    login_ip_limit_per_min: int
    login_failures_window_minutes: int
    password_temporary_ttl_hours: int
    allowed_origins: tuple[str, ...]
    trusted_proxies: tuple[IPv4Network | IPv6Network, ...]
    session_cookie_secure: bool
    session_cookie_name: str = "reqflow_session"
    groq_api_key: str | None = field(default=None, repr=False)
    groq_model: str = DEFAULT_GROQ_MODEL
    groq_enabled: bool = False

    @classmethod
    def from_env(cls) -> Settings:
        origins_value = _required("ALLOWED_ORIGINS")
        if "*" in origins_value:
            raise RuntimeError("ALLOWED_ORIGINS no admite el comodín '*'.")
        origins = tuple(
            dict.fromkeys(
                normalize_origin(origin)
                for origin in origins_value.split(",")
                if origin.strip()
            )
        )
        if not origins:
            raise RuntimeError("ALLOWED_ORIGINS debe incluir al menos un origen.")

        trusted_proxy_values = os.getenv("TRUSTED_PROXIES", "")
        try:
            trusted_proxies = tuple(
                ipaddress.ip_network(value.strip(), strict=False)
                for value in trusted_proxy_values.split(",")
                if value.strip()
            )
        except ValueError as exc:
            raise RuntimeError("TRUSTED_PROXIES contiene una red IP inválida.") from exc

        secure_value = _required("SESSION_COOKIE_SECURE").lower()
        if secure_value not in {"true", "false"}:
            raise RuntimeError("SESSION_COOKIE_SECURE debe ser true o false.")

        groq_enabled = os.getenv("GROQ_ENABLED", "false").strip().lower()
        if groq_enabled not in {"true", "false"}:
            raise RuntimeError("GROQ_ENABLED debe ser true o false.")

        return cls(
            password_min_length=_integer("PASSWORD_MIN_LENGTH"),
            session_idle_minutes=_integer("SESSION_IDLE_MINUTES"),
            session_absolute_hours=_integer("SESSION_ABSOLUTE_HOURS"),
            login_ip_limit_per_min=_integer("LOGIN_IP_LIMIT_PER_MIN"),
            login_failures_window_minutes=_integer("LOGIN_FALLOS_VENTANA_MIN"),
            # A propósito no tiene default: el equipo debe decidir el vencimiento.
            password_temporary_ttl_hours=_integer("PASSWORD_TEMPORAL_TTL_HORAS"),
            allowed_origins=origins,
            trusted_proxies=trusted_proxies,
            session_cookie_secure=secure_value == "true",
            groq_api_key=os.getenv("GROQ_API_KEY", "").strip() or None,
            groq_model=os.getenv("GROQ_MODEL", "").strip() or DEFAULT_GROQ_MODEL,
            groq_enabled=groq_enabled == "true",
        )


settings = Settings.from_env()
