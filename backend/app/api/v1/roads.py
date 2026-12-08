"""
Roads API router: provides GeoJSON endpoints for road network, evacuation corridors, and disrupted routes.
"""
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Query

router = APIRouter(prefix="/roads", tags=["Road Network & Disruptions"])

WAYANAD_ROADS_DATA = [
    {
        "id": "RD-NH766",
        "name": "NH 766 (Kozhikode-Kollegal National Highway)",
        "highway": "trunk",
        "status": "normal",
        "risk_level": "low",
        "speed_limit_kmh": 60,
        "description": "Primary high-capacity inter-district evacuation artery. Fully operational.",
        "coordinates": [
            [76.01, 11.53],
            [76.04, 11.55],
            [76.078, 11.6087],
            [76.12, 11.615],
            [76.164, 11.623],
            [76.21, 11.645],
            [76.2324, 11.7629],
            [76.264, 11.78],
        ],
    },
    {
        "id": "RD-SH54",
        "name": "SH 54 (Kuttiyadi-Mananthavady Highway)",
        "highway": "primary",
        "status": "normal",
        "risk_level": "low",
        "speed_limit_kmh": 50,
        "description": "Northern district connector linking Kuttiyadi pass with Mananthavady relief hubs.",
        "coordinates": [
            [75.92, 11.75],
            [75.97, 11.78],
            [76.006, 11.804],
            [76.1902, 11.8153],
        ],
    },
    {
        "id": "RD-SH59",
        "name": "SH 59 (Hill Highway: Mananthavady-Panamaram-Kalpetta)",
        "highway": "primary",
        "status": "normal",
        "risk_level": "low",
        "speed_limit_kmh": 45,
        "description": "Central spine connecting Mananthavady, Panamaram, and district headquarters Kalpetta.",
        "coordinates": [
            [76.006, 11.804],
            [76.034, 11.775],
            [76.077, 11.735],
            [76.078, 11.6087],
        ],
    },
    {
        "id": "RD-CHOORALMALA-CORRIDOR",
        "name": "Meppadi-Chooralmala-Mundakkai Disaster Corridor",
        "highway": "secondary",
        "status": "disrupted",
        "risk_level": "severe",
        "speed_limit_kmh": 20,
        "description": "Severe debris flow damage & temporary Bailey bridge crossing. Restricted to emergency response teams only.",
        "coordinates": [
            [76.1189, 11.571],
            [76.14, 11.574],
            [76.1605, 11.5792],
            [76.1907, 11.5813],
        ],
    },
    {
        "id": "RD-PUTHUMALA-ACCESS",
        "name": "Puthumala-Meppadi Plantation Route",
        "highway": "tertiary",
        "status": "high_risk",
        "risk_level": "moderate",
        "speed_limit_kmh": 25,
        "description": "High slope gradient with history of debris movement. Prone to flash road blocks during >100mm rainfall.",
        "coordinates": [
            [76.1086, 11.4892],
            [76.112, 11.52],
            [76.1189, 11.571],
        ],
    },
    {
        "id": "RD-VYTHIRI-THARIODE",
        "name": "Vythiri-Padinjarathara Ghat Link",
        "highway": "secondary",
        "status": "high_risk",
        "risk_level": "moderate",
        "speed_limit_kmh": 30,
        "description": "Steep ghat road traversing Western Catchment. Caution advisory during red alerts.",
        "coordinates": [
            [76.2381, 11.5647],
            [76.15, 11.58],
            [76.05, 11.60],
            [75.9057, 11.6092],
        ],
    },
    {
        "id": "RD-SULTHANBATHERY-PULPALLY",
        "name": "Sulthan Bathery-Pulpally Evacuation Corridor",
        "highway": "secondary",
        "status": "normal",
        "risk_level": "low",
        "speed_limit_kmh": 50,
        "description": "Eastern plains corridor providing safe transit to Pulpally high-capacity shelters.",
        "coordinates": [
            [76.264, 11.663],
            [76.22, 11.72],
            [76.179, 11.793],
        ],
    },
    {
        "id": "RD-AMBALAVAYAL-MEENANGADI",
        "name": "Ambalavayal-Meenangadi Connecting Route",
        "highway": "secondary",
        "status": "normal",
        "risk_level": "low",
        "speed_limit_kmh": 40,
        "description": "Direct evacuation pathway connecting agricultural settlements with Meenangadi Community Ground.",
        "coordinates": [
            [76.218, 11.633],
            [76.19, 11.628],
            [76.164, 11.623],
        ],
    },
]


@router.get("", response_model=Dict[str, Any])
def get_roads_geojson(
    district_id: str = Query("wayanad", description="District identifier"),
    status: Optional[str] = Query(None, description="Filter by normal, high_risk, disrupted"),
    limit: int = Query(3000, ge=1, le=10000, description="Max road segments to return"),
):
    """
    Returns standard GeoJSON FeatureCollection of district road infrastructure.
    Prefers real extracted OSM road GeoJSON (`data/cache/osm/<district>_roads.geojson`)
    and falls back to curated corridors only if OSM extract is unavailable.
    """
    import json as _json
    from backend.app.core.settings import get_settings

    settings = get_settings()
    osm_file = settings.DATA_PATH / "cache" / "osm" / f"{district_id}_roads.geojson"
    if osm_file.exists():
        with open(osm_file, "r", encoding="utf-8") as f:
            fc = _json.load(f)
        raw_features = fc.get("features", [])
        if status:
            raw_features = [feat for feat in raw_features if feat.get("properties", {}).get("status") == status]
        # Prioritize trunk/primary/secondary/tertiary & disrupted segments if > limit
        if len(raw_features) > limit:
            priority_order = {"disrupted": 0, "high_risk": 1, "normal": 2}
            hw_order = {"trunk": 0, "primary": 1, "secondary": 2, "tertiary": 3, "unclassified": 4, "residential": 5}
            raw_features = sorted(
                raw_features,
                key=lambda feat: (
                    priority_order.get(feat.get("properties", {}).get("status", "normal"), 9),
                    hw_order.get(feat.get("properties", {}).get("highway", "residential"), 9),
                ),
            )[:limit]
        return {
            "type": "FeatureCollection",
            "total_count": len(raw_features),
            "district_id": district_id,
            "road_source": "osm_pbf_extract",
            "data_origin": "CACHED",
            "features": raw_features,
        }

    features = []
    for rd in WAYANAD_ROADS_DATA:
        if status and rd["status"] != status:
            continue

        props = {
            "id": rd["id"],
            "name": rd["name"],
            "highway": rd["highway"],
            "status": rd["status"],
            "risk_level": rd["risk_level"],
            "speed_limit_kmh": rd["speed_limit_kmh"],
            "description": rd["description"],
            "data_origin": "CURATED_FALLBACK",
        }
        features.append({
            "type": "Feature",
            "id": rd["id"],
            "geometry": {
                "type": "LineString",
                "coordinates": rd["coordinates"],
            },
            "properties": props,
        })

    return {
        "type": "FeatureCollection",
        "total_count": len(features),
        "district_id": district_id,
        "road_source": "curated_fallback",
        "data_origin": "CURATED_FALLBACK",
        "features": features,
    }


@router.get("/health-facilities", response_model=Dict[str, Any])
def get_health_facilities_geojson(
    district_id: str = Query("wayanad", description="District identifier"),
):
    """Return real OSM healthcare facilities (`data/cache/osm/<district>_health.geojson`)."""
    import json as _json
    from backend.app.core.settings import get_settings

    settings = get_settings()
    h_file = settings.DATA_PATH / "cache" / "osm" / f"{district_id}_health.geojson"
    if not h_file.exists():
        return {"type": "FeatureCollection", "total_count": 0, "district_id": district_id, "features": []}
    with open(h_file, "r", encoding="utf-8") as f:
        fc = _json.load(f)
    feats = fc.get("features", [])
    return {
        "type": "FeatureCollection",
        "total_count": len(feats),
        "district_id": district_id,
        "data_origin": "CACHED",
        "features": feats,
    }
