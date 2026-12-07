import crypto from 'node:crypto';

const PW = process.env.DASHBOARD_PASSWORD || '';
const KEY = crypto.createHash('sha256').update('films-session:' + PW + ':' + (process.env.SYNC_TOKEN || '')).digest();
const DAYS = 7;

const sign = (s) => crypto.createHmac('sha256', KEY).update(s).digest('base64url');
const eq = (a, b) => a.length === b.length && crypto.timingSafeEqual(Buffer.from(a), Buffer.from(b));

export function checkPassword(p) {
  if (!PW) return false;
  const a = crypto.createHash('sha256').update(String(p)).digest();
  const b = crypto.createHash('sha256').update(PW).digest();
  return crypto.timingSafeEqual(a, b);
}
export function sessionCookie() {
  const exp = String(Date.now() + DAYS * 864e5);
  return `fs=${exp}.${sign(exp)}; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=${DAYS * 86400}`;
}
export const clearCookie = 'fs=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0';
export function authed(req) {
  const m = /(?:^|;\s*)fs=([^;]+)/.exec(req.headers.cookie || '');
  if (!m || !PW) return false;
  const [exp, sig] = m[1].split('.');
  return !!sig && eq(sig, sign(exp)) && Number(exp) > Date.now();
}
export function bearerOk(req) {
  const t = process.env.SYNC_TOKEN || '';
  const got = (req.headers.authorization || '').replace(/^Bearer /, '');
  return t.length >= 16 && eq(got, t);
}
