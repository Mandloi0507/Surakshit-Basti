import React, { useEffect, useState, useCallback } from 'react';
import { Navbar } from './components/Navbar';
import { KpiStrip } from './components/KpiStrip';
import { MapLibreMap } from './components/MapLibreMap';
import { WhatIfPanel } from './components/WhatIfPanel';
import { PriorityHabitationsList } from './components/PriorityHabitationsList';
import { PriorityTable } from './components/PriorityTable';
import { CapacityVisualizer } from './components/CapacityVisualizer';
import { DetailDrawer } from './components/DetailDrawer';
import { ExportBar } from './components/ExportBar';
import { api } from './api/client';
import type { GeoJSONFeatureCollection, Habitation, Site, DistrictDetails, SystemStatus, RoadProperties } from './types';

export const App: React.FC = () => {
  const [district] = useState('wayanad');
  const [activeView, setActiveView] = useState<'dashboard' | 'priority' | 'capacity'>('dashboard');
  const [isLoading, setIsLoading] = useState(false);
  const [lastUpdated, setLastUpdated] = useState<Date>(new Date());

  // Domain State
  const [cellsData, setCellsData] = useState<GeoJSONFeatureCollection | null>(null);
  const [roadsData, setRoadsData] = useState<GeoJSONFeatureCollection<RoadProperties> | null>(null);
  const [habitationsData, setHabitationsData] = useState<GeoJSONFeatureCollection<Habitation>>({ type: 'FeatureCollection', features: [] });
  const [habitationsList, setHabitationsList] = useState<Habitation[]>([]);
  const [sitesData, setSitesData] = useState<GeoJSONFeatureCollection<Site>>({ type: 'FeatureCollection', features: [] });
  const [sitesList, setSitesList] = useState<Site[]>([]);
  const [flowData, setFlowData] = useState<GeoJSONFeatureCollection | null>(null);
  const [districtDetails, setDistrictDetails] = useState<DistrictDetails | null>(null);
  const [systemStatus, setSystemStatus] = useState<SystemStatus | null>(null);

  // Scenario State
  const [activeScenarioId, setActiveScenarioId] = useState<string>('scen_wayanad_baseline');
  const [activeScenarioName, setActiveScenarioName] = useState<string>('Baseline Wayanad Relocation Plan');
  const [rainfallMultiplier, setRainfallMultiplier] = useState<number>(1.0);

  // Selected Entities
  const [selectedHabitation, setSelectedHabitation] = useState<Habitation | null>(null);
  const [selectedSite, setSelectedSite] = useState<Site | null>(null);

  // Load complete dashboard data with dynamic rainfall multiplier propagation
  const loadDashboardData = useCallback(
    async (scenarioIdToLoad?: string, multiplierToUse?: number) => {
      setIsLoading(true);
      try {
        const currentScenId = scenarioIdToLoad || activeScenarioId;
        const currentMultiplier = multiplierToUse !== undefined ? multiplierToUse : rainfallMultiplier;

        // Parallel fetch of all project GIS & relational datasets
        const [statusRes, distRes, cells, roads, habsGeo, habsTable, sitesGeo, flows] = await Promise.all([
          api.getSystemStatus().catch(() => null),
          api.getDistrictDetails(district).catch(() => null),
          api.getCells(district, undefined, 4000, currentMultiplier).catch(() => null),
          api.getRoadsGeoJSON(district).catch(() => null),
          api.getHabitationsGeoJSON(district).catch(() => null),
          api.getPriorityTable(district).catch(() => []),
          api.getSitesGeoJSON(district).catch(() => null),
          api.getAssignmentFlows(currentScenId).catch(() => null),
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
    loadDashboardData();
  }, []);

  // Handle Simulation Complete
  const handleSimulationComplete = (newScenId: string, newScenName: string, newMultiplier: number) => {
    setActiveScenarioId(newScenId);
    setActiveScenarioName(newScenName);
    setRainfallMultiplier(newMultiplier);
    loadDashboardData(newScenId, newMultiplier);
  };

  // Handle Re-Seed
  const handleSeedData = async () => {
    if (!confirm('Re-seed deterministic pilot dataset for Wayanad?')) return;
    setIsLoading(true);
    try {
      await api.seedDemoData(district);
      setRainfallMultiplier(1.0);
      setActiveScenarioName('Baseline Wayanad Relocation Plan');
      await loadDashboardData(`scen_${district}_baseline`, 1.0);
      alert('Demo data successfully re-seeded and baseline computed!');
    } catch (err: any) {
      alert(`Seed failed: ${err.message}`);
    } finally {
      setIsLoading(false);
    }
  };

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
      {/* Top Navbar */}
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

      {/* Main Command Workspace */}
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
        {/* Dynamic Top KPI Strip */}
        <KpiStrip
          habitations={habitationsList}
          sites={sitesList}
          rainfallMultiplier={rainfallMultiplier}
          activeScenarioName={activeScenarioName}
        />

        {/* Integrated Command Center View */}
        {activeView === 'dashboard' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
            {/* Top Workspace Grid: Map (Dominant) + Right Control Column */}
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: '1fr 380px',
                gap: '14px',
                minHeight: '660px',
              }}
            >
              {/* Center GIS Interactive Map */}
              <div style={{ height: '100%', minHeight: '660px' }}>
                <MapLibreMap
                  cellsGeoJSON={cellsData}
                  roadsGeoJSON={roadsData}
                  habitationsGeoJSON={habitationsData}
                  sitesGeoJSON={sitesData}
                  flowGeoJSON={flowData}
                  districtDetails={districtDetails}
                  selectedHabitationId={selectedHabitation?.id || null}
                  selectedSiteId={selectedSite?.id || null}
                  onSelectHabitation={(hab) => setSelectedHabitation(hab)}
                  onSelectSite={(site) => setSelectedSite(site)}
                  isSimulating={isLoading}
                />
              </div>

              {/* Right Sidebar: Scenario Simulator + Priority Habitations Ranking */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', height: '100%' }}>
                <WhatIfPanel
                  district={district}
                  currentMultiplier={rainfallMultiplier}
                  onSimulationComplete={handleSimulationComplete}
                />
                <PriorityHabitationsList
                  habitations={habitationsList}
                  selectedHabitationId={selectedHabitation?.id || null}
                  onSelectHabitation={(hab) => setSelectedHabitation(hab)}
                />
              </div>
            </div>

            {/* Lower Section: Candidate Relocation Sites Intelligence & Export */}
            <div className="glass-panel" style={{ padding: '18px 20px', display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '10px' }}>
                <div>
                  <h3 style={{ fontSize: '1rem', fontWeight: 800, color: '#ffffff' }}>
                    Relocation Intelligence & Carrying Capacity Matrix
                  </h3>
                  <p style={{ fontSize: '0.75rem', color: '#94a3b8', marginTop: '2px' }}>
                    Safe candidate relocation sites evaluated against multi-resource bottleneck constraints: Land, Water, Sanitation, Road Access, and Essential Services.
                  </p>
                </div>
                <ExportBar activeScenarioId={activeScenarioId} />
              </div>

              <CapacityVisualizer
                sites={sitesList}
                onSelectSite={(site) => {
                  setSelectedSite(site);
                  window.scrollTo({ top: 120, behavior: 'smooth' });
                }}
              />
            </div>
          </div>
        )}

        {/* Tab View: Full Priority Table */}
        {activeView === 'priority' && (
          <div style={{ flex: 1, minHeight: '700px' }}>
            <PriorityTable
              habitations={habitationsList}
              selectedHabitationId={selectedHabitation?.id || null}
              onSelectHabitation={(hab) => setSelectedHabitation(hab)}
            />
          </div>
        )}

        {/* Tab View: Full Capacity Visualizer */}
        {activeView === 'capacity' && (
          <div style={{ flex: 1, minHeight: '700px' }}>
            <CapacityVisualizer
              sites={sitesList}
              onSelectSite={(site) => setSelectedSite(site)}
            />
          </div>
        )}
      </main>

      {/* Slide-in Detail Drawer for Explainable AI (XAI) */}
      <DetailDrawer
        habitation={selectedHabitation}
        onClose={() => setSelectedHabitation(null)}
      />
    </div>
  );
};

export default App;
