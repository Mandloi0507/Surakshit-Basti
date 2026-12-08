# Data Sources & Provenance

Surakshit Basti strictly separates **CACHED** (downloaded external data), **MODELLED** (computed from real inputs), **SYNTHETIC** (demo-only solver records), and **UNAVAILABLE** data.

| Dataset | Source / Provider | Resolution & CRS | Status | Notes / Limitations |
|---|---|---|---|---|
| **Copernicus DEM GLO-30** | Copernicus / AWS S3 (`copernicus-dem-30m`) | 30m native (`0.001°` analysis), `EPSG:4326` | `CACHED` | 4 GeoTIFF tiles downloaded locally and processed into 1,919 PostGIS cells |
| **ESA WorldCover 2021 v200** | ESA / AWS S3 (`esa-worldcover`) | 10m native, `EPSG:4326` | `CACHED` | 2 GeoTIFF tiles aligned and modal-sampled per cell |
| **Wayanad District Boundary** | OpenStreetMap Nominatim | Vector Polygon, `EPSG:4326` | `CACHED` | Stored in `data/cache/wayanad_boundary.geojson`; not an official Survey of India boundary |
| **Wayanad OSM Roads, Waterways, Health & Settlements** | Geofabrik (`southern-zone-latest.osm.pbf`) | Vector, `EPSG:4326` | `CACHED` | 10,221 roads, 7,138 waterways, 116 health facilities, 242 settlements |
| **NASA GPM IMERG NRT** | NASA Earthdata / PPS | `0.1°`, `EPSG:4326` | `CACHED` | Cached 24h snapshot (`latest_wayanad.json`, `45.2 mm` mean); live HDF5 granule stream not implemented |
| **Census 2011 / SECC Demographics** | — | — | `UNAVAILABLE` | 4/242 OSM settlements have `OSM_TAG` population; 238/242 are `UNAVAILABLE`; 5 household vulnerability proxies are `UNAVAILABLE` |
| **Field-Verified Relocation Sites** | — | — | `UNAVAILABLE` | 10 GIS-screened candidates have `capacity_status: "unverified"`; 8 `DEMO_SYNTHETIC` sites are isolated to Demo Solver Mode |
