import React from 'react';
import { AlertTriangle, Users, Database, ShieldCheck, CloudRain } from 'lucide-react';
import type { Habitation, Site } from '../types';

interface KpiStripProps {
  habitations: Habitation[];
  sites: Site[];
  rainfallMultiplier: number;
  activeScenarioName: string;
}

export const KpiStrip: React.FC<KpiStripProps> = ({
  habitations,
  sites,
  rainfallMultiplier,
  activeScenarioName,
}) => {
  // 1. High-risk habitations in immediate bucket
  const immediateHabs = habitations.filter((h) => h.bucket === 'Immediate');
  const shortTermHabs = habitations.filter((h) => h.bucket === 'Short-term');

  // 2. Population requiring immediate relocation
  const immediatePopulation = immediateHabs.reduce((acc, h) => acc + (h.population || 0), 0);
  const totalAtRiskPopulation = habitations.reduce((acc, h) => acc + (h.population || 0), 0);

  // 3. Relocation site capacities
  const totalCapacity = sites.reduce((acc, s) => acc + (s.final_capacity || 0), 0);
  const totalAllocated = sites.reduce((acc, s) => acc + (s.allocated_population || 0), 0);
  const totalRemaining = Math.max(0, totalCapacity - totalAllocated);
  const utilizationPct = totalCapacity > 0 ? Math.round((totalAllocated / totalCapacity) * 100) : 0;

  // 4. Assigned vs unassigned habitations count
  const assignedCount = habitations.filter((h) => h.assigned_site_id).length;
  const unassignedCount = habitations.length - assignedCount;

  return (
    <section
      style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
        gap: '12px',
        width: '100%',
      }}
    >
      {/* 1. High-Risk Habitations */}
      <div
        className="glass-panel"
        style={{
          padding: '14px 16px',
          display: 'flex',
          flexDirection: 'column',
          gap: '6px',
          borderLeft: '4px solid #ef4444',
          background: 'rgba(239, 68, 68, 0.08)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <span style={{ fontSize: '0.75rem', fontWeight: 600, color: '#fca5a5', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
            Immediate Risk Zones
          </span>
          <AlertTriangle size={16} color="#ef4444" />
        </div>
        <div style={{ display: 'flex', alignItems: 'baseline', gap: '8px' }}>
          <span style={{ fontSize: '1.6rem', fontWeight: 800, color: '#ffffff', fontFamily: 'var(--font-mono)' }}>
            {immediateHabs.length}
          </span>
          <span style={{ fontSize: '0.75rem', color: '#94a3b8' }}>
            / {habitations.length} habitations
          </span>
        </div>
        <div style={{ fontSize: '0.72rem', color: '#cbd5e1' }}>
          +{shortTermHabs.length} short-term monitoring
        </div>
      </div>

      {/* 2. Population Requiring Relocation */}
      <div
        className="glass-panel"
        style={{
          padding: '14px 16px',
          display: 'flex',
          flexDirection: 'column',
          gap: '6px',
          borderLeft: '4px solid #f59e0b',
          background: 'rgba(245, 158, 11, 0.08)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <span style={{ fontSize: '0.75rem', fontWeight: 600, color: '#fcd34d', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
            Immediate Relocation Need
          </span>
          <Users size={16} color="#f59e0b" />
        </div>
        <div style={{ display: 'flex', alignItems: 'baseline', gap: '8px' }}>
          <span style={{ fontSize: '1.6rem', fontWeight: 800, color: '#ffffff', fontFamily: 'var(--font-mono)' }}>
            {immediatePopulation.toLocaleString()}
          </span>
          <span style={{ fontSize: '0.75rem', color: '#94a3b8' }}>persons</span>
        </div>
        <div style={{ fontSize: '0.72rem', color: '#cbd5e1' }}>
          Total at-risk: {totalAtRiskPopulation.toLocaleString()} persons
        </div>
      </div>

      {/* 3. Available Relocation Capacity */}
      <div
        className="glass-panel"
        style={{
          padding: '14px 16px',
          display: 'flex',
          flexDirection: 'column',
          gap: '6px',
          borderLeft: '4px solid #10b981',
          background: 'rgba(16, 185, 129, 0.08)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <span style={{ fontSize: '0.75rem', fontWeight: 600, color: '#6ee7b7', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
            Carrying Capacity
          </span>
          <Database size={16} color="#10b981" />
        </div>
        <div style={{ display: 'flex', alignItems: 'baseline', gap: '8px' }}>
          <span style={{ fontSize: '1.6rem', fontWeight: 800, color: '#ffffff', fontFamily: 'var(--font-mono)' }}>
            {totalCapacity.toLocaleString()}
          </span>
          <span style={{ fontSize: '0.75rem', color: '#6ee7b7', fontWeight: 600 }}>
            ({totalRemaining.toLocaleString()} remaining)
          </span>
        </div>
        <div style={{ fontSize: '0.72rem', color: '#cbd5e1' }}>
          {sites.filter((s) => s.is_verified).length} field-verified / {sites.length} GIS-screened
        </div>
      </div>

      {/* 4. Allocation & Capacity Utilization */}
      <div
        className="glass-panel"
        style={{
          padding: '14px 16px',
          display: 'flex',
          flexDirection: 'column',
          gap: '6px',
          borderLeft: '4px solid #3b82f6',
          background: 'rgba(59, 130, 246, 0.08)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <span style={{ fontSize: '0.75rem', fontWeight: 600, color: '#93c5fd', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
            Solver Allocation Status
          </span>
          <ShieldCheck size={16} color="#3b82f6" />
        </div>
        <div style={{ display: 'flex', alignItems: 'baseline', gap: '8px' }}>
          <span style={{ fontSize: '1.6rem', fontWeight: 800, color: '#ffffff', fontFamily: 'var(--font-mono)' }}>
            {assignedCount}
          </span>
          <span style={{ fontSize: '0.75rem', color: '#94a3b8' }}>
            assigned / {unassignedCount > 0 ? <strong style={{ color: '#f87171' }}>{unassignedCount} pending</strong> : '100% placed'}
          </span>
        </div>
        <div style={{ fontSize: '0.72rem', color: '#cbd5e1' }}>
          Utilization: {utilizationPct}% of net capacity
        </div>
      </div>

      {/* 5. Active Stress / Alert Scenario */}
      <div
        className="glass-panel"
        style={{
          padding: '14px 16px',
          display: 'flex',
          flexDirection: 'column',
          gap: '6px',
          borderLeft: `4px solid ${rainfallMultiplier > 1.4 ? '#ef4444' : rainfallMultiplier > 1.0 ? '#f59e0b' : '#8b5cf6'}`,
          background: rainfallMultiplier > 1.4 ? 'rgba(239, 68, 68, 0.1)' : 'rgba(139, 92, 246, 0.08)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <span style={{ fontSize: '0.75rem', fontWeight: 600, color: '#c4b5fd', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
            Rainfall Stress Level
          </span>
          <CloudRain size={16} color={rainfallMultiplier > 1.4 ? '#ef4444' : '#8b5cf6'} />
        </div>
        <div style={{ display: 'flex', alignItems: 'baseline', gap: '8px' }}>
          <span style={{ fontSize: '1.6rem', fontWeight: 800, color: '#ffffff', fontFamily: 'var(--font-mono)' }}>
            {rainfallMultiplier.toFixed(1)}x
          </span>
          <span
            className={`badge ${rainfallMultiplier > 1.4 ? 'badge-red' : rainfallMultiplier > 1.0 ? 'badge-amber' : 'badge-purple'}`}
            style={{ fontSize: '0.65rem' }}
          >
            {rainfallMultiplier > 1.4 ? 'RED ALERT' : rainfallMultiplier > 1.0 ? 'ORANGE ALERT' : 'BASELINE'}
          </span>
        </div>
        <div style={{ fontSize: '0.72rem', color: '#cbd5e1', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
          {activeScenarioName}
        </div>
      </div>
    </section>
  );
};

export default KpiStrip;
