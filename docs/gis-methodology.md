# GIS Methodology & Hazard Validation

## 1. Terrain Processing (`real_gis_service.py` & `terrain_engine.py`)

- **Inputs:** Copernicus DEM GLO-30 (4 tiles, `30m` native, analyzed at `0.001°` ~110m) and ESA WorldCover 2021 v200 (`10m` native, modal-sampled per cell).
- **Boundary Clipping:** Rectangular grid cells (`0.01°` ~1 km) are clipped against the official Wayanad administrative boundary (`data/cache/wayanad_boundary.geojson`), yielding **1,919** in-district cells (`469 Red`, `647 Amber`, `803 Green`).
- **Metric CRS:** Spatial distances (`dist_road_m`, `dist_health_m`, `dist_waterway_m`, route exposure) are computed in `EPSG:32643` (UTM Zone 43N).

## 2. Multi-Hazard Combination (`hazard_engine.py`)

$$H = 1 - (1 - H_{\text{landslide}})(1 - H_{\text{flood}})(1 - H_{\text{coastal}})(1 - H_{\text{flash\_flood}})$$

- **Thresholds (`config/districts/wayanad.yaml`):**
  - `Red`: $H \ge 0.65$
  - `Amber`: $0.52 \le H < 0.65$
  - `Green`: $H < 0.52$
- **Assumptions:** Independence assumption across hazard components; modelled outputs represent susceptibility assessments, not guaranteed predictions.

## 3. Held-Out Historical Landslide Validation (`scripts/validate_hazard_model.py`)

Evaluated against 2 documented Wayanad events (`Meppadi Chooralmala 2024-07-30`, `Puthumala 2019-08-08`; 9 cells within 1.5 km vs. 1,910 non-event cells):

- **Mode A (Event-Informed):** Event cells `mean_combined = 0.6971` (min `0.5007`, max `0.8549`).
- **Mode B (Held-Out, `past_event_count = 0`):**
  - Event cells (9): `mean_combined = 0.6583`, `median_combined = 0.6679`, `mean_landslide = 0.3002`.
  - Non-event cells (1,910): `mean_combined = 0.5219`, `median_combined = 0.5524`, `mean_landslide = 0.2491`.
- **Limitation:** Sample size ($N = 2$ historical events) is too small for statistical ROC/AUC accuracy claims.

## 4. Non-Overlapping Route Exposure (`routing_engine.py`)

`analyze_route_hazard_exposure` unions hazard polygons per class in `EPSG:32643` with strict precedence (**Red > Amber > Green**) so overlapping polygons are never double-counted. Hazard exposure (`high_exposure`, `moderate_exposure`, `low_exposure`, `uncertain_missing_coverage`) is reported separately from operational accessibility (`accessible_clear`, `accessible_with_caution`, `blocked_disrupted`, `indicative_disconnected`).
