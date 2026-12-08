// The designed cover: the video's hero 3D shot, frozen, with a 2-4 word hook.
// Shown as the first frames of every Short (Shorts take their cover from the video) and saved as cover.png.
import React from 'react';
import {AbsoluteFill, Sequence, continueRender, delayRender, staticFile} from 'remotion';
import {VIDEOS} from './videos';
import {theme} from './theme';

export type CoverSpec = {frame: number; hook: string; accent?: string | null; hold?: number; overlay?: boolean};

let fontsReady: Promise<void> | null = null;
const loadFonts = () => {
  if (!fontsReady) {
    const faces = [
      new FontFace('CoverDisplay', `url(${staticFile('fonts/Inter-Black.otf')})`, {weight: '900'}),
      new FontFace('CoverMono', `url(${staticFile('fonts/IBMPlexMono-Medium.ttf')})`, {weight: '500'}),
    ];
    fontsReady = Promise.all(faces.map((f) => f.load().then((ff) => { document.fonts.add(ff); }))).then(() => undefined)
      .catch(() => undefined);  // a missing font falls back to the system sans; never block the render
  }
  return fontsReady;
};

export const useCoverFonts = () => {
  const [handle] = React.useState(() => delayRender('cover fonts'));
  React.useEffect(() => { loadFonts().then(() => continueRender(handle)); }, [handle]);
};

/** Break the hook into 1-3 balanced lines (shortest longest-line wins) so every word stays huge. */
const lines = (hook: string): string[] => {
  const w = hook.trim().split(/\s+/).filter(Boolean);
  let best: string[] = [w.join(' ')];
  const score = (ls: string[]) => Math.max(...ls.map((l) => l.length)) + (ls.length - 1) * 3;  // prefer fewer lines
  for (let i = 1; i < w.length; i++) {
    const two = [w.slice(0, i).join(' '), w.slice(i).join(' ')];
    if (score(two) < score(best)) best = two;
    for (let j = i + 1; j < w.length; j++) {
      const three = [w.slice(0, i).join(' '), w.slice(i, j).join(' '), w.slice(j).join(' ')];
      if (score(three) < score(best)) best = three;
    }
  }
  return best;
};

const norm = (w: string) => w.toLowerCase().replace(/[^a-z0-9']/g, '');

export const Hook: React.FC<{hook: string; accent?: string | null}> = ({hook, accent}) => {
  const ls = lines(hook);
  const longest = Math.max(...ls.map((l) => l.length));
  // Inter Black caps are ~0.7em wide: fit 960px across, and keep the block above the subject (about 430px tall)
  const size = Math.round(Math.min(200, 960 / (Math.max(4, longest) * 0.7), 430 / (ls.length * 0.96)));
  const acc = norm(accent || hook.trim().split(/\s+/).slice(-1)[0]);
  return (
    <div style={{position: 'absolute', top: 150, left: 60, right: 60, textAlign: 'center',
      fontFamily: 'CoverDisplay, Inter, "Segoe UI", Arial, sans-serif', fontWeight: 900, fontSize: size, lineHeight: 0.96,
      letterSpacing: -0.03 * size, textTransform: 'uppercase', color: theme.ink,
      textShadow: `0 6px 0 ${theme.bg}, 0 10px 40px rgba(14,26,43,.85)`}}>
      {ls.map((l, i) => (
        <div key={i} style={{whiteSpace: 'nowrap'}}>{l.split(' ').map((w, j) => (
          <span key={j} style={{color: norm(w) === acc ? theme.accent : theme.ink}}>{j ? ' ' : ''}{w}</span>
        ))}</div>
      ))}
    </div>
  );
};

export const CoverFrame: React.FC<{video?: string | null; scenes: any[]; cover: CoverSpec}> = ({video, scenes, cover}) => {
  useCoverFonts();
  const V = video ? VIDEOS[video] : null;
  return (
    <AbsoluteFill className="cover" style={{backgroundColor: theme.bg}}>
      <style>{'.cover .k3-label{display:none !important}'}</style>
      {/* shift time so the scene plays from its hero frame (Freeze does not reach inside the 3D canvas);
          nudge the subject down and in a touch to leave clean space for the words */}
      {V ? (
        <AbsoluteFill style={{transform: 'translateY(150px) scale(0.94)', transformOrigin: '50% 40%'}}>
          <Sequence from={-cover.frame} layout="none"><V scenes={scenes} /></Sequence>
        </AbsoluteFill>
      ) : null}
      {/* navy wash under the words only (solid at the very top, hiding the shifted canvas edge), so the 3D subject below stays untouched */}
      <div style={{position: 'absolute', left: 0, right: 0, top: 0, height: 900,
        background: 'linear-gradient(#0E1A2B 0%, #0E1A2B 26%, rgba(14,26,43,.8) 50%, rgba(14,26,43,0) 100%)'}} />
      <Hook hook={cover.hook} accent={cover.accent} />
    </AbsoluteFill>
  );
};
