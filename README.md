# Surakshit Basti — Disaster Relocation Intelligence Platform

**Surakshit Basti** is a full-stack GIS decision-support platform for proactive disaster-relocation planning, piloted for **Wayanad, Kerala**. It combines terrain-derived multi-hazard modelling, partial/complete vulnerability indexing, GIS candidate-site screening, carrying-capacity constraints, risk-aware road-network routing, and capacity-constrained optimization (Greedy & OR-Tools CP-SAT).

---

## Problem Statement

Disaster-prone districts often rely on reactive evacuation rather than proactive relocation planning. Authorities need to answer:
- Which settlements are exposed to landslide, flood, and flash-flood hazards?
- Which communities are most vulnerable, and where is demographic data missing?
- Which candidate relocation sites are outside hazard zones, and what resource limits their carrying capacity?
- What happens to priorities and assignments under extreme monsoon scenarios without corrupting baseline plans?

---

## Main Capabilities

- **Real GIS Terrain & Hazard Pipeline:** Processes Copernicus DEM GLO-30 (`30m`) and ESA WorldCover 2021 (`10m`) clipped to the Wayanad boundary (`1,919` cells: `469 Red`, `647 Amber`, `803 Green`).
- **Real OSM Infrastructure & Settlements:** Extracts `10,221` road segments (`177,541` graph nodes), `7,138` waterways, `116` health facilities, and `242` OSM settlements from Geofabrik PBF.
- **Data-Honest Vulnerability & Population Provenance:** Separates `OFFICIAL_CENSUS`, `OSM_TAG`, and `UNAVAILABLE` population; missing vulnerability indicators are never silently converted to zero (`quality_status: "partial"` / `"unavailable"`).
- **GIS Candidate Screening & Capacity Constraints:** Enforces $C_j = \min(C_{\text{land}}, C_{\text{water}}, C_{\text{sanitation}}, C_{\text{road}}, C_{\text{services}})$ and explicitly flags unverified resources (`capacity_status: "unverified"`).
- **Risk-Aware Road-Network Routing:** Computes shortest paths excluding disrupted corridors (`NetworkX`) and measures non-overlapping Red/Amber/Green route exposure in `EPSG:32643`.
- **Scenario Isolation & Async Jobs:** Runs what-if scenarios in isolated snapshots (`Scenario.weight_overrides_json["_snapshot"]`) and supports async execution via `/api/v1/jobs`.

---

## Technology Stack

- **Backend:** Python 3.11, FastAPI, SQLAlchemy 2.1, GeoAlchemy2, Alembic, Pydantic v2, OR-Tools, NetworkX, GeoPandas, Rasterio
- **Database:** PostgreSQL 17 + PostGIS 3.6 (GiST spatial + composite B-tree indexes)
- **Frontend:** React 19, TypeScript, Vite, MapLibre GL JS, Axios, Lucide
- **DevOps & QA:** Docker, Docker Compose, Nginx, GitHub Actions CI, Pytest (64 tests), Playwright E2E (3 specs), `oxlint`

---

## System Architecture

```text
React + MapLibre
       |
       v  (/api/v1 via Vite proxy / Nginx)
FastAPI REST API
       |
       v
Service and GIS layers
       |
       v
PostgreSQL + PostGIS
```

Detailed diagrams and module documentation:
- [Architecture Overview](docs/architecture.md)
- [Database Schema & PostGIS Indexes](docs/database-schema.md)
- [API Reference](docs/api-reference.md)
- [GIS Methodology & Validation](docs/gis-methodology.md)
- [Data Sources & Provenance](docs/data-provenance.md)
- [Performance & Benchmarks](docs/performance.md)

---

## Application Screenshots

| Risk Map (Real OSM + GIS Mode) | Overview Dashboard |
|---|---|
| ![Risk Map](docs/screenshots/risk-map.png) | ![Overview](docs/screenshots/overview.png) |

| Priority Habitations | Relocation & Carrying Capacity |
|---|---|
| ![Priority Habitations](docs/screenshots/priority-habitations.png) | ![Capacity](docs/screenshots/relocation-capacity.png) |

| Scenario Simulator | Data & Sources |
|---|---|
| ![Scenario Simulator](docs/screenshots/scenario-simulator.png) | ![Data and Sources](docs/screenshots/data-sources.png) |

---

## Data Provenance Summary

| Layer | Provenance | Details |
|---|---|---|
| Copernicus DEM GLO-30 & ESA WorldCover 2021 | `CACHED` / `MODELLED` | Real rasters downloaded & processed into `1,919` Wayanad PostGIS cells |
| OSM Roads, Waterways, Health, Settlements | `CACHED` | Real Geofabrik PBF extract (`10,221` roads, `242` settlements, `116` health) |
| NASA GPM IMERG NRT | `CACHED` | Cached 24h snapshot (`45.2 mm` mean); live HDF5 stream not implemented |
| Census Village Demographics & Field Site Surveys | `UNAVAILABLE` | `4/242` settlements have OSM population tags; `10` GIS candidates are unverified |
| Solver Optimization Records | `DEMO_SYNTHETIC` | `10` synthetic habitations & `8` synthetic sites isolated in **Demo Solver Mode** |

---

## Performance Benchmarks (Measured)

- **Road-Graph Cache (`177,541` nodes, `wayanad_roads.geojson`):**
  - Cold build: `2,992.3 ms`
  - Cached hit: `0.3560 ms` (**~8,405x faster**)
- **PostGIS `EXPLAIN ANALYZE`:**
  - Spatial envelope (`ST_Intersects`): `Bitmap Index Scan on idx_cells_geometry` (`8.393 ms`, 455 rows)
  - See [docs/performance.md](docs/performance.md) for methodology and limitations.

---

## Local Installation & Running

### 1. Environment Configuration
```powershell
copy .env.example .env
# Edit .env with your PostgreSQL/PostGIS credentials and optional ADMIN_API_KEY
```

### 2. Database Migrations & Backend
```powershell
backend\.venv\Scripts\alembic.exe upgrade head
backend\.venv\Scripts\uvicorn.exe backend.app.main:app --reload --port 8000
```
- Optional real GIS & OSM pipeline:
  ```powershell
  backend\.venv\Scripts\python.exe scripts/ingest_district.py --district wayanad
  backend\.venv\Scripts\python.exe scripts/extract_wayanad_osm.py
  backend\.venv\Scripts\python.exe scripts/process_wayanad_gis.py
  ```

### 3. Frontend
```powershell
cd frontend
npm install
npm run dev
```

### 4. Docker Compose
```bash
cp .env.example .env
docker compose up --build -d
```
*(Note: `docker compose config` is validated; container build/up requires a running Docker daemon.)*

---

## Testing

- **Backend Pytest (64 tests):**
  ```powershell
  backend\.venv\Scripts\python.exe -m pytest -v
  ```
- **Frontend Build, Lint & Playwright E2E:**
  ```powershell
  cd frontend
  npm run build
  npm run lint
  npm run test:e2e
  ```

---

## Known Limitations

1. **Pilot Scope Only:** Models Wayanad, Kerala (`config/districts/wayanad.yaml`); not nationwide coverage.
2. **Demographic & Field-Verification Gaps:** Official Census/SECC household tables and field-verified relocation-site capacities are `UNAVAILABLE`, so real-data settlements cannot be capacity-allocated without synthetic or official inputs.
3. **Rainfall Snapshot:** NASA GPM IMERG uses a cached 24h JSON snapshot rather than live HDF5 granule streaming.
4. **In-Memory Background Jobs:** `/api/v1/jobs` uses bounded in-process `BackgroundTasks` (`MAX_STORED_JOBS=200`) and does not persist across restarts.
