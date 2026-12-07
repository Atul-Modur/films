import * as THREE from 'three';
import React from 'react';

// House look: soft studio lighting, clean physically-based materials, brand accents.
export const C = {
  bg: '#0E1A2B', ceramic: '#F3F5F8', ceramicIn: '#C9D3E0', water: '#3FA7E0', waterDeep: '#1F6FB2',
  rubber: '#FF6B5B', accent: '#FFC845', metal: '#B8C4D4', dark: '#24364F', plastic: '#E8ECF2', cool: '#5BC0EB',
};

type MatProps = {color?: string; clip?: THREE.Plane[]; opacity?: number; emissive?: string; emissiveIntensity?: number};
const side = THREE.DoubleSide;

export const Ceramic: React.FC<MatProps> = ({color = C.ceramic, clip, emissive, emissiveIntensity}) => (
  <meshPhysicalMaterial color={color} roughness={0.18} clearcoat={1} clearcoatRoughness={0.08} clippingPlanes={clip} side={side}
    emissive={emissive || '#000000'} emissiveIntensity={emissiveIntensity || 0} />
);
export const Rubber: React.FC<MatProps> = ({color = C.rubber, clip, emissive, emissiveIntensity}) => (
  <meshStandardMaterial color={color} roughness={0.65} clippingPlanes={clip} emissive={emissive || '#000000'} emissiveIntensity={emissiveIntensity || 0} />
);
export const Plastic: React.FC<MatProps> = ({color = C.plastic, clip, emissive, emissiveIntensity}) => (
  <meshStandardMaterial color={color} roughness={0.35} clippingPlanes={clip} emissive={emissive || '#000000'} emissiveIntensity={emissiveIntensity || 0} />
);
export const Metal: React.FC<MatProps> = ({color = C.metal, clip}) => (
  <meshStandardMaterial color={color} roughness={0.25} metalness={0.85} clippingPlanes={clip} />
);
export const Water: React.FC<MatProps> = ({color = C.water, clip, opacity = 0.72}) => (
  <meshPhysicalMaterial color={color} roughness={0.05} clearcoat={1} transparent opacity={opacity} clippingPlanes={clip} side={side} depthWrite={false} />
);
/** Glow used to point at the part being explained. */
export const glow = (on: number) => ({emissive: C.accent, emissiveIntensity: on * 0.55});
