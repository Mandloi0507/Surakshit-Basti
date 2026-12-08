# API Reference (`/api/v1`)

Interactive OpenAPI/Swagger documentation is served at `/docs` when the backend is running.

## Health & System Status

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Liveness check (`{"status": "healthy"}`) |
| `GET` | `/health/db` | PostgreSQL + PostGIS connectivity & version check |
| `GET` | `/api/v1/status` | System status, active district config, and truthful dataset provenance (`CACHED`/`UNAVAILABLE`) |
| `GET` | `/api/v1/districts/{district_id}` | District metadata, official boundary GeoJSON, thresholds, weights, and historical events |

## Geospatial & Hazard Layers

| Method | Path | Query Params | Description |
|---|---|---|---|
| `GET` | `/api/v1/cells` | `district_id`, `hazard_class`, `rainfall_multiplier`, `limit`, `offset` | Paginated GeoJSON `FeatureCollection` of 1,919 Wayanad hazard cells with dynamic recalculation |
| `GET` | `/api/v1/roads` | `district_id`, `status`, `limit` | Real extracted OSM road segments (`osm_pbf_extract`) or `curated_fallback` |
| `GET` | `/api/v1/roads/health-facilities` | `district_id` | 116 extracted OSM healthcare facilities (`CACHED`) |

## Habitations & Real-Data Assessment

| Method | Path | Query Params | Description |
|---|---|---|---|
| `GET` | `/api/v1/habitations` | `district_id`, `bucket`, `scenario_id` | Demo habitations GeoJSON (overlays isolated scenario snapshot when `scenario_id` is passed) |
| `GET` | `/api/v1/habitations/priority-table` | `district_id`, `scenario_id` | Priority-sorted habitations with 0–100 `risk_rating` and urgency breakdown |
| `GET` | `/api/v1/habitations/real-settlements` | `district_id` | 242 real OSM settlements joined to hazard cells, health distance, and population/vulnerability provenance |
| `GET` | `/api/v1/habitations/real-assessment` | `district_id` | Explainable real-data relocation assessment (`ASSESSMENT_COMPLETE`, `PARTIAL_DATA`, `INSUFFICIENT_DATA`, `NOT_ASSESSABLE`) |

## Relocation Sites & Carrying Capacity

| Method | Path | Query Params | Description |
|---|---|---|---|
| `GET` | `/api/v1/sites` | `district_id`, `tier`, `scenario_id` | Demo sites GeoJSON with `verification_status` and `is_verified` |
| `GET` | `/api/v1/sites/gis-candidates` | `district_id`, `limit` | Top 10 GIS-screened candidate locations from real PostGIS cells (`capacity_status: "unverified"`) |

## Scenarios, Assignments & Background Jobs

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/scenarios` | Paginated list of evaluated scenarios (`limit`, `offset`) |
| `POST` | `/api/v1/scenarios/run` | Execute what-if scenario (`greedy` or `ilp_ortools`) using isolated snapshots |
| `GET` | `/api/v1/scenarios/{id}/compare/{other_id}` | Side-by-side baseline vs. scenario comparison and assignment shifts |
| `GET` | `/api/v1/assignments` | Paginated assignment rows (`scenario_id`, `limit`, `offset`) |
| `GET` | `/api/v1/assignments/export/csv` | Downloadable CSV action list |
| `GET` | `/api/v1/assignments/export/geojson` | Road-network route `LineString`s with non-overlapping hazard exposure (`red_exposed_km`, `amber_exposed_km`, `operational_accessibility_status`) |
| `POST` | `/api/v1/jobs/scenarios/run` | Enqueue async scenario job (`202 Accepted`, returns `job_id`) |
| `GET` | `/api/v1/jobs/{job_id}` | Poll job status (`PENDING`, `PROCESSING`, `COMPLETED`, `FAILED`) |
| `POST` | `/api/v1/seed/demo` | Reset/seed deterministic demo records (guarded by `X-API-Key` when `ADMIN_API_KEY` is set; fail-closed `503` in production if unset) |
