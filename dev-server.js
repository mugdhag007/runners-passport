// Local preview that behaves like Vercel: static files from /public, the same
// rewrites as vercel.json, and the /api functions.
//   npm run dev      → in-memory database + fake certificate reading (costs nothing)
// To try it against your real Supabase / Claude key, run with those env vars instead.
const http = require('http'), fs = require('fs'), path = require('path'), { URL } = require('url');
const PORT = +(process.env.PORT || 3000);
const PUB = path.join(__dirname, 'public');
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.png': 'image/png', '.svg': 'image/svg+xml', '.json': 'application/json', '.ico': 'image/x-icon' };
const api = { passport: require('./api/passport'), scan: require('./api/scan'), share: require('./api/share') };

http.createServer(async (req, res) => {
  const u = new URL(req.url, 'http://' + req.headers.host);
  let p = u.pathname;
  const share = p.match(/^\/p\/([^/]+)\/?$/);
  if (share) { p = '/api/share'; u.searchParams.set('id', share[1]); }
  if (/^\/e\/[^/]+\/?$/.test(p)) p = '/index.html';
  const fn = p.match(/^\/api\/(\w+)$/);
  if (fn && api[fn[1]]) {
    let raw = '';
    for await (const c of req) raw += c;
    req.query = Object.fromEntries(u.searchParams);
    try { req.body = raw ? JSON.parse(raw) : {}; } catch { req.body = {}; }
    return api[fn[1]](req, res);
  }
  if (p === '/') p = '/index.html';
  const f = path.join(PUB, path.normalize(p).replace(/^(\.\.[/\\])+/, ''));
  fs.readFile(f, (err, data) => {
    if (err) { res.statusCode = 404; return res.end('Not found'); }
    res.setHeader('Content-Type', TYPES[path.extname(f)] || 'application/octet-stream');
    res.end(data);
  });
}).listen(PORT, () => console.log('Runner\'s Passport on http://localhost:' + PORT));
