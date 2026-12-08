import React from 'react';
import { X, ShieldAlert, ShieldCheck, Users, Droplets, Compass, Route, Building2 } from 'lucide-react';
import type { Site, Habitation } from '../types';

interface SiteDetailDrawerProps {
  site: Site | null;
  assignedHabitations: Habitation[];
  onClose: () => void;
}

export const SiteDetailDrawer: React.FC<SiteDetailDrawerProps> = ({
  site,
  assignedHabitations,
  onClose,
}) => {
  if (!site) return null;

  const isVerified = Boolean(site.is_verified);
  const verStatus = site.verification_status || 'screened';

  const resources = [
    { key: 'land', label: 'Land Area', cap: site.cap_land, icon: Compass },
    { key: 'water', label: 'Water Supply', cap: site.cap_water, icon: Droplets },
    { key: 'sanitation', label: 'Sanitation', cap: site.cap_sanitation, icon: Building2 },
    { key: 'road', label: 'Road Access', cap: site.cap_road, icon: Route },
    { key: 'services', label: 'Essential Services', cap: site.cap_services, icon: Users },
  ];
  const maxCap = Math.max(site.final_capacity, ...resources.map((r) => r.cap), 1);

  return (
    <div
      className="glass-panel"
      style={{
        position: 'fixed',
        top: 0,
        right: 0,
        bottom: 0,
        width: '420px',
        maxWidth: '90vw',
        zIndex: 100,
        borderRadius: '16px 0 0 16px',
        display: 'flex',
        flexDirection: 'column',
        boxShadow: '-8px 0 32px rgba(0,0,0,0.6)',
        borderLeft: '1px solid rgba(255,255,255,0.15)',
        background: 'rgba(15, 23, 42, 0.95)',
        backdropFilter: 'blur(20px)',
      }}
    >
      <div style={{ padding: '18px 20px', borderBottom: '1px solid var(--border-color)', display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between' }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            <span className={`badge ${isVerified ? 'badge-green' : 'badge-amber'}`}>
              {isVerified ? <ShieldCheck size={12} /> : <ShieldAlert size={12} />}
              {verStatus.toUpperCase()} {isVerified ? '(Field Verified)' : '(Unverified Candidate)'}
            </span>
            <span className="provenance-pill">{site.data_origin}</span>
          </div>
          <h2 style={{ fontSize: '1.2rem', fontWeight: 700, color: '#ffffff', marginTop: '6px' }}>{site.name}</h2>
          <p style={{ fontSize: '0.75rem', color: '#64748b', fontFamily: 'var(--font-mono)' }}>
            {site.id} &bull; {site.tier.replace('_', ' ')}
          </p>
        </div>
        <button aria-label="Close site drawer" onClick={onClose} style={{ background: 'transparent', border: 'none', color: '#94a3b8', cursor: 'pointer', padding: '4px' }}>
          <X size={20} />
        </button>
      </div>

      <div style={{ flex: 1, overflowY: 'auto', padding: '20px', display: 'flex', flexDirection: 'column', gap: '18px' }}>
        {!isVerified && (
          <div style={{ background: 'rgba(245, 158, 11, 0.12)', border: '1px solid rgba(245, 158, 11, 0.35)', borderRadius: '8px', padding: '10px 12px', fontSize: '0.75rem', color: '#fcd34d' }}>
            GIS-screened candidate only. Field verification, land ownership check, and official approval are required before final allocation.
          </div>
        )}

        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
          <div style={{ background: 'rgba(255,255,255,0.03)', padding: '12px', borderRadius: '10px', border: '1px solid rgba(255,255,255,0.06)' }}>
            <div style={{ fontSize: '0.74rem', color: '#94a3b8' }}>Final Capacity</div>
            <div style={{ fontSize: '1.35rem', fontWeight: 800, color: '#10b981', fontFamily: 'var(--font-mono)' }}>{site.final_capacity}</div>
          </div>
          <div style={{ background: 'rgba(255,255,255,0.03)', padding: '12px', borderRadius: '10px', border: '1px solid rgba(255,255,255,0.06)' }}>
            <div style={{ fontSize: '0.74rem', color: '#94a3b8' }}>Remaining Capacity</div>
            <div style={{ fontSize: '1.35rem', fontWeight: 800, color: site.remaining_capacity <= 0 ? '#ef4444' : '#38bdf8', fontFamily: 'var(--font-mono)' }}>
              {site.remaining_capacity}
            </div>
          </div>
          <div style={{ background: 'rgba(255,255,255,0.03)', padding: '12px', borderRadius: '10px', border: '1px solid rgba(255,255,255,0.06)' }}>
            <div style={{ fontSize: '0.74rem', color: '#94a3b8' }}>Allocated Population</div>
            <div style={{ fontSize: '1.1rem', fontWeight: 700, color: '#ffffff', fontFamily: 'var(--font-mono)' }}>{site.allocated_population}</div>
          </div>
          <div style={{ background: 'rgba(255,255,255,0.03)', padding: '12px', borderRadius: '10px', border: '1px solid rgba(255,255,255,0.06)' }}>
            <div style={{ fontSize: '0.74rem', color: '#94a3b8' }}>Limiting Factor</div>
            <div style={{ fontSize: '1.05rem', fontWeight: 700, color: '#f59e0b', textTransform: 'uppercase' }}>{site.limiting_factor}</div>
          </div>
        </div>

        <div>
          <h4 style={{ fontSize: '0.8rem', fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: '10px' }}>
            Resource-Wise Carrying Capacity (C_j = min)
          </h4>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {resources.map((r) => {
              const isLimiting = r.key === site.limiting_factor;
              return (
                <div key={r.key}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.75rem', marginBottom: '3px' }}>
                    <span style={{ color: isLimiting ? '#f59e0b' : '#cbd5e1', fontWeight: isLimiting ? 700 : 500, display: 'flex', alignItems: 'center', gap: '6px' }}>
                      <r.icon size={13} /> {r.label} {isLimiting && '(Bottleneck)'}
                    </span>
                    <span style={{ fontFamily: 'var(--font-mono)', color: '#f8fafc' }}>{r.cap} persons</span>
                  </div>
                  <div style={{ width: '100%', height: '5px', background: 'rgba(255,255,255,0.08)', borderRadius: '3px', overflow: 'hidden' }}>
                    <div style={{ width: `${Math.min(100, (r.cap / maxCap) * 100)}%`, height: '100%', background: isLimiting ? '#f59e0b' : '#10b981' }} />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div>
          <h4 style={{ fontSize: '0.8rem', fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: '8px' }}>
            Assigned Habitations ({assignedHabitations.length})
          </h4>
          {assignedHabitations.length === 0 ? (
            <p style={{ fontSize: '0.76rem', color: '#64748b' }}>No habitations currently assigned to this site.</p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
              {assignedHabitations.map((h) => (
                <div key={h.id} style={{ background: 'rgba(255,255,255,0.04)', padding: '8px 10px', borderRadius: '8px', display: 'flex', justifyContent: 'space-between', fontSize: '0.76rem' }}>
                  <span style={{ color: '#f8fafc', fontWeight: 600 }}>{h.name}</span>
                  <span style={{ color: '#38bdf8', fontFamily: 'var(--font-mono)' }}>{h.population} pop ({h.bucket})</span>
                </div>
              ))}
            </div>
          )}
        </div>

        {site.screening_reasons_json && site.screening_reasons_json.length > 0 && (
          <div>
            <h4 style={{ fontSize: '0.8rem', fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: '6px' }}>
              GIS Screening Notes
            </h4>
            <ul style={{ fontSize: '0.75rem', color: '#cbd5e1', paddingLeft: '18px', display: 'flex', flexDirection: 'column', gap: '3px' }}>
              {site.screening_reasons_json.map((reason, i) => (
                <li key={i} style={{ color: reason.startsWith('REJECTION') ? '#fca5a5' : '#cbd5e1' }}>{reason}</li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  );
};
