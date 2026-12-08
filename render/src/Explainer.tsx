import React from 'react';
import {AbsoluteFill, Audio, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {theme, color} from './theme';
import {Element, El} from './elements';
import {VIDEOS} from './videos';
import {CoverFrame, CoverSpec} from './Cover';
import {ArtScene, buildTimeline, partAt, cameraAt, renderNodes, useParsed, FlowArrow, CalloutView} from './Art';

export type Scene = ArtScene & {start: number; frames: number; onScreen: string; elements: El[]; index: number};
export type Caption = {text: string; start: number; end: number};
export type ExplainerProps = {
  fps: number; totalFrames: number; audio: string | null; music: string | null;
  scenes: Scene[]; captions: Caption[]; art?: {svg: string} | null; video?: string | null;
  cover?: CoverSpec | null;  // designed cover held for the first cover.hold frames; everything else starts after it
};

const Grid: React.FC = () => {
  const f = useCurrentFrame();
  const off = (f * 0.4) % 60;
  return (
    <AbsoluteFill style={{
      backgroundColor: theme.bg,
      backgroundImage: `linear-gradient(${theme.grid} 2px, transparent 2px), linear-gradient(90deg, ${theme.grid} 2px, transparent 2px)`,
      backgroundSize: '60px 60px', backgroundPosition: `${off}px ${off}px`,
    }} />
  );
};

const Headline: React.FC<{text: string}> = ({text}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const words = text.split(' ');
  return (
    <div style={{position: 'absolute', top: 210, left: 70, right: 70, textAlign: 'center',
      fontFamily: theme.font, fontWeight: 900, fontSize: 84, textShadow: '0 4px 24px rgba(0,0,0,.55)', lineHeight: 1.05, color: theme.ink,
      textTransform: 'uppercase', letterSpacing: -1}}>
      {words.map((w, i) => {
        const s = spring({frame: f - i * 3, fps, config: {damping: 12, mass: 0.6}});
        const hi = i === words.length - 1;
        return (
          <span key={i} style={{display: 'inline-block', marginRight: 22,
            transform: `translateY(${(1 - s) * 60}px) scale(${0.8 + 0.2 * s})`, opacity: s,
            color: hi ? theme.accent : theme.ink}}>{w}</span>
        );
      })}
    </div>
  );
};

const SceneView: React.FC<{scene: Scene}> = ({scene}) => {
  const f = useCurrentFrame();
  const out = interpolate(f, [scene.frames - 6, scene.frames], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  return (
    <AbsoluteFill style={{opacity: out}}>
      <Headline text={scene.onScreen} />
      {scene.elements.map((el, i) => <Element key={i} el={el} sceneFrames={scene.frames} />)}
    </AbsoluteFill>
  );
};

// Stage: the art (1000x1000 space) sits at canvas x 40..1040, y 520..1520, under a moving camera.
const STAGE = {x: 40, y: 520, size: 1000};
const ArtStage: React.FC<{svg: string; scenes: Scene[]}> = ({svg, scenes}) => {
  const f = useCurrentFrame();
  const nodes = useParsed(svg);
  const tl = React.useMemo(() => buildTimeline(scenes), [scenes]);
  const cam = cameraAt(scenes, f);
  const cur = scenes.find((s) => f >= s.start && f < s.start + s.frames) || scenes[scenes.length - 1];
  const style = (id: string): React.CSSProperties | null => {
    const r = partAt(tl[id], f);
    const hl = (cur?.highlight || []).find((h) => h.id === id);
    let out: React.CSSProperties | null = null;
    if (r) {
      const [p, origin] = r;
      out = {transformBox: 'fill-box' as any, transformOrigin: origin, opacity: p.opacity,
        transform: `translate(${p.x}px, ${p.y}px) rotate(${p.rotate}deg) scale(${p.scale * p.scaleX}, ${p.scale * p.scaleY})`};
    }
    if (hl) {
      const [a, b] = hl.at || [0, 1];
      const on = f >= cur.start + a * cur.frames && f <= cur.start + b * cur.frames;
      if (on) {
        const pulse = 0.6 + 0.4 * Math.sin((f - cur.start) / 5);
        out = {...(out || {}), filter: `drop-shadow(0 0 ${6 + 10 * pulse}px ${theme.accent}) drop-shadow(0 0 2px ${theme.accent})`};
      }
    }
    return out;
  };
  const k = STAGE.size / 1000;
  const tx = 500 - cam.x * cam.zoom, ty = 500 - cam.y * cam.zoom;
  return (
    <svg width={1080} height={1920} style={{position: 'absolute', inset: 0}}>
      <defs><clipPath id="stageclip"><rect x={0} y={STAGE.y - 40} width={1080} height={STAGE.size + 80} /></clipPath></defs>
      <g clipPath="url(#stageclip)">
        <g transform={`translate(${STAGE.x}, ${STAGE.y}) scale(${k}) translate(${tx}, ${ty}) scale(${cam.zoom})`}>
          {renderNodes(nodes, style)}
          {cur ? (cur.flows || []).map((fl, i) => <FlowArrow key={i} flow={fl} f={f} s={cur} />) : null}
          {cur ? (cur.callouts || []).map((c, i) => <CalloutView key={`${cur.index}-${i}`} c={c} f={f} s={cur} zoom={cam.zoom} />) : null}
        </g>
      </g>
    </svg>
  );
};

const Captions: React.FC<{captions: Caption[]}> = ({captions}) => {
  const f = useCurrentFrame();
  const cur = captions.find((c) => f >= c.start && f < c.end);
  if (!cur) return null;
  const s = spring({frame: f - cur.start, fps: 30, config: {damping: 14}});
  return (
    <div style={{position: 'absolute', bottom: 330, left: 60, right: 60, textAlign: 'center'}}>
      <span style={{fontFamily: theme.font, fontWeight: 800, fontSize: cur.text.length <= 12 ? 88 : 64, color: theme.bg,
        background: theme.accent, padding: '10px 26px', borderRadius: 18, display: 'inline-block',
        transform: `scale(${0.85 + 0.15 * s})`}}>{cur.text}</span>
    </div>
  );
};

const Progress: React.FC<{total: number}> = ({total}) => {
  const f = useCurrentFrame();
  return <div style={{position: 'absolute', top: 0, left: 0, height: 12, width: `${(f / total) * 100}%`, background: theme.accent}} />;
};

const Scene3D: React.FC<{video: string; scenes: Scene[]}> = ({video, scenes}) => {
  const V = VIDEOS[video];
  if (!V) throw new Error(`unknown 3D scene "${video}" (not registered in src/videos/index.ts)`);
  return <V scenes={scenes} />;
};

const Body: React.FC<ExplainerProps> = ({scenes, captions, audio, music, totalFrames, art, video}) => (
  <AbsoluteFill>
    {video ? <Scene3D video={video} scenes={scenes} /> : <Grid />}
    {!video && art?.svg ? <ArtStage svg={art.svg} scenes={scenes} /> : null}
    <div style={{position: 'absolute', left: 0, right: 0, top: 0, height: 520, background: 'linear-gradient(#0E1A2Bdd, #0E1A2B00)'}} />
    {scenes.map((s) => (
      <Sequence key={s.index} from={s.start} durationInFrames={s.frames}>
        <SceneView scene={s} />
      </Sequence>
    ))}
    <Captions captions={captions} />
    <Progress total={totalFrames} />
    {audio ? <Audio src={staticFile(audio)} /> : null}
    {music ? <Audio src={staticFile(music)} volume={0.12} /> : null}
  </AbsoluteFill>
);

const coverShown = (p: ExplainerProps) => (p.cover && p.cover.hook ? (p.cover.hold ?? 12) : 0);
// Frames the body is pushed back by. An overlay cover (the default since 2026-12-08) pushes nothing back:
// the narration and scene 1 start on frame 0 underneath it, so the hook is heard from the first frame.
export const coverHold = (p: ExplainerProps) => (p.cover && p.cover.overlay ? 0 : coverShown(p));

// totalFrames includes any cover hold; scene/caption timings are relative to the end of the hold.
export const Explainer: React.FC<ExplainerProps> = (p) => {
  const shown = coverShown(p);
  if (!shown) return <Body {...p} />;
  if (p.cover!.overlay) {
    return (
      <AbsoluteFill>
        <Body {...p} />
        <Sequence from={0} durationInFrames={shown}><CoverFrame video={p.video} scenes={p.scenes} cover={p.cover!} /></Sequence>
      </AbsoluteFill>
    );
  }
  const hold = shown;
  return (
    <AbsoluteFill>
      <Sequence from={0} durationInFrames={hold}><CoverFrame video={p.video} scenes={p.scenes} cover={p.cover!} /></Sequence>
      <Sequence from={hold}><Body {...p} totalFrames={p.totalFrames - hold} /></Sequence>
    </AbsoluteFill>
  );
};

/** The cover as a still (1 frame): saved as cover.png and sent to YouTube as the thumbnail. */
export const CoverStill: React.FC<ExplainerProps> = (p) => (
  p.cover ? <CoverFrame video={p.video} scenes={p.scenes} cover={p.cover} /> : <AbsoluteFill style={{background: '#0E1A2B'}} />
);
