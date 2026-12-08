# Database Schema & PostGIS Design

Managed via SQLAlchemy ORM (`backend/app/models/`) and Alembic migrations (`backend/migrations/versions/`):
- `c7c1fc0ebe42` — Baseline environment
- `8fc2b09eb97c` — Core domain tables
- `ca8fb6b1c71e` — `structural_hazard` on `cells`
- `1f6d35b58c2a` — Habitation Phase 5 scoring fields
- `d4e8b12a9c01` — Composite B-tree indexes (`ix_cells_district_hazard_class`, `ix_habitations_district_urgency`)

## Entity Relationship Diagram

```mermaid
erDiagram
    districts ||--o{ cells : "has grid cells"
    districts ||--o{ habitations : "contains"
    districts ||--o{ sites : "contains"
    districts ||--o{ scenarios : "evaluates"
    districts ||--o{ datasets : "tracks"
    districts ||--o{ events : "records"
    districts ||--o{ rainfall_observations : "observes"
    datasets ||--o{ ingestion_runs : "logs"
    sites ||--o{ habitations : "assigned_site_id"
    scenarios ||--o{ assignments : "produces"
    habitations ||--o{ assignments : "assigned in"
    sites ||--o{ assignments : "receives"

    districts {
        string id PK
        string name
        string state
        json bbox_json
        string projected_crs
        int grid_resolution_m
    }
    cells {
        string id PK
        string district_id FK
        geometry geometry "SRID 4326 (GiST)"
        float landslide_score
        float flood_score
        float structural_hazard
        float combined_hazard
        string hazard_class
        string data_origin
    }
    habitations {
        string id PK
        string district_id FK
        string assigned_site_id FK
        geometry geometry "SRID 4326 (GiST)"
        int population
        float vulnerability_index
        float urgency_score
        string bucket
        string data_origin
    }
    sites {
        string id PK
        string district_id FK
        geometry geometry "SRID 4326 (GiST)"
        string tier
        int cap_land
        int cap_water
        int cap_sanitation
        int cap_road
        int cap_services
        int final_capacity
        string limiting_factor
        int remaining_capacity
        string data_origin
    }
    scenarios {
        string id PK
        string district_id FK
        float rainfall_multiplier
        json weight_overrides_json "includes isolated _snapshot"
        json site_adjustments_json
    }
    assignments {
        string id PK
        string scenario_id FK
        string habitation_id FK
        string site_id FK
        int assigned_population
        float distance_km
        string routing_method
        string solver_method
    }
```

## Indexes

- **Spatial GiST Indexes:** `idx_cells_geometry`, `idx_habitations_geometry`, `idx_sites_geometry`, `idx_districts_geometry`, `idx_events_geometry`.
- **Composite B-tree Indexes (`d4e8b12a9c01`):** `ix_cells_district_hazard_class (district_id, hazard_class)`, `ix_habitations_district_urgency (district_id, urgency_score)`.
- **Single-Column B-tree Indexes:** Foreign keys (`district_id`, `scenario_id`, `habitation_id`, `site_id`) and filter columns (`combined_hazard`, `structural_hazard`, `bucket`, `final_capacity`).
