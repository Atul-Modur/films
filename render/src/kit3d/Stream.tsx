import React, {useMemo} from 'react';
import * as THREE from 'three';
import {C} from './materials';

/** A stream of water along a path: a translucent tube plus bright pulses travelling along it. */
export const Stream: React.FC<{points: [number, number, number][]; on: number; f: number; radius?: number; speed?: number; color?: string}> =
  ({points, on, f, radius = 0.035, speed = 0.03, color = C.water}) => {
    const curve = useMemo(() => new THREE.CatmullRomCurve3(points.map((p) => new THREE.Vector3(...p))), [JSON.stringify(points)]);
    const geo = useMemo(() => new THREE.TubeGeometry(curve, 48, radius, 12, false), [curve, radius]);
    if (on <= 0.01) return null;
    const pulses = 6;
    return (
      <group>
        <mesh geometry={geo}>
          <meshPhysicalMaterial color={color} roughness={0.05} clearcoat={1} transparent opacity={0.55 * on} emissive={color} emissiveIntensity={0.25} />
        </mesh>
        {Array.from({length: pulses}, (_, k) => {
          const t = (f * speed + k / pulses) % 1;
          const p = curve.getPoint(t);
          return <mesh key={k} position={p}><sphereGeometry args={[radius * 1.25, 12, 12]} />
            <meshStandardMaterial color="#DFF4FF" emissive="#BFE8FF" emissiveIntensity={0.6} transparent opacity={on} /></mesh>;
        })}
      </group>
    );
  };
