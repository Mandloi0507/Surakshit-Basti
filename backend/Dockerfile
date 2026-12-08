FROM python:3.11-slim

WORKDIR /app

# System geospatial libraries for GDAL / Rasterio / GeoPandas / psycopg2
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libgdal-dev \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend /app/backend
COPY config /app/config
COPY scripts /app/scripts
COPY alembic.ini /app/alembic.ini
COPY data/metadata /app/data/metadata
COPY data/cache/rainfall /app/data/cache/rainfall
COPY data/cache/wayanad_boundary.geojson /app/data/cache/wayanad_boundary.geojson

ENV PYTHONPATH=/app
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
