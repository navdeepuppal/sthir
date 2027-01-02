-- STHIR: login by Telegram-verified phone number or Google, with a separate watchlist, trades and Telegram bot per user.
-- Run once in Supabase > SQL Editor. Safe to run again.
-- It also closes the old no-login functions, so publish the new site right after.

create extension if not exists pgcrypto with schema extensions;

create table if not exists accounts (
  phone text primary key,
  email text unique,                      -- Google sign-in; Google-only accounts use it as `phone` too
  marks jsonb not null default '{}',
  trades jsonb not null default '[]',
  token text,
  chat_id text
);
alter table accounts add column if not exists email text unique;
alter table accounts drop column if exists pass_hash, drop column if exists fails, drop column if exists locked_until;
create table if not exists sessions (
  id text primary key,
  phone text not null references accounts on delete cascade,
  expires timestamptz not null
);
create table if not exists auth_config (
  id int primary key default 1 check (id = 1),
  old_data_taken boolean not null default false
);
insert into auth_config (id) values (1) on conflict do nothing;
alter table auth_config drop column if exists reset_code;      -- the old universal passcode
-- One-time codes sent by the Telegram login bot (supabase/functions/tg-login).
create table if not exists phone_codes (
  phone text primary key,
  code_hash text not null,
  expires timestamptz not null,
  tries int not null default 0
);
alter table phone_codes enable row level security;
-- The login bot's token, if it is not saved as an Edge Function secret.
create table if not exists app_secrets (name text primary key, value text not null);
alter table app_secrets enable row level security;
alter table accounts enable row level security;
alter table sessions enable row level security;
alter table auth_config enable row level security;
revoke all on accounts, sessions, auth_config, phone_codes, app_secrets from anon, authenticated;

create or replace function new_session(p_phone text) returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare s text := encode(gen_random_bytes(32), 'hex');
begin
  delete from sessions where expires < now();
  insert into sessions values (encode(digest(s, 'sha256'), 'hex'), p_phone, now() + interval '90 days');
  return jsonb_build_object('session', s);
end $$;

create or replace function session_phone(p_session text) returns text
language sql security definer set search_path = public, extensions as $$
  select phone from sessions where id = encode(digest(p_session, 'sha256'), 'hex') and expires > now()
$$;

-- Passcodes are gone.
drop function if exists check_code(text, text, boolean);
drop function if exists check_passcode(text, text);
drop function if exists auth_status(text);
drop function if exists auth_register(text, text);
drop function if exists auth_register(text, text, text);
drop function if exists auth_login(text, text);
drop function if exists auth_reset(text, text, text);
drop function if exists auth_delete(text, text);

-- Only the Telegram bot may call this, after the user shared their own number.
create or replace function tg_code(p_phone text) returns text
language plpgsql security definer set search_path = public, extensions as $$
declare c text := lpad((('x' || encode(gen_random_bytes(4), 'hex'))::bit(32)::bigint % 1000000)::text, 6, '0');
begin
  delete from phone_codes where expires < now();
  insert into phone_codes values (p_phone, encode(digest(c, 'sha256'), 'hex'), now() + interval '10 minutes')
    on conflict (phone) do update set code_hash = excluded.code_hash, expires = excluded.expires, tries = 0;
  return c;
end $$;

-- A code works once, and is dropped after five wrong tries.
create or replace function use_code(p_phone text, p_code text) returns text
language plpgsql security definer set search_path = public, extensions as $$
declare r phone_codes;
begin
  select * into r from phone_codes where phone = p_phone and expires > now() for update;
  if not found then return 'Get a new code from Telegram.'; end if;
  if r.code_hash = encode(digest(coalesce(p_code, ''), 'sha256'), 'hex') then
    delete from phone_codes where phone = p_phone;
    return null;
  end if;
  if r.tries >= 4 then delete from phone_codes where phone = p_phone;
  else update phone_codes set tries = tries + 1 where phone = p_phone; end if;
  return 'Wrong code.';
end $$;

drop function if exists bad_passcode(text);

-- The first account takes over the watchlist, trades and Telegram saved before logins existed.
create or replace function new_account(p_id text, p_email text) returns void
language plpgsql security definer set search_path = public as $$
begin
  insert into accounts (phone, email) values (p_id, p_email) on conflict do nothing;
  if not found then return; end if;
  update auth_config set old_data_taken = true where id = 1 and not old_data_taken;
  if found then
    update accounts a set marks = coalesce(s.marks::jsonb, '{}'), trades = coalesce(s.trades::jsonb, '[]')
      from app_state s where s.id = 1 and a.phone = p_id;
    update accounts a set token = t.token, chat_id = t.chat_id::text
      from telegram_settings t where t.id = 1 and a.phone = p_id;
  end if;
end $$;

-- Phone login: a code from the Telegram bot is the only thing needed.
create or replace function auth_phone(p_phone text, p_code text) returns jsonb
language plpgsql security definer set search_path = public as $$
declare err text := use_code(p_phone, p_code);
begin
  if err is not null then return jsonb_build_object('error', err); end if;
  perform new_account(p_phone, null);
  return new_session(p_phone);
end $$;

-- Called only by the google-login function, after it has checked Google's token.
create or replace function google_login(p_email text, p_session text) returns jsonb
language plpgsql security definer set search_path = public as $$
declare me text := session_phone(p_session); other accounts;
begin
  select * into other from accounts where email = p_email;
  if me is not null then                       -- link Google to the signed-in account
    if other.phone is not null and other.phone <> me then
      if other.marks <> '{}' or other.trades <> '[]' then
        return jsonb_build_object('error', 'This Google account already has its own data.');
      end if;
      delete from accounts where phone = other.phone;
    end if;
    update accounts set email = p_email where phone = me;
    return jsonb_build_object('linked', p_email);
  end if;
  if other.phone is null then perform new_account(p_email, p_email); end if;
  return new_session((select phone from accounts where email = p_email));
end $$;

create or replace function auth_me(p_session text) returns jsonb
language sql security definer set search_path = public as $$
  select jsonb_build_object('id', phone, 'email', email) from accounts where phone = session_phone(p_session)
$$;

create or replace function auth_delete_me(p_session text) returns void
language sql security definer set search_path = public as $$
  delete from accounts where phone = session_phone(p_session)
$$;

create or replace function auth_logout(p_session text) returns void
language sql security definer set search_path = public, extensions as $$
  delete from sessions where id = encode(digest(p_session, 'sha256'), 'hex')
$$;

-- The newest version of each symbol and trade wins. Finished bot trades go after 60 days.
create or replace function merge_account(p_phone text, p_marks jsonb, p_trades jsonb) returns jsonb
language plpgsql security definer set search_path = public as $$
declare m jsonb; t jsonb; k text; v jsonb;
begin
  if coalesce(pg_column_size(p_marks), 0) + coalesce(pg_column_size(p_trades), 0) > 500000 then raise exception 'Too much data'; end if;
  select marks, trades into m, t from accounts where phone = p_phone for update;
  for k, v in select * from jsonb_each(coalesce(p_marks, '{}')) loop
    if k ~ '^[A-Z0-9&.\-]{1,24}$' and jsonb_typeof(v -> 0) = 'number' and jsonb_typeof(v -> 1) = 'number'
       and (not m ? k or (v ->> 1)::numeric > (m -> k ->> 1)::numeric) then
      m := m || jsonb_build_object(k, jsonb_build_array(v -> 0, v -> 1));
    end if;
  end loop;
  select coalesce(jsonb_agg(x order by x ->> 'id'), '[]') into t from (
    select distinct on (e ->> 'id') e as x
    from (select e, 0 as src from jsonb_array_elements(t) e
          union all select e, 1 from jsonb_array_elements(coalesce(p_trades, '[]')) e   -- well-formed records only
          where ((e ->> 'id' ~ '^[a-z0-9]{1,30}$' and e ->> 's' ~ '^[A-Z0-9&.\-]{1,24}$')
              or (e ->> 'id' = 'bot-config' and e ->> 'type' = 'bot-config' and e ->> 's' = '')
              or (e ->> 'id' ~ '^bot-\d{4}-\d\d-\d\d-[A-Z0-9&.\-]{1,24}$' and e ->> 'type' = 'bot' and e ->> 's' ~ '^[A-Z0-9&.\-]{1,24}$'))
            and e ->> 'date' ~ '^\d{4}-\d\d-\d\d$' and jsonb_typeof(e -> 'price') = 'number'
            and jsonb_typeof(e -> 'qty') = 'number' and jsonb_typeof(e -> 'u') = 'number'
            and coalesce(jsonb_typeof(e -> 'cost'), 'number') = 'number') u
    order by e ->> 'id', coalesce((e ->> 'u')::numeric, 0) desc, src desc
  ) latest
  where not coalesce(
    x ->> 'type' = 'bot'
    and coalesce(x ->> 'exit_date', x ->> 'date')::date < (now() at time zone 'Asia/Kolkata')::date - 60
    and (coalesce((x ->> 'del')::boolean, false)
         or (x ->> 'status' = 'closed'
             and (not coalesce((x ->> 'live_buy')::boolean, false) or coalesce((x ->> 'live_sell')::boolean, false)
                  or (x ->> 'units')::numeric - coalesce((x ->> 'sold')::numeric, 0) <= 0.000001))), false);
  if (select count(*) from jsonb_object_keys(m)) > 2000 or jsonb_array_length(t) > 3000 then raise exception 'Storage is full'; end if;
  update accounts set marks = m, trades = t where phone = p_phone;
  return jsonb_build_object('marks', m, 'trades', t);
end $$;

create or replace function user_sync(p_session text, p_marks jsonb, p_trades jsonb) returns jsonb
language plpgsql security definer set search_path = public as $$
declare p text := session_phone(p_session);
begin
  if p is null then return jsonb_build_object('error', 'login'); end if;
  return merge_account(p, p_marks, p_trades);
end $$;

create or replace function user_telegram_status(p_session text) returns boolean
language sql security definer set search_path = public as $$
  select exists (select 1 from accounts where phone = session_phone(p_session) and token is not null)
$$;

create or replace function user_save_telegram(p_session text, p_token text, p_chat_id text) returns void
language plpgsql security definer set search_path = public as $$
begin
  if p_token !~ '^\d+:[A-Za-z0-9_\-]{20,}$' then raise exception 'That bot token is not valid'; end if;
  if p_chat_id !~ '^-?\d{3,20}$' then raise exception 'That chat ID is not valid'; end if;
  update accounts set token = p_token, chat_id = p_chat_id where phone = session_phone(p_session);
end $$;

-- Who may call what: the site gets the login and user_ functions, the weekly jobs get merge_account.
do $$
declare f record;
begin
  for f in select p.oid::regprocedure as sig, p.proname as name from pg_proc p
    where p.pronamespace = 'public'::regnamespace and p.proname in (
      'new_session','session_phone','use_code','tg_code','new_account','google_login','merge_account',
      'auth_phone','auth_me','auth_delete_me','auth_logout',
      'user_sync','user_telegram_status','user_save_telegram',
      'sync_state','telegram_status','save_telegram')
  loop
    execute format('revoke execute on function %s from public, anon, authenticated', f.sig);
    if f.name like 'auth\_%' or f.name like 'user\_%' then
      execute format('grant execute on function %s to anon', f.sig);
    elsif f.name in ('merge_account', 'tg_code', 'google_login') then
      execute format('grant execute on function %s to service_role', f.sig);
    end if;
  end loop;
end $$;
