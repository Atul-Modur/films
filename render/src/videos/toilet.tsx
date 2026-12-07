// "How does your toilet know when to stop filling?" -- 3D cutaway of a gravity toilet tank.
import React, {useMemo} from 'react';
import * as THREE from 'three';
import {RoundedBox} from '@react-three/drei';
import {useCurrentFrame} from 'remotion';
import {Stage3D, Label, Stream, Ceramic, Rubber, Plastic, Metal, Water, C, glow, prog, track, track3, pulse, fadeInOut, Beat} from '../kit3d';

// Scene index map (matches the script): 0 hook, 1 two doors, 2 flush, 3 float drops, 4 flapper closes,
// 5 float rises/valve shuts, 6 overflow, 7 payoff.
const TANK = {x: 0, y: 2.0, z: -0.55, w: 1.7, h: 1.25, d: 0.62};
const BOTTOM = TANK.y - TANK.h / 2 + 0.07;      // inside floor of tank
const FULL = 2.3, LOW = BOTTOM + 0.12;         // water levels

const bowlProfile = () => {
  const pts: THREE.Vector2[] = [];
  const prof: [number, number][] = [[0.0, 0.62], [0.42, 0.62], [0.52, 0.75], [0.66, 0.95], [0.74, 1.08], [0.72, 1.12], [0.62, 1.1], [0.5, 0.92], [0.3, 0.8], [0.0, 0.78]];
  prof.forEach(([r, y]) => pts.push(new THREE.Vector2(r, y)));
  return pts;
};

export const Scene: React.FC<{scenes: Beat[]}> = ({scenes}) => {
  const f = useCurrentFrame();
  const S = scenes;

  // --- camera: whole toilet, then push into the cutaway, then follow the action ---
  const pos = track3(S, f, [5.2, 3.4, 8.6], [
    [0, 0.0, 1.0, [4.2, 3.0, 7.4]],
    [1, 0.0, 0.7, [0.0, 2.6, 4.6]],
    [2, 0.0, 0.5, [-1.1, 2.6, 3.9]],
    [3, 0.0, 0.5, [1.2, 2.7, 3.9]],
    [4, 0.0, 0.5, [-0.9, 2.6, 3.9]],
    [5, 0.0, 0.4, [0.9, 2.8, 4.0]],
    [6, 0.0, 0.4, [-0.3, 2.8, 4.0]],
    [7, 0.0, 0.5, [4.0, 3.0, 7.2]],
  ]);
  const look = track3(S, f, [0, 1.45, -0.1], [
    [0, 0.0, 1.0, [0, 1.45, -0.15]],
    [1, 0.0, 0.7, [0, 1.95, -0.6]],
    [2, 0.0, 0.5, [-0.3, 1.7, -0.6]],
    [3, 0.0, 0.5, [0.45, 1.9, -0.6]],
    [4, 0.0, 0.5, [-0.3, 1.7, -0.6]],
    [5, 0.0, 0.4, [0.45, 2.05, -0.6]],
    [6, 0.0, 0.4, [0.0, 2.1, -0.6]],
    [7, 0.0, 0.5, [0, 1.45, -0.15]],
  ]);

  // --- cutaway: front half of the tank wipes away in scene 1 ---
  // plane with normal -z keeps points where z < constant; slide it from "keep all" to the tank's middle
  const cut = track(S, f, 4, [[1, 0.1, 0.55, TANK.z]]);
  const clip = useMemo(() => [new THREE.Plane(new THREE.Vector3(0, 0, -1), 4)], []);
  clip[0].constant = cut;
  const lidLift = track(S, f, 0, [[1, 0.0, 0.35, 1]]);

  // --- mechanism state ---
  const handle = track(S, f, 0, [[2, 0.05, 0.25, 1], [4, 0.0, 0.3, 0]]);            // 0 rest, 1 pressed
  const flap = track(S, f, 0, [[2, 0.1, 0.3, 1], [4, 0.1, 0.45, 0]]);                 // flapper open
  const level = track(S, f, FULL - 0.12, [
    [0, 0.05, 0.85, FULL],             // hook: tank filling and stopping dead
    [2, 0.3, 1.0, LOW],                // flush drains it
    [4, 0.35, 1.0, LOW + 0.35],        // refill starts climbing
    [5, 0.0, 0.55, FULL],              // ...until full
    [6, 0.1, 0.45, FULL + 0.2],        // valve "fails": overfills to the overflow rim
    [6, 0.75, 0.95, FULL],
  ]);
  const floatY = Math.max(level, LOW + 0.05) - 0.08;
  const valveOpen = Math.min(1, Math.max(0, (FULL - level) / 0.12));    // linked to the float
  const valveShown = f >= (S[3]?.start ?? 0) + 0.4 * (S[3]?.frames ?? 0) && (f < (S[6]?.start ?? 1e9) || f > S[6].start + 0.75 * S[6].frames);
  const refill = (valveShown ? valveOpen : 0) * (f > (S[3]?.start ?? 1e9) ? 1 : 0);
  const flushFlow = flap > 0.5 && level > LOW + 0.02 ? 1 : 0;
  const overflow = level > FULL + 0.12 ? 1 : 0;

  // highlights
  const hFlap = fadeInOut(S, f, 1, 0.45, 0.75) + fadeInOut(S, f, 2, 0.1, 0.6) + fadeInOut(S, f, 4, 0.0, 0.5);
  const hFill = fadeInOut(S, f, 1, 0.7, 1.0) + fadeInOut(S, f, 5, 0.45, 0.85);
  const hFloat = fadeInOut(S, f, 3, 0.05, 0.9) + fadeInOut(S, f, 5, 0.0, 0.6) + fadeInOut(S, f, 7, 0.2, 0.9);
  const hOver = fadeInOut(S, f, 6, 0.1, 0.95);

  // flowing droplets along simple paths
  const drops = (n0: number, path: (t: number) => [number, number, number], on: number, speed = 0.02, color = C.cool) =>
    on > 0 ? Array.from({length: n0 * 2}, (_, k) => {
      const t = ((f * speed + k / (n0 * 2)) % 1);
      return <mesh key={k} position={path(t)}><sphereGeometry args={[0.028, 12, 12]} /><meshStandardMaterial color={color} emissive={color} emissiveIntensity={0.4} /></mesh>;
    }) : null;

  const hingeX = -0.15;
  return (
    <Stage3D pos={pos} look={look}>
      {/* ---------------- bowl + pedestal ---------------- */}
      <group position={[0, 0, 0.3]} scale={1.2}>
        <mesh castShadow><latheGeometry args={[bowlProfile(), 64]} /><Ceramic /></mesh>
        <mesh position={[0, 0.32, -0.05]} castShadow><cylinderGeometry args={[0.32, 0.42, 0.64, 48]} /><Ceramic /></mesh>
        <mesh position={[0, 1.12, 0]} rotation={[Math.PI / 2, 0, 0]} castShadow><torusGeometry args={[0.62, 0.06, 20, 64]} /><Plastic color="#FFFFFF" /></mesh>
        <mesh position={[0, 0.86, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <circleGeometry args={[0.36 + 0.04 * flushFlow * pulse(f, 3), 48]} /><Water opacity={0.85} />
        </mesh>
      </group>

      {/* back deck the tank sits on */}
      <RoundedBox args={[0.9, 0.5, 0.6]} radius={0.06} smoothness={4} position={[0, 1.15, -0.45]} castShadow><Ceramic /></RoundedBox>
      {/* ---------------- tank shell (cut away) ---------------- */}
      <group position={[TANK.x, TANK.y, TANK.z]}>
        <RoundedBox args={[TANK.w, TANK.h, TANK.d]} radius={0.08} smoothness={4} castShadow>
          <Ceramic clip={clip} />
        </RoundedBox>
        {/* inner wall tint so the inside reads as a hollow tank */}
        <mesh position={[0, 0, -TANK.d / 2 + 0.07]}><planeGeometry args={[TANK.w - 0.14, TANK.h - 0.14]} /><meshStandardMaterial color={C.ceramicIn} roughness={0.6} /></mesh>
      </group>
      {/* lid lifts off */}
      <group position={[0, TANK.y + TANK.h / 2 + 0.06 + lidLift * 1.6, TANK.z - lidLift * 0.6]} rotation={[-lidLift * 0.5, 0, 0]}>
        <RoundedBox args={[TANK.w + 0.1, 0.12, TANK.d + 0.1]} radius={0.05} smoothness={4} castShadow><Ceramic /></RoundedBox>
      </group>

      {/* ---------------- water in tank ---------------- */}
      <mesh position={[0, (BOTTOM + level) / 2, TANK.z]}>
        <boxGeometry args={[TANK.w - 0.16, Math.max(0.01, level - BOTTOM), TANK.d - 0.16]} />
        <Water clip={clip} />
      </mesh>

      {/* ---------------- flush valve seat + overflow tube ---------------- */}
      <mesh position={[-0.36, BOTTOM + 0.03, TANK.z]}><cylinderGeometry args={[0.2, 0.2, 0.06, 40]} /><Plastic color={C.dark} /></mesh>
      <mesh position={[-0.05, (BOTTOM + FULL + 0.2) / 2, TANK.z]}>
        <cylinderGeometry args={[0.07, 0.07, FULL + 0.2 - BOTTOM, 32, 1, true]} /><Plastic color="#DDE3EA" {...glow(hOver)} />
      </mesh>
      <Stream points={[[-0.05, FULL + 0.22, TANK.z], [-0.05, (FULL + BOTTOM) / 2, TANK.z], [-0.05, BOTTOM, TANK.z], [0, 1.2, -0.1], [0, 1.0, 0.3]]} on={overflow} f={f} radius={0.04} speed={0.04} />

      {/* flapper: hinged on the overflow tube side */}
      <group position={[hingeX, BOTTOM + 0.08, TANK.z]} rotation={[0, 0, flap * 1.05]}>
        <mesh position={[-0.22, 0, 0]} castShadow><cylinderGeometry args={[0.22, 0.2, 0.07, 40]} /><Rubber {...glow(hFlap)} /></mesh>
        <mesh position={[-0.38, 0.06, 0]}><sphereGeometry args={[0.035, 12, 12]} /><Metal /></mesh>
      </group>
      {/* chain from flapper tip to the lever */}
      {(() => {
        const tip = new THREE.Vector3(hingeX - 0.38 * Math.cos(flap * 1.05), BOTTOM + 0.14 + 0.38 * Math.sin(flap * 1.05), TANK.z);
        const top = new THREE.Vector3(-0.52, 2.45 + handle * 0.2, TANK.z);
        const mid = tip.clone().add(top).multiplyScalar(0.5);
        const len = tip.distanceTo(top);
        const dir = top.clone().sub(tip).normalize();
        const q = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir);
        return <mesh position={mid} quaternion={q}><cylinderGeometry args={[0.012, 0.012, len, 8]} /><Metal color="#8AA0B8" /></mesh>;
      })()}
      {/* lever arm + handle on the left wall */}
      <group position={[-0.88, 2.45, TANK.z + 0.2]} rotation={[0, 0, handle * 0.35]}>
        <mesh position={[0.2, 0, -0.2]}><boxGeometry args={[0.45, 0.05, 0.05]} /><Metal /></mesh>
        <mesh position={[-0.06, 0, 0]} rotation={[0, 0, Math.PI / 2]}><cylinderGeometry args={[0.05, 0.05, 0.12, 20]} /><Metal /></mesh>
        <RoundedBox args={[0.12, 0.08, 0.32]} radius={0.03} position={[-0.14, -0.02, 0.1]}><Metal color="#DCE2EA" /></RoundedBox>
      </group>

      {/* flush water: tank -> bowl */}
      <Stream points={[[-0.36, BOTTOM + 0.05, TANK.z], [-0.36, BOTTOM - 0.15, TANK.z], [-0.2, 1.2, -0.2], [0, 1.05, 0.25]]} on={flushFlow} f={f} radius={0.07} speed={0.05} />

      {/* ---------------- fill valve + float ---------------- */}
      <mesh position={[0.5, (BOTTOM + FULL + 0.1) / 2, TANK.z]}><cylinderGeometry args={[0.05, 0.05, FULL + 0.1 - BOTTOM, 24]} /><Plastic color="#A7B3C4" {...glow(hFill)} /></mesh>
      <mesh position={[0.5, FULL + 0.14, TANK.z]}><cylinderGeometry args={[0.13, 0.13, 0.12, 32]} /><Plastic color="#7D8CA3" {...glow(hFill)} /></mesh>
      <mesh position={[0.5, floatY, TANK.z]} castShadow><cylinderGeometry args={[0.17, 0.17, 0.2, 40]} /><Plastic color={C.accent} {...glow(hFloat)} /></mesh>
      {/* rod from float to valve head */}
      <mesh position={[0.58, (floatY + FULL + 0.14) / 2, TANK.z]}><cylinderGeometry args={[0.012, 0.012, FULL + 0.14 - floatY, 8]} /><Metal /></mesh>
      {/* valve head indicator ring: green when open, red when shut */}
      <mesh position={[0.5, FULL + 0.21, TANK.z]} rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[0.13, 0.018, 12, 40]} />
        <meshStandardMaterial color={refill > 0.05 ? '#6FD3A0' : '#FF6B5B'} emissive={refill > 0.05 ? '#6FD3A0' : '#FF6B5B'} emissiveIntensity={0.8} />
      </mesh>
      <Stream points={[[0.5, BOTTOM - 0.3, TANK.z], [0.5, FULL + 0.1, TANK.z], [0.62, FULL + 0.12, TANK.z + 0.05], [0.68, FULL - 0.2, TANK.z + 0.1], [0.66, BOTTOM + 0.1, TANK.z + 0.12]]} on={refill} f={f} radius={0.03} speed={0.035} />

      {/* full line marker on back wall */}
      <mesh position={[0, FULL, TANK.z - TANK.d / 2 + 0.08]}><boxGeometry args={[TANK.w - 0.2, 0.015, 0.01]} />
        <meshStandardMaterial color={C.accent} emissive={C.accent} emissiveIntensity={0.6 * (fadeInOut(S, f, 0, 0.3, 1) + fadeInOut(S, f, 5, 0.3, 0.95))} transparent opacity={0.9} /></mesh>

      {/* ---------------- labels ---------------- */}
      <Label at={[-0.36, BOTTOM + 0.1, TANK.z]} text="OUT: flapper" show={fadeInOut(S, f, 1, 0.4, 0.98) + fadeInOut(S, f, 2, 0.15, 0.7)} dx={60} dy={-300} />
      <Label at={[0.5, FULL + 0.15, TANK.z]} text="IN: fill valve" show={fadeInOut(S, f, 1, 0.65, 1.0) + fadeInOut(S, f, 5, 0.5, 0.95)} dx={-120} dy={-200} />
      <Label at={[0.5, floatY, TANK.z]} text="Float" show={fadeInOut(S, f, 3, 0.1, 0.95) + fadeInOut(S, f, 7, 0.3, 0.95)} dx={-200} dy={90} />
      <Label at={[-0.05, FULL + 0.18, TANK.z]} text="Overflow tube" show={fadeInOut(S, f, 6, 0.1, 0.95)} dx={120} dy={-200} />
      <Label at={[-1.0, 2.45, TANK.z + 0.3]} text="Handle" show={fadeInOut(S, f, 2, 0.0, 0.35)} dx={160} dy={-180} />
    </Stage3D>
  );
};
