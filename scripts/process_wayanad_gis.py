#!/usr/bin/env python
"""
Process downloaded real Copernicus DEM & ESA WorldCover rasters for Wayanad,
compute terrain derivatives & multi-hazard cells, and populate PostGIS.
"""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.services.real_gis_service import process_real_dem_and_worldcover


if __name__ == "__main__":
    summary = process_real_dem_and_worldcover("wayanad")
    print("GIS Processing Summary:", summary)
