FROM python:3.12-slim AS api
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home truthfit
COPY apps/api/ apps/api/
COPY apps/web/lib/stages.json apps/web/lib/stages.json
COPY source/ source/
COPY scripts/ scripts/
COPY alembic/ alembic/
COPY alembic.ini .
RUN mkdir -p .truthfit && chown truthfit .truthfit
USER truthfit
EXPOSE 8000
CMD ["python","-m","uvicorn","apps.api.app.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]

FROM node:24-bookworm-slim AS web
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY apps/web/package*.json ./
COPY apps/web/scripts/ scripts/
RUN npm ci --no-audit --no-fund
COPY apps/web/ ./
ARG NEXT_PUBLIC_TRUTHFIT_API_URL
ARG NEXT_PUBLIC_SUPABASE_URL
ARG NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
ARG NEXT_PUBLIC_HCAPTCHA_SITE_KEY
RUN npm run build && chown -R node:node .next
USER node
EXPOSE 3000
CMD ["npm","run","start"]
