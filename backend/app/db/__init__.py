from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError


def parse_database_url(url: str) -> URL:
    """Accept the PostgreSQL URL copied from Neon with the installed driver."""
    try:
        parsed = make_url(url)
    except (ArgumentError, ValueError):
        raise RuntimeError("DATABASE_URL no tiene un formato válido.") from None
    if parsed.drivername == "postgresql":
        return parsed.set(drivername="postgresql+psycopg")
    return parsed
