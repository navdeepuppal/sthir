create table public.watchlist_state (
  id smallint primary key default 1 check (id = 1),
  state jsonb not null,
  updated_at timestamptz not null default now()
);

alter table public.watchlist_state enable row level security;
revoke all on public.watchlist_state from anon, authenticated;
grant all on public.watchlist_state to service_role;
