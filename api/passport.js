// /api/passport
//   POST                      → create a new passport, returns { id, token }
//   GET    ?id=…              → read a passport (public view; owners also get blood group)
//   PATCH  ?id=…              → save holder details        (owner only, body { profile })
//   PUT    ?id=…&race=…       → save one stamp             (owner only, body { race, proof? })
//   DELETE ?id=…&race=…       → delete one stamp           (owner only)
const L = require('./_lib');

module.exports = async (req, res) => {
  try {
    const q = req.query || {};
    const body = typeof req.body === 'string' ? JSON.parse(req.body || '{}') : (req.body || {});

    if (req.method === 'POST') {
      const ip = L.ipHash(req);
      if (await L.db.countEvents('create', 'ip_hash', ip, 864e5) >= 25) return L.send(res, 429, { error: 'too_many' });
      const id = L.newId(), token = L.newToken();
      await L.db.createPassport(id, L.sha(token));
      await L.db.addEvent('create', id, ip);
      return L.send(res, 201, { id, token });
    }

    const id = String(q.id || '');
    if (!L.ID_RE.test(id)) return L.send(res, 400, { error: 'bad_id' });

    if (req.method === 'GET') {
      const { p, ok } = await L.owner(req, id);
      if (!p) return L.send(res, 404, { error: 'not_found' });
      const profile = { ...(p.profile || {}) };
      if (!ok) delete profile.blood; // blood group never leaves for viewers
      const races = (await L.db.listRaces(id)).filter(L.live).sort((a, b) => (a.created || 0) - (b.created || 0));
      return L.send(res, 200, { id, owner: ok, profile, races });
    }

    const { p, ok } = await L.owner(req, id);
    if (!p) return L.send(res, 404, { error: 'not_found' });
    if (!ok) return L.send(res, 403, { error: 'not_owner' });

    if (req.method === 'PATCH') {
      await L.db.setProfile(id, L.cleanProfile(body.profile));
      return L.send(res, 200, { ok: true });
    }

    const raceId = String(q.race || '');
    if (!L.RACE_RE.test(raceId)) return L.send(res, 400, { error: 'bad_race' });

    if (req.method === 'PUT') {
      const race = L.cleanRace(body.race);
      if (!race) return L.send(res, 400, { error: 'bad_race_data' });
      race.id = raceId;
      if (!(await L.db.hasRace(id, raceId)) && (await L.db.countRaces(id)) >= L.MAX_RACES) return L.send(res, 400, { error: 'too_many_races' });
      await L.db.putRace(id, raceId, race, L.cleanProof(body.proof));
      return L.send(res, 200, { ok: true });
    }

    if (req.method === 'DELETE') {
      await L.db.deleteRace(id, raceId);
      return L.send(res, 200, { ok: true });
    }

    return L.send(res, 405, { error: 'method' });
  } catch (e) {
    console.error(e);
    return L.send(res, 500, { error: 'server' });
  }
};
