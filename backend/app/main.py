from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes.auth import router as auth_router
from app.api.routes.health import router as health_router
from app.api.routes.protected import router as protected_router
from app.auth.limiter import AddressRateLimiter, client_address
from app.core.clock import utc_now
from app.core.config import normalize_origin, settings
from app.core.errors import APIError

app = FastAPI(title="ReqFlow IA API")
app.state.login_limiter = AddressRateLimiter(settings.login_ip_limit_per_min)

@app.middleware("http")
async def enforce_csrf_origin(request: Request, call_next):
    if request.method == "POST" and request.url.path == "/api/auth/login":
        allowed, retry_after = request.app.state.login_limiter.consume(
            client_address(request), utc_now()
        )
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={
                    "codigo": "LIMITE_POR_DIRECCION",
                    "mensaje": "Usuario o contraseña incorrectos. Esperá antes de reintentar.",
                },
                headers={"Retry-After": str(retry_after)},
            )
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        source = request.headers.get("origin")
        if source is None:
            referer = request.headers.get("referer")
            if referer:
                parsed = urlsplit(referer)
                source = f"{parsed.scheme}://{parsed.netloc}"
        try:
            normalized = normalize_origin(source) if source else None
        except RuntimeError:
            normalized = None
        if normalized not in settings.allowed_origins:
            return JSONResponse(
                status_code=403,
                content={"codigo": "ORIGEN_NO_PERMITIDO", "mensaje": "El origen de la solicitud no está permitido."},
            )
    return await call_next(request)


# Register this after the function middleware so CORS wraps its early 403/429
# responses as well as normal route responses.
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.allowed_origins),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Idempotency-Key"],
    expose_headers=["Retry-After"],
)


@app.exception_handler(APIError)
async def api_error_handler(request: Request, exc: APIError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=exc.body(),
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"codigo": "SOLICITUD_INVALIDA", "mensaje": "El cuerpo de la solicitud no es válido."},
    )


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    messages = {404: "El recurso no existe.", 405: "El método no está permitido."}
    codes = {404: "NO_ENCONTRADO", 405: "METODO_NO_PERMITIDO"}
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "codigo": codes.get(exc.status_code, "ERROR_HTTP"),
            "mensaje": messages.get(exc.status_code, "No se pudo procesar la solicitud."),
        },
        headers=exc.headers,
    )


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
    # Deliberately avoid logging request data, credentials, or session tokens.
    return JSONResponse(
        status_code=500,
        content={"codigo": "ERROR_INTERNO", "mensaje": "Ocurrió un error interno."},
    )


app.include_router(health_router)
app.include_router(auth_router)
app.include_router(protected_router)
