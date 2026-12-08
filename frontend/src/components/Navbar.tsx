import React from 'react';
import { ShieldAlert, RefreshCw, Database, Activity, Server, CloudRain } from 'lucide-react';
import type { SystemStatus } from '../types';

export type NavView = 'overview' | 'map' | 'priority' | 'capacity' | 'simulator' | 'alerts' | 'sources';

interface NavbarProps {
  district: string;
  activeScenarioName: string;
  rainfallMultiplier: number;
  isSimulating: boolean;
  systemStatus: SystemStatus | null;
  lastUpdated: Date;
  onRefresh: () => void;
  onSeedData: () => void;
  activeView: NavView;
  setActiveView: (view: NavView) => void;
}

export const Navbar: React.FC<NavbarProps> = ({
  district,
  activeScenarioName,
  rainfallMultiplier,
  isSimulating,
  systemStatus,
  lastUpdated,
  onRefresh,
  onSeedData,
  activeView,
  setActiveView,
}) => {
  return (
    <header
      className="glass-panel"
      style={{
        margin: '12px 16px',
        padding: '12px 20px',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        borderRadius: '14px',
        border: '1px solid var(--border-color)',
        flexWrap: 'wrap',
        gap: '12px',
      }}
    >
      {/* Brand & District Title */}
      <div style={{ display: 'flex', alignItems: 'center', gap: '14px' }}>
        <div
          style={{
            background: 'linear-gradient(135deg, #ef4444, #f97316)',
            padding: '10px',
            borderRadius: '10px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            boxShadow: '0 0 16px rgba(239, 68, 68, 0.4)',
          }}
        >
          <ShieldAlert size={22} color="#ffffff" />
        </div>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <h1
              style={{
                fontSize: '1.25rem',
                fontWeight: 800,
                letterSpacing: '-0.02em',
                background: 'linear-gradient(90deg, #ffffff, #cbd5e1)',
                WebkitBackgroundClip: 'text',
                WebkitTextFillColor: 'transparent',
              }}
            >
              Surakshit Basti
            </h1>
            <span
              style={{
                fontSize: '0.72rem',
                color: '#94a3b8',
                fontWeight: 500,
                borderLeft: '1px solid rgba(255,255,255,0.15)',
                paddingLeft: '10px',
              }}
            >
              Disaster Relocation Decision Support System
            </span>
            <span className="badge badge-red" style={{ fontSize: '0.68rem', padding: '2px 8px' }}>
              <span className="pulsing-dot-red" style={{ width: 6, height: 6 }} />
              SIH26191 (MHA/NDRF)
            </span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '12px', fontSize: '0.76rem', color: '#94a3b8', marginTop: '3px' }}>
            <span>
              Pilot District: <strong style={{ color: '#f8fafc', textTransform: 'capitalize' }}>{district}</strong>
            </span>
            <span>&bull;</span>
            <span>
              Active Plan: <strong style={{ color: '#38bdf8' }}>{activeScenarioName}</strong>
            </span>
            {rainfallMultiplier !== 1.0 && (
              <span className="badge badge-amber" style={{ fontSize: '0.68rem', padding: '1px 6px' }}>
                <CloudRain size={11} /> {rainfallMultiplier.toFixed(1)}x Rainfall Stress
              </span>
            )}
          </div>
        </div>
      </div>

      {/* View Switcher Tabs */}
      <nav
        style={{
          display: 'flex',
          gap: '4px',
          background: 'rgba(0,0,0,0.35)',
          padding: '4px',
          borderRadius: '10px',
          border: '1px solid rgba(255,255,255,0.06)',
          flexWrap: 'wrap',
        }}
      >
        {(
          [
            { id: 'overview', label: 'Overview' },
            { id: 'map', label: 'Risk Map' },
            { id: 'priority', label: 'Priority Habitations' },
            { id: 'capacity', label: 'Capacity' },
            { id: 'simulator', label: 'Simulator' },
            { id: 'alerts', label: 'Alerts' },
            { id: 'sources', label: 'Data & Sources' },
          ] as const
        ).map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveView(tab.id)}
            className={activeView === tab.id ? 'btn-primary' : 'btn-secondary'}
            style={{ fontSize: '0.78rem', padding: '6px 12px', border: 'none' }}
          >
            {tab.id === 'overview' && <Activity size={13} />}
            {tab.label}
          </button>
        ))}
      </nav>

      {/* System Status & Actions */}
      <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
        {/* Connection Status Pill */}
        <div
          className="provenance-pill"
          title={`PostGIS: ${systemStatus?.database?.connected ? 'Connected' : 'Offline'} | Last Sync: ${lastUpdated.toLocaleTimeString()}`}
        >
          <Server size={12} color={systemStatus?.database?.connected ? '#10b981' : '#f59e0b'} />
          <span>{systemStatus?.database?.connected ? 'PostGIS Active' : 'Connecting'}</span>
          <span style={{ color: '#64748b' }}>&bull;</span>
          <span style={{ color: '#94a3b8', fontSize: '0.68rem' }}>{lastUpdated.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}</span>
        </div>

        <button
          onClick={onSeedData}
          className="btn-secondary"
          style={{ fontSize: '0.76rem', padding: '6px 10px' }}
          title="Reset and seed deterministic demo dataset"
        >
          <Database size={13} /> Re-Seed
        </button>

        <button
          onClick={onRefresh}
          disabled={isSimulating}
          className="btn-secondary"
          style={{ fontSize: '0.76rem', padding: '6px 12px' }}
          title="Refresh real-time data"
        >
          <RefreshCw size={13} className={isSimulating ? 'spin-anim' : ''} />
          {isSimulating ? 'Syncing...' : 'Refresh'}
        </button>
      </div>
    </header>
  );
};

export default Navbar;
