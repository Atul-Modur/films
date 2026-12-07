import {clearCookie} from './_lib/auth.js';
export default function handler(req, res) {
  res.setHeader('Set-Cookie', clearCookie);
  res.redirect(303, '/login');
}
