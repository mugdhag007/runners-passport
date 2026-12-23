// /p/<id>  (rewritten here by vercel.json)
// Serves the normal app page, but with link-preview tags filled in for that runner,
// so WhatsApp / LinkedIn / iMessage show "Mugdha's Runner's Passport · 3 stamps".
const L = require('./_lib');
const fs = require('fs'), path = require('path');

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

module.exports = async (req, res) => {
  const id = String((req.query || {}).id || '');
  const proto = req.headers['x-forwarded-proto'] || (req.socket && req.socket.encrypted ? 'https' : 'http');
  const origin = proto + '://' + req.headers.host;
  let html;
  try {
    html = fs.readFileSync(path.join(process.cwd(), 'public', 'index.html'), 'utf8');
  } catch (e) {
    try { html = await (await fetch(origin + '/index.html')).text(); }
    catch (e2) { res.statusCode = 302; res.setHeader('Location', '/'); return res.end(); }
  }
  let title = "A Runner's Passport", desc = 'Every race, stamped. Flip through it.';
  try {
    if (L.ID_RE.test(id)) {
      const p = await L.db.getPassport(id);
      if (p) {
        const name = String((p.profile && (p.profile.given || p.profile.name)) || '').trim().split(/\s+/)[0];
        const n = (await L.db.listRaces(id)).filter(r => L.live(r) && !r.trial).length;
        title = (name ? name + "'s" : 'A') + " Runner's Passport";
        desc = n + (n === 1 ? ' race' : ' races') + ' stamped. Flip through it, then make your own.';
      }
    }
  } catch (e) { /* keep the generic preview */ }
  const tags = `<title>${esc(title)}</title>
<meta property="og:title" content="${esc(title)}">
<meta property="og:description" content="${esc(desc)}">
<meta property="og:image" content="${origin}/og.png">
<meta property="og:url" content="${origin}/p/${esc(id)}">
<meta name="twitter:card" content="summary_large_image">`;
  html = html.replace(/<title>[\s\S]*?<\/title>/, '').replace(/<!--OG-->[\s\S]*?<!--\/OG-->/, '').replace('</head>', tags + '\n</head>');
  res.statusCode = 200;
  res.setHeader('Content-Type', 'text/html; charset=utf-8');
  res.setHeader('Cache-Control', 'public, max-age=0, s-maxage=300');
  res.end(html);
};
