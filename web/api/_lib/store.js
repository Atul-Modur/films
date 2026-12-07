// Upstash Redis over REST (free tier). Accepts either env-var naming the Vercel integration uses.
const URL_ = process.env.KV_REST_API_URL || process.env.UPSTASH_REDIS_REST_URL;
const TOKEN = process.env.KV_REST_API_TOKEN || process.env.UPSTASH_REDIS_REST_TOKEN;

export async function cmd(args) {
  if (!URL_ || !TOKEN) throw new Error('Redis not connected: add Upstash Redis to this Vercel project');
  const r = await fetch(URL_, {method: 'POST', headers: {Authorization: `Bearer ${TOKEN}`}, body: JSON.stringify(args)});
  const j = await r.json();
  if (j.error) throw new Error(j.error);
  return j.result;
}
export const get = (k) => cmd(['GET', k]);
export const set = (k, v) => cmd(['SET', k, v]);
