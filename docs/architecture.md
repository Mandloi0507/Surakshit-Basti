# System Architecture — Surakshit Basti

## High-Level Application Stack

```text
React 19 + TypeScript + MapLibre GL JS
                  |
                  v  (/api/v1 via Vite proxy or Nginx)
          FastAPI REST API
     (routers, Pydantic schemas, security, jobs)
                  |
                  v
    Service & GIS Processing Layers
(real_gis_service, osm_extract_service, real_relocation_service,
 assignment_service, scenario_service, hazard/routing/capacity engines)
                  |
                  v
        PostgreSQL 17 + PostGIS 3.6
  (GiST spatial indexes + composite B-tree indexes)
```

## Data Ingestion & Hazard Assessment Pipeline

```text
Copernicus DEM GLO-30 (30m GeoTIFFs) ──┐
ESA WorldCover 2021 (10m GeoTIFFs) ───┼──▶ real_gis_service.py (110m terrain derivatives:
Geofabrik OSM PBF (roads/places/health)┘    slope, aspect, curvature, D8 flow, TWI, HAND)
                                                │
                                                ▼
                                    Wayanad Boundary Clipping (1,919 cells)
                                                │
                                                ▼
                                    hazard_engine.py (Landslide + Flood + Flash Flood)
                                                │
                                                ▼
                     PostGIS (`cells`, `datasets`, `ingestion_runs`)
                                                │
           ┌────────────────────────────────────┴────────────────────────────────────┐
           ▼                                                                         ▼
  Real-Data Assessment Mode                                              Demo Solver Mode
  - 242 OSM settlements (partial vuln)                                   - 10 DEMO_SYNTHETIC habitations
  - 10 GIS-screened candidates (unverified)                              - 8 DEMO_SYNTHETIC sites
  - Never assigns to unverified sites                                    - Greedy / OR-Tools CP-SAT + What-If
```

## Key Design Decisions

- **Pure Decision Engines:** Core math (`hazard_engine.py`, `vulnerability_engine.py`, `urgency_engine.py`, `capacity_engine.py`, `routing_engine.py`, `assignment_engine.py`) is decoupled from SQLAlchemy and FastAPI for deterministic unit testing.
- **Scenario Isolation:** Hypothetical scenarios store computed habitation scores, site capacities, and assignments in `Scenario.weight_overrides_json["_snapshot"]` without mutating baseline `habitations` or `sites` rows.
- **In-Process Caching & Background Jobs:** `get_cached_road_graph` caches the 177,541-node OSM NetworkX graph with a `threading.Lock`, and `/api/v1/jobs` tracks async `BackgroundTasks` without external Redis/Celery dependencies.
