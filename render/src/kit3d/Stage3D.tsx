import React from 'react';
import {ThreeCanvas} from '@remotion/three';
import {useThree} from '@react-three/fiber';
import {ContactShadows} from '@react-three/drei';
import {useVideoConfig} from 'remotion';
import * as THREE from 'three';
import {C} from './materials';

/** Camera that is fully driven by props each frame (no internal animation loop). */
const CameraRig: React.FC<{pos: [number, number, number]; look: [number, number, number]; fov: number}> = ({pos, look, fov}) => {
  const {camera, gl} = useThree();
  gl.localClippingEnabled = true;
  camera.position.set(...pos);
  (camera as THREE.PerspectiveCamera).fov = fov;
  camera.lookAt(...look);
  camera.updateProjectionMatrix();
  return null;
};

export const Stage3D: React.FC<{pos: [number, number, number]; look: [number, number, number]; fov?: number;
  floorY?: number; children: React.ReactNode}> = ({pos, look, fov = 32, floorY = 0, children}) => {
  const {width, height} = useVideoConfig();
  // fog scales with camera distance so wide shots (e.g. from frameShot on a big scene) never fade to nothing
  const dist = Math.hypot(pos[0] - look[0], pos[1] - look[1], pos[2] - look[2]);
  const fogNear = Math.max(9, dist * 1.15), fogFar = Math.max(22, dist * 2.6);
  return (
    <ThreeCanvas width={width} height={height} gl={{antialias: true, preserveDrawingBuffer: true}} shadows
      style={{position: 'absolute', inset: 0}} camera={{fov, near: 0.05, far: 300}}>
      <color attach="background" args={[C.bg]} />
      <fog attach="fog" args={[C.bg, fogNear, fogFar]} />
      <CameraRig pos={pos} look={look} fov={fov} />
      <hemisphereLight args={['#DCE8FF', '#16263D', 0.9]} />
      <directionalLight position={[4, 7, 5]} intensity={2.2} castShadow shadow-mapSize={[2048, 2048]} />
      <directionalLight position={[-5, 3, 2]} intensity={0.7} color="#9CC7FF" />
      <directionalLight position={[0, 4, -6]} intensity={1.1} color="#FFD58A" />
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, floorY - 0.001, 0]} receiveShadow>
        <circleGeometry args={[Math.max(6, dist * 1.5), 64]} />
        <meshStandardMaterial color="#132238" roughness={0.9} />
      </mesh>
      <ContactShadows position={[0, floorY, 0]} opacity={0.55} scale={8} blur={2.4} far={3} frames={1} />
      {children}
    </ThreeCanvas>
  );
};
