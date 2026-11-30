-- Runner's Passport: run this once in Supabase → SQL Editor → New query → Run.

create table if not exists passports (
  id          text primary key,
  token_hash  text not null,              -- sha256 of the private edit token
  profile     jsonb not null default '{}',
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

create table if not exists races (
  passport_id text not null references passports(id) on delete cascade,
  race_id     text not null,
  data        jsonb not null,             -- the stamp + "this race felt like"
  proof       text,                       -- small copy of the certificate (never shown to viewers)
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now(),
  primary key (passport_id, race_id)
);

create table if not exists events (       -- used for daily limits (scans, new passports)
  id          bigserial primary key,
  kind        text not null,
  passport_id text not null default '',
  ip_hash     text not null,
  at          timestamptz not null default now()
);
create index if not exists events_lookup on events (kind, ip_hash, at);
create index if not exists events_passport on events (kind, passport_id, at);

-- Lock the tables: only the server (service-role key) can read or write.
alter table passports enable row level security;
alter table races     enable row level security;
alter table events    enable row level security;
