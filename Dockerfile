FROM node:22-alpine AS frontend-build

WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN VITE_API_BASE_URL= npm run build

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PASSWORD_MIN_LENGTH=12 \
    SESSION_IDLE_MINUTES=30 \
    SESSION_ABSOLUTE_HOURS=8 \
    LOGIN_IP_LIMIT_PER_MIN=10 \
    LOGIN_FALLOS_VENTANA_MIN=15 \
    PASSWORD_TEMPORAL_TTL_HORAS=1 \
    SESSION_COOKIE_SECURE=true

WORKDIR /app
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app/ ./app/
COPY backend/alembic.ini ./
COPY backend/migrations/ ./migrations/
COPY --from=frontend-build /build/dist/ ./frontend/

EXPOSE 10000
CMD ["sh", "-c", "export ALLOWED_ORIGINS=\"${ALLOWED_ORIGINS:-${RENDER_EXTERNAL_URL:-}}\"; exec uvicorn app.demo:app --host 0.0.0.0 --port \"${PORT:-10000}\" --workers 1 --no-proxy-headers"]
