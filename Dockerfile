# 1. build the React app
FROM node:22-slim AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# 2. Python API + worker, serving the built app
FROM python:3.13-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 DATA_ROOT=/data PORT=8000
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY --from=ui /ui/dist ./frontend/dist
EXPOSE 8000
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT}
