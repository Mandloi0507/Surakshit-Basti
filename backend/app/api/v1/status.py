from datetime import datetime, timezone
from typing import Any, Dict, Optional
from fastapi import APIRouter
from pydantic import BaseModel

from backend.app.core.district_config import DistrictConfig, load_district_config
from backend.app.core.provenance import (
    DataOrigin,
    FreshnessStatus,
    ProvenanceEnvelope,
    create_provenance,
)
from backend.app.core.settings import get_settings
from backend.app.database import test_database_connection


router = APIRouter()


class DataSourceStatus(BaseModel):
    source_name: str
    provenance: ProvenanceEnvelope
    configured: bool
    details: Optional[Dict[str, Any]] = None


class SystemStatusResponse(BaseModel):
    status: str
    app_name: str
    version: str
    environment: str
    timestamp: datetime
    active_district: Dict[str, Any]
    database: Dict[str, Any]
    data_sources: Dict[str, DataSourceStatus]


@router.get("/status", response_model=SystemStatusResponse)
def get_system_status():
    settings = get_settings()
    now = datetime.now(timezone.utc)

    # 1. District info
    try:
        district: DistrictConfig = load_district_config()
        district_info = {
            "id": district.id,
            "name": district.name,
            "state": district.state,
            "bbox": district.bbox,
            "projected_crs": district.projected_crs,
            "grid_resolution_m": district.grid_resolution_m,
            "hazards_active": district.hazards_active,
            "historical_events": [ev.model_dump() for ev in district.historical_events],
        }
    except Exception as e:
        district_info = {
            "id": settings.ACTIVE_DISTRICT,
            "error": f"Failed to load district config: {str(e)}",
        }

    # 2. Database status
    try:
        postgis_ver = test_database_connection()
        db_status = {
            "connected": True,
            "postgis_version": postgis_ver,
        }
    except Exception as e:
        db_status = {
            "connected": False,
            "error": str(e),
        }

    # 3. Data Sources Status & Provenance (truthful local cache inspection)
    dem_cached = any((settings.DATA_PATH / "raw").rglob("*DEM*.tif")) or any((settings.DATA_PATH / "processed").rglob("*.tif"))
    wc_cached = any((settings.DATA_PATH / "raw").rglob("*WorldCover*.tif")) or any((settings.DATA_PATH / "processed").rglob("*worldcover*"))
    osm_cached = any((settings.DATA_PATH / "cache" / "osm").glob("*.geojson")) or any((settings.DATA_PATH / "raw").rglob("*.pbf"))
    imerg_file = settings.DATA_PATH / "cache" / "rainfall" / f"latest_{settings.ACTIVE_DISTRICT}.json"
    imerg_cached = imerg_file.exists()
    imerg_meta: Dict[str, Any] = {}
    if imerg_cached:
        import json as _json
        try:
            with open(imerg_file, "r", encoding="utf-8") as rf:
                imerg_meta = _json.load(rf)
        except Exception:
            imerg_meta = {}

    data_sources = {
        "nasa_gpm_imerg": DataSourceStatus(
            source_name="NASA GPM IMERG Early/Late Run NRT",
            provenance=create_provenance(
                source="NASA Earthdata / PPS",
                origin=DataOrigin.CACHED if imerg_cached else DataOrigin.UNAVAILABLE,
                license="NASA Open Data",
                notes="Cached 24h rainfall snapshot (not live HDF5 granule stream)",
                now=now,
            ),
            configured=settings.has_pps_credentials or imerg_cached,
            details={
                "has_pps_credentials": settings.has_pps_credentials,
                "has_earthdata_token": settings.has_earthdata_token,
                "cached_snapshot": imerg_cached,
                "observation_time": imerg_meta.get("observation_time"),
                "mean_rainfall_24h_mm": imerg_meta.get("mean_rainfall_24h_mm"),
                "max_rainfall_24h_mm": imerg_meta.get("max_rainfall_24h_mm"),
                "snapshot_source": imerg_meta.get("source"),
                "base_url": settings.NASA_GPM_BASE_URL,
            },
        ),
        "copernicus_dem": DataSourceStatus(
            source_name="Copernicus DEM GLO-30",
            provenance=create_provenance(
                source="Copernicus / AWS S3 Open Data",
                origin=DataOrigin.CACHED if dem_cached else DataOrigin.UNAVAILABLE,
                license="Copernicus Open Access / CC-BY",
                notes="30m global DEM (4 GeoTIFF tiles downloaded & processed into PostGIS cells)" if dem_cached else "DEM GeoTIFFs not yet downloaded",
                now=now,
            ),
            configured=True,
            details={"s3_bucket": settings.COPERNICUS_DEM_BUCKET, "local_raster_cached": dem_cached},
        ),
        "esa_worldcover": DataSourceStatus(
            source_name="ESA WorldCover 2021 v200",
            provenance=create_provenance(
                source="ESA / AWS S3 Open Data",
                origin=DataOrigin.CACHED if wc_cached else DataOrigin.UNAVAILABLE,
                license="CC-BY 4.0",
                notes="10m global LULC (2 GeoTIFF tiles downloaded & processed into PostGIS cells)" if wc_cached else "WorldCover GeoTIFFs not yet downloaded",
                now=now,
            ),
            configured=True,
            details={"s3_bucket": settings.ESA_WORLDCOVER_BUCKET, "local_raster_cached": wc_cached},
        ),
        "openstreetmap": DataSourceStatus(
            source_name="OpenStreetMap Hybrid Ladder",
            provenance=create_provenance(
                source="OpenStreetMap",
                origin=DataOrigin.CACHED if osm_cached else DataOrigin.UNAVAILABLE,
                license="ODbL 1.0",
                notes="OSM Overpass extract unavailable; routing uses curated Wayanad corridor fallback" if not osm_cached else "Cached OSM extract active",
                now=now,
            ),
            configured=bool(settings.OSM_OVERPASS_URL),
            details={"overpass_endpoint": settings.OSM_OVERPASS_URL, "local_extract_cached": osm_cached},
        ),
    }

    return SystemStatusResponse(
        status="operational",
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        timestamp=now,
        active_district=district_info,
        database=db_status,
        data_sources=data_sources,
    )


@router.get("/districts/{district_id}")
def get_district_details(district_id: str):
    """
    Returns district metadata, bounding box coordinates, boundary polygon GeoJSON,
    and historical disaster incidents.
    """
    try:
        district: DistrictConfig = load_district_config(district_id)
        minx, miny, maxx, maxy = district.bbox
        
        # Official administrative boundary GeoJSON if cached, else bounding box fallback
        boundary_geojson = None
        boundary_file = get_settings().DATA_PATH / "cache" / f"{district_id.lower()}_boundary.geojson"
        if boundary_file.exists():
            import json as _json
            try:
                with open(boundary_file, "r", encoding="utf-8") as bf:
                    boundary_geojson = _json.load(bf)
            except Exception:
                boundary_geojson = None

        if not boundary_geojson:
            boundary_geojson = {
                "type": "Feature",
                "properties": {
                    "id": district.id,
                    "name": district.name,
                    "state": district.state,
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[
                        [minx, miny],
                        [maxx, miny],
                        [maxx, maxy],
                        [minx, maxy],
                        [minx, miny],
                    ]],
                },
            }

        # Incidents GeoJSON
        incidents_geojson = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "id": ev.id,
                    "geometry": {
                        "type": "Point",
                        "coordinates": [ev.lon, ev.lat],
                    },
                    "properties": {
                        "id": ev.id,
                        "name": ev.name,
                        "date": ev.date,
                        "hazard_type": ev.hazard_type,
                        "description": ev.description,
                    },
                }
                for ev in district.historical_events
            ],
        }

        return {
            "id": district.id,
            "name": district.name,
            "state": district.state,
            "bbox": district.bbox,
            "center": [(minx + maxx) / 2.0, (miny + maxy) / 2.0],
            "projected_crs": district.projected_crs,
            "grid_resolution_m": district.grid_resolution_m,
            "hazards_active": district.hazards_active,
            "thresholds": district.thresholds.model_dump(),
            "weights": district.weights.model_dump(),
            "boundary_geojson": boundary_geojson,
            "incidents_geojson": incidents_geojson,
            "historical_events": [ev.model_dump() for ev in district.historical_events],
        }
    except Exception as e:
        return {
            "id": district_id,
            "name": district_id.title(),
            "state": "Kerala",
            "bbox": [75.78, 11.45, 76.45, 12.00],
            "center": [76.132, 11.685],
            "error": str(e),
        }

