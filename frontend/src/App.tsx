import React, { useEffect, useState, useCallback, useRef } from 'react';
import { Navbar, type NavView } from './components/Navbar';
import { KpiStrip } from './components/KpiStrip';
import { MapLibreMap } from './components/MapLibreMap';
import { WhatIfPanel } from './components/WhatIfPanel';
import { PriorityHabitationsList } from './components/PriorityHabitationsList';
import { PriorityTable } from './components/PriorityTable';
import { CapacityVisualizer } from './components/CapacityVisualizer';
import { DetailDrawer } from './components/DetailDrawer';
import { SiteDetailDrawer } from './components/SiteDetailDrawer';
import { ExportBar } from './components/ExportBar';
import { api } from './api/client';
import type { GeoJSONFeatureCollection, Habitation, Site, DistrictDetails, SystemStatus, RoadProperties } from './types';

export const App: React.FC = () => {
  const [district] = useState('wayanad');
  const [activeView, setActiveView] = useState<NavView>('map');
  const [isLoading, setIsLoading] = useState(false);
  const [lastUpdated, setLastUpdated] = useState<Date>(() => new Date());
  const hasInitializedRef = useRef(false);

  // Domain State
  const [cellsData, setCellsData] = useState<GeoJSONFeatureCollection | null>(null);
  const [roadsData, setRoadsData] = useState<GeoJSONFeatureCollection<RoadProperties> | null>(null);
  const [habitationsData, setHabitationsData] = useState<GeoJSONFeatureCollection<Habitation>>({ type: 'FeatureCollection', features: [] });
  const [habitationsList, setHabitationsList] = useState<Habitation[]>([]);
  const [sitesData, setSitesData] = useState<GeoJSONFeatureCollection<Site>>({ type: 'FeatureCollection', features: [] });
  const [sitesList, setSitesList] = useState<Site[]>([]);
  const [realSettlementsData, setRealSettlementsData] = useState<GeoJSONFeatureCollection | null>(null);
  const [gisCandidatesData, setGisCandidatesData] = useState<GeoJSONFeatureCollection | null>(null);
  const [healthFacilitiesData, setHealthFacilitiesData] = useState<GeoJSONFeatureCollection | null>(null);
  const [realAssessment, setRealAssessment] = useState<any>(null);
  const [dataMode, setDataMode] = useState<'real' | 'demo_solver'>('real');
  const [flowData, setFlowData] = useState<GeoJSONFeatureCollection | null>(null);
  const [districtDetails, setDistrictDetails] = useState<DistrictDetails | null>(null);
  const [systemStatus, setSystemStatus] = useState<SystemStatus | null>(null);

  // Scenario State
  const [activeScenarioId, setActiveScenarioId] = useState<string>('scen_wayanad_baseline');
  const [activeScenarioName, setActiveScenarioName] = useState<string>('Baseline Wayanad Relocation Plan');
  const [rainfallMultiplier, setRainfallMultiplier] = useState<number>(1.0);
  const [scenarioComparison, setScenarioComparison] = useState<any>(null);

  // Selected Entities
  const [selectedHabitation, setSelectedHabitation] = useState<Habitation | null>(null);
  const [selectedSite, setSelectedSite] = useState<Site | null>(null);

  const loadDashboardData = useCallback(
    async (scenarioIdToLoad?: string, multiplierToUse?: number) => {
      setIsLoading(true);
      try {
        const currentScenId = scenarioIdToLoad || activeScenarioId;
        const currentMultiplier = multiplierToUse !== undefined ? multiplierToUse : rainfallMultiplier;

        const [statusRes, distRes, cells, roads, habsGeo, habsTable, sitesGeo, flows, realSet, gisCands, healthGeo, realAss] = await Promise.all([
          api.getSystemStatus().catch(() => null),
          api.getDistrictDetails(district).catch(() => null),
          api.getCells(district, undefined, 4000, currentMultiplier).catch(() => null),
          api.getRoadsGeoJSON(district).catch(() => null),
          api.getHabitationsGeoJSON(district, currentScenId).catch(() => null),
          api.getPriorityTable(district, currentScenId).catch(() => []),
          api.getSitesGeoJSON(district, currentScenId).catch(() => null),
          api.getAssignmentFlows(currentScenId).catch(() => null),
          api.getRealSettlements(district).catch(() => null),
          api.getGisCandidates(district, 10).catch(() => null),
          api.getHealthFacilitiesGeoJSON(district).catch(() => null),
          api.getRealAssessment(district).catch(() => null),
        ]);

        if (statusRes) setSystemStatus(statusRes);
        if (distRes) setDistrictDetails(distRes);
        if (cells) setCellsData(cells);
        if (roads) setRoadsData(roads);
        if (habsGeo) setHabitationsData(habsGeo);
        if (habsTable && Array.isArray(habsTable)) setHabitationsList(habsTable);
        if (sitesGeo) {
          setSitesData(sitesGeo);
          setSitesList(sitesGeo.features.map((f) => f.properties));
        }
        if (flows) setFlowData(flows);
        if (realSet) setRealSettlementsData(realSet);
        if (gisCands) setGisCandidatesData(gisCands);
        if (healthGeo) setHealthFacilitiesData(healthGeo);
        if (realAss) setRealAssessment(realAss);

        if (currentScenId !== `scen_${district}_baseline`) {
          const cmp = await api.compareScenarios(`scen_${district}_baseline`, currentScenId).catch(() => null);
          setScenarioComparison(cmp);
        } else {
          setScenarioComparison(null);
        }

        setLastUpdated(new Date());
      } catch (err) {
        console.error('Failed to load dashboard data:', err);
      } finally {
        setIsLoading(false);
      }
    },
    [district, activeScenarioId, rainfallMultiplier]
  );

  useEffect(() => {
    if (hasInitializedRef.current) return;
    hasInitializedRef.current = true;
    queueMicrotask(() => {
      void loadDashboardData();
    });
  }, [loadDashboardData]);

  const handleSimulationComplete = (newScenId: string, newScenName: string, newMultiplier: number) => {
    setActiveScenarioId(newScenId);
    setActiveScenarioName(newScenName);
    setRainfallMultiplier(newMultiplier);
    loadDashboardData(newScenId, newMultiplier);
  };

  const handleSeedData = async () => {
    if (!confirm('Re-seed deterministic pilot dataset for Wayanad?')) return;
    setIsLoading(true);
    try {
      await api.seedDemoData(district);
      setRainfallMultiplier(1.0);
      setActiveScenarioId(`scen_${district}_baseline`);
      setActiveScenarioName('Baseline Wayanad Relocation Plan');
      await loadDashboardData(`scen_${district}_baseline`, 1.0);
    } catch (err: any) {
      alert(`Seed failed: ${err.message}`);
    } finally {
      setIsLoading(false);
    }
  };

  const unassignedPopulation = habitationsList
    .filter((h) => !h.assigned_site_id)
    .reduce((acc, h) => acc + (h.population || 0), 0);

  return (
    <div
      style={{
        minHeight: '100vh',
        display: 'flex',
        flexDirection: 'column',
        background: 'var(--bg-primary)',
        color: 'var(--text-main)',
      }}
    >
      <Navbar
        district={district}
        activeScenarioName={activeScenarioName}
        rainfallMultiplier={rainfallMultiplier}
        isSimulating={isLoading}
        systemStatus={systemStatus}
        lastUpdated={lastUpdated}
        onRefresh={() => loadDashboardData()}
        onSeedData={handleSeedData}
        activeView={activeView}
        setActiveView={setActiveView}
      />

      <main
        style={{
          flex: 1,
          display: 'flex',
          flexDirection: 'column',
          padding: '0 16px 20px',
          gap: '14px',
          maxWidth: '1920px',
          margin: '0 auto',
          width: '100%',
        }}
      >
        <KpiStrip
          habitations={habitationsList}
          sites={sitesList}
          rainfallMultiplier={rainfallMultiplier}
          activeScenarioName={activeScenarioName}
        />

        {/* 1. Overview Page */}
        {activeView === 'overview' && (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: '14px' }}>
            <div className="glass-panel" style={{ padding: '18px 20px', display: 'flex', flexDirection: 'column', gap: '10px' }}>
              <h3 style={{ fontSize: '1rem', fontWeight: 800, color: '#ffffff' }}>
                District Operational Summary — {districtDetails?.name || 'Wayanad'}
              </h3>
              <p style={{ fontSize: '0.8rem', color: '#94a3b8', lineHeight: 1.5 }}>
                Proactive relocation planning for disaster-prone habitations. Screening recommendations are decision-support outputs and require official field verification before evacuation or relocation orders.
              </p>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px', fontSize: '0.8rem' }}>
                <div style={{ background: 'rgba(255,255,255,0.03)', padding: '10px', borderRadius: '8px' }}>
                  <div style={{ color: '#94a3b8', fontSize: '0.72rem' }}>Unassigned Population</div>
                  <div style={{ fontSize: '1.25rem', fontWeight: 800, color: unassignedPopulation > 0 ? '#f87171' : '#6ee7b7', fontFamily: 'var(--font-mono)' }}>
                    {unassignedPopulation.toLocaleString()}
                  </div>
                </div>
                <div style={{ background: 'rgba(255,255,255,0.03)', padding: '10px', borderRadius: '8px' }}>
                  <div style={{ color: '#94a3b8', fontSize: '0.72rem' }}>Hazard Zones (Red / Amber)</div>
                  <div style={{ fontSize: '1.05rem', fontWeight: 700, color: '#fcd34d', fontFamily: 'var(--font-mono)' }}>
                    &ge; {districtDetails?.thresholds?.red_zone_min ?? 0.65} / &ge; {districtDetails?.thresholds?.amber_zone_min ?? 0.52}
                  </div>
                </div>
              </div>
              {realAssessment && (
                <div style={{ background: 'rgba(16, 185, 129, 0.08)', border: '1px solid rgba(16, 185, 129, 0.25)', padding: '10px 12px', borderRadius: '8px', fontSize: '0.76rem', color: '#cbd5e1' }}>
                  <strong style={{ color: '#6ee7b7' }}>Real-Data Assessment ({realAssessment.total_settlements} OSM Settlements):</strong>{' '}
                  {realAssessment.state_counts?.PARTIAL_DATA ?? 0} PARTIAL_DATA &bull;{' '}
                  {realAssessment.state_counts?.INSUFFICIENT_DATA ?? 0} INSUFFICIENT_DATA &bull;{' '}
                  {realAssessment.verified_sites_available ?? 0} field-verified sites ({realAssessment.gis_screened_candidates ?? 0} GIS-screened only).
                </div>
              )}
              <div style={{ display: 'flex', gap: '8px', marginTop: '4px' }}>
                <button onClick={() => setActiveView('map')} className="btn-primary" style={{ fontSize: '0.78rem' }}>
                  Open Risk Map
                </button>
                <button onClick={() => setActiveView('simulator')} className="btn-secondary" style={{ fontSize: '0.78rem' }}>
                  Run Rainfall Scenario
                </button>
              </div>
            </div>

            <div className="glass-panel" style={{ padding: '18px 20px' }}>
              <h3 style={{ fontSize: '1rem', fontWeight: 800, color: '#ffffff', marginBottom: '10px' }}>
                Top Priority Habitations
              </h3>
              <PriorityHabitationsList
                habitations={habitationsList.slice(0, 5)}
                selectedHabitationId={selectedHabitation?.id || null}
                onSelectHabitation={(hab) => {
                  setSelectedSite(null);
                  setSelectedHabitation(hab);
                }}
              />
            </div>
          </div>
        )}

        {/* 2. Risk Map Page */}
        {activeView === 'map' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
            <div className="glass-panel" style={{ padding: '8px 14px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '8px' }}>
              <div style={{ fontSize: '0.78rem', color: '#cbd5e1' }}>
                Map Data Layer Mode:{' '}
                <strong style={{ color: dataMode === 'real' ? '#10b981' : '#f59e0b' }}>
                  {dataMode === 'real'
                    ? `REAL WAYANAD DATA (${realSettlementsData?.total_count ?? 0} OSM Settlements, ${gisCandidatesData?.total_count ?? 0} GIS-Screened Candidates — Unverified)`
                    : 'DEMO SOLVER MODE (10 DEMO_SYNTHETIC Habitations & 8 DEMO_SYNTHETIC Sites)'}
                </strong>
              </div>
              <div style={{ display: 'flex', gap: '6px' }}>
                <button
                  onClick={() => setDataMode('real')}
                  className={dataMode === 'real' ? 'btn-primary' : 'btn-secondary'}
                  style={{ fontSize: '0.74rem', padding: '5px 10px' }}
                >
                  Real OSM + GIS Mode
                </button>
                <button
                  onClick={() => setDataMode('demo_solver')}
                  className={dataMode === 'demo_solver' ? 'btn-primary' : 'btn-secondary'}
                  style={{ fontSize: '0.74rem', padding: '5px 10px' }}
                >
                  Demo Solver Mode
                </button>
              </div>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 360px', gap: '14px', minHeight: '660px' }}>
              <div style={{ height: '100%', minHeight: '660px' }}>
                <MapLibreMap
                  cellsGeoJSON={cellsData}
                  roadsGeoJSON={roadsData}
                  habitationsGeoJSON={habitationsData}
                  sitesGeoJSON={sitesData}
                  realSettlementsGeoJSON={realSettlementsData}
                  gisCandidatesGeoJSON={gisCandidatesData}
                  healthFacilitiesGeoJSON={healthFacilitiesData}
                  flowGeoJSON={flowData}
                  districtDetails={districtDetails}
                  dataMode={dataMode}
                  selectedHabitationId={selectedHabitation?.id || null}
                  selectedSiteId={selectedSite?.id || null}
                  onSelectHabitation={(hab) => {
                    setSelectedSite(null);
                    setSelectedHabitation(hab);
                  }}
                  onSelectSite={(site) => {
                    setSelectedHabitation(null);
                    setSelectedSite(site);
                  }}
                  isSimulating={isLoading}
                />
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', height: '100%' }}>
                <WhatIfPanel
                  district={district}
                  currentMultiplier={rainfallMultiplier}
                  onSimulationComplete={(id, name, mult) => {
                    setDataMode('demo_solver');
                    handleSimulationComplete(id, name, mult);
                  }}
                />
                <PriorityHabitationsList
                  habitations={habitationsList}
                  selectedHabitationId={selectedHabitation?.id || null}
                  onSelectHabitation={(hab) => {
                    setSelectedSite(null);
                    setSelectedHabitation(hab);
                  }}
                />
              </div>
            </div>
          </div>
        )}

        {/* 3. Priority Habitations Page */}
        {activeView === 'priority' && (
          <div style={{ flex: 1, minHeight: '700px' }}>
            <PriorityTable
              habitations={habitationsList}
              selectedHabitationId={selectedHabitation?.id || null}
              onSelectHabitation={(hab) => {
                setSelectedSite(null);
                setSelectedHabitation(hab);
              }}
            />
          </div>
        )}

        {/* 4. Relocation & Carrying Capacity Page */}
        {activeView === 'capacity' && (
          <div className="glass-panel" style={{ padding: '18px 20px', display: 'flex', flexDirection: 'column', gap: '14px', flex: 1 }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '10px' }}>
              <div>
                <h3 style={{ fontSize: '1rem', fontWeight: 800, color: '#ffffff' }}>
                  Relocation & Carrying Capacity Matrix
                </h3>
                <p style={{ fontSize: '0.75rem', color: '#94a3b8', marginTop: '2px' }}>
                  GIS-screened candidate sites evaluated by C_j = min(Land, Water, Sanitation, Road, Services). Click any site to inspect resource breakdown and assigned habitations.
                </p>
              </div>
              <ExportBar activeScenarioId={activeScenarioId} />
            </div>
            <CapacityVisualizer
              sites={sitesList}
              onSelectSite={(site) => {
                setSelectedHabitation(null);
                setSelectedSite(site);
              }}
            />
          </div>
        )}

        {/* 5. Scenario Simulator Page */}
        {activeView === 'simulator' && (
          <div style={{ display: 'grid', gridTemplateColumns: '380px 1fr', gap: '14px' }}>
            <WhatIfPanel
              district={district}
              currentMultiplier={rainfallMultiplier}
              onSimulationComplete={handleSimulationComplete}
            />
            <div className="glass-panel" style={{ padding: '18px 20px', display: 'flex', flexDirection: 'column', gap: '12px' }}>
              <h3 style={{ fontSize: '1rem', fontWeight: 800, color: '#ffffff' }}>
                Baseline vs. Scenario Comparison (Hypothetical Stress Test)
              </h3>
              {!scenarioComparison ? (
                <p style={{ fontSize: '0.82rem', color: '#94a3b8' }}>
                  Currently viewing baseline ({activeScenarioName}). Run a rainfall multiplier (&gt; 1.0x) or ILP solver scenario to compare shifts against the baseline plan.
                </p>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px', fontSize: '0.8rem' }}>
                    {[
                      { label: 'Baseline', data: scenarioComparison.scenario_1 },
                      { label: 'Active Scenario', data: scenarioComparison.scenario_2 },
                    ].map((col, idx) => (
                      <div key={idx} style={{ background: 'rgba(255,255,255,0.03)', padding: '12px', borderRadius: '8px', border: '1px solid rgba(255,255,255,0.08)' }}>
                        <div style={{ fontWeight: 700, color: '#38bdf8', marginBottom: '6px' }}>
                          {col.label}: {col.data?.name}
                        </div>
                        <div>Rainfall Multiplier: <strong>{col.data?.rainfall_multiplier}x</strong></div>
                        <div>Assigned Habitations: <strong>{col.data?.total_assigned}</strong></div>
                        <div>Unassigned Habitations: <strong style={{ color: col.data?.total_unassigned > 0 ? '#f87171' : '#6ee7b7' }}>{col.data?.total_unassigned}</strong></div>
                        <div>Population Relocated: <strong>{col.data?.total_population_relocated}</strong></div>
                        <div>Unassigned Population: <strong style={{ color: col.data?.unassigned_population > 0 ? '#f87171' : '#6ee7b7' }}>{col.data?.unassigned_population ?? 0}</strong></div>
                        <div>Avg Distance: <strong>{col.data?.average_distance_km ?? 0} km</strong></div>
                      </div>
                    ))}
                  </div>
                  <div>
                    <h4 style={{ fontSize: '0.85rem', fontWeight: 700, color: '#f8fafc', marginBottom: '6px' }}>
                      Assignment Shifts ({scenarioComparison.shift_count})
                    </h4>
                    {scenarioComparison.shifts.length === 0 ? (
                      <p style={{ fontSize: '0.78rem', color: '#94a3b8' }}>No habitation site assignments changed between baseline and this scenario.</p>
                    ) : (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                        {scenarioComparison.shifts.map((sh: any) => (
                          <div key={sh.habitation_id} style={{ background: 'rgba(255,255,255,0.03)', padding: '8px 10px', borderRadius: '6px', fontSize: '0.78rem', display: 'flex', justifyContent: 'space-between' }}>
                            <strong>{sh.habitation_name || sh.habitation_id} ({sh.population} pop)</strong>
                            <span>
                              {sh.scenario_1_site || 'UNASSIGNED'} &rarr; {sh.scenario_2_site || 'UNASSIGNED'} ({sh.distance_delta_km >= 0 ? '+' : ''}{sh.distance_delta_km} km)
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {/* 6. Alerts Page */}
        {activeView === 'alerts' && (
          <div className="glass-panel" style={{ padding: '18px 20px', display: 'flex', flexDirection: 'column', gap: '12px' }}>
            <h3 style={{ fontSize: '1rem', fontWeight: 800, color: '#ffffff' }}>
              Historical Disaster Incidents & Simulated Stress Alerts
            </h3>
            <div style={{ fontSize: '0.78rem', color: '#cbd5e1', background: 'rgba(56, 189, 248, 0.08)', padding: '10px 12px', borderRadius: '8px', border: '1px solid rgba(56, 189, 248, 0.25)' }}>
              Active Scenario Mode: <strong>{rainfallMultiplier > 1.2 ? `HYPOTHETICAL STRESS (${rainfallMultiplier.toFixed(1)}x)` : 'BASELINE (No live IMD/GPM alert active)'}</strong>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '12px' }}>
              {(districtDetails?.historical_events || []).map((ev) => (
                <div key={ev.id} style={{ background: 'rgba(239, 68, 68, 0.08)', border: '1px solid rgba(239, 68, 68, 0.3)', borderRadius: '10px', padding: '14px' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '4px' }}>
                    <span className="badge badge-red">HISTORICAL RECORD</span>
                    <span style={{ fontSize: '0.74rem', color: '#94a3b8', fontFamily: 'var(--font-mono)' }}>{ev.date}</span>
                  </div>
                  <h4 style={{ fontSize: '0.95rem', fontWeight: 700, color: '#ffffff', margin: '4px 0' }}>{ev.name}</h4>
                  <p style={{ fontSize: '0.78rem', color: '#cbd5e1', lineHeight: 1.45 }}>{ev.description}</p>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* 7. Data & Sources Page */}
        {activeView === 'sources' && (
          <div className="glass-panel" style={{ padding: '18px 20px', display: 'flex', flexDirection: 'column', gap: '12px' }}>
            <h3 style={{ fontSize: '1rem', fontWeight: 800, color: '#ffffff' }}>
              Data Sources, Provenance & Limitations
            </h3>
            <p style={{ fontSize: '0.78rem', color: '#94a3b8' }}>
              Pilot grid cells, habitations, and candidate sites currently loaded in PostGIS are labeled <code>DEMO_SYNTHETIC</code> for pipeline verification until local Copernicus DEM / WorldCover rasters and official census/field-verified site datasets are ingested.
            </p>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '12px' }}>
              {systemStatus?.data_sources &&
                Object.entries(systemStatus.data_sources).map(([key, src]) => (
                  <div key={key} style={{ background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: '10px', padding: '14px' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                      <strong style={{ color: '#f8fafc', fontSize: '0.88rem' }}>{src.source_name}</strong>
                      <span className={`badge ${src.provenance?.data_origin === 'LIVE' ? 'badge-green' : src.provenance?.data_origin === 'CACHED' ? 'badge-blue' : 'badge-amber'}`}>
                        {src.provenance?.data_origin || 'UNKNOWN'}
                      </span>
                    </div>
                    <div style={{ fontSize: '0.75rem', color: '#94a3b8' }}>Provider: {src.provenance?.source}</div>
                    {src.provenance?.license && <div style={{ fontSize: '0.74rem', color: '#94a3b8' }}>License: {src.provenance.license}</div>}
                    {src.details?.observation_time && (
                      <div style={{ fontSize: '0.74rem', color: '#38bdf8', marginTop: '4px' }}>
                        Obs Time: {new Date(src.details.observation_time).toLocaleString()} &bull; 24h Mean: {src.details.mean_rainfall_24h_mm ?? 'N/A'} mm
                      </div>
                    )}
                    {src.provenance?.notes && <p style={{ fontSize: '0.75rem', color: '#cbd5e1', marginTop: '6px' }}>{src.provenance.notes}</p>}
                  </div>
                ))}
            </div>
          </div>
        )}
      </main>

      <DetailDrawer
        habitation={selectedHabitation}
        onClose={() => setSelectedHabitation(null)}
      />
      <SiteDetailDrawer
        site={selectedSite}
        assignedHabitations={
          selectedSite ? habitationsList.filter((h) => h.assigned_site_id === selectedSite.id) : []
        }
        onClose={() => setSelectedSite(null)}
      />
    </div>
  );
};

export default App;
