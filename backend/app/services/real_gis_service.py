"""
Real GIS processing service:
Reads downloaded Copernicus DEM GLO-30 and ESA WorldCover 2021 GeoTIFFs,
computes terrain derivatives (slope, aspect, curvature, D8 flow accumulation, TWI, HAND)
and dominant LULC per grid cell, integrates historical landslide events,
computes multi-hazard scores via hazard_engine, and populates PostGIS `cells`, `datasets`,
and `ingestion_runs` idempotently.
"""
import json
import math
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.merge import merge as rasterio_merge
from rasterio.warp import Resampling, reproject
from shapely.geometry import LineString, Point, box, shape
from geoalchemy2.elements import WKTElement
from sqlalchemy.orm import Session

from backend.app.core.district_config import DistrictConfig, load_district_config
from backend.app.core.logging import get_logger
from backend.app.core.provenance import DataOrigin
from backend.app.core.settings import get_settings
from backend.app.database import SessionLocal
from backend.app.engines.hazard_engine import CellFactors, compute_cell_hazard
from backend.app.engines.terrain_engine import (
    compute_d8_flow_accumulation,
    compute_hand_approx,
    compute_slope_aspect_curvature,
    compute_topographic_wetness_index,
)
from backend.app.ingestion.manifest import compute_sha256
from backend.app.models.cell import Cell
from backend.app.models.dataset import Dataset, IngestionRun
from backend.app.services.hazard_service import ensure_district_in_db

logger = get_logger(__name__)

WORLDCOVER_CLASS_MAP: Dict[int, str] = {
    10: "Tree cover",
    20: "Shrubland",
    30: "Grassland",
    40: "Cropland",
    50: "Built-up",
    60: "Bare / sparse vegetation",
    70: "Snow and ice",
    80: "Permanent water bodies",
    90: "Herbaceous wetland",
    95: "Mangroves",
    100: "Moss and lichen",
}


def _find_dem_files(district_id: str) -> List[Path]:
    settings = get_settings()
    dem_dir = settings.DATA_PATH / "raw" / "copernicus_dem" / district_id
    if not dem_dir.exists():
        return []
    return sorted(p for p in dem_dir.glob("*.tif") if p.stat().st_size > 1000)


def _find_worldcover_files(district_id: str) -> List[Path]:
    settings = get_settings()
    wc_dir = settings.DATA_PATH / "raw" / "worldcover" / district_id
    if not wc_dir.exists():
        return []
    return sorted(p for p in wc_dir.glob("*.tif") if p.stat().st_size > 1000)


def process_real_dem_and_worldcover(
    district_id: str = "wayanad",
    grid_size_deg: float = 0.01,
    analysis_res_deg: float = 0.001,  # ~110m analysis grid (matches wayanad.yaml grid_resolution_m: 100)
    db: Optional[Session] = None,
) -> Dict[str, Any]:
    """
    Process real Copernicus DEM and ESA WorldCover GeoTIFFs for a district
    and update PostGIS `cells`, `datasets`, and `ingestion_runs`.
    """
    settings = get_settings()
    district: DistrictConfig = load_district_config(district_id)
    minx, miny, maxx, maxy = district.bbox

    dem_files = _find_dem_files(district_id)
    if not dem_files:
        raise FileNotFoundError(f"No Copernicus DEM GeoTIFFs found for {district_id}")

    wc_files = _find_worldcover_files(district_id)

    logger.info("Merging %d Copernicus DEM tiles for %s at %.4f deg...", len(dem_files), district_id, analysis_res_deg)
    dem_srcs = [rasterio.open(p) for p in dem_files]
    try:
        dem_mosaic, dem_transform = rasterio_merge(
            dem_srcs,
            bounds=(minx, miny, maxx, maxy),
            res=(analysis_res_deg, analysis_res_deg),
            resampling=Resampling.bilinear,
        )
        dem_crs = str(dem_srcs[0].crs)
    finally:
        for s in dem_srcs:
            s.close()

    elev = dem_mosaic[0].astype(np.float64)
    elev = np.where(np.isnan(elev) | (elev < -500) | (elev > 9000), np.nanmedian(elev), elev)

    # Approximate metric cell size at district mid-latitude (~11.7 deg N -> ~275m for 0.0025 deg)
    mid_lat = (miny + maxy) / 2.0
    cell_size_m = analysis_res_deg * 111320.0 * math.cos(math.radians(mid_lat))

    slope_deg, aspect_deg, curvature = compute_slope_aspect_curvature(elev, cell_size=cell_size_m)
    flow_accum = compute_d8_flow_accumulation(elev)
    twi = compute_topographic_wetness_index(slope_deg, flow_accum, cell_size=cell_size_m)
    stream_thresh = 100.0
    hand = compute_hand_approx(elev, flow_accum, stream_threshold=stream_thresh)

    # Stream cells for drainage proximity
    stream_mask = flow_accum >= stream_thresh
    stream_rows, stream_cols = np.where(stream_mask)
    if len(stream_rows) > 0:
        from scipy import ndimage
        dist_pixels = ndimage.distance_transform_edt(~stream_mask)
        dist_drainage_m = dist_pixels * cell_size_m
    else:
        dist_drainage_m = np.full_like(elev, 500.0)

    # Merge / align WorldCover to same grid if available
    lulc_grid = None
    if wc_files:
        logger.info("Aligning %d ESA WorldCover tiles to DEM analysis grid...", len(wc_files))
        wc_srcs = [rasterio.open(p) for p in wc_files]
        try:
            wc_mosaic, _ = rasterio_merge(
                wc_srcs,
                bounds=(minx, miny, maxx, maxy),
                res=(analysis_res_deg, analysis_res_deg),
                resampling=Resampling.nearest,
            )
            lulc_grid = wc_mosaic[0]
        finally:
            for s in wc_srcs:
                s.close()

    # Road network geometry for metric distance-to-road (prefer real OSM extract)
    road_lines: List[LineString] = []
    osm_roads_file = settings.DATA_PATH / "cache" / "osm" / f"{district_id}_roads.geojson"
    if osm_roads_file.exists():
        try:
            osm_r_gdf = gpd.read_file(osm_roads_file)
            if len(osm_r_gdf) > 0:
                roads_gdf = osm_r_gdf.to_crs(district.projected_crs)
                logger.info("Using %d real OSM road segments for dist_road_m", len(roads_gdf))
            else:
                roads_gdf = None
        except Exception:
            roads_gdf = None
    else:
        roads_gdf = None

    if roads_gdf is None and district_id.lower() == "wayanad":
        from backend.app.api.v1.roads import WAYANAD_ROADS_DATA
        for rd in WAYANAD_ROADS_DATA:
            road_lines.append(LineString(rd["coordinates"]))
        roads_gdf = gpd.GeoDataFrame(geometry=road_lines, crs="EPSG:4326").to_crs(district.projected_crs) if road_lines else None

    # Historical events in projected CRS for proximity check (within 3 km)
    event_pts = [Point(ev.lon, ev.lat) for ev in district.historical_events]
    events_gdf = gpd.GeoDataFrame(geometry=event_pts, crs="EPSG:4326").to_crs(district.projected_crs) if event_pts else None

    # Save processed terrain summary artifact
    proc_dir = settings.DATA_PATH / "processed" / district_id
    proc_dir.mkdir(parents=True, exist_ok=True)
    processed_dem_path = proc_dir / f"{district_id}_terrain_analysis.tif"
    with rasterio.open(
        processed_dem_path,
        "w",
        driver="GTiff",
        height=elev.shape[0],
        width=elev.shape[1],
        count=3,
        dtype="float32",
        crs=dem_crs,
        transform=dem_transform,
    ) as dst:
        dst.write(elev.astype(np.float32), 1)
        dst.write(slope_deg.astype(np.float32), 2)
        dst.write(hand.astype(np.float32), 3)

    # Build 0.01 deg (~1km) vector cells by aggregating analysis raster pixels per cell
    cols_grid = math.ceil((maxx - minx) / grid_size_deg)
    rows_grid = math.ceil((maxy - miny) / grid_size_deg)

    # Read latest cached rainfall if available
    rainfall_mm = 0.0
    imerg_cache = settings.DATA_PATH / "cache" / "rainfall" / f"latest_{district_id}.json"
    if imerg_cache.exists():
        with open(imerg_cache, "r", encoding="utf-8") as rf:
            r_data = json.load(rf)
            rainfall_mm = float(r_data.get("mean_rainfall_24h_mm", 0.0))

    # Load official district boundary polygon if available so cells outside district are excluded
    boundary_geom = None
    boundary_file = settings.DATA_PATH / "cache" / f"{district_id.lower()}_boundary.geojson"
    if boundary_file.exists():
        try:
            with open(boundary_file, "r", encoding="utf-8") as bf:
                b_json = json.load(bf)
                geom_dict = b_json.get("geometry") if b_json.get("type") == "Feature" else b_json
                if geom_dict:
                    boundary_geom = shape(geom_dict)
                    logger.info("Loaded official district boundary polygon from %s", boundary_file)
        except Exception as exc:
            logger.warning("Failed to load boundary polygon %s: %s", boundary_file, exc)

    cell_records: List[Dict[str, Any]] = []
    cell_centers_wgs84: List[Point] = []
    idx = 1

    n_rows_r, n_cols_r = elev.shape
    for r in range(rows_grid):
        for c in range(cols_grid):
            c_minx = minx + c * grid_size_deg
            c_maxx = min(maxx, c_minx + grid_size_deg)
            c_miny = miny + r * grid_size_deg
            c_maxy = min(maxy, c_miny + grid_size_deg)
            poly = box(c_minx, c_miny, c_maxx, c_maxy)
            if boundary_geom is not None and not poly.intersects(boundary_geom):
                continue
            center_lon = (c_minx + c_maxx) / 2.0
            center_lat = (c_miny + c_maxy) / 2.0

            # Map cell bounds to raster indices
            r0, c0 = rasterio.transform.rowcol(dem_transform, c_minx, c_maxy)
            r1, c1 = rasterio.transform.rowcol(dem_transform, c_maxx, c_miny)
            r_start, r_end = max(0, min(r0, r1)), min(n_rows_r, max(r0, r1) + 1)
            c_start, c_end = max(0, min(c0, c1)), min(n_cols_r, max(c0, c1) + 1)

            if r_end <= r_start or c_end <= c_start:
                continue

            sub_slope = slope_deg[r_start:r_end, c_start:c_end]
            sub_aspect = aspect_deg[r_start:r_end, c_start:c_end]
            sub_curv = curvature[r_start:r_end, c_start:c_end]
            sub_flow = flow_accum[r_start:r_end, c_start:c_end]
            sub_twi = twi[r_start:r_end, c_start:c_end]
            sub_hand = hand[r_start:r_end, c_start:c_end]
            sub_drain = dist_drainage_m[r_start:r_end, c_start:c_end]

            # Mean slope across ~110m DEM pixels captures terrain steepness without extreme outlier inflation
            cell_slope = float(np.mean(sub_slope))
            cell_aspect = float(np.mean(sub_aspect))
            cell_curv = float(np.mean(sub_curv))
            cell_flow = float(np.max(sub_flow))
            cell_twi = float(np.mean(sub_twi))
            cell_hand = float(np.percentile(sub_hand, 25))
            cell_drain = float(np.min(sub_drain))

            lulc_label = "Tree cover"
            if lulc_grid is not None:
                sub_wc = lulc_grid[r_start:r_end, c_start:c_end].ravel()
                vals, counts = np.unique(sub_wc[sub_wc > 0], return_counts=True)
                if len(vals) > 0:
                    dominant_code = int(vals[np.argmax(counts)])
                    lulc_label = WORLDCOVER_CLASS_MAP.get(dominant_code, "Tree cover")

            cell_centers_wgs84.append(Point(center_lon, center_lat))
            cell_records.append({
                "id": f"{district_id}_cell_{idx:05d}",
                "poly": poly,
                "slope_deg": round(cell_slope, 2),
                "aspect_deg": round(cell_aspect, 1),
                "curvature": round(cell_curv, 5),
                "flow_accum": round(cell_flow, 1),
                "wetness_index": round(cell_twi, 2),
                "hand_m": round(cell_hand, 2),
                "dist_drainage_m": round(cell_drain, 1),
                "lulc_class": lulc_label,
            })
            idx += 1

    # Vectorized projected distance-to-road and historical event counts
    centers_proj = gpd.GeoSeries(cell_centers_wgs84, crs="EPSG:4326").to_crs(district.projected_crs)
    if roads_gdf is not None and len(roads_gdf) > 0:
        road_union = roads_gdf.geometry.union_all()
        road_dists = centers_proj.distance(road_union).tolist()
    else:
        road_dists = [500.0] * len(cell_records)

    if events_gdf is not None and len(events_gdf) > 0:
        ev_geoms = list(events_gdf.geometry)
        event_counts = [sum(1 for eg in ev_geoms if pt.distance(eg) <= 3000.0) for pt in centers_proj]
    else:
        event_counts = [0] * len(cell_records)

    # Compute multi-hazard scores
    class_counts = {"Red": 0, "Amber": 0, "Green": 0}
    for i, rec in enumerate(cell_records):
        dist_rd = float(road_dists[i])
        past_cnt = int(event_counts[i])
        factors = CellFactors(
            slope_deg=rec["slope_deg"],
            aspect_deg=rec["aspect_deg"],
            curvature=rec["curvature"],
            flow_accum=rec["flow_accum"],
            wetness_index=rec["wetness_index"],
            hand_m=rec["hand_m"],
            dist_drainage_m=rec["dist_drainage_m"],
            dist_road_m=round(dist_rd, 1),
            lulc_class=rec["lulc_class"],
            past_event_count=past_cnt,
        )
        hazard = compute_cell_hazard(
            factors,
            landslide_weights=district.weights.landslide,
            flood_weights=district.weights.flood,
            rainfall_mm=rainfall_mm,
            rainfall_alert_trigger_mm=district.thresholds.rainfall_alert_trigger_mm_day,
            threshold_red=district.thresholds.red_zone_min,
            threshold_amber=district.thresholds.amber_zone_min,
        )
        rec["dist_road_m"] = round(dist_rd, 1)
        rec["hazard"] = hazard
        class_counts[hazard.hazard_class] = class_counts.get(hazard.hazard_class, 0) + 1

    # Persist to PostGIS idempotently
    session = db or SessionLocal()
    should_close = db is None
    now = datetime.now(timezone.utc)
    try:
        ensure_district_in_db(district_id, session)
        session.query(Cell).filter(Cell.district_id == district_id).delete()
        session.flush()

        for rec in cell_records:
            h = rec["hazard"]
            session.add(Cell(
                id=rec["id"],
                district_id=district_id,
                geometry=WKTElement(rec["poly"].wkt, srid=4326),
                slope_deg=rec["slope_deg"],
                aspect_deg=rec["aspect_deg"],
                curvature=rec["curvature"],
                flow_accum=rec["flow_accum"],
                wetness_index=rec["wetness_index"],
                hand_m=rec["hand_m"],
                dist_drainage_m=rec["dist_drainage_m"],
                dist_road_m=rec["dist_road_m"],
                lulc_class=rec["lulc_class"],
                landslide_score=h.landslide_score,
                flood_score=h.flood_score,
                flash_flood_score=h.flash_flood_score,
                coastal_score=h.coastal_score,
                structural_hazard=h.structural_hazard,
                combined_hazard=h.combined_hazard,
                hazard_class=h.hazard_class,
                factor_contributions_json=h.factor_contributions,
                data_origin=DataOrigin.CACHED.value,
            ))

        # Register real datasets in `datasets` and `ingestion_runs`
        datasets_to_upsert = [
            {
                "id": f"{district_id}_copernicus_dem_glo30",
                "dataset_name": "Copernicus DEM GLO-30",
                "source": "Copernicus / AWS S3 Open Data",
                "version": "2021",
                "license": "Copernicus Open Access / CC-BY",
                "data_origin": DataOrigin.CACHED.value,
                "checksum": compute_sha256(dem_files[0]),
                "processing_status": "processed_to_postgis",
                "metadata_json": {
                    "files": [str(p.name) for p in dem_files],
                    "crs": dem_crs,
                    "resolution": "30m (analyzed at 0.0025 deg)",
                    "bbox": list(district.bbox),
                },
            },
            {
                "id": f"{district_id}_esa_worldcover_2021",
                "dataset_name": "ESA WorldCover 2021 v200",
                "source": "ESA / AWS S3 Open Data",
                "version": "v200",
                "license": "CC-BY 4.0",
                "data_origin": DataOrigin.CACHED.value if wc_files else DataOrigin.UNAVAILABLE.value,
                "checksum": compute_sha256(wc_files[0]) if wc_files else None,
                "processing_status": "processed_to_postgis" if wc_files else "unavailable",
                "metadata_json": {
                    "files": [str(p.name) for p in wc_files],
                    "resolution": "10m",
                    "bbox": list(district.bbox),
                },
            },
            {
                "id": f"{district_id}_nasa_gpm_imerg",
                "dataset_name": "NASA GPM IMERG NRT",
                "source": "NASA Earthdata / PPS",
                "version": "V07B",
                "license": "NASA Open Data",
                "data_origin": DataOrigin.CACHED.value if imerg_cache.exists() else DataOrigin.UNAVAILABLE.value,
                "checksum": compute_sha256(imerg_cache) if imerg_cache.exists() else None,
                "processing_status": "cached_snapshot" if imerg_cache.exists() else "unavailable",
                "metadata_json": {"mean_rainfall_24h_mm": rainfall_mm},
            },
        ]

        for ds_info in datasets_to_upsert:
            existing = session.query(Dataset).filter(Dataset.id == ds_info["id"]).first()
            if existing:
                for k, v in ds_info.items():
                    if k != "id":
                        setattr(existing, k, v)
                existing.access_date = now.strftime("%Y-%m-%d")
            else:
                session.add(Dataset(
                    **ds_info,
                    district_id=district_id,
                    access_date=now.strftime("%Y-%m-%d"),
                ))
            session.flush()
            session.add(IngestionRun(
                id=f"run_{ds_info['id']}_{uuid.uuid4().hex[:8]}",
                dataset_id=ds_info["id"],
                district_id=district_id,
                source=ds_info["source"],
                data_origin=ds_info["data_origin"],
                status="COMPLETED",
                started_at=now,
                completed_at=datetime.now(timezone.utc),
                row_count=len(cell_records),
                metadata_json={"class_counts": class_counts},
            ))

        session.commit()
    except Exception:
        session.rollback()
        logger.exception("Failed real GIS processing for %s", district_id)
        raise
    finally:
        if should_close:
            session.close()

    summary = {
        "district_id": district_id,
        "cells_processed": len(cell_records),
        "class_counts": class_counts,
        "dem_files": [p.name for p in dem_files],
        "worldcover_files": [p.name for p in wc_files],
        "processed_terrain_tif": str(processed_dem_path),
        "data_origin": DataOrigin.CACHED.value,
    }
    with open(proc_dir / "gis_processing_summary.json", "w", encoding="utf-8") as sf:
        json.dump(summary, sf, indent=2)

    logger.info("Real GIS processing complete for %s: %s cells (%s)", district_id, len(cell_records), class_counts)
    return summary
