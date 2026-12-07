import React from 'react';
import {Plastic, Rubber, C} from './materials';

/**
 * A clean, stylised person (head, hair, torso, arms, hands, legs, shoes) that reads instantly as a human,
 * unlike a pawn or capsule. Feet at `position`. height in world units (1 unit ~ 40 cm, so an adult ~ 4.2).
 * armL/armR: arm raise in degrees (0 = down at the side, 90 = straight forward, 160 = up).
 * lean: forward lean in degrees. glowOn: 0..1 highlight (use glow on the one being talked about).
 */
export const Person: React.FC<{position?: [number, number, number]; rotationY?: number; height?: number;
  shirt?: string; pants?: string; skin?: string; hair?: string; armL?: number; armR?: number; lean?: number; glowOn?: number}> = ({
  position = [0, 0, 0], rotationY = 0, height = 4.2, shirt = C.cool, pants = C.dark, skin = '#E9B89A', hair = '#3A2A20',
  armL = 0, armR = 0, lean = 0, glowOn = 0,
}) => {
  const s = height / 4.2;
  const g = {emissive: C.accent, emissiveIntensity: glowOn * 0.5};
  const arm = (side: 1 | -1, raise: number) => (
    <group position={[0.62 * side, 2.9, 0]} rotation={[-raise * Math.PI / 180, 0, side * 0.08]}>
      <mesh position={[0, -0.6, 0]} castShadow><capsuleGeometry args={[0.17, 0.95, 6, 12]} /><Plastic color={shirt} {...g} /></mesh>
      <mesh position={[0, -1.28, 0]} castShadow><sphereGeometry args={[0.17, 16, 12]} /><Plastic color={skin} /></mesh>
    </group>
  );
  return (
    <group position={position} rotation={[0, rotationY, 0]} scale={s}>
      <group rotation={[lean * Math.PI / 180, 0, 0]}>
        {/* legs + shoes */}
        {[-1, 1].map((k) => (
          <group key={k}>
            <mesh position={[0.24 * k, 0.85, 0]} castShadow><capsuleGeometry args={[0.2, 1.2, 6, 12]} /><Plastic color={pants} /></mesh>
            <mesh position={[0.24 * k, 0.1, 0.1]} castShadow><boxGeometry args={[0.34, 0.2, 0.6]} /><Rubber color="#1B2433" /></mesh>
          </group>
        ))}
        {/* torso */}
        <mesh position={[0, 2.35, 0]} castShadow><capsuleGeometry args={[0.5, 0.9, 8, 16]} /><Plastic color={shirt} {...g} /></mesh>
        {arm(-1, armL)}
        {arm(1, armR)}
        {/* neck, head, hair, nose (so the facing direction reads) */}
        <mesh position={[0, 3.25, 0]}><cylinderGeometry args={[0.14, 0.16, 0.25, 12]} /><Plastic color={skin} /></mesh>
        <mesh position={[0, 3.68, 0]} castShadow><sphereGeometry args={[0.42, 24, 18]} /><Plastic color={skin} /></mesh>
        <mesh position={[0, 3.78, -0.04]} scale={[1.04, 0.85, 1.04]}>
          <sphereGeometry args={[0.42, 24, 18, 0, Math.PI * 2, 0, Math.PI / 2]} /><Plastic color={hair} />
        </mesh>
        <mesh position={[0, 3.64, 0.42]}><sphereGeometry args={[0.07, 10, 8]} /><Plastic color={skin} /></mesh>
      </group>
    </group>
  );
};
