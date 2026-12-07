import React from 'react';
import {spring, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {theme, color} from './theme';

// The animation kit. Coordinates are on a 1080x1920 canvas; the usable stage is y 520..1500.
export type El =
  | {type: 'box'; x: number; y: number; w: number; h: number; label?: string; color?: string; at?: number}
  | {type: 'circle'; x: number; y: number; r: number; label?: string; color?: string; at?: number}
  | {type: 'arrow'; x1: number; y1: number; x2: number; y2: number; label?: string; color?: string; at?: number}
  | {type: 'label'; x: number; y: number; text: string; size?: number; color?: string; at?: number}
  | {type: 'icon'; x: number; y: number; emoji: string; size?: number; at?: number}
  | {type: 'counter'; x: number; y: number; from: number; to: number; suffix?: string; color?: string; at?: number}
  | {type: 'bar'; x: number; y: number; w: number; h: number; fill: number; label?: string; color?: string; at?: number};

const useIn = (at: number | undefined, sceneFrames: number) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const delay = Math.round((at ?? 0) * sceneFrames);
  return {s: spring({frame: f - delay, fps, config: {damping: 13, mass: 0.7}}), t: Math.max(0, f - delay)};
};

const Label: React.FC<{text?: string; x: number; y: number; size?: number; c?: string}> = ({text, x, y, size = 44, c}) =>
  text ? (
    <div style={{position: 'absolute', left: x - 300, top: y - size * 0.6, width: 600, textAlign: 'center',
      fontFamily: theme.font, fontWeight: 700, fontSize: size, color: c || theme.ink}}>{text}</div>
  ) : null;

export const Element: React.FC<{el: El; sceneFrames: number}> = ({el, sceneFrames}) => {
  const {s, t} = useIn(el.at, sceneFrames);
  const bob = Math.sin(t / 18) * 4;
  switch (el.type) {
    case 'box':
      return (
        <div style={{opacity: s, transform: `scale(${s})`, transformOrigin: `${el.x}px ${el.y}px`, position: 'absolute', inset: 0}}>
          <div style={{position: 'absolute', left: el.x - el.w / 2, top: el.y - el.h / 2 + bob, width: el.w, height: el.h,
            border: `6px solid ${color(el.color)}`, borderRadius: 24, background: 'rgba(255,255,255,0.04)'}} />
          <Label text={el.label} x={el.x} y={el.y + bob} />
        </div>
      );
    case 'circle':
      return (
        <div style={{opacity: s, position: 'absolute', inset: 0}}>
          <div style={{position: 'absolute', left: el.x - el.r * s, top: el.y - el.r * s + bob, width: el.r * 2 * s, height: el.r * 2 * s,
            borderRadius: '50%', border: `6px solid ${color(el.color)}`, background: 'rgba(255,200,69,0.08)'}} />
          <Label text={el.label} x={el.x} y={el.y + bob} />
        </div>
      );
    case 'arrow': {
      const len = Math.hypot(el.x2 - el.x1, el.y2 - el.y1);
      const ang = Math.atan2(el.y2 - el.y1, el.x2 - el.x1);
      const p = interpolate(s, [0, 1], [0, 1]);
      const c = color(el.color || 'accent');
      return (
        <svg width={1080} height={1920} style={{position: 'absolute', inset: 0}}>
          <line x1={el.x1} y1={el.y1} x2={el.x1 + Math.cos(ang) * len * p} y2={el.y1 + Math.sin(ang) * len * p}
            stroke={c} strokeWidth={10} strokeLinecap="round" strokeDasharray="1 22" />
          {p > 0.95 ? (
            <polygon points="0,-22 40,0 0,22" fill={c}
              transform={`translate(${el.x2},${el.y2}) rotate(${(ang * 180) / Math.PI}) translate(-30,0)`} />
          ) : null}
          {el.label ? (
            <text x={(el.x1 + el.x2) / 2} y={(el.y1 + el.y2) / 2 - 24} fill={theme.ink} opacity={p}
              fontFamily={theme.font} fontWeight={700} fontSize={40} textAnchor="middle">{el.label}</text>
          ) : null}
        </svg>
      );
    }
    case 'label':
      return <div style={{opacity: s, transform: `translateY(${(1 - s) * 30}px)`, position: 'absolute', inset: 0}}>
        <Label text={el.text} x={el.x} y={el.y} size={el.size || 52} c={color(el.color)} /></div>;
    case 'icon':
      return <div style={{position: 'absolute', left: el.x - (el.size || 200) / 2, top: el.y - (el.size || 200) / 2 + bob,
        fontSize: el.size || 200, lineHeight: 1, transform: `scale(${s}) rotate(${(1 - s) * -20}deg)`}}>{el.emoji}</div>;
    case 'counter': {
      const v = Math.round(interpolate(s, [0, 1], [el.from, el.to]));
      return <div style={{opacity: s, position: 'absolute', inset: 0}}>
        <Label text={`${v.toLocaleString()}${el.suffix || ''}`} x={el.x} y={el.y} size={140} c={color(el.color || 'accent')} /></div>;
    }
    case 'bar':
      return (
        <div style={{opacity: s, position: 'absolute', inset: 0}}>
          <div style={{position: 'absolute', left: el.x - el.w / 2, top: el.y - el.h / 2, width: el.w, height: el.h,
            borderRadius: el.h / 2, background: 'rgba(255,255,255,0.1)'}}>
            <div style={{width: `${el.fill * s * 100}%`, height: '100%', borderRadius: el.h / 2, background: color(el.color || 'accent')}} />
          </div>
          <Label text={el.label} x={el.x} y={el.y - el.h - 20} size={40} />
        </div>
      );
  }
  return null;
};
