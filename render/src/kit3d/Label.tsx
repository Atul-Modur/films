import React from 'react';
import {Html} from '@react-three/drei';
import {C} from './materials';

/** A callout (class k3-label: the cover frame hides labels with CSS) pinned to a 3D point: dot on the part, line, and a pill label offset on screen. */
export const Label: React.FC<{at: [number, number, number]; text: string; show: number; dx?: number; dy?: number}> = ({at, text, show, dx = 140, dy = -110}) => {
  if (show <= 0.01) return null;
  const len = Math.hypot(dx, dy), ang = Math.atan2(dy, dx) * 180 / Math.PI;
  return (
    <Html position={at} zIndexRange={[10, 0]} style={{pointerEvents: 'none'}}>
      <div className="k3-label" style={{position: 'relative', opacity: Math.min(1, show * 1.4), fontFamily: '"Segoe UI", Inter, Arial, sans-serif'}}>
        <div style={{position: 'absolute', left: -9, top: -9, width: 18, height: 18, borderRadius: 9, background: C.accent, border: `4px solid ${C.bg}`}} />
        <div style={{position: 'absolute', left: 0, top: -2, width: len * show, height: 4, background: '#F4F1E8',
          transform: `rotate(${ang}deg)`, transformOrigin: '0 50%'}} />
        <div style={{position: 'absolute', left: dx, top: dy, transform: `translate(-50%, -50%) scale(${0.7 + 0.3 * show})`,
          background: '#F4F1E8', color: C.bg, fontWeight: 800, fontSize: 46, padding: '10px 26px', borderRadius: 40, whiteSpace: 'nowrap',
          boxShadow: '0 6px 20px rgba(0,0,0,.35)'}}>{text}</div>
      </div>
    </Html>
  );
};
