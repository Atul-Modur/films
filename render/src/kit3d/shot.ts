import {track3, Beat} from './beats';

type V3 = [number, number, number];
export type Shot = {pos: V3; look: V3};

/**
 * Camera that frames a subject so it fills the middle band of the vertical frame (between the headline
 * and the captions). center = middle of what should be framed, width = its widest size in world units
 * (as seen from the camera), yaw/pitch in degrees (0,0 = straight on from +z; yaw 30 = from the right,
 * pitch 20 = from above). fill = share of the frame width it should take (0.8 = 80%).
 */
export const frameShot = (center: V3, width: number, yaw = 25, pitch = 15, fill = 0.8, fov = 32): Shot => {
  const vHalf = (fov / 2) * Math.PI / 180;
  const hHalf = Math.atan(Math.tan(vHalf) * 9 / 16);          // 9:16 frame: horizontal view is narrow
  const d = (width / 2) / (Math.tan(hHalf) * fill);
  const y = yaw * Math.PI / 180, p = pitch * Math.PI / 180;
  const dir: V3 = [Math.sin(y) * Math.cos(p), Math.sin(p), Math.cos(y) * Math.cos(p)];
  // the visible middle band sits a little below the frame centre (headline 520px vs captions 400px)
  const look: V3 = [center[0], center[1] + width * 0.03, center[2]];
  return {pos: [look[0] + dir[0] * d, look[1] + dir[1] * d, look[2] + dir[2] * d], look};
};

/** Move the camera between shots: keys are [sceneIndex, a, b, Shot] like track(). Returns props for Stage3D. */
export const camTrack = (scenes: Beat[], f: number, first: Shot, keys: [number, number, number, Shot][]): Shot => ({
  pos: track3(scenes, f, first.pos, keys.map(([i, a, b, s]) => [i, a, b, s.pos])),
  look: track3(scenes, f, first.look, keys.map(([i, a, b, s]) => [i, a, b, s.look])),
});
