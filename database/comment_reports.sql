-- Run after admin_hub.sql and the novel/list review and reply migrations.
begin;
create table if not exists public.comment_reports (
 id bigint generated always as identity primary key,
 target_type text not null check (target_type in ('novel_review','novel_reply','list_review','list_reply')),
 target_id bigint not null check (target_id > 0),
 reporter_id uuid not null,
 reporter_name text not null,
 reason text not null check (reason in ('spam','harassment','hate','spoilers','other')),
 details text not null default '' check (char_length(details) <= 2000),
 snapshot jsonb not null,
 created_at timestamptz not null default now(),
 status text not null default 'open' check (status in ('open','reviewed','dismissed')),
 notes text not null default '' check (char_length(notes) <= 4000),
 reviewed_by uuid,
 reviewed_at timestamptz,
 unique (target_type, target_id, reporter_id)
);
create index if not exists comment_reports_created_idx on public.comment_reports (created_at desc);
alter table public.comment_reports enable row level security;
revoke all on public.comment_reports from anon, authenticated;
grant all on public.comment_reports to service_role;
grant usage, select on sequence public.comment_reports_id_seq to service_role;
drop policy if exists axiom_banned_accounts on public.comment_reports;
create policy axiom_banned_accounts on public.comment_reports as restrictive for all to authenticated
 using (public.axiom_account_allowed()) with check (public.axiom_account_allowed());
create or replace view public.comment_report_summary as
 select target_type, target_id, count(*) as report_count,
 count(*) filter (where status = 'open') as open_count,
 max(created_at) as last_reported_at,
 (array_agg(snapshot order by created_at desc))[1] as snapshot
 from public.comment_reports group by target_type, target_id;
revoke all on public.comment_report_summary from public, anon, authenticated;
grant select on public.comment_report_summary to service_role;
commit;
