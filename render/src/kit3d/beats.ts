import {Easing, interpolate} from 'remotion';

export type Beat = {start: number; frames: number};
const ease = Easing.bezier(0.45, 0, 0.2, 1);

/** Progress 0..1 of a motion that runs from fraction a to b of scene i (clamped, eased). */
export const prog = (scenes: Beat[], f: number, i: number, a = 0, b = 1) => {
  const s = scenes[i];
  if (!s) return f > 0 ? 1 : 0;
  const f0 = s.start + a * s.frames, f1 = s.start + b * s.frames;
  return ease(Math.min(1, Math.max(0, (f - f0) / Math.max(1, f1 - f0))));
};

/** Blend a value across a list of [sceneIndex, a, b, value] keys; holds the last value reached. */
export const track = (scenes: Beat[], f: number, initial: number, keys: [number, number, number, number][]) => {
  let v = initial;
  for (const [i, a, b, to] of keys) {
    const p = prog(scenes, f, i, a, b);
    if (p <= 0) break;
    v = v + (to - v) * p;
  }
  return v;
};

/** Same as track for [x,y,z] vectors. */
export const track3 = (scenes: Beat[], f: number, initial: [number, number, number],
  keys: [number, number, number, [number, number, number]][]) =>
  [0, 1, 2].map((k) => track(scenes, f, initial[k], keys.map(([i, a, b, v]) => [i, a, b, v[k]]))) as [number, number, number];

export const sceneAt = (scenes: Beat[], f: number) => {
  let idx = 0;
  scenes.forEach((s, i) => { if (f >= s.start) idx = i; });
  return idx;
};

export const pulse = (f: number, speed = 6) => 0.5 + 0.5 * Math.sin(f / speed);
export const fadeInOut = (scenes: Beat[], f: number, i: number, a = 0.05, b = 0.95) => {
  const s = scenes[i];
  if (!s) return 0;
  return interpolate(f, [s.start + a * s.frames, s.start + a * s.frames + 8, s.start + b * s.frames - 8, s.start + b * s.frames],
    [0, 1, 1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
};
