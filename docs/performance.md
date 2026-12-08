# Performance Benchmarks & Database Query Analysis

## 1. Road Graph Caching Benchmark

- **Dataset:** `data/cache/osm/wayanad_roads.geojson` (`10,221` road segments → `177,541` NetworkX graph nodes, `179,763` edges).
- **Environment:** Local Windows 11 host, Python 3.11.9 (`backend/.venv`).
- **Methodology:** Measured `get_cached_road_graph('wayanad', path)` using `time.perf_counter()` after `clear_road_graph_cache()` (cold build) vs. immediate second call (cached hit).
- **Measured Results:**
  - **Cold graph build:** `2,992.3 ms`
  - **Cached retrieval:** `0.3560 ms` (`g1 is g2`, ~`8,405x` faster)
- **Cache Invalidation & Concurrency:** Keyed by `(district_id, file_mtime)` under a `threading.Lock()` (`_ROAD_GRAPH_LOCK`). Modifying a district's GeoJSON invalidates only that district's entry; other districts remain cached.
- **Limitations:** Single-process in-memory cache measured on a warm local filesystem; multi-worker deployments (`uvicorn --workers N`) maintain one cache per worker process.

## 2. PostgreSQL / PostGIS `EXPLAIN ANALYZE` Observations

Executed directly against PostgreSQL 17 + PostGIS 3.6 (`1,919` cells, `10` habitations):

- **Spatial Envelope Query on `cells`:**
  ```sql
  SELECT id, hazard_class FROM cells
  WHERE district_id = 'wayanad'
    AND ST_Intersects(geometry, ST_MakeEnvelope(76.0, 11.5, 76.2, 11.7, 4326));
  ```
  - **Plan:** `Bitmap Index Scan on idx_cells_geometry` (GiST) → `Bitmap Heap Scan on cells` (455 rows returned).
  - **Execution Time:** `8.393 ms`.

- **District + Hazard Class Filter on `cells`:**
  ```sql
  SELECT id, hazard_class, combined_hazard, ST_AsGeoJSON(geometry)
  FROM cells WHERE district_id = 'wayanad' AND hazard_class = 'Red' LIMIT 500;
  ```
  - **Plan:** `Seq Scan on cells` (469 rows returned; planner prefers sequential scan at 24.4% selectivity on 1,919 rows).
  - **Execution Time:** `1.086 ms`. Composite index `ix_cells_district_hazard_class` (`d4e8b12a9c01`) is in place for multi-district scale.

- **District + Urgency Sort on `habitations`:**
  - **Plan:** `Sort` + `Seq Scan on habitations` (10 rows).
  - **Execution Time:** `0.080 ms`.
