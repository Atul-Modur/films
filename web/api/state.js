import {authed} from './_lib/auth.js';
import {get} from './_lib/store.js';
export default async function handler(req, res) {
  res.setHeader('Cache-Control', 'no-store');
  if (!authed(req)) return res.status(401).json({error: 'login'});
  const snap = await get('films:snapshot');
  if (!snap) return res.status(200).json({empty: true});
  res.setHeader('Content-Type', 'application/json');
  res.status(200).send(snap);
}
