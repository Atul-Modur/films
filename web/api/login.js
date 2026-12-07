import {checkPassword, sessionCookie} from './_lib/auth.js';

async function readForm(req) {
  if (req.body && typeof req.body === 'object') return req.body;
  let raw = typeof req.body === 'string' ? req.body : '';
  if (!raw) for await (const c of req) raw += c;
  return Object.fromEntries(new URLSearchParams(raw));
}

export default async function handler(req, res) {
  if (req.method !== 'POST') return res.redirect(303, '/login');
  const {password = ''} = await readForm(req);
  if (!process.env.DASHBOARD_PASSWORD) return res.redirect(303, '/login?error=unset');
  if (!checkPassword(password)) {
    await new Promise((r) => setTimeout(r, 1000));
    return res.redirect(303, '/login?error=bad');
  }
  res.setHeader('Set-Cookie', sessionCookie());
  res.redirect(303, '/');
}
