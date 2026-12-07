// Render several stills of the Explainer in one go: bundle once, open the browser once.
// The CLI's `remotion still` re-bundles the whole project for every frame, which made the director's
// test renders and the visual QA slow. Usage:
//   node stills.mjs <props.json> <outDir> <scale> <gl> <browserExecutable|-> <frame> [<frame> ...]
// Writes <outDir>/f<frame>.jpg for each frame. Prints one JSON line: {"ok": [...], "error": "..."}
import path from 'node:path';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import {bundle} from '@remotion/bundler';
import {openBrowser, renderStill, selectComposition} from '@remotion/renderer';

const [propsPath, outDir, scaleS, gl, exe, ...framesS] = process.argv.slice(2);
const here = path.dirname(fileURLToPath(import.meta.url));
const inputProps = JSON.parse(fs.readFileSync(propsPath, 'utf-8'));
const frames = framesS.map(Number);
const browserExecutable = exe && exe !== '-' ? exe : null;
fs.mkdirSync(outDir, {recursive: true});

const done = [];
let browser;
try {
  const serveUrl = await bundle({entryPoint: path.join(here, 'src', 'index.ts'), publicDir: path.join(here, 'public')});
  const chromiumOptions = {gl};
  browser = await openBrowser('chrome', {browserExecutable, chromiumOptions});
  const composition = await selectComposition({serveUrl, id: 'Explainer', inputProps, puppeteerInstance: browser,
    browserExecutable, chromiumOptions});
  for (const frame of frames) {
    const output = path.join(outDir, `f${frame}.jpg`);
    await renderStill({serveUrl, composition, inputProps, frame: Math.min(frame, composition.durationInFrames - 1), output,
      imageFormat: 'jpeg', jpegQuality: 80, scale: Number(scaleS), puppeteerInstance: browser, browserExecutable,
      chromiumOptions, overwrite: true});
    done.push(frame);
  }
  console.log(JSON.stringify({ok: done}));
} catch (e) {
  console.log(JSON.stringify({ok: done, error: String(e && e.stack || e).slice(0, 3000)}));
  process.exitCode = 1;
} finally {
  if (browser) await browser.close({silent: true}).catch(() => {});
}
