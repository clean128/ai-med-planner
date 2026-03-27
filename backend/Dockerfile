# Stage 1: Build React frontend
FROM node:20-slim AS frontend-builder

WORKDIR /frontend

# Copy frontend package files
COPY frontend/package*.json ./

# Install dependencies
RUN npm install --legacy-peer-deps

# Copy frontend source
COPY frontend/ .

# Build production bundle (use npx to ensure craco is found)
RUN npx craco build

# Stage 2: Python backend with frontend static files
FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend code
COPY backend/ .

# Copy built frontend to static directory
COPY --from=frontend-builder /frontend/build ./static

# Expose port
EXPOSE 8080

# Use $PORT (Railway assigns 8080) - healthcheck requires this
CMD uvicorn _server_core:app --host 0.0.0.0 --port ${PORT:-8080}
