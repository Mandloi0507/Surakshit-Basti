"""
Population data ingestion and provenance module.
Distinguishes OFFICIAL_CENSUS, GRIDDED_ESTIMATE, OSM_TAG, and UNAVAILABLE.
Never fabricates population counts or distributes village totals uniformly without an explicit model.
"""
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional

from backend.app.core.settings import get_settings


@dataclass(frozen=True)
class PopulationRecord:
    population: Optional[int]
    source_name: str
    source_year: Optional[int]
    spatial_unit: str
    data_resolution: str
    population_type: str  # OFFICIAL_CENSUS, GRIDDED_ESTIMATE, OSM_TAG, UNAVAILABLE
    collection_date: Optional[str]
    data_provenance: str  # REAL, ESTIMATED, CACHED, UNAVAILABLE
    quality_classification: str  # high, medium, low, unavailable
    notes: str = ""


def load_official_population_lookup(district_id: str) -> Dict[str, PopulationRecord]:
    """
    Load optional official Census/village population CSV from
    `data/external/population/<district_id>_population.csv` if present.
    """
    settings = get_settings()
    csv_path = settings.DATA_PATH / "external" / "population" / f"{district_id.lower()}_population.csv"
    lookup: Dict[str, PopulationRecord] = {}
    if not csv_path.exists():
        return lookup

    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            name_key = (row.get("name") or "").strip().lower()
            pop_str = (row.get("population") or "").strip()
            if not name_key or not pop_str.isdigit():
                continue
            lookup[name_key] = PopulationRecord(
                population=int(pop_str),
                source_name=row.get("source_name") or "Census of India",
                source_year=int(row["source_year"]) if (row.get("source_year") or "").isdigit() else 2011,
                spatial_unit=row.get("spatial_unit") or "village",
                data_resolution=row.get("data_resolution") or "Admin Village",
                population_type="OFFICIAL_CENSUS",
                collection_date=row.get("collection_date") or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                data_provenance="REAL",
                quality_classification="high",
                notes="Loaded from external official population table.",
            )
    return lookup


def resolve_settlement_population(
    name: str,
    osm_pop_tag: Optional[str],
    official_lookup: Dict[str, PopulationRecord],
) -> PopulationRecord:
    """Resolve population with strict provenance hierarchy: Official -> OSM Tag -> UNAVAILABLE."""
    key = (name or "").strip().lower()
    if key in official_lookup:
        return official_lookup[key]

    if isinstance(osm_pop_tag, str) and osm_pop_tag.strip().isdigit():
        return PopulationRecord(
            population=int(osm_pop_tag.strip()),
            source_name="OpenStreetMap population tag",
            source_year=None,
            spatial_unit="osm_node",
            data_resolution="Point",
            population_type="OSM_TAG",
            collection_date=None,
            data_provenance="CACHED",
            quality_classification="low",
            notes="Crowd-sourced OSM tag; not a substitute for official Census village totals.",
        )

    return PopulationRecord(
        population=None,
        source_name="Unavailable",
        source_year=None,
        spatial_unit="settlement_point",
        data_resolution="N/A",
        population_type="UNAVAILABLE",
        collection_date=None,
        data_provenance="UNAVAILABLE",
        quality_classification="unavailable",
        notes="No official Census/SECC village table or WorldPop local extract available; population not fabricated.",
    )
