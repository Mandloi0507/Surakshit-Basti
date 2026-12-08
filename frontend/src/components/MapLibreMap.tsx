import React, { useEffect, useRef, useState, useCallback } from 'react';
import * as maplibregl from 'maplibre-gl';
import { setWorkerUrl } from 'maplibre-gl';
import maplibreWorkerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url';
import 'maplibre-gl/dist/maplibre-gl.css';
import { Layers, Maximize2, Eye, EyeOff, RotateCcw, AlertTriangle, ShieldCheck, MapPin, Navigation } from 'lucide-react';
import type { GeoJSONFeatureCollection, Habitation, Site, DistrictDetails, RoadProperties } from '../types';

setWorkerUrl(maplibreWorkerUrl);

interface MapProps {
  cellsGeoJSON: GeoJSONFeatureCollection | null;
  roadsGeoJSON?: GeoJSONFeatureCollection<RoadProperties> | null;
  habitationsGeoJSON: GeoJSONFeatureCollection<Habitation> | null;
  sitesGeoJSON: GeoJSONFeatureCollection<Site> | null;
  realSettlementsGeoJSON?: GeoJSONFeatureCollection | null;
  gisCandidatesGeoJSON?: GeoJSONFeatureCollection | null;
  healthFacilitiesGeoJSON?: GeoJSONFeatureCollection | null;
  flowGeoJSON: GeoJSONFeatureCollection | null;
  districtDetails?: DistrictDetails | null;
  dataMode?: 'real' | 'demo_solver';
  selectedHabitationId: string | null;
  selectedSiteId?: string | null;
  onSelectHabitation: (hab: Habitation | null) => void;
  onSelectSite: (site: Site | null) => void;
  isSimulating?: boolean;
}

const OSM_BASEMAP = {
  name: 'OpenStreetMap',
  tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
};

const WAYANAD_BBOX: [number, number, number, number] = [75.78, 11.45, 76.45, 12.00];

export const MapLibreMap: React.FC<MapProps> = ({
  cellsGeoJSON,
  roadsGeoJSON,
  habitationsGeoJSON,
  sitesGeoJSON,
  realSettlementsGeoJSON = null,
  gisCandidatesGeoJSON = null,
  healthFacilitiesGeoJSON = null,
  flowGeoJSON,
  districtDetails,
  dataMode = 'real',
  selectedHabitationId,
  selectedSiteId,
  onSelectHabitation,
  onSelectSite,
  isSimulating = false,
}) => {
  const mapContainer = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const popupRef = useRef<maplibregl.Popup | null>(null);

  // Independent Layer Controls State
  const [showCells, setShowCells] = useState(true);
  const [showRedZone, setShowRedZone] = useState(true);
  const [showAmberZone, setShowAmberZone] = useState(true);
  const [showGreenZone, setShowGreenZone] = useState(true);

  const [showRoads, setShowRoads] = useState(true);
  const [showNormalRoads, setShowNormalRoads] = useState(true);
  const [showCautionRoads, setShowCautionRoads] = useState(true);
  const [showDisruptedRoads, setShowDisruptedRoads] = useState(true);

  const [showHabitations, setShowHabitations] = useState(true);
  const [habFilterBucket, setHabFilterBucket] = useState<'all' | 'Immediate' | 'Short-term' | 'Medium-term'>('all');

  const [showSites, setShowSites] = useState(true);
  const [showFlows, setShowFlows] = useState(true);
  const [showIncidents, setShowIncidents] = useState(true);
  const [showHealthFacilities, setShowHealthFacilities] = useState(true);
  const [showBoundary, setShowBoundary] = useState(true);
  const [controlsCollapsed, setControlsCollapsed] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');

  const redMin = districtDetails?.thresholds?.red_zone_min ?? 0.65;
  const amberMin = districtDetails?.thresholds?.amber_zone_min ?? 0.52;

  // Latest props stored in refs to avoid closure race conditions
  const cellsRef = useRef(cellsGeoJSON);
  const roadsRef = useRef(roadsGeoJSON);
  const habsRef = useRef(habitationsGeoJSON);
  const sitesRef = useRef(sitesGeoJSON);
  const flowsRef = useRef(flowGeoJSON);
  const districtRef = useRef(districtDetails);
  const realSettlementsRef = useRef(realSettlementsGeoJSON);
  const gisCandidatesRef = useRef(gisCandidatesGeoJSON);
  const healthRef = useRef(healthFacilitiesGeoJSON);

  useEffect(() => {
    cellsRef.current = cellsGeoJSON;
    roadsRef.current = roadsGeoJSON;
    habsRef.current = habitationsGeoJSON;
    sitesRef.current = sitesGeoJSON;
    flowsRef.current = flowGeoJSON;
    districtRef.current = districtDetails;
    realSettlementsRef.current = realSettlementsGeoJSON;
    gisCandidatesRef.current = gisCandidatesGeoJSON;
    healthRef.current = healthFacilitiesGeoJSON;
  }, [cellsGeoJSON, roadsGeoJSON, habitationsGeoJSON, sitesGeoJSON, flowGeoJSON, districtDetails, realSettlementsGeoJSON, gisCandidatesGeoJSON, healthFacilitiesGeoJSON]);

  // Safe source updater
  const updateSource = useCallback((sourceId: string, data: any) => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;
    try {
      const src = map.getSource(sourceId) as maplibregl.GeoJSONSource | undefined;
      if (src && data) {
        src.setData(data);
      }
    } catch (e) {
      console.warn(`Could not update source ${sourceId}:`, e);
    }
  }, []);

  // Fit to Wayanad bounds
  const handleFitBounds = useCallback(() => {
    const map = mapRef.current;
    if (!map) return;
    const bbox = districtRef.current?.bbox || WAYANAD_BBOX;
    map.fitBounds(
      [
        [bbox[0], bbox[1]],
        [bbox[2], bbox[3]],
      ],
      { padding: 40, duration: 1200, maxZoom: 12 }
    );
  }, []);

  // Setup all GIS layers in strict hierarchical visual order (Section 16)
  const setupLayers = useCallback((map: maplibregl.Map) => {
    // 0. District Boundary Source & Layer
    const boundaryData = districtRef.current?.boundary_geojson
      ? { type: 'FeatureCollection', features: [districtRef.current.boundary_geojson] }
      : {
          type: 'FeatureCollection',
          features: [
            {
              type: 'Feature',
              properties: { name: 'Wayanad District' },
              geometry: {
                type: 'Polygon',
                coordinates: [[
                  [WAYANAD_BBOX[0], WAYANAD_BBOX[1]],
                  [WAYANAD_BBOX[2], WAYANAD_BBOX[1]],
                  [WAYANAD_BBOX[2], WAYANAD_BBOX[3]],
                  [WAYANAD_BBOX[0], WAYANAD_BBOX[3]],
                  [WAYANAD_BBOX[0], WAYANAD_BBOX[1]],
                ]],
              },
            },
          ],
        };

    if (!map.getSource('district-src')) {
      map.addSource('district-src', {
        type: 'geojson',
        data: boundaryData as any,
      });
    }

    // 1. Cells Source & Layers (Multi-Hazard Geographical Zones)
    if (!map.getSource('cells-src')) {
      map.addSource('cells-src', {
        type: 'geojson',
        data: (cellsRef.current as any) || { type: 'FeatureCollection', features: [] },
      });
    }

    if (!map.getLayer('cells-fill')) {
      map.addLayer({
        id: 'cells-fill',
        type: 'fill',
        source: 'cells-src',
        paint: {
          'fill-color': [
            'match',
            ['get', 'hazard_class'],
            'Red', 'rgba(239, 68, 68, 0.58)',
            'Amber', 'rgba(245, 158, 11, 0.50)',
            'Green', 'rgba(34, 197, 94, 0.42)',
            'rgba(148, 163, 184, 0.10)',
          ],
          'fill-outline-color': 'rgba(255, 255, 255, 0.30)',
        },
      });
    }

    if (!map.getLayer('cells-outline')) {
      map.addLayer({
        id: 'cells-outline',
        type: 'line',
        source: 'cells-src',
        paint: {
          'line-color': [
            'match',
            ['get', 'hazard_class'],
            'Red', '#dc2626',
            'Amber', '#d97706',
            'Green', '#16a34a',
            '#94a3b8',
          ],
          'line-width': [
            'interpolate',
            ['linear'],
            ['zoom'],
            9, 0.5,
            12, 1.2,
            15, 2.0,
          ],
          'line-opacity': 0.70,
        },
      });
    }

    // 2. District Outline (Above hazard cells)
    if (!map.getLayer('district-outline')) {
      map.addLayer({
        id: 'district-outline',
        type: 'line',
        source: 'district-src',
        paint: {
          'line-color': '#38bdf8',
          'line-width': 2.0,
          'line-dasharray': [4, 2],
          'line-opacity': 0.75,
        },
      });
    }

    // 3. Roads Source & Layers (Visible OVER hazard polygons, Section 5)
    if (!map.getSource('roads-src')) {
      map.addSource('roads-src', {
        type: 'geojson',
        data: (roadsRef.current as any) || { type: 'FeatureCollection', features: [] },
      });
    }

    // Road Casing (Subtle dark outline for maximum legibility over colored cells)
    if (!map.getLayer('roads-casing')) {
      map.addLayer({
        id: 'roads-casing',
        type: 'line',
        source: 'roads-src',
        paint: {
          'line-color': 'rgba(15, 23, 42, 0.85)',
          'line-width': [
            'interpolate',
            ['linear'],
            ['zoom'],
            9, 2.5,
            12, 4.5,
            15, 7.0,
          ],
          'line-opacity': 0.85,
        },
      });
    }

    // Road Center Lines — split into 3 per-status layers (dasharray can't use expressions)
    if (!map.getLayer('roads-normal')) {
      map.addLayer({
        id: 'roads-normal',
        type: 'line',
        source: 'roads-src',
        filter: ['==', ['get', 'status'], 'normal'],
        paint: {
          'line-color': '#f8fafc',
          'line-width': ['interpolate', ['linear'], ['zoom'], 9, 1.2, 12, 2.5, 15, 4.0],
          'line-opacity': 0.92,
        },
      });
    }

    if (!map.getLayer('roads-caution')) {
      map.addLayer({
        id: 'roads-caution',
        type: 'line',
        source: 'roads-src',
        filter: ['==', ['get', 'status'], 'high_risk'],
        paint: {
          'line-color': '#f59e0b',
          'line-width': ['interpolate', ['linear'], ['zoom'], 9, 1.2, 12, 2.5, 15, 4.0],
          'line-dasharray': [4, 1],
          'line-opacity': 0.92,
        },
      });
    }

    if (!map.getLayer('roads-disrupted')) {
      map.addLayer({
        id: 'roads-disrupted',
        type: 'line',
        source: 'roads-src',
        filter: ['==', ['get', 'status'], 'disrupted'],
        paint: {
          'line-color': '#ef4444',
          'line-width': ['interpolate', ['linear'], ['zoom'], 9, 1.2, 12, 2.5, 15, 4.0],
          'line-dasharray': [3, 2],
          'line-opacity': 0.95,
        },
      });
    }


    // 4. Flows Source & Layer (Relocation Assignment Paths)
    if (!map.getSource('flows-src')) {
      map.addSource('flows-src', {
        type: 'geojson',
        data: (flowsRef.current as any) || { type: 'FeatureCollection', features: [] },
      });
    }

    if (!map.getLayer('flows-lines')) {
      map.addLayer({
        id: 'flows-lines',
        type: 'line',
        source: 'flows-src',
        paint: {
          'line-color': '#0ea5e9',
          'line-width': 2.5,
          'line-dasharray': [3, 2],
          'line-opacity': 0.85,
        },
      });
    }

    // 5. Incidents Source & Layer (Historical Disaster Events)
    const incidentsData = districtRef.current?.incidents_geojson || {
      type: 'FeatureCollection',
      features: [
        {
          type: 'Feature',
          id: 'EV-2024-WYND-01',
          geometry: { type: 'Point', coordinates: [76.1315, 11.5342] },
          properties: {
            id: 'EV-2024-WYND-01',
            name: 'Meppadi Chooralmala Debris Flow',
            date: '2024-07-30',
            hazard_type: 'landslide',
            description: 'Catastrophic rainfall-triggered debris flow and slope failure along Iruvazhinji river basin.',
          },
        },
        {
          type: 'Feature',
          id: 'EV-2019-WYND-01',
          geometry: { type: 'Point', coordinates: [76.1287, 11.5208] },
          properties: {
            id: 'EV-2019-WYND-01',
            name: 'Puthumala Landslide',
            date: '2019-08-08',
            hazard_type: 'landslide',
            description: 'Heavy monsoon-induced massive landslide wiping out plantation settlement.',
          },
        },
      ],
    };

    if (!map.getSource('incidents-src')) {
      map.addSource('incidents-src', {
        type: 'geojson',
        data: incidentsData as any,
      });
    }

    if (!map.getLayer('incidents-halo')) {
      map.addLayer({
        id: 'incidents-halo',
        type: 'circle',
        source: 'incidents-src',
        paint: {
          'circle-radius': 16,
          'circle-color': 'rgba(239, 68, 68, 0.25)',
          'circle-stroke-width': 1.5,
          'circle-stroke-color': '#ef4444',
        },
      });
    }

    if (!map.getLayer('incidents-points')) {
      map.addLayer({
        id: 'incidents-points',
        type: 'circle',
        source: 'incidents-src',
        paint: {
          'circle-radius': 7,
          'circle-color': '#dc2626',
          'circle-stroke-width': 2,
          'circle-stroke-color': '#ffffff',
        },
      });
    }

    // 6. Candidate Relocation Sites Source & Layer (Destinations, Section 8)
    if (!map.getSource('sites-src')) {
      map.addSource('sites-src', {
        type: 'geojson',
        data: (sitesRef.current as any) || { type: 'FeatureCollection', features: [] },
      });
    }

    if (!map.getLayer('sites-halo')) {
      map.addLayer({
        id: 'sites-halo',
        type: 'circle',
        source: 'sites-src',
        paint: {
          'circle-radius': 18,
          'circle-color': [
            'case',
            ['<=', ['get', 'remaining_capacity'], 0], 'rgba(239, 68, 68, 0.25)',
            ['<', ['/', ['get', 'remaining_capacity'], ['get', 'final_capacity']], 0.25], 'rgba(245, 158, 11, 0.25)',
            'rgba(16, 185, 129, 0.25)',
          ],
          'circle-stroke-width': 1.5,
          'circle-stroke-color': [
            'case',
            ['<=', ['get', 'remaining_capacity'], 0], '#ef4444',
            ['<', ['/', ['get', 'remaining_capacity'], ['get', 'final_capacity']], 0.25], '#f59e0b',
            '#10b981',
          ],
        },
      });
    }

    if (!map.getLayer('sites-points')) {
      map.addLayer({
        id: 'sites-points',
        type: 'circle',
        source: 'sites-src',
        paint: {
          'circle-radius': 9,
          'circle-color': [
            'case',
            ['<=', ['get', 'remaining_capacity'], 0], '#ef4444',
            ['<', ['/', ['get', 'remaining_capacity'], ['get', 'final_capacity']], 0.25], '#f59e0b',
            '#10b981',
          ],
          'circle-stroke-width': 2.5,
          'circle-stroke-color': '#ffffff',
          'circle-opacity': 0.95,
        },
      });
    }

    // 7. Habitations Source & Layer (Settlements, Section 6 & 7)
    if (!map.getSource('habitations-src')) {
      map.addSource('habitations-src', {
        type: 'geojson',
        data: (habsRef.current as any) || { type: 'FeatureCollection', features: [] },
      });
    }

    // Habitations Pulse Halo for Immediate Priority
    if (!map.getLayer('habitations-halo')) {
      map.addLayer({
        id: 'habitations-halo',
        type: 'circle',
        source: 'habitations-src',
        paint: {
          'circle-radius': [
            'interpolate',
            ['linear'],
            ['get', 'population'],
            100, 14,
            800, 24,
          ],
          'circle-color': [
            'match',
            ['get', 'bucket'],
            'Immediate', 'rgba(239, 68, 68, 0.28)',
            'Short-term', 'rgba(249, 115, 22, 0.20)',
            'Medium-term', 'rgba(234, 179, 8, 0.15)',
            'rgba(148, 163, 184, 0.10)',
          ],
          'circle-stroke-width': 1.5,
          'circle-stroke-color': [
            'match',
            ['get', 'bucket'],
            'Immediate', '#ef4444',
            'Short-term', '#f97316',
            'Medium-term', '#eab308',
            '#94a3b8',
          ],
        },
      });
    }

    if (!map.getLayer('habitations-points')) {
      map.addLayer({
        id: 'habitations-points',
        type: 'circle',
        source: 'habitations-src',
        paint: {
          'circle-radius': [
            'interpolate',
            ['linear'],
            ['get', 'population'],
            100, 8,
            800, 16,
          ],
          'circle-color': [
            'match',
            ['get', 'bucket'],
            'Immediate', '#dc2626',
            'Short-term', '#ea580c',
            'Medium-term', '#d97706',
            '#64748b',
          ],
          'circle-stroke-width': 2.5,
          'circle-stroke-color': '#ffffff',
          'circle-opacity': 0.95,
        },
      });
    }

    // 8. Real OSM Settlements & Real GIS-Screened Candidates (Non-Synthetic Real-Data Layers)
    if (!map.getSource('real-settlements-src')) {
      map.addSource('real-settlements-src', {
        type: 'geojson',
        data: (realSettlementsRef.current as any) || { type: 'FeatureCollection', features: [] },
      });
    }
    if (!map.getLayer('real-settlements-points')) {
      map.addLayer({
        id: 'real-settlements-points',
        type: 'circle',
        source: 'real-settlements-src',
        paint: {
          'circle-radius': 5.5,
          'circle-color': [
            'match',
            ['get', 'hazard_class'],
            'Red', '#dc2626',
            'Amber', '#f59e0b',
            'Green', '#10b981',
            '#64748b',
          ],
          'circle-stroke-width': 1.5,
          'circle-stroke-color': '#ffffff',
          'circle-opacity': 0.9,
        },
      });
    }

    if (!map.getSource('gis-candidates-src')) {
      map.addSource('gis-candidates-src', {
        type: 'geojson',
        data: (gisCandidatesRef.current as any) || { type: 'FeatureCollection', features: [] },
      });
    }
    if (!map.getLayer('gis-candidates-points')) {
      map.addLayer({
        id: 'gis-candidates-points',
        type: 'circle',
        source: 'gis-candidates-src',
        paint: {
          'circle-radius': 8.5,
          'circle-color': '#06b6d4',
          'circle-stroke-width': 2.5,
          'circle-stroke-color': '#ffffff',
          'circle-opacity': 0.95,
        },
      });
    }

    map.on('click', 'real-settlements-points', (e: maplibregl.MapLayerMouseEvent) => {
      if (e.features && e.features[0]) {
        const p = e.features[0].properties as any;
        const coordinates = (e.features[0].geometry as any).coordinates.slice();
        if (popupRef.current) popupRef.current.remove();
        popupRef.current = new maplibregl.Popup({ closeButton: true, maxWidth: '320px', offset: 10 })
          .setLngLat(coordinates)
          .setHTML(`
            <div style="font-family: var(--font-sans); padding: 4px;">
              <div style="display: flex; justify-content: space-between; align-items: center; gap: 8px;">
                <strong style="color: #fff; font-size: 0.95rem;">${p.name}</strong>
                <span style="font-size: 0.68rem; font-weight: 700; color: #38bdf8; border: 1px solid #38bdf8; padding: 1px 6px; border-radius: 4px;">OSM ${p.place_type || 'place'}</span>
              </div>
              <div style="font-size: 0.72rem; color: #94a3b8; margin: 4px 0 8px;">Hazard: <strong style="color: #f8fafc;">${p.hazard_class} (${p.combined_hazard ?? 'N/A'})</strong> &bull; Match: ${p.matching_status}</div>
              <div style="font-size: 0.74rem; color: #cbd5e1; background: rgba(0,0,0,0.35); padding: 7px; border-radius: 6px;">
                <div>Population: <strong>${p.population ?? 'Unavailable'}</strong> (${p.population_status})</div>
                <div>Vulnerability: <strong>${p.vulnerability_index ?? 'N/A'}</strong> (${p.vulnerability_quality_status || 'partial'})</div>
                <div>Health Access: <strong>${p.dist_health_m ? `${p.dist_health_m} m` : 'N/A'}</strong></div>
              </div>
              <div style="font-size: 0.68rem; color: #fcd34d; margin-top: 6px;">Household survey demographics unavailable (non-fabricated).</div>
            </div>
          `)
          .addTo(map);
      }
    });

    map.on('click', 'gis-candidates-points', (e: maplibregl.MapLayerMouseEvent) => {
      if (e.features && e.features[0]) {
        const p = e.features[0].properties as any;
        const coordinates = (e.features[0].geometry as any).coordinates.slice();
        if (popupRef.current) popupRef.current.remove();
        popupRef.current = new maplibregl.Popup({ closeButton: true, maxWidth: '330px', offset: 10 })
          .setLngLat(coordinates)
          .setHTML(`
            <div style="font-family: var(--font-sans); padding: 4px;">
              <div style="display: flex; justify-content: space-between; align-items: center; gap: 6px;">
                <strong style="color: #fff; font-size: 0.9rem;">${p.name}</strong>
                <span style="font-size: 0.66rem; font-weight: 700; color: #fcd34d; border: 1px solid #f59e0b; padding: 1px 6px; border-radius: 4px;">GIS SCREENED (UNVERIFIED)</span>
              </div>
              <div style="font-size: 0.74rem; color: #cbd5e1; background: rgba(0,0,0,0.35); padding: 7px; border-radius: 6px; margin-top: 6px;">
                <div>Hazard: <strong>${p.hazard_score}</strong> (Green) &bull; Slope: <strong>${p.slope_deg}°</strong></div>
                <div>LULC: <strong>${p.lulc_class}</strong></div>
                <div>Road: <strong>${p.dist_road_m} m</strong> &bull; Health: <strong>${p.dist_health_m ?? 'N/A'} m</strong></div>
                <div>Capacity: <strong style="color: #fca5a5;">${p.capacity_status}</strong> (Field survey required)</div>
              </div>
            </div>
          `)
          .addTo(map);
      }
    });

    if (!map.getSource('health-src')) {
      map.addSource('health-src', {
        type: 'geojson',
        data: (healthRef.current as any) || { type: 'FeatureCollection', features: [] },
      });
    }
    if (!map.getLayer('health-points')) {
      map.addLayer({
        id: 'health-points',
        type: 'circle',
        source: 'health-src',
        paint: {
          'circle-radius': 4.5,
          'circle-color': '#ec4899',
          'circle-stroke-width': 1.2,
          'circle-stroke-color': '#ffffff',
          'circle-opacity': 0.85,
        },
      });
    }

    // Interactivity: Rich Context Popups

    // Hazard Grid Cell Click Popup
    map.on('click', 'cells-fill', (e: maplibregl.MapLayerMouseEvent) => {
      if (e.features && e.features[0]) {
        const p = e.features[0].properties as any;
        const coordinates = e.lngLat;
        const hClass = p.hazard_class || 'Unknown';
        const badgeColor = hClass === 'Red' ? '#ef4444' : hClass === 'Amber' ? '#f59e0b' : '#10b981';
        const badgeBg = hClass === 'Red' ? 'rgba(239, 68, 68, 0.2)' : hClass === 'Amber' ? 'rgba(245, 158, 11, 0.2)' : 'rgba(16, 185, 129, 0.2)';
        const zoneDesc =
          hClass === 'Red'
            ? 'High Hazard Zone (Relocation Priority)'
            : hClass === 'Amber'
            ? 'Moderate Risk Zone (Buffer / Monitoring)'
            : 'Lower Hazard Zone (Relocation Suitable)';

        if (popupRef.current) popupRef.current.remove();
        popupRef.current = new maplibregl.Popup({ closeButton: true, maxWidth: '320px', offset: 8 })
          .setLngLat(coordinates)
          .setHTML(`
            <div style="font-family: var(--font-sans); padding: 4px;">
              <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 6px;">
                <span style="font-size: 0.72rem; font-family: var(--font-mono); color: #94a3b8;">${p.id || 'Hazard Cell'}</span>
                <span style="background: ${badgeBg}; color: ${badgeColor}; border: 1px solid ${badgeColor}; font-size: 0.72rem; font-weight: 800; padding: 2px 7px; border-radius: 4px; text-transform: uppercase;">
                  ${hClass} Zone
                </span>
              </div>
              <div style="font-size: 0.82rem; font-weight: 700; color: #f8fafc; margin-bottom: 8px;">
                ${zoneDesc}
              </div>
              <div style="background: rgba(0,0,0,0.35); padding: 8px; border-radius: 6px; font-size: 0.74rem; display: grid; grid-template-columns: 1fr 1fr; gap: 6px;">
                <div>
                  <span style="color: #94a3b8; display: block;">Combined Hazard:</span>
                  <strong style="color: ${badgeColor}; font-size: 0.95rem; font-family: var(--font-mono);">${p.combined_hazard}</strong>
                </div>
                <div>
                  <span style="color: #94a3b8; display: block;">Landslide Score:</span>
                  <strong style="color: #f8fafc; font-family: var(--font-mono);">${p.landslide_score ?? 'N/A'}</strong>
                </div>
                <div>
                  <span style="color: #94a3b8; display: block;">Flood Score:</span>
                  <strong style="color: #f8fafc; font-family: var(--font-mono);">${p.flood_score ?? 'N/A'}</strong>
                </div>
                <div>
                  <span style="color: #94a3b8; display: block;">Slope Angle:</span>
                  <strong style="color: #f8fafc; font-family: var(--font-mono);">${p.slope_deg ? `${p.slope_deg}°` : 'N/A'}</strong>
                </div>
              </div>
              ${p.lulc_class ? `<div style="font-size: 0.7rem; color: #94a3b8; margin-top: 6px;">Land Cover: <strong style="color: #cbd5e1;">${p.lulc_class}</strong></div>` : ''}
            </div>
          `)
          .addTo(map);
      }
    });

    // Roads Click Popup (registered on all three split layers)
    const handleRoadClick = (e: maplibregl.MapLayerMouseEvent) => {
      if (e.features && e.features[0]) {
        const p = e.features[0].properties as any;
        const coordinates = e.lngLat;
        const statusColor = p.status === 'disrupted' ? '#ef4444' : p.status === 'high_risk' ? '#f59e0b' : '#38bdf8';
        const statusLabel = p.status === 'disrupted' ? 'Blocked / Disrupted' : p.status === 'high_risk' ? 'Caution / High Risk' : 'Normal Operational';

        if (popupRef.current) popupRef.current.remove();
        popupRef.current = new maplibregl.Popup({ closeButton: true, maxWidth: '320px', offset: 8 })
          .setLngLat(coordinates)
          .setHTML(`
            <div style="font-family: var(--font-sans); padding: 4px;">
              <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 6px;">
                <span style="font-size: 0.72rem; font-family: var(--font-mono); color: #94a3b8;">${p.id}</span>
                <span style="background: ${statusColor}25; color: ${statusColor}; border: 1px solid ${statusColor}; font-size: 0.7rem; font-weight: 800; padding: 2px 6px; border-radius: 4px;">
                  ${statusLabel}
                </span>
              </div>
              <h4 style="font-size: 0.88rem; font-weight: 700; color: #f8fafc; margin: 0 0 4px;">${p.name}</h4>
              <div style="font-size: 0.72rem; color: #94a3b8; margin-bottom: 6px;">
                Type: <strong style="color: #cbd5e1; text-transform: capitalize;">${p.highway} Highway</strong> &bull; Speed Limit: <strong style="color: #cbd5e1;">${p.speed_limit_kmh} km/h</strong>
              </div>
              <p style="font-size: 0.74rem; color: #cbd5e1; background: rgba(0,0,0,0.35); padding: 6px 8px; border-radius: 6px; margin: 0; line-height: 1.4;">
                ${p.description}
              </p>
            </div>
          `)
          .addTo(map);
      }
    };
    map.on('click', 'roads-normal', handleRoadClick);
    map.on('click', 'roads-caution', handleRoadClick);
    map.on('click', 'roads-disrupted', handleRoadClick);


    // Habitation Click
    map.on('click', 'habitations-points', (e: maplibregl.MapLayerMouseEvent) => {
      if (e.features && e.features[0]) {
        const props = e.features[0].properties as any;
        const coordinates = (e.features[0].geometry as any).coordinates.slice();

        const habObj: Habitation = {
          ...props,
          vulnerability_breakdown_json: typeof props.vulnerability_breakdown_json === 'string' ? JSON.parse(props.vulnerability_breakdown_json) : props.vulnerability_breakdown_json,
          urgency_breakdown_json: typeof props.urgency_breakdown_json === 'string' ? JSON.parse(props.urgency_breakdown_json) : props.urgency_breakdown_json,
          decision_reasons_json: typeof props.decision_reasons_json === 'string' ? JSON.parse(props.decision_reasons_json) : props.decision_reasons_json,
        };

        onSelectHabitation(habObj);

        if (popupRef.current) popupRef.current.remove();
        const bucketColor = habObj.bucket === 'Immediate' ? '#ef4444' : habObj.bucket === 'Short-term' ? '#f59e0b' : '#38bdf8';

        popupRef.current = new maplibregl.Popup({ closeButton: true, maxWidth: '320px', offset: 12 })
          .setLngLat(coordinates)
          .setHTML(`
            <div style="font-family: var(--font-sans); padding: 4px;">
              <div style="display: flex; align-items: center; justify-content: space-between; gap: 8px;">
                <div style="display: flex; align-items: center; gap: 5px;">
                  <span style="font-size: 1rem;">🏠</span>
                  <h4 style="font-size: 0.95rem; font-weight: 800; color: #ffffff; margin: 0;">${habObj.name}</h4>
                </div>
                <span style="background: ${bucketColor}25; color: ${bucketColor}; border: 1px solid ${bucketColor}60; font-size: 0.7rem; font-weight: 700; padding: 2px 6px; border-radius: 4px;">
                  ${habObj.bucket} Priority
                </span>
              </div>
              <div style="font-size: 0.72rem; color: #94a3b8; font-family: var(--font-mono); margin: 2px 0 8px;">${habObj.id}</div>
              
              <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 6px; font-size: 0.75rem; background: rgba(0,0,0,0.35); padding: 8px; border-radius: 6px; margin-bottom: 8px;">
                <div>Population: <strong style="color: #fff;">${habObj.population}</strong></div>
                <div>Households: <strong style="color: #fff;">${habObj.households}</strong></div>
                <div>Hazard Score: <strong style="color: #fca5a5;">${typeof habObj.hazard_score === 'number' ? habObj.hazard_score.toFixed(3) : habObj.hazard_score}</strong></div>
                <div>Urgency Score: <strong style="color: ${bucketColor}; font-family: var(--font-mono);">${typeof habObj.urgency_score === 'number' ? habObj.urgency_score.toFixed(3) : habObj.urgency_score}</strong></div>
              </div>

              <div style="background: rgba(56, 189, 248, 0.1); border: 1px solid rgba(56, 189, 248, 0.25); padding: 6px 8px; border-radius: 6px; font-size: 0.75rem;">
                <div style="color: #94a3b8; font-size: 0.68rem; text-transform: uppercase; font-weight: 700;">Relocation Decision</div>
                <div style="color: ${habObj.assigned_site_id ? '#6ee7b7' : '#fca5a5'}; font-weight: 600; margin-top: 2px;">
                  ${habObj.assigned_site_id ? `Assigned to: ${habObj.assigned_site_id}` : 'Unassigned (Seeking Capacity)'}
                </div>
              </div>
            </div>
          `)
          .addTo(map);
      }
    });

    // Relocation Site Click
    map.on('click', 'sites-points', (e: maplibregl.MapLayerMouseEvent) => {
      if (e.features && e.features[0]) {
        const props = e.features[0].properties as any;
        const coordinates = (e.features[0].geometry as any).coordinates.slice();

        const siteObj: Site = {
          ...props,
          screening_reasons_json: typeof props.screening_reasons_json === 'string' ? JSON.parse(props.screening_reasons_json) : props.screening_reasons_json,
        };

        onSelectSite(siteObj);

        if (popupRef.current) popupRef.current.remove();
        const capStatus = siteObj.remaining_capacity <= 0 ? 'Full' : siteObj.remaining_capacity / siteObj.final_capacity < 0.25 ? 'Near Capacity' : 'Available';
        const capColor = capStatus === 'Full' ? '#ef4444' : capStatus === 'Near Capacity' ? '#f59e0b' : '#10b981';

        popupRef.current = new maplibregl.Popup({ closeButton: true, maxWidth: '320px', offset: 12 })
          .setLngLat(coordinates)
          .setHTML(`
            <div style="font-family: var(--font-sans); padding: 4px;">
              <div style="display: flex; align-items: center; justify-content: space-between; gap: 8px;">
                <div style="display: flex; align-items: center; gap: 5px;">
                  <span style="font-size: 1rem;">📍</span>
                  <h4 style="font-size: 0.95rem; font-weight: 800; color: #10b981; margin: 0;">${siteObj.name}</h4>
                </div>
                <span style="background: ${capColor}25; color: ${capColor}; border: 1px solid ${capColor}; font-size: 0.7rem; font-weight: 800; padding: 2px 6px; border-radius: 4px;">
                  ${capStatus}
                </span>
              </div>
              <div style="font-size: 0.72rem; color: #94a3b8; font-family: var(--font-mono); margin: 2px 0 8px;">${siteObj.id} &bull; ${siteObj.tier === 'permanent_site' ? 'Permanent Site' : 'Temporary Shelter'}</div>
              
              <div style="background: rgba(0,0,0,0.35); padding: 8px; border-radius: 6px; margin-bottom: 8px; font-size: 0.75rem;">
                <div style="display: flex; justify-content: space-between; margin-bottom: 4px;">
                  <span>Carrying Capacity:</span>
                  <strong style="color: #10b981; font-size: 0.9rem; font-family: var(--font-mono);">${siteObj.final_capacity} persons</strong>
                </div>
                <div style="display: flex; justify-content: space-between; margin-bottom: 4px;">
                  <span>Allocated Population:</span>
                  <strong style="color: #ffffff;">${siteObj.allocated_population}</strong>
                </div>
                <div style="display: flex; justify-content: space-between;">
                  <span>Remaining Capacity:</span>
                  <strong style="color: ${siteObj.remaining_capacity > 0 ? '#6ee7b7' : '#f87171'}; font-family: var(--font-mono);">${siteObj.remaining_capacity} persons</strong>
                </div>
              </div>

              <div style="font-size: 0.72rem; color: #94a3b8;">
                Limiting Bottleneck: <strong style="color: #f59e0b; text-transform: uppercase;">${siteObj.limiting_factor}</strong>
              </div>
            </div>
          `)
          .addTo(map);
      }
    });

    // Historical Incident Click
    map.on('click', 'incidents-points', (e: maplibregl.MapLayerMouseEvent) => {
      if (e.features && e.features[0]) {
        const p = e.features[0].properties as any;
        const coordinates = (e.features[0].geometry as any).coordinates.slice();

        if (popupRef.current) popupRef.current.remove();
        popupRef.current = new maplibregl.Popup({ closeButton: true, maxWidth: '300px', offset: 12 })
          .setLngLat(coordinates)
          .setHTML(`
            <div style="font-family: var(--font-sans); padding: 4px;">
              <div style="display: flex; align-items: center; gap: 6px; color: #ef4444; font-weight: 800; font-size: 0.85rem; margin-bottom: 4px;">
                <span>⚠️ Historical Disaster Event</span>
              </div>
              <h4 style="font-size: 0.9rem; font-weight: 700; color: #ffffff; margin: 0 0 2px;">${p.name}</h4>
              <div style="font-size: 0.72rem; color: #f59e0b; font-weight: 600; margin-bottom: 6px;">Date: ${p.date} &bull; Type: ${p.hazard_type}</div>
              <p style="font-size: 0.74rem; color: #cbd5e1; line-height: 1.4; background: rgba(0,0,0,0.3); padding: 6px; border-radius: 6px;">
                ${p.description}
              </p>
            </div>
          `)
          .addTo(map);
      }
    });

    // Cursors
    ['habitations-points', 'sites-points', 'incidents-points', 'cells-fill', 'roads-normal', 'roads-caution', 'roads-disrupted'].forEach((layerId) => {
      map.on('mouseenter', layerId, () => { map.getCanvas().style.cursor = 'pointer'; });
      map.on('mouseleave', layerId, () => { map.getCanvas().style.cursor = ''; });
    });
  }, [onSelectHabitation, onSelectSite]);

  // Initialize Map instance with standard OSM raster tiles
  useEffect(() => {
    if (!mapContainer.current || mapRef.current) return;

    const bbox = districtRef.current?.bbox || WAYANAD_BBOX;

    const map = new maplibregl.Map({
      container: mapContainer.current,
      style: {
        version: 8,
        sources: {
          'base-raster': {
            type: 'raster',
            tiles: OSM_BASEMAP.tiles,
            tileSize: 256,
            attribution: OSM_BASEMAP.attribution,
          },
        },
        layers: [
          {
            id: 'base-raster-layer',
            type: 'raster',
            source: 'base-raster',
            minzoom: 0,
            maxzoom: 20,
          },
        ],
      },
      center: [(bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2],
      zoom: 10.3,
      pitch: 35,
    });

    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'top-right');
    map.addControl(new maplibregl.ScaleControl({ maxWidth: 100, unit: 'metric' }), 'bottom-left');

    map.on('load', () => {
      setupLayers(map);
    });

    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, [setupLayers]);

  // Live update GeoJSON layers when props arrive (Section 17: Performance)
  useEffect(() => {
    updateSource('cells-src', cellsGeoJSON);
  }, [cellsGeoJSON, updateSource]);

  useEffect(() => {
    updateSource('roads-src', roadsGeoJSON);
  }, [roadsGeoJSON, updateSource]);

  useEffect(() => {
    updateSource('habitations-src', habitationsGeoJSON);
  }, [habitationsGeoJSON, updateSource]);

  useEffect(() => {
    updateSource('sites-src', sitesGeoJSON);
  }, [sitesGeoJSON, updateSource]);

  useEffect(() => {
    updateSource('flows-src', flowGeoJSON);
  }, [flowGeoJSON, updateSource]);

  useEffect(() => {
    updateSource('real-settlements-src', realSettlementsGeoJSON);
  }, [realSettlementsGeoJSON, updateSource]);

  useEffect(() => {
    updateSource('gis-candidates-src', gisCandidatesGeoJSON);
  }, [gisCandidatesGeoJSON, updateSource]);

  useEffect(() => {
    updateSource('health-src', healthFacilitiesGeoJSON);
  }, [healthFacilitiesGeoJSON, updateSource]);

  useEffect(() => {
    if (districtDetails?.incidents_geojson) {
      updateSource('incidents-src', districtDetails.incidents_geojson);
    }
    if (districtDetails?.boundary_geojson) {
      updateSource('district-src', {
        type: 'FeatureCollection',
        features: [districtDetails.boundary_geojson],
      });
    }
  }, [districtDetails, updateSource]);

  // Update Layer Visibilities & Independent Sub-Toggles (Section 12)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;

    // District Boundary
    if (map.getLayer('district-outline')) {
      map.setLayoutProperty('district-outline', 'visibility', showBoundary ? 'visible' : 'none');
    }

    // Hazard Zones
    const activeClasses: string[] = [];
    if (showRedZone) activeClasses.push('Red');
    if (showAmberZone) activeClasses.push('Amber');
    if (showGreenZone) activeClasses.push('Green');

    const hazardVisibility = showCells && activeClasses.length > 0 ? 'visible' : 'none';
    if (map.getLayer('cells-fill')) {
      map.setLayoutProperty('cells-fill', 'visibility', hazardVisibility);
      map.setFilter('cells-fill', ['in', ['get', 'hazard_class'], ['literal', activeClasses]] as any);
    }
    if (map.getLayer('cells-outline')) {
      map.setLayoutProperty('cells-outline', 'visibility', hazardVisibility);
      map.setFilter('cells-outline', ['in', ['get', 'hazard_class'], ['literal', activeClasses]] as any);
    }

    // Roads Infrastructure
    const activeRoadStatuses: string[] = [];
    if (showNormalRoads) activeRoadStatuses.push('normal');
    if (showCautionRoads) activeRoadStatuses.push('high_risk');
    if (showDisruptedRoads) activeRoadStatuses.push('disrupted');

    // Toggle each split road layer independently
    if (map.getLayer('roads-casing')) {
      map.setLayoutProperty('roads-casing', 'visibility', showRoads ? 'visible' : 'none');
    }
    if (map.getLayer('roads-normal')) {
      map.setLayoutProperty('roads-normal', 'visibility', showRoads && showNormalRoads ? 'visible' : 'none');
    }
    if (map.getLayer('roads-caution')) {
      map.setLayoutProperty('roads-caution', 'visibility', showRoads && showCautionRoads ? 'visible' : 'none');
    }
    if (map.getLayer('roads-disrupted')) {
      map.setLayoutProperty('roads-disrupted', 'visibility', showRoads && showDisruptedRoads ? 'visible' : 'none');
    }

    // Habitations & Priority Bucket Filter (Demo Solver Mode only)
    const isDemo = dataMode === 'demo_solver';
    const habVisibility = isDemo && showHabitations ? 'visible' : 'none';
    const habFilter =
      habFilterBucket === 'all'
        ? null
        : ['==', ['get', 'bucket'], habFilterBucket];

    if (map.getLayer('habitations-points')) {
      map.setLayoutProperty('habitations-points', 'visibility', habVisibility);
      if (habFilter) map.setFilter('habitations-points', habFilter as any);
      else map.setFilter('habitations-points', null);
    }
    if (map.getLayer('habitations-halo')) {
      map.setLayoutProperty('habitations-halo', 'visibility', habVisibility);
      if (habFilter) map.setFilter('habitations-halo', habFilter as any);
      else map.setFilter('habitations-halo', null);
    }

    // Sites (Demo Solver Mode only)
    if (map.getLayer('sites-points')) {
      map.setLayoutProperty('sites-points', 'visibility', isDemo && showSites ? 'visible' : 'none');
    }
    if (map.getLayer('sites-halo')) {
      map.setLayoutProperty('sites-halo', 'visibility', isDemo && showSites ? 'visible' : 'none');
    }

    // Flows (Demo Solver Mode only)
    if (map.getLayer('flows-lines')) {
      map.setLayoutProperty('flows-lines', 'visibility', isDemo && showFlows ? 'visible' : 'none');
    }

    // Real-Data Mode Layers (OSM Settlements & GIS-Screened Candidates)
    if (map.getLayer('real-settlements-points')) {
      map.setLayoutProperty('real-settlements-points', 'visibility', !isDemo && showHabitations ? 'visible' : 'none');
    }
    if (map.getLayer('gis-candidates-points')) {
      map.setLayoutProperty('gis-candidates-points', 'visibility', !isDemo && showSites ? 'visible' : 'none');
    }
    if (map.getLayer('health-points')) {
      map.setLayoutProperty('health-points', 'visibility', !isDemo && showHealthFacilities ? 'visible' : 'none');
    }

    // Incidents
    if (map.getLayer('incidents-points')) {
      map.setLayoutProperty('incidents-points', 'visibility', showIncidents ? 'visible' : 'none');
    }
    if (map.getLayer('incidents-halo')) {
      map.setLayoutProperty('incidents-halo', 'visibility', showIncidents ? 'visible' : 'none');
    }
  }, [
    showBoundary,
    showCells,
    showRedZone,
    showAmberZone,
    showGreenZone,
    showRoads,
    showNormalRoads,
    showCautionRoads,
    showDisruptedRoads,
    showHabitations,
    habFilterBucket,
    showSites,
    showFlows,
    showIncidents,
    showHealthFacilities,
    dataMode,
  ]);

  // Fly to and highlight selected habitation and its assignment path (Section 13)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded() || !map.getLayer('habitations-points')) return;

    if (selectedHabitationId) {
      map.setPaintProperty('habitations-points', 'circle-stroke-color', [
        'case',
        ['==', ['get', 'id'], selectedHabitationId], '#38bdf8',
        '#ffffff',
      ]);
      map.setPaintProperty('habitations-points', 'circle-stroke-width', [
        'case',
        ['==', ['get', 'id'], selectedHabitationId], 5.0,
        2.5,
      ]);

      if (map.getLayer('flows-lines')) {
        map.setPaintProperty('flows-lines', 'line-width', [
          'case',
          ['==', ['get', 'habitation_id'], selectedHabitationId], 4.5,
          1.5,
        ]);
        map.setPaintProperty('flows-lines', 'line-color', [
          'case',
          ['==', ['get', 'habitation_id'], selectedHabitationId], '#f43f5e',
          '#0ea5e9',
        ]);
      }

      // Fly to habitation coordinates
      if (habitationsGeoJSON) {
        const feature = habitationsGeoJSON.features.find((f) => f.properties.id === selectedHabitationId);
        if (feature && feature.geometry && feature.geometry.coordinates) {
          map.flyTo({
            center: feature.geometry.coordinates,
            zoom: 12.5,
            speed: 1.2,
            curve: 1.3,
          });
        }
      }
    } else {
      map.setPaintProperty('habitations-points', 'circle-stroke-color', '#ffffff');
      map.setPaintProperty('habitations-points', 'circle-stroke-width', 2.5);
      if (map.getLayer('flows-lines')) {
        map.setPaintProperty('flows-lines', 'line-width', 2.5);
        map.setPaintProperty('flows-lines', 'line-color', '#0ea5e9');
      }
    }
  }, [selectedHabitationId, habitationsGeoJSON]);

  // Fly to selected site
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded() || !selectedSiteId || !sitesGeoJSON) return;
    const feature = sitesGeoJSON.features.find((f) => f.properties.id === selectedSiteId);
    if (feature && feature.geometry && feature.geometry.coordinates) {
      map.flyTo({
        center: feature.geometry.coordinates,
        zoom: 12.5,
        speed: 1.2,
        curve: 1.3,
      });
    }
  }, [selectedSiteId, sitesGeoJSON]);

  return (
    <div
      style={{
        position: 'relative',
        width: '100%',
        height: '100%',
        minHeight: '640px',
        borderRadius: '16px',
        overflow: 'hidden',
        border: '1px solid var(--border-color)',
        boxShadow: 'var(--shadow-card)',
      }}
    >
      {/* Map Container */}
      <div ref={mapContainer} style={{ width: '100%', height: '100%' }} />

      {/* Simulating Overlay Spinner */}
      {isSimulating && (
        <div
          style={{
            position: 'absolute',
            top: '16px',
            right: '60px',
            background: 'rgba(15, 23, 42, 0.85)',
            border: '1px solid rgba(56, 189, 248, 0.4)',
            padding: '6px 12px',
            borderRadius: '8px',
            zIndex: 10,
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
            fontSize: '0.75rem',
            color: '#38bdf8',
            backdropFilter: 'blur(8px)',
          }}
        >
          <span className="pulsing-dot-red" style={{ width: 8, height: 8 }} />
          <span>Updating GIS Risk Layers...</span>
        </div>
      )}

      {/* Floating GIS Layer Control Center (Section 12) */}
      <div
        className="glass-panel"
        style={{
          position: 'absolute',
          top: '16px',
          left: '16px',
          padding: '12px 14px',
          zIndex: 10,
          display: 'flex',
          flexDirection: 'column',
          gap: '10px',
          minWidth: controlsCollapsed ? 'auto' : '260px',
          maxWidth: '300px',
          maxHeight: 'calc(100% - 32px)',
          overflowY: 'auto',
          transition: 'all 0.2s ease',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.82rem', fontWeight: 700, color: '#f8fafc' }}>
            <Layers size={15} color="#38bdf8" />
            {!controlsCollapsed && <span>GIS Layer Controls</span>}
          </div>
          <button
            onClick={() => setControlsCollapsed(!controlsCollapsed)}
            style={{
              background: 'transparent',
              border: 'none',
              color: '#94a3b8',
              cursor: 'pointer',
              padding: '2px',
              display: 'flex',
              alignItems: 'center',
            }}
            title={controlsCollapsed ? 'Expand Controls' : 'Collapse Controls'}
          >
            {controlsCollapsed ? <Eye size={15} /> : <EyeOff size={15} />}
          </button>
        </div>

        {!controlsCollapsed && (
          <>
            {/* Quick Search Habitation or Site */}
            <div>
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && searchQuery.trim()) {
                    const q = searchQuery.trim().toLowerCase();
                    const habMatch = habitationsGeoJSON?.features.find((f) =>
                      f.properties.name.toLowerCase().includes(q) || f.properties.id.toLowerCase().includes(q)
                    );
                    if (habMatch) {
                      onSelectHabitation(habMatch.properties);
                      mapRef.current?.flyTo({ center: habMatch.geometry.coordinates, zoom: 13 });
                      return;
                    }
                    const siteMatch = sitesGeoJSON?.features.find((f) =>
                      f.properties.name.toLowerCase().includes(q) || f.properties.id.toLowerCase().includes(q)
                    );
                    if (siteMatch) {
                      onSelectSite(siteMatch.properties);
                      mapRef.current?.flyTo({ center: siteMatch.geometry.coordinates, zoom: 13 });
                    }
                  }
                }}
                placeholder="Search habitation or site (Enter)..."
                style={{
                  width: '100%',
                  padding: '5px 8px',
                  borderRadius: '6px',
                  border: '1px solid rgba(255,255,255,0.15)',
                  background: 'rgba(15, 23, 42, 0.7)',
                  color: '#f8fafc',
                  fontSize: '0.72rem',
                  outline: 'none',
                }}
              />
            </div>

            {/* Basemap Status Indicator */}
            <div>
              <div style={{ fontSize: '0.68rem', fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: '4px' }}>
                Base Map
              </div>
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '7px',
                  padding: '5px 8px',
                  borderRadius: '6px',
                  background: 'rgba(16, 185, 129, 0.12)',
                  border: '1px solid rgba(16, 185, 129, 0.3)',
                  fontSize: '0.72rem',
                  color: '#6ee7b7',
                  fontWeight: 600,
                }}
              >
                <span style={{ width: 7, height: 7, borderRadius: '50%', background: '#10b981', display: 'inline-block' }} />
                <span>OpenStreetMap (Standard Free)</span>
              </div>
            </div>

            {/* 1. Multi-Hazard Geographical Zones (Section 3) */}
            <div style={{ borderTop: '1px solid rgba(255,255,255,0.08)', paddingTop: '8px' }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '4px' }}>
                <span style={{ fontSize: '0.7rem', fontWeight: 700, color: '#f8fafc', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                  Hazard Zones (Polygons)
                </span>
                <input
                  type="checkbox"
                  checked={showCells}
                  onChange={(e) => setShowCells(e.target.checked)}
                  title="Toggle all hazard zones"
                />
              </div>

              {showCells && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', paddingLeft: '8px', borderLeft: '2px solid rgba(56, 189, 248, 0.3)' }}>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.72rem', cursor: 'pointer', color: '#fca5a5' }}>
                    <input type="checkbox" checked={showRedZone} onChange={(e) => setShowRedZone(e.target.checked)} />
                    <span style={{ width: 8, height: 8, background: '#ef4444', borderRadius: 2 }} />
                    <span>Red Zone (High Risk &ge; {redMin.toFixed(2)})</span>
                  </label>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.72rem', cursor: 'pointer', color: '#fcd34d' }}>
                    <input type="checkbox" checked={showAmberZone} onChange={(e) => setShowAmberZone(e.target.checked)} />
                    <span style={{ width: 8, height: 8, background: '#f59e0b', borderRadius: 2 }} />
                    <span>Amber Zone ({amberMin.toFixed(2)}-{redMin.toFixed(2)})</span>
                  </label>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.72rem', cursor: 'pointer', color: '#86efac' }}>
                    <input type="checkbox" checked={showGreenZone} onChange={(e) => setShowGreenZone(e.target.checked)} />
                    <span style={{ width: 8, height: 8, background: '#10b981', borderRadius: 2 }} />
                    <span>Green Zone (&lt; {amberMin.toFixed(2)})</span>
                  </label>
                </div>
              )}
            </div>

            {/* 2. Road Infrastructure (Section 5) */}
            <div style={{ borderTop: '1px solid rgba(255,255,255,0.08)', paddingTop: '8px' }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '4px' }}>
                <span style={{ fontSize: '0.7rem', fontWeight: 700, color: '#f8fafc', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                  Road Network Layer
                </span>
                <input
                  type="checkbox"
                  checked={showRoads}
                  onChange={(e) => setShowRoads(e.target.checked)}
                  title="Toggle road network layer"
                />
              </div>

              {showRoads && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', paddingLeft: '8px', borderLeft: '2px solid rgba(56, 189, 248, 0.3)' }}>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.72rem', cursor: 'pointer', color: '#cbd5e1' }}>
                    <input type="checkbox" checked={showNormalRoads} onChange={(e) => setShowNormalRoads(e.target.checked)} />
                    <span style={{ width: 12, height: 2, background: '#f8fafc' }} />
                    <span>Operational Highways</span>
                  </label>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.72rem', cursor: 'pointer', color: '#fcd34d' }}>
                    <input type="checkbox" checked={showCautionRoads} onChange={(e) => setShowCautionRoads(e.target.checked)} />
                    <span style={{ width: 12, height: 2, background: '#f59e0b' }} />
                    <span>Caution / Slope Ghat Roads</span>
                  </label>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.72rem', cursor: 'pointer', color: '#fca5a5' }}>
                    <input type="checkbox" checked={showDisruptedRoads} onChange={(e) => setShowDisruptedRoads(e.target.checked)} />
                    <span style={{ width: 12, height: 2, borderBottom: '2px dashed #ef4444' }} />
                    <span>Blocked / Disrupted Corridors</span>
                  </label>
                </div>
              )}
            </div>

            {/* 3. Habitations & Priorities (Section 6 & 7) */}
            <div style={{ borderTop: '1px solid rgba(255,255,255,0.08)', paddingTop: '8px' }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '4px' }}>
                <span style={{ fontSize: '0.7rem', fontWeight: 700, color: '#f8fafc', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                  Exposed Habitations 🏠
                </span>
                <input
                  type="checkbox"
                  checked={showHabitations}
                  onChange={(e) => setShowHabitations(e.target.checked)}
                />
              </div>

              {showHabitations && (
                <div style={{ display: 'flex', gap: '4px', marginTop: '4px' }}>
                  {(['all', 'Immediate', 'Short-term', 'Medium-term'] as const).map((bucket) => (
                    <button
                      key={bucket}
                      onClick={() => setHabFilterBucket(bucket)}
                      style={{
                        flex: 1,
                        padding: '3px 4px',
                        borderRadius: '4px',
                        border: habFilterBucket === bucket ? '1px solid #38bdf8' : '1px solid rgba(255,255,255,0.1)',
                        background: habFilterBucket === bucket ? 'rgba(56, 189, 248, 0.25)' : 'rgba(0,0,0,0.3)',
                        color: habFilterBucket === bucket ? '#ffffff' : '#94a3b8',
                        fontSize: '0.66rem',
                        fontWeight: 600,
                        cursor: 'pointer',
                        textTransform: 'capitalize',
                      }}
                    >
                      {bucket === 'all' ? 'All' : bucket === 'Immediate' ? 'Imm.' : bucket === 'Short-term' ? 'Short' : 'Med.'}
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* 4. Candidate Relocation Sites (Section 8 & 9) */}
            <div style={{ borderTop: '1px solid rgba(255,255,255,0.08)', paddingTop: '8px' }}>
              <label style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: '0.74rem', cursor: 'pointer', color: '#cbd5e1' }}>
                <span style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <MapPin size={13} color="#10b981" />
                  <span>Relocation Sites (Capacities)</span>
                </span>
                <input type="checkbox" checked={showSites} onChange={(e) => setShowSites(e.target.checked)} />
              </label>
            </div>

            {/* 5. Assignment Flows & Incidents */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '5px' }}>
              <label style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: '0.74rem', cursor: 'pointer', color: '#cbd5e1' }}>
                <span style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <Navigation size={13} color="#0ea5e9" />
                  <span>Indicative Assignment Links</span>
                </span>
                <input type="checkbox" checked={showFlows} onChange={(e) => setShowFlows(e.target.checked)} />
              </label>
              <label style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: '0.74rem', cursor: 'pointer', color: '#cbd5e1' }}>
                <span style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <AlertTriangle size={13} color="#ef4444" />
                  <span>Historical Disaster Events</span>
                </span>
                <input type="checkbox" checked={showIncidents} onChange={(e) => setShowIncidents(e.target.checked)} />
              </label>
              <label style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: '0.74rem', cursor: 'pointer', color: '#cbd5e1' }}>
                <span style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <span style={{ width: 9, height: 9, background: '#ec4899', borderRadius: '50%', display: 'inline-block' }} />
                  <span>OSM Health Facilities</span>
                </span>
                <input type="checkbox" checked={showHealthFacilities} onChange={(e) => setShowHealthFacilities(e.target.checked)} />
              </label>
              <label style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: '0.74rem', cursor: 'pointer', color: '#cbd5e1' }}>
                <span style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <ShieldCheck size={13} color="#38bdf8" />
                  <span>District Boundary Outline</span>
                </span>
                <input type="checkbox" checked={showBoundary} onChange={(e) => setShowBoundary(e.target.checked)} />
              </label>
            </div>

            {/* Quick Actions */}
            <div style={{ borderTop: '1px solid rgba(255,255,255,0.08)', paddingTop: '8px', display: 'flex', gap: '6px' }}>
              <button
                onClick={handleFitBounds}
                className="btn-secondary"
                style={{
                  flex: 1,
                  fontSize: '0.7rem',
                  padding: '5px 8px',
                  justifyContent: 'center',
                }}
              >
                <Maximize2 size={12} /> Fit Wayanad
              </button>
              <button
                onClick={() => {
                  onSelectHabitation(null);
                  onSelectSite(null);
                  handleFitBounds();
                }}
                className="btn-secondary"
                style={{
                  fontSize: '0.7rem',
                  padding: '5px 8px',
                  justifyContent: 'center',
                }}
                title="Reset Selection"
              >
                <RotateCcw size={12} />
              </button>
            </div>
          </>
        )}
      </div>

      {/* Floating GIS Legend (Section 11: Explicit distinction between Zones, Roads, Locations) */}
      <div
        className="glass-panel"
        style={{
          position: 'absolute',
          bottom: '24px',
          right: '16px',
          padding: '12px 16px',
          zIndex: 10,
          display: 'flex',
          gap: '16px',
          fontSize: '0.74rem',
          maxWidth: '560px',
        }}
      >
        {/* 1. Geographical Hazard Zones (Polygons) */}
        <div>
          <div style={{ fontWeight: 800, color: '#f8fafc', fontSize: '0.7rem', textTransform: 'uppercase', marginBottom: '5px', letterSpacing: '0.04em' }}>
            Hazard Zones (Polygons)
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <span style={{ width: 10, height: 10, background: '#ef4444', borderRadius: 2, border: '1px solid #b91c1c' }} />
              <span style={{ color: '#fca5a5' }}>Red (High Hazard &ge; {redMin.toFixed(2)})</span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <span style={{ width: 10, height: 10, background: '#f59e0b', borderRadius: 2, border: '1px solid #d97706' }} />
              <span style={{ color: '#fcd34d' }}>Amber ({amberMin.toFixed(2)}-{redMin.toFixed(2)})</span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <span style={{ width: 10, height: 10, background: '#10b981', borderRadius: 2, border: '1px solid #059669' }} />
              <span style={{ color: '#86efac' }}>Green (Lower Hazard &lt; {amberMin.toFixed(2)})</span>
            </div>
          </div>
        </div>

        {/* 2. Infrastructure & Evacuation Lifelines (Lines) */}
        <div style={{ borderLeft: '1px solid rgba(255,255,255,0.1)', paddingLeft: '14px' }}>
          <div style={{ fontWeight: 800, color: '#f8fafc', fontSize: '0.7rem', textTransform: 'uppercase', marginBottom: '5px', letterSpacing: '0.04em' }}>
            Infrastructure
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <span style={{ width: 12, height: 2, background: '#f8fafc' }} />
              <span>Normal Road</span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <span style={{ width: 12, height: 2, background: '#f59e0b' }} />
              <span style={{ color: '#fcd34d' }}>Caution Road</span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <span style={{ width: 12, height: 2, borderBottom: '2px dashed #ef4444' }} />
              <span style={{ color: '#fca5a5' }}>Disrupted Corridor</span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <span style={{ width: 12, height: 2, borderBottom: '2px dashed #0ea5e9' }} />
              <span style={{ color: '#38bdf8' }}>Indicative Link (Straight-Line)</span>
            </div>
          </div>
        </div>

        {/* 3. Entities & Locations (Markers) */}
        <div style={{ borderLeft: '1px solid rgba(255,255,255,0.1)', paddingLeft: '14px' }}>
          <div style={{ fontWeight: 800, color: '#f8fafc', fontSize: '0.7rem', textTransform: 'uppercase', marginBottom: '5px', letterSpacing: '0.04em' }}>
            Locations
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <span style={{ width: 9, height: 9, background: '#dc2626', borderRadius: '50%' }} />
              <span>🏠 Immediate Habitation</span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <span style={{ width: 9, height: 9, background: '#ea580c', borderRadius: '50%' }} />
              <span>🏠 Short-term Habitation</span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <span style={{ width: 9, height: 9, background: '#10b981', borderRadius: '50%', border: '1.5px solid #ffffff' }} />
              <span>📍 Relocation Site</span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <span style={{ width: 7, height: 7, background: '#dc2626', borderRadius: '50%' }} />
              <span>⚠️ Disaster Incident</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default MapLibreMap;
