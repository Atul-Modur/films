// Small preview copies of finished videos, so they can be watched here before (or without) YouTube.
// POST (pipeline, bearer token): raw MP4 body, ?id=<video id>. GET (signed-in viewer): streams it, with Range support for phones.
import {authed, bearerOk} from './_lib/auth.js';
import {cmd} from './_lib/store.js';

export const config = {api: {bodyParser: false}};
const KEEP = 16; // newest previews kept, both channels together (free Redis has 256 MB)

async function readRaw(req) {
  const chunks = [];
  for await (const c of req) chunks.push(typeof c === 'string' ? Buffer.from(c) : c);
  return Buffer.concat(chunks);
}

export default async function handler(req, res) {
  const id = String(req.query?.id || new URL(req.url, 'http://x').searchParams.get('id') || '');
  if (!/^c?\d+$/.test(id)) return res.status(400).json({error: 'id'});  // c12 = clips channel video 12
  const key = `films:preview:${id}`;

  if (req.method === 'POST') {
    if (!bearerOk(req)) return res.status(401).json({error: 'unauthorized'});
    const buf = await readRaw(req);
    if (!buf.length || buf.length > 4_000_000) return res.status(413).json({error: 'size'});
    await cmd(['SET', key, buf.toString('base64')]);
    await cmd(['LREM', 'films:previews', '0', id]);
    await cmd(['LPUSH', 'films:previews', id]);
    const old = await cmd(['LRANGE', 'films:previews', String(KEEP), '-1']);
    for (const o of old || []) await cmd(['DEL', `films:preview:${o}`]);
    await cmd(['LTRIM', 'films:previews', '0', String(KEEP - 1)]);
    return res.status(200).json({ok: true, bytes: buf.length});
  }

  if (!authed(req)) return res.status(401).json({error: 'login'});
  const b64 = await cmd(['GET', key]);
  if (!b64) return res.status(404).json({error: 'no preview'});
  const buf = Buffer.from(b64, 'base64'), total = buf.length;
  res.setHeader('Content-Type', 'video/mp4');
  res.setHeader('Accept-Ranges', 'bytes');
  res.setHeader('Cache-Control', 'private, max-age=3600');
  const m = /bytes=(\d*)-(\d*)/.exec(req.headers.range || '');
  if (m) {
    let start = m[1] ? +m[1] : total - +m[2], end = m[1] && m[2] ? +m[2] : total - 1;
    if (!m[1]) end = total - 1;
    start = Math.max(0, start); end = Math.min(end, total - 1);
    if (start > end) { res.setHeader('Content-Range', `bytes */${total}`); return res.status(416).end(); }
    res.setHeader('Content-Range', `bytes ${start}-${end}/${total}`);
    res.setHeader('Content-Length', end - start + 1);
    return res.status(206).end(buf.subarray(start, end + 1));
  }
  res.setHeader('Content-Length', total);
  res.status(200).end(buf);
}
