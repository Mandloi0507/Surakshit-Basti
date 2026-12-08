#!/usr/bin/env python
"""
Extract Wayanad OSM roads, waterways, health facilities, and settlements
from data/external/osm/southern-zone-latest.osm.pbf.
"""
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.services.osm_extract_service import extract_wayanad_from_pbf


if __name__ == "__main__":
    summary = extract_wayanad_from_pbf("wayanad")
    print(json.dumps(summary, indent=2))
