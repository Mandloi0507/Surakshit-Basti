import React, { useState } from 'react';
import { Search, AlertTriangle, UserCheck, UserX, ArrowUpRight } from 'lucide-react';
import type { Habitation } from '../types';

interface PriorityHabitationsListProps {
  habitations: Habitation[];
  selectedHabitationId: string | null;
  onSelectHabitation: (hab: Habitation) => void;
}

export const PriorityHabitationsList: React.FC<PriorityHabitationsListProps> = ({
  habitations,
  selectedHabitationId,
  onSelectHabitation,
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedBucket, setSelectedBucket] = useState<string>('ALL');

  const filteredHabs = habitations.filter((h) => {
    const matchesSearch =
      h.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
      h.id.toLowerCase().includes(searchTerm.toLowerCase());
    const matchesBucket = selectedBucket === 'ALL' || h.bucket === selectedBucket;
    return matchesSearch && matchesBucket;
  });

  return (
    <div
      className="glass-panel"
      style={{
        display: 'flex',
        flexDirection: 'column',
        flex: 1,
        minHeight: '380px',
        maxHeight: '480px',
        overflow: 'hidden',
        border: '1px solid var(--border-color)',
      }}
    >
      {/* Header */}
      <div style={{ padding: '12px 14px', borderBottom: '1px solid var(--border-color)' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '8px' }}>
          <h3 style={{ fontSize: '0.88rem', fontWeight: 700, color: '#f8fafc', display: 'flex', alignItems: 'center', gap: '6px' }}>
            <AlertTriangle size={15} color="#ef4444" />
            Priority Habitations
          </h3>
          <span style={{ fontSize: '0.7rem', color: '#94a3b8', fontFamily: 'var(--font-mono)' }}>
            {filteredHabs.length} ranked
          </span>
        </div>

        {/* Search */}
        <div style={{ position: 'relative', marginBottom: '6px' }}>
          <Search size={13} style={{ position: 'absolute', left: '8px', top: '50%', transform: 'translateY(-50%)', color: '#64748b' }} />
          <input
            type="text"
            placeholder="Filter habitation..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            style={{
              width: '100%',
              padding: '5px 8px 5px 26px',
              background: 'rgba(0, 0, 0, 0.35)',
              border: '1px solid rgba(255, 255, 255, 0.1)',
              borderRadius: '6px',
              color: '#fff',
              fontSize: '0.74rem',
              outline: 'none',
            }}
          />
        </div>

        {/* Bucket filter pills */}
        <div style={{ display: 'flex', gap: '3px' }}>
          {['ALL', 'Immediate', 'Short-term', 'Medium-term'].map((b) => (
            <button
              key={b}
              onClick={() => setSelectedBucket(b)}
              style={{
                flex: 1,
                padding: '3px 2px',
                borderRadius: '4px',
                border: 'none',
                fontSize: '0.66rem',
                fontWeight: 600,
                cursor: 'pointer',
                background: selectedBucket === b ? 'rgba(56, 189, 248, 0.25)' : 'rgba(0,0,0,0.25)',
                color: selectedBucket === b ? '#ffffff' : '#94a3b8',
                transition: 'all 0.1s ease',
              }}
            >
              {b === 'ALL' ? 'All' : b === 'Immediate' ? 'Immediate' : b === 'Short-term' ? 'Short' : 'Medium'}
            </button>
          ))}
        </div>
      </div>

      {/* List items */}
      <div style={{ flex: 1, overflowY: 'auto', padding: '6px', display: 'flex', flexDirection: 'column', gap: '5px' }}>
        {filteredHabs.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '24px 12px', color: '#64748b', fontSize: '0.75rem' }}>
            No habitations match criteria.
          </div>
        ) : (
          filteredHabs.map((h, idx) => {
            const isSelected = h.id === selectedHabitationId;
            const isImmediate = h.bucket === 'Immediate';
            const isShort = h.bucket === 'Short-term';
            const bucketColor = isImmediate ? '#ef4444' : isShort ? '#f59e0b' : '#38bdf8';

            return (
              <div
                key={h.id}
                onClick={() => onSelectHabitation(h)}
                style={{
                  padding: '8px 10px',
                  borderRadius: '8px',
                  background: isSelected ? 'rgba(56, 189, 248, 0.18)' : 'rgba(255, 255, 255, 0.03)',
                  border: isSelected ? '1px solid #38bdf8' : '1px solid rgba(255, 255, 255, 0.05)',
                  cursor: 'pointer',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '4px',
                  transition: 'background 0.15s ease, border-color 0.15s ease',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                    <span style={{ fontSize: '0.72rem', fontWeight: 800, color: '#94a3b8', fontFamily: 'var(--font-mono)' }}>
                      #{idx + 1}
                    </span>
                    <strong style={{ fontSize: '0.82rem', color: '#ffffff' }}>{h.name}</strong>
                  </div>
                  <span
                    style={{
                      background: `${bucketColor}20`,
                      color: bucketColor,
                      border: `1px solid ${bucketColor}50`,
                      fontSize: '0.64rem',
                      fontWeight: 700,
                      padding: '1px 5px',
                      borderRadius: '4px',
                    }}
                  >
                    {h.bucket}
                  </span>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: '0.72rem', color: '#94a3b8' }}>
                  <span>
                    Pop: <strong style={{ color: '#f8fafc' }}>{h.population}</strong>
                  </span>
                  <span>
                    Hazard: <strong style={{ color: isImmediate ? '#fca5a5' : '#cbd5e1' }}>{h.hazard_score.toFixed(2)}</strong>
                  </span>
                  <span>
                    Urgency: <strong style={{ color: bucketColor, fontFamily: 'var(--font-mono)' }}>{h.urgency_score.toFixed(3)}</strong>
                  </span>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: '0.68rem', paddingTop: '2px' }}>
                  <span style={{ color: h.assigned_site_id ? '#6ee7b7' : '#f87171', display: 'flex', alignItems: 'center', gap: '4px' }}>
                    {h.assigned_site_id ? (
                      <>
                        <UserCheck size={11} /> {h.assigned_site_id.replace('wayanad_site_', 'Site ')}
                      </>
                    ) : (
                      <>
                        <UserX size={11} /> Unassigned
                      </>
                    )}
                  </span>
                  <span style={{ color: '#38bdf8', display: 'flex', alignItems: 'center', gap: '2px' }}>
                    Map <ArrowUpRight size={11} />
                  </span>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};

export default PriorityHabitationsList;
