from pathlib import Path

from fastapi import Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.main import app, http_error_handler

frontend = Path(__file__).resolve().parents[1] / "frontend"
app.mount("/assets", StaticFiles(directory=frontend / "assets"), name="frontend-assets")


@app.exception_handler(StarletteHTTPException)
async def serve_frontend_on_404(request: Request, exc: StarletteHTTPException):
    prefix = request.url.path.split("/", 2)[1]
    if (
        exc.status_code == 404
        and request.method in {"GET", "HEAD"}
        and prefix not in {"api", "assets", "docs", "health", "openapi.json", "redoc"}
    ):
        return FileResponse(frontend / "index.html", headers={"Cache-Control": "no-cache"})
    return await http_error_handler(request, exc)
