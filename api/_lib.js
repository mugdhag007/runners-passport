// Shared helpers for the Runner's Passport API (Vercel serverless functions).
// Storage: Supabase (Postgres) through its REST API, using the service-role key,
// which only ever lives on the server. Set MEMORY_DB=1 to use an in-memory store
// for local testing (data is lost when the process stops).
const crypto = require('crypto');

const ID_RE = /^[a-z0-9]{6,16}$/;
const RACE_RE = /^[A-Za-z0-9]{1,40}$/;
const MAX_RACES = 60;

const newId = () => {
  const a = 'abcdefghijkmnpqrstuvwxyz23456789';
  const b = crypto.randomBytes(8);
  let s = '';
  for (let i = 0; i < 8; i++) s += a[b[i] % a.length];
  return s;
};
const newToken = () => crypto.randomBytes(24).toString('base64url');
const sha = (s) => crypto.createHash('sha256').update(String(s)).digest('hex');
const safeEq = (a, b) => {
  const x = Buffer.from(String(a)), y = Buffer.from(String(b));
  return x.length === y.length && crypto.timingSafeEqual(x, y);
};
const ipHash = (req) => {
  const ip = String(req.headers['x-forwarded-for'] || req.socket?.remoteAddress || '').split(',')[0].trim();
  return sha((process.env.IP_SALT || 'runners-passport') + ip).slice(0, 32);
};

// ---------- tidy what the browser sends ----------
const str = (v, n) => (typeof v === 'string' ? v : v == null ? '' : String(v)).slice(0, n);
function cleanProfile(p) {
  p = p && typeof p === 'object' ? p : {};
  const out = {
    name: str(p.name, 60), given: str(p.given, 40), surname: str(p.surname, 40),
    city: str(p.city, 30), blood: str(p.blood, 8), sign: str(p.sign, 40), photo: ''
  };
  if (typeof p.photo === 'string' && p.photo.startsWith('data:image/') && p.photo.length < 350000) out.photo = p.photo;
  const sg = p.song, okUrl = (u, re) => typeof u === 'string' && u.length < 400 && re.test(u);
  out.song = sg && typeof sg === 'object' && okUrl(sg.u, /^https:\/\/[a-z0-9.-]+\.(apple\.com|mzstatic\.com)\//i)
    ? { t: str(sg.t, 80), a: str(sg.a, 60), u: sg.u,
        art: okUrl(sg.art, /^https:\/\/[a-z0-9.-]+\.mzstatic\.com\//i) ? sg.art : '',
        l: okUrl(sg.l, /^https:\/\/(music|itunes)\.apple\.com\//i) ? sg.l : '' }
    : null;
  return out;
}
function cleanRace(r) {
  if (!r || typeof r !== 'object') return null;
  const keep = ['id', 'name', 'cat', 'dist', 'distance', 'year', 'city', 'code', 'icon', 'ink', 'course', 'verified',
    'time', 'bib', 'pace', 'unit', 'felt', 'rot', 'inkA', 'inkLo', 'style', 'created'];
  const out = {};
  for (const k of keep) if (r[k] !== undefined) out[k] = typeof r[k] === 'string' ? r[k].slice(0, k === 'felt' ? 400 : 80) : r[k];
  if (JSON.stringify(out).length > 6000) return null;
  return out;
}
const cleanProof = (p) => (typeof p === 'string' && p.startsWith('data:image/') && p.length < 600000 ? p : undefined);

// ---------- storage ----------
const mem = global.__rpMem || (global.__rpMem = { passports: new Map(), races: new Map(), events: [] });

function sb(path, { method = 'GET', body, prefer, headers } = {}) {
  const url = process.env.SUPABASE_URL, key = process.env.SUPABASE_SERVICE_ROLE_KEY;
  if (!url || !key) throw new Error('Supabase is not configured (SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY).');
  return fetch(url.replace(/\/$/, '') + '/rest/v1/' + path, {
    method,
    headers: { apikey: key, ...(key.startsWith('eyJ') ? { Authorization: 'Bearer ' + key } : {}), 'Content-Type': 'application/json',
      ...(prefer ? { Prefer: prefer } : {}), ...(headers || {}) },
    body: body === undefined ? undefined : JSON.stringify(body)
  }).then(async (r) => {
    if (!r.ok) throw new Error('Supabase ' + r.status + ': ' + (await r.text()).slice(0, 200));
    return r;
  });
}
const useMem = () => process.env.MEMORY_DB === '1';

const db = {
  async createPassport(id, tokenHash) {
    if (useMem()) { mem.passports.set(id, { id, token_hash: tokenHash, profile: {} }); return; }
    await sb('passports', { method: 'POST', body: { id, token_hash: tokenHash, profile: {} }, prefer: 'return=minimal' });
  },
  async getPassport(id) {
    if (useMem()) return mem.passports.get(id) || null;
    const r = await sb('passports?id=eq.' + id + '&select=id,token_hash,profile');
    return (await r.json())[0] || null;
  },
  async setProfile(id, profile) {
    if (useMem()) { mem.passports.get(id).profile = profile; return; }
    await sb('passports?id=eq.' + id, { method: 'PATCH', body: { profile, updated_at: new Date().toISOString() }, prefer: 'return=minimal' });
  },
  async listRaces(id) {
    if (useMem()) return [...mem.races.values()].filter((x) => x.passport_id === id).map((x) => x.data);
    const r = await sb('races?passport_id=eq.' + id + '&select=data');
    return (await r.json()).map((x) => x.data);
  },
  async countRaces(id) {
    if (useMem()) return [...mem.races.values()].filter((x) => x.passport_id === id).length;
    const r = await sb('races?passport_id=eq.' + id + '&select=race_id', { headers: { Range: '0-0' }, prefer: 'count=exact' });
    return +((r.headers.get('content-range') || '*/0').split('/')[1]) || 0;
  },
  async hasRace(id, raceId) {
    if (useMem()) return mem.races.has(id + '/' + raceId);
    const r = await sb('races?passport_id=eq.' + id + '&race_id=eq.' + raceId + '&select=race_id');
    return (await r.json()).length > 0;
  },
  async putRace(id, raceId, data, proof) {
    if (useMem()) {
      const k = id + '/' + raceId, old = mem.races.get(k);
      mem.races.set(k, { passport_id: id, data, proof: proof !== undefined ? proof : old && old.proof });
      return;
    }
    const row = { passport_id: id, race_id: raceId, data, updated_at: new Date().toISOString() };
    if (proof !== undefined) row.proof = proof;
    await sb('races?on_conflict=passport_id,race_id', { method: 'POST', body: row, prefer: 'resolution=merge-duplicates,return=minimal' });
  },
  async deleteRace(id, raceId) {
    if (useMem()) { mem.races.delete(id + '/' + raceId); return; }
    await sb('races?passport_id=eq.' + id + '&race_id=eq.' + raceId, { method: 'DELETE', prefer: 'return=minimal' });
  },
  // events: one row per scan / passport created, used for daily limits
  async countEvents(kind, field, value, sinceMs) {
    const since = new Date(Date.now() - sinceMs).toISOString();
    if (useMem()) return mem.events.filter((e) => e.kind === kind && e[field] === value && e.at >= since).length;
    const r = await sb('events?kind=eq.' + kind + '&' + field + '=eq.' + encodeURIComponent(value) + '&at=gte.' + since + '&select=id',
      { headers: { Range: '0-0' }, prefer: 'count=exact' });
    return +((r.headers.get('content-range') || '*/0').split('/')[1]) || 0;
  },
  async addEvent(kind, passportId, ip) {
    if (useMem()) { mem.events.push({ kind, passport_id: passportId || '', ip_hash: ip, at: new Date().toISOString() }); return; }
    await sb('events', { method: 'POST', body: { kind, passport_id: passportId || '', ip_hash: ip }, prefer: 'return=minimal' });
  }
};

// Is the caller the owner of passport `id`? (edit token in the x-edit-token header)
async function owner(req, id) {
  const p = await db.getPassport(id);
  if (!p) return { p: null, ok: false };
  const t = req.headers['x-edit-token'];
  return { p, ok: !!t && safeEq(sha(t), p.token_hash) };
}

const send = (res, code, data) => { res.statusCode = code; res.setHeader('Content-Type', 'application/json'); res.setHeader('Cache-Control', 'no-store'); res.end(JSON.stringify(data)); };

module.exports = { ID_RE, RACE_RE, MAX_RACES, newId, newToken, sha, ipHash, cleanProfile, cleanRace, cleanProof, db, owner, send };
