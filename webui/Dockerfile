# ── Stage 1: Build frontend ─────────────────────────────────────────
FROM node:20-slim AS frontend-builder

WORKDIR /frontend

# The project uses pnpm (pnpm-lock.yaml + packageManager field). Using npm
# here intermittently fails to install rollup's Linux native binary, breaking
# `vite build`. Enable pnpm via corepack and install from the lockfile.
RUN corepack enable
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --registry=https://registry.npmmirror.com

# Copy frontend source and build
COPY frontend/ ./
RUN pnpm build

# ── Stage 2: Python backend ─────────────────────────────────────────
FROM python:3.11-slim

WORKDIR /app

# Install backend dependencies
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend source
COPY backend/ .

# Copy built frontend into static directory (served by FastAPI)
COPY --from=frontend-builder /frontend/dist ./static

# Ensure data directory exists for SQLite
RUN mkdir -p data

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
