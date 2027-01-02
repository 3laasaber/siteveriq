-- IronEye online (optional): a small table of scan results that a person can look at away from their computer.
-- Made for an empty Supabase project of its own. It holds no pictures, no addresses, no page texts and no findings.
--
-- Who may do what:
--   a signed-in person   reads and deletes their own rows, asks for a pairing code, removes a computer, deletes the account
--   a paired computer    adds summaries under its own token, and leaves. It can read nothing, and no answer carries an order for it
--   everybody else       nothing
-- Tokens and codes are kept only as SHA-256 values, in a schema that the web interface of Supabase does not serve.

create schema private;
revoke all on schema private from public;

create table public.devices (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  name text not null check (char_length(name) between 1 and 40),
  paired_at timestamptz not null default now(),
  sent_at timestamptz,
  removed_at timestamptz
);
create index devices_of_user on public.devices (user_id);

create table public.summaries (
  device_id uuid not null references public.devices (id) on delete cascade,
  id uuid not null,  -- made by the computer, so that the same summary sent twice is one row
  user_id uuid not null references auth.users (id) on delete cascade,
  site text not null check (char_length(site) between 1 and 40),  -- a name that the person chose, not the address
  scanned_at timestamptz not null,
  score smallint check (score between 0 and 100),  -- empty when too little was checked
  checked smallint not null check (checked between 0 and 100),
  measured smallint not null check (measured between 0 and 16),
  high integer not null check (high between 0 and 100000),
  medium integer not null check (medium between 0 and 100000),
  low integer not null check (low between 0 and 100000),
  primary key (device_id, id)
);
create index summaries_of_user on public.summaries (user_id, scanned_at desc);

create table private.device_keys (
  device_id uuid primary key references public.devices (id) on delete cascade,
  token_hash bytea not null unique,
  seq bigint not null default 0,
  day date not null default current_date,
  sent_today integer not null default 0
);

create table private.pairings (
  code_hash bytea primary key,
  user_id uuid not null references auth.users (id) on delete cascade,
  made_at timestamptz not null default now(),
  expires_at timestamptz not null default now() + interval '5 minutes',
  used_at timestamptz
);
create index pairings_of_user on private.pairings (user_id);

alter table public.devices enable row level security;
alter table public.summaries enable row level security;
alter table private.device_keys enable row level security;
alter table private.pairings enable row level security;
revoke all on public.devices, public.summaries from anon, authenticated;
revoke all on all tables in schema private from public, anon, authenticated;
grant select on public.devices to authenticated;
grant select, delete on public.summaries to authenticated;
create policy "own computers" on public.devices for select to authenticated using (user_id = (select auth.uid()));
create policy "read own summaries" on public.summaries for select to authenticated using (user_id = (select auth.uid()));
create policy "delete own summaries" on public.summaries for delete to authenticated using (user_id = (select auth.uid()));

create function private.hashed(secret text) returns bytea language sql immutable set search_path = ''
  as $$ select sha256(convert_to(secret, 'UTF8')) $$;

-- PostgREST turns PT403 into the status 403, and so on.
create function private.refuse(status integer, why text) returns void language plpgsql set search_path = ''
  as $$ begin raise exception using errcode = 'PT' || status, message = why; end $$;

create function private.me() returns uuid language plpgsql stable set search_path = '' as $$
declare me uuid := auth.uid();
begin
  if me is null then perform private.refuse(401, 'sign_in'); end if;
  return me;
end $$;

-- ---- for the signed-in person ----

create function public.new_pairing() returns jsonb language plpgsql security definer set search_path = '' as $$
declare me uuid := private.me(); code text;
begin
  perform pg_advisory_xact_lock(hashtextextended(me::text, 0));
  delete from private.pairings where user_id = me and made_at < now() - interval '1 hour';
  if (select count(*) from private.pairings where user_id = me) >= 5 then perform private.refuse(429, 'too_many_codes'); end if;
  if (select count(*) from public.devices where user_id = me and removed_at is null) >= 10 then perform private.refuse(409, 'too_many_computers'); end if;
  update private.pairings set expires_at = now() where user_id = me and used_at is null;  -- only the newest code works
  code := upper(left(replace(gen_random_uuid()::text, '-', ''), 12));  -- 48 random bits, for five minutes
  insert into private.pairings (code_hash, user_id) values (private.hashed(code), me);
  return jsonb_build_object('code', code, 'seconds', 300);
end $$;

create function public.remove_device(device uuid) returns void language plpgsql security definer set search_path = '' as $$
declare me uuid := private.me();
begin
  update public.devices set removed_at = now() where id = device and user_id = me and removed_at is null;
  if not found then perform private.refuse(404, 'not_found'); end if;
  delete from private.device_keys where device_id = device;
end $$;

create function public.delete_account() returns void language plpgsql security definer set search_path = '' as $$
begin
  delete from auth.users where id = private.me();  -- everything above goes with it
end $$;

-- ---- for a computer ----

create function public.pair(code text, name text) returns jsonb language plpgsql security definer set search_path = '' as $$
declare owner uuid; device uuid; token text;
begin
  update private.pairings p set used_at = now()
    where p.code_hash = private.hashed(upper(regexp_replace(coalesce(pair.code, ''), '[^0-9A-Za-z]', '', 'g'))) and p.used_at is null and p.expires_at > now()
    returning p.user_id into owner;
  if owner is null then perform private.refuse(403, 'bad_code'); end if;
  insert into public.devices (user_id, name) values (owner, left(coalesce(nullif(btrim(pair.name), ''), 'Computer'), 40)) returning id into device;
  token := replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', '');
  insert into private.device_keys (device_id, token_hash) values (device, private.hashed(token));
  return jsonb_build_object('token', token);
end $$;

-- `seq` grows with every call, so a recorded call is refused when it is played again. At most 50 summaries a call and 200 a day.
create function public.send(token text, seq bigint, items jsonb) returns jsonb language plpgsql security definer set search_path = '' as $$
declare k private.device_keys; owner uuid; n integer; added integer;
begin
  select * into k from private.device_keys d where d.token_hash = private.hashed(send.token) for update;
  if k.device_id is null then perform private.refuse(403, 'removed'); end if;
  if send.seq is null or send.seq <= k.seq then perform private.refuse(409, 'replayed'); end if;
  if send.items is null or jsonb_typeof(send.items) <> 'array' or jsonb_array_length(send.items) not between 1 and 50 then perform private.refuse(400, 'bad_items'); end if;
  if exists (select 1 from jsonb_array_elements(send.items) i where jsonb_typeof(i) <> 'object'
             or (select array_agg(x order by x) from jsonb_object_keys(case jsonb_typeof(i) when 'object' then i else '{}' end) x)
                is distinct from array['checked', 'high', 'id', 'low', 'measured', 'medium', 'scanned_at', 'score', 'site']) then
    perform private.refuse(400, 'bad_items');
  end if;
  n := jsonb_array_length(send.items);
  if k.day <> current_date then k.sent_today := 0; end if;
  if k.sent_today + n > 200 then perform private.refuse(429, 'too_many_today'); end if;
  select d.user_id into owner from public.devices d where d.id = k.device_id;
  begin
    insert into public.summaries (device_id, id, user_id, site, scanned_at, score, checked, measured, high, medium, low)
      select k.device_id, i.id, owner, i.site, i.scanned_at, i.score, i.checked, i.measured, i.high, i.medium, i.low
      from jsonb_to_recordset(send.items) as i (id uuid, site text, scanned_at timestamptz, score smallint, checked smallint, measured smallint, high integer, medium integer, low integer)
      on conflict (device_id, id) do nothing;
    get diagnostics added = row_count;
  exception when data_exception or integrity_constraint_violation then
    perform private.refuse(400, 'bad_items');
  end;
  update private.device_keys d set seq = send.seq, day = current_date, sent_today = k.sent_today + n where d.device_id = k.device_id;
  update public.devices set sent_at = now() where id = k.device_id;
  -- What is kept: 400 days, and the newest 5,000 of a person. It is tidied here, so no timer runs.
  delete from public.summaries s where s.user_id = owner and (s.scanned_at < now() - interval '400 days' or (s.device_id, s.id) in
    (select x.device_id, x.id from public.summaries x where x.user_id = owner order by x.scanned_at desc offset 5000));
  return jsonb_build_object('received', n, 'added', added);
end $$;

create function public.leave(token text, erase boolean default false) returns void language plpgsql security definer set search_path = '' as $$
declare device uuid;
begin
  delete from private.device_keys d where d.token_hash = private.hashed(leave.token) returning d.device_id into device;
  if device is null then perform private.refuse(403, 'removed'); end if;
  if erase then delete from public.devices where id = device;
  else update public.devices set removed_at = now() where id = device; end if;
end $$;

revoke execute on all functions in schema public, private from public, anon, authenticated;
grant execute on function public.new_pairing(), public.remove_device(uuid), public.delete_account() to authenticated;
grant execute on function public.pair(text, text), public.send(text, bigint, jsonb), public.leave(text, boolean) to anon;
