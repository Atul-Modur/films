import React, {useMemo} from 'react';
import {interpolate, Easing} from 'remotion';
import {theme} from './theme';

// ---------- Types ----------
export type PartState = {x: number; y: number; rotate: number; scale: number; scaleX: number; scaleY: number; opacity: number};
export type PartAnim = {id: string; to: Partial<PartState>; origin?: string; at?: [number, number]};
export type Flow = {d: string; color?: string; width?: number; at?: [number, number]; arrow?: boolean};
export type Callout = {text: string; x: number; y: number; tx: number; ty: number; at?: number};
export type Camera = {x: number; y: number; zoom: number};
export type ArtScene = {start: number; frames: number; camera?: Camera; parts?: PartAnim[]; highlight?: {id: string; at?: [number, number]}[];
  flows?: Flow[]; callouts?: Callout[]};

const BASE: PartState = {x: 0, y: 0, rotate: 0, scale: 1, scaleX: 1, scaleY: 1, opacity: 1};
const ease = Easing.bezier(0.45, 0, 0.2, 1);
type Seg = {f0: number; f1: number; from: PartState; to: PartState; origin: string};

// Build a global timeline per part id so a part keeps where it ended up in later scenes.
export function buildTimeline(scenes: ArtScene[]) {
  const cur: Record<string, PartState> = {};
  const origin: Record<string, string> = {};
  const segs: Record<string, Seg[]> = {};
  for (const s of scenes) {
    for (const p of s.parts || []) {
      const from = cur[p.id] || BASE;
      const to = {...from, ...p.to};
      const [a, b] = p.at || [0.05, 0.6];
      origin[p.id] = p.origin || origin[p.id] || 'center';
      (segs[p.id] ||= []).push({f0: s.start + a * s.frames, f1: s.start + Math.max(a + 0.02, b) * s.frames, from, to, origin: origin[p.id]});
      cur[p.id] = to;
    }
  }
  return segs;
}

export function partAt(segs: Seg[] | undefined, f: number): [PartState, string] | null {
  if (!segs) return null;
  let st = segs[0].from, o = segs[0].origin;
  for (const g of segs) {
    if (f < g.f0) break;
    const t = ease(Math.min(1, (f - g.f0) / Math.max(1, g.f1 - g.f0)));
    st = Object.fromEntries(Object.keys(BASE).map((k) => [k, (g.from as any)[k] + ((g.to as any)[k] - (g.from as any)[k]) * t])) as PartState;
    o = g.origin;
  }
  return [st, o];
}

export function cameraAt(scenes: ArtScene[], f: number): Camera {
  let prev: Camera = {x: 500, y: 500, zoom: 1};
  for (const s of scenes) {
    const target = s.camera || prev;
    if (f < s.start) return prev;
    const t = ease(Math.min(1, (f - s.start) / 24));
    const c = {x: prev.x + (target.x - prev.x) * t, y: prev.y + (target.y - prev.y) * t, zoom: prev.zoom + (target.zoom - prev.zoom) * t};
    if (f < s.start + s.frames) return c;
    prev = target;
  }
  return prev;
}

// ---------- SVG string -> React elements (so we can restyle parts every frame) ----------
const ATTR_MAP: Record<string, string> = {class: 'className', 'stroke-width': 'strokeWidth', 'stroke-linecap': 'strokeLinecap',
  'stroke-linejoin': 'strokeLinejoin', 'stroke-dasharray': 'strokeDasharray', 'fill-opacity': 'fillOpacity', 'stroke-opacity': 'strokeOpacity',
  'font-size': 'fontSize', 'font-weight': 'fontWeight', 'font-family': 'fontFamily', 'text-anchor': 'textAnchor', 'fill-rule': 'fillRule',
  'clip-path': 'clipPath', 'clip-rule': 'clipRule', 'stop-color': 'stopColor', 'stop-opacity': 'stopOpacity', 'dominant-baseline': 'dominantBaseline',
  'xlink:href': 'href', 'letter-spacing': 'letterSpacing'};

type Node = {tag: string; attrs: Record<string, string>; children: (Node | string)[]};
export function parseSvg(svg: string): Node[] {
  const doc = new DOMParser().parseFromString(`<svg xmlns="http://www.w3.org/2000/svg">${svg}</svg>`, 'image/svg+xml');
  const conv = (el: Element): Node => ({tag: el.tagName, attrs: Object.fromEntries([...el.attributes].map((a) => [a.name, a.value])),
    children: [...el.childNodes].map((c) => (c.nodeType === 1 ? conv(c as Element) : (c.textContent || ''))).filter((c) => typeof c !== 'string' || c.trim())});
  const root = doc.documentElement;
  if (root.querySelector('parsererror')) throw new Error('bad SVG in art');
  return [...root.children].map(conv);
}

const toStyleObj = (s: string) => Object.fromEntries(s.split(';').filter(Boolean).map((d) => {
  const [k, ...v] = d.split(':'); return [k.trim().replace(/-([a-z])/g, (_, c) => c.toUpperCase()), v.join(':').trim()];
}));

export const renderNodes = (nodes: (Node | string)[], style: (id: string) => React.CSSProperties | null, key = 'n'): React.ReactNode[] =>
  nodes.map((n, i) => {
    if (typeof n === 'string') return n;
    const props: any = {key: `${key}-${i}`};
    for (const [k, v] of Object.entries(n.attrs)) {
      if (k === 'style') props.style = toStyleObj(v);
      else props[ATTR_MAP[k] || k] = v;
    }
    const extra = n.attrs.id ? style(n.attrs.id) : null;
    if (extra) props.style = {...(props.style || {}), ...extra};
    return React.createElement(n.tag, props, ...renderNodes(n.children, style, `${key}-${i}`));
  });

// ---------- Overlays drawn in art space ----------
export const FlowArrow: React.FC<{flow: Flow; f: number; s: ArtScene}> = ({flow, f, s}) => {
  const [a, b] = flow.at || [0.1, 1];
  const f0 = s.start + a * s.frames, f1 = s.start + b * s.frames;
  if (f < f0 || f > f1 + 8) return null;
  const op = interpolate(f, [f0, f0 + 8, f1, f1 + 8], [0, 1, 1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const c = flow.color || theme.cool;
  return (
    <g opacity={op}>
      <path d={flow.d} fill="none" stroke={c} strokeWidth={flow.width || 10} strokeLinecap="round" strokeDasharray="2 26"
        strokeDashoffset={-(f - f0) * 3} opacity={0.95} />
    </g>
  );
};

export const CalloutView: React.FC<{c: Callout; f: number; s: ArtScene; zoom: number}> = ({c, f, s, zoom}) => {
  const f0 = s.start + (c.at ?? 0.15) * s.frames;
  const t = interpolate(f, [f0, f0 + 12, s.start + s.frames - 6, s.start + s.frames], [0, 1, 1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  if (t <= 0) return null;
  const k = 1 / zoom; // keep text the same size on screen whatever the zoom
  const fs = 34 * k, padX = 18 * k, w = c.text.length * fs * 0.58 + padX * 2, h = fs * 1.6;
  const lx = c.x + (c.tx - c.x) * Math.min(1, t * 1.4), ly = c.y + (c.ty - c.y) * Math.min(1, t * 1.4);
  return (
    <g opacity={Math.min(1, t * 1.5)}>
      <line x1={c.x} y1={c.y} x2={lx} y2={ly} stroke={theme.ink} strokeWidth={3 * k} />
      <circle cx={c.x} cy={c.y} r={7 * k} fill={theme.accent} stroke={theme.bg} strokeWidth={3 * k} />
      <g transform={`translate(${c.tx - w / 2}, ${c.ty - h / 2})`} opacity={t}>
        <rect width={w} height={h} rx={h / 2} fill={theme.ink} />
        <text x={w / 2} y={h / 2} dominantBaseline="central" textAnchor="middle" fontFamily={theme.font} fontWeight={800}
          fontSize={fs} fill={theme.bg}>{c.text}</text>
      </g>
    </g>
  );
};

export function useParsed(svg: string) {
  return useMemo(() => (svg ? parseSvg(svg) : []), [svg]);
}
