// The laptop posts its latest snapshot here after every pipeline run.
import {bearerOk} from './_lib/auth.js';
import {set} from './_lib/store.js';
export const config = {api: {bodyParser: {sizeLimit: '4mb'}}};
export default async function handler(req, res) {
  if (req.method !== 'POST' || !bearerOk(req)) return res.status(401).json({error: 'unauthorized'});
  const snap = typeof req.body === 'string' ? JSON.parse(req.body) : req.body;
  snap.synced_at = Date.now() / 1000;
  await set('films:snapshot', JSON.stringify(snap));
  res.status(200).json({ok: true});
}
