import React, { useState } from 'react';
import { Play, CloudRain, Cpu, Sliders, CheckCircle2, Zap, RotateCcw } from 'lucide-react';
import { api } from '../api/client';

interface WhatIfPanelProps {
  district: string;
  currentMultiplier: number;
  onSimulationComplete: (scenarioId: string, scenarioName: string, multiplier: number) => void;
}

const getNowMs = () => performance.now();

export const WhatIfPanel: React.FC<WhatIfPanelProps> = ({
  district,
  currentMultiplier,
  onSimulationComplete,
}) => {
  const [rainfallMultiplier, setRainfallMultiplier] = useState(currentMultiplier || 1.0);
  const [solverMethod, setSolverMethod] = useState<'greedy' | 'ilp_ortools'>('greedy');
  const [isExecuting, setIsExecuting] = useState(false);
  const [lastResult, setLastResult] = useState<any>(null);

  const handleRunSimulation = async (multiplierToRun?: number, customName?: string) => {
    const mult = multiplierToRun !== undefined ? multiplierToRun : rainfallMultiplier;
    const sName = customName || (mult === 1.0 ? 'Baseline Relocation Plan' : `Monsoon Stress ${mult.toFixed(1)}x`);

    setIsExecuting(true);
    const startTime = getNowMs();
    try {
      const res = await api.runScenario({
        district_id: district,
        name: sName,
        rainfall_multiplier: mult,
        solver_method: solverMethod,
      });
      const durationMs = Math.round(getNowMs() - startTime);
      setLastResult({ ...res, execution_time_ms: durationMs });
      onSimulationComplete(res.scenario_id, sName, mult);
    } catch (err: any) {
      alert(`Simulation failed: ${err.message || 'Unknown error'}`);
    } finally {
      setIsExecuting(false);
    }
  };

  const handlePreset = (mult: number, name: string) => {
    setRainfallMultiplier(mult);
    handleRunSimulation(mult, name);
  };

  const handleResetBaseline = () => {
    setRainfallMultiplier(1.0);
    handleRunSimulation(1.0, 'Baseline Relocation Plan');
  };

  return (
    <div
      className="glass-panel"
      style={{
        padding: '16px 18px',
        display: 'flex',
        flexDirection: 'column',
        gap: '12px',
        border: '1px solid var(--border-color)',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <h3 style={{ fontSize: '0.92rem', fontWeight: 700, color: '#f8fafc', display: 'flex', alignItems: 'center', gap: '7px' }}>
          <Sliders size={16} color="#38bdf8" />
          What-If Scenario Simulator
        </h3>
        {rainfallMultiplier !== 1.0 ? (
          <span className="badge badge-amber" style={{ fontSize: '0.68rem', padding: '2px 8px' }}>
            <span className="pulsing-dot-red" style={{ width: 6, height: 6 }} /> Stress Test Active
          </span>
        ) : (
          <span className="badge badge-gray" style={{ fontSize: '0.68rem', padding: '2px 8px' }}>
            Baseline
          </span>
        )}
      </div>

      {/* Preset Quick Selectors */}
      <div>
        <div style={{ fontSize: '0.72rem', color: '#94a3b8', fontWeight: 600, marginBottom: '5px' }}>
          Rainfall Stress Presets
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '4px' }}>
          {[
            { label: '1.0x Base', val: 1.0, name: 'Baseline Relocation Plan' },
            { label: '+10%', val: 1.1, name: 'Rainfall Surge +10%' },
            { label: '+20%', val: 1.2, name: 'Rainfall Surge +20%' },
            { label: '1.5x Alert', val: 1.5, name: 'Orange Alert Surge 1.5x' },
          ].map((preset) => (
            <button
              key={preset.val}
              type="button"
              onClick={() => handlePreset(preset.val, preset.name)}
              disabled={isExecuting}
              style={{
                padding: '5px 4px',
                borderRadius: '6px',
                border: Math.abs(rainfallMultiplier - preset.val) < 0.05 ? '1px solid #38bdf8' : '1px solid rgba(255,255,255,0.08)',
                background: Math.abs(rainfallMultiplier - preset.val) < 0.05 ? 'rgba(56, 189, 248, 0.25)' : 'rgba(0,0,0,0.3)',
                color: Math.abs(rainfallMultiplier - preset.val) < 0.05 ? '#ffffff' : '#94a3b8',
                fontSize: '0.7rem',
                fontWeight: 600,
                cursor: 'pointer',
                transition: 'all 0.15s ease',
              }}
            >
              {preset.label}
            </button>
          ))}
        </div>
      </div>

      {/* Continuous Range Slider */}
      <div>
        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.74rem', marginBottom: '4px' }}>
          <span style={{ color: '#cbd5e1', display: 'flex', alignItems: 'center', gap: '5px' }}>
            <CloudRain size={13} color="#38bdf8" /> Rainfall Multiplier
          </span>
          <strong style={{ color: rainfallMultiplier > 1.4 ? '#ef4444' : rainfallMultiplier > 1.0 ? '#f59e0b' : '#38bdf8', fontFamily: 'var(--font-mono)' }}>
            {rainfallMultiplier.toFixed(1)}x
          </strong>
        </div>
        <input
          type="range"
          min="1.0"
          max="3.0"
          step="0.1"
          value={rainfallMultiplier}
          onChange={(e) => {
            const val = parseFloat(e.target.value);
            setRainfallMultiplier(val);
          }}
          style={{ width: '100%', cursor: 'pointer', accentColor: rainfallMultiplier > 1.4 ? '#ef4444' : '#38bdf8' }}
        />
      </div>

      {/* Solver Algorithm Selection */}
      <div>
        <div style={{ fontSize: '0.72rem', color: '#94a3b8', fontWeight: 600, marginBottom: '5px' }}>
          Optimization Solver
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '6px' }}>
          <button
            type="button"
            onClick={() => setSolverMethod('greedy')}
            style={{
              padding: '6px 8px',
              borderRadius: '6px',
              border: solverMethod === 'greedy' ? '1px solid #3b82f6' : '1px solid rgba(255,255,255,0.08)',
              background: solverMethod === 'greedy' ? 'rgba(59, 130, 246, 0.25)' : 'rgba(0,0,0,0.2)',
              color: '#ffffff',
              fontSize: '0.72rem',
              fontWeight: 600,
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: '5px',
            }}
          >
            <Cpu size={13} color={solverMethod === 'greedy' ? '#38bdf8' : '#94a3b8'} />
            Greedy Priority
          </button>
          <button
            type="button"
            onClick={() => setSolverMethod('ilp_ortools')}
            style={{
              padding: '6px 8px',
              borderRadius: '6px',
              border: solverMethod === 'ilp_ortools' ? '1px solid #8b5cf6' : '1px solid rgba(255,255,255,0.08)',
              background: solverMethod === 'ilp_ortools' ? 'rgba(139, 92, 246, 0.25)' : 'rgba(0,0,0,0.2)',
              color: '#ffffff',
              fontSize: '0.72rem',
              fontWeight: 600,
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: '5px',
            }}
          >
            <Zap size={13} color={solverMethod === 'ilp_ortools' ? '#c4b5fd' : '#94a3b8'} />
            OR-Tools CP-SAT (ILP)
          </button>
        </div>
      </div>

      {/* Action Buttons */}
      <div style={{ display: 'flex', gap: '6px' }}>
        <button
          onClick={() => handleRunSimulation()}
          disabled={isExecuting}
          className="btn-primary"
          style={{ flex: 1, justifyContent: 'center', padding: '8px 12px', fontSize: '0.78rem' }}
        >
          <Play size={14} />
          {isExecuting ? 'Recomputing GIS Risk...' : 'Run Simulation'}
        </button>

        {rainfallMultiplier !== 1.0 && (
          <button
            onClick={handleResetBaseline}
            disabled={isExecuting}
            className="btn-secondary"
            style={{ padding: '8px 10px', fontSize: '0.75rem' }}
            title="Reset to 1.0x Baseline"
          >
            <RotateCcw size={13} />
          </button>
        )}
      </div>

      {/* Last Result Snapshot */}
      {lastResult && (
        <div
          style={{
            background: 'rgba(16, 185, 129, 0.08)',
            border: '1px solid rgba(16, 185, 129, 0.25)',
            borderRadius: '6px',
            padding: '8px 10px',
            fontSize: '0.72rem',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '5px', color: '#6ee7b7', fontWeight: 700, marginBottom: '2px' }}>
            <CheckCircle2 size={12} /> Optimization Completed ({lastResult.execution_time_ms} ms)
          </div>
          <div style={{ color: '#cbd5e1' }}>
            Assigned: <strong style={{ color: '#ffffff' }}>{lastResult.total_assigned}</strong> habitations &bull; Unassigned: <strong style={{ color: lastResult.total_unassigned > 0 ? '#fca5a5' : '#6ee7b7' }}>{lastResult.total_unassigned}</strong>
          </div>
        </div>
      )}
    </div>
  );
};

export default WhatIfPanel;
