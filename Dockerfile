FROM node:24-bookworm-slim AS frontend
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS fixtures
WORKDIR /app
COPY scripts/catalogue.py scripts/
RUN python scripts/catalogue.py

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 COOKIE_SECURE=true
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt && python -m pip check
COPY backend/app backend/app
COPY genie genie
COPY scripts/catalogue.py scripts/start.sh scripts/
COPY --from=fixtures /app/.catalogue .catalogue
COPY --from=frontend /web/dist frontend/dist
USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["bash", "scripts/start.sh"]
