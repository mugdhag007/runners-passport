// /api/scan  POST { image: "data:image/jpeg;base64,…", id?: "<passport id>" }
// Reads a race certificate with the Claude API (your ANTHROPIC_API_KEY, billed to you)
// and returns the details as JSON. Daily limits per device/network keep costs in check.
const L = require('./_lib');

const PER_IP_PER_DAY = +(process.env.SCANS_PER_IP_PER_DAY || 15);
const PER_PASSPORT_PER_DAY = +(process.env.SCANS_PER_PASSPORT_PER_DAY || 10);

const PROMPT = `The image should be a running race certificate: a finisher, timing, e-certificate or participation certificate all count (participation certificates often have no time or bib). Read it carefully and reply with only this JSON object:
{"is_certificate": true/false, "race": "event name without year or sponsor taglines, e.g. TCS World 10K Bengaluru", "category": "race category e.g. Open 10K, Half Marathon, 10K", "distance_km": number or null, "name": "participant name exactly as printed", "bib": "bib or running number", "time": "net/chip finish time as HH:MM:SS; if only gun time exists use it; empty if no time is printed", "date": "YYYY-MM-DD or empty", "year": "YYYY", "city": "city or empty", "problem": "empty if everything is clearly legible, else a short note of what is unclear"}
Never guess a value you cannot read: leave it empty. Only mention in problem what is printed but unclear; a missing time or bib on a participation certificate is not a problem.`;

module.exports = async (req, res) => {
  if (req.method !== 'POST') return L.send(res, 405, { error: 'method' });
  try {
    const body = typeof req.body === 'string' ? JSON.parse(req.body || '{}') : (req.body || {});
    const m = /^data:(image\/(?:jpeg|png|webp));base64,(.+)$/.exec(String(body.image || ''));
    if (!m || m[2].length > 4_000_000) return L.send(res, 400, { error: 'bad_image' });
    const id = L.ID_RE.test(String(body.id || '')) ? String(body.id) : '';

    const ip = L.ipHash(req);
    if (await L.db.countEvents('scan', 'ip_hash', ip, 864e5) >= PER_IP_PER_DAY) return L.send(res, 429, { error: 'limit' });
    if (id && await L.db.countEvents('scan', 'passport_id', id, 864e5) >= PER_PASSPORT_PER_DAY) return L.send(res, 429, { error: 'limit' });
    await L.db.addEvent('scan', id, ip);

    // Local testing without spending anything: MOCK_SCAN=1
    if (process.env.MOCK_SCAN === '1') {
      return L.send(res, 200, { is_certificate: true, race: 'TCS World 10K Bengaluru', category: 'Open 10K', distance_km: 10,
        name: 'Test Runner', bib: '14312', time: '01:20:16', date: '2026-04-26', year: '2026', city: 'Bengaluru', problem: '' });
    }

    const key = process.env.ANTHROPIC_API_KEY;
    if (!key) return L.send(res, 503, { error: 'not_configured' });
    const r = await fetch('https://api.anthropic.com/v1/messages', {
      method: 'POST',
      headers: { 'x-api-key': key, 'anthropic-version': '2023-06-01', 'content-type': 'application/json' },
      body: JSON.stringify({
        model: process.env.ANTHROPIC_MODEL || 'claude-haiku-5-5',
        max_tokens: 600,
        messages: [{ role: 'user', content: [
          { type: 'image', source: { type: 'base64', media_type: m[1], data: m[2] } },
          { type: 'text', text: PROMPT }
        ] }]
      })
    });
    if (!r.ok) { console.error('anthropic', r.status, (await r.text()).slice(0, 300)); return L.send(res, 502, { error: 'read_failed' }); }
    const out = await r.json();
    const text = (out.content || []).filter((c) => c.type === 'text').map((c) => c.text).join('');
    const j = text.slice(text.indexOf('{'), text.lastIndexOf('}') + 1);
    let data;
    try { data = JSON.parse(j); } catch { return L.send(res, 502, { error: 'read_failed' }); }
    return L.send(res, 200, data);
  } catch (e) {
    console.error(e);
    return L.send(res, 500, { error: 'server' });
  }
};
