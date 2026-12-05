# Runner's Passport

A digital runner's passport. Upload a race certificate, watch it get stamped, write down how the race felt, and share your passport with friends.

- **No login.** Your passport is created the first time you add something. Your browser remembers it, and a private **edit link** lets you open it on another device.
- **Every stamp starts with a certificate.** Reading is free: PDF certificates are read from their text, and photos (plus race-name artwork) with Tesseract OCR right in the runner's browser. Known Indian races are recognised from clues such as name, tagline, city and date. If the race can't be read, the runner picks it and the stamp is marked self-reported.
- **Optional Claude reading:** set `SCAN_MODE='claude'` in `tools/make_web.py` and add `ANTHROPIC_API_KEY` to read certificates with the Claude API instead (more accurate on unusual designs, costs a little per scan).
- **Share.** Every passport has a view-only link, `/p/<id>`. Friends can flip through it but can't change anything, and the blood group is never sent to them.

## How it's built

```
public/index.html   the whole app (one file: 3D passport, stamps, sharing)
public/og.png       link-preview image for WhatsApp / LinkedIn
api/passport.js     create / read / save a passport and its stamps
api/scan.js         reads a certificate with the Claude API
api/share.js        /p/<id>: the app page with link-preview tags for that runner
api/_lib.js         storage (Supabase) + helpers
supabase.sql        database tables, run once
vercel.json         routes: /p/<id> → view-only, /e/<id> → edit link
```

## Deploy (about 15 minutes)

### 1. Supabase (free): the database
1. Create a project at [supabase.com](https://supabase.com).
2. **SQL Editor → New query**, paste the contents of `supabase.sql`, then click **Run**.
3. **Project Settings → API**, then copy the **Project URL** and the **secret** key (or the legacy **service_role** key). That key is secret, so never put it in code.

### 2. (Optional) Anthropic: only if you switch to Claude reading
1. Create an API key at [console.anthropic.com](https://console.anthropic.com), add a little credit, and set a monthly spend limit.

### 3. Vercel
1. **Add New → Project**, then import this GitHub repo. Framework preset: **Other**. Leave the build settings empty.
2. Add **Environment Variables**:

| Name | Value |
|---|---|
| `SUPABASE_URL` | your Supabase Project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | your service_role key |
| `ANTHROPIC_API_KEY` | optional, only for Claude reading |
| `ANTHROPIC_MODEL` | optional, default `claude-haiku-5-5` |
| `SCANS_PER_IP_PER_DAY` | optional, default `15` |
| `SCANS_PER_PASSPORT_PER_DAY` | optional, default `10` |
| `IP_SALT` | optional: any random text |

3. Click **Deploy**. Every push to `main` redeploys automatically.

## Run it locally

```
npm run dev        # http://localhost:3000, in-memory data + fake certificate reading, costs nothing
```

## Notes
- **Verification:** "Verified" means the certificate was read and the name on it matches the passport. It isn't checked against official results.
- **Certificate copies:** a small copy of each certificate is stored with the stamp as proof. Viewers never receive it.
- **Lost edit link:** if a runner loses their edit link and clears their browser, they can't edit anymore, though the share link keeps working. The share card reminds them to keep the edit link.
