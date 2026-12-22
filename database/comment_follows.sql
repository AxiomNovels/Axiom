-- Apply AFTER comment_notifications.sql, notification_email.sql, admin_hub.sql,
-- and all four review/reply like tables. See docs/COMMENT_FOLLOWS.md.
begin;
create table if not exists public.comment_follows (
 user_id uuid not null references auth.users(id) on delete cascade,
 target_type text not null check (target_type in ('novel_review','novel_reply','list_review','list_reply')),
 target_id bigint not null check (target_id > 0),
 created_at timestamptz not null default now(),
 primary key (user_id, target_type, target_id)
);
create index if not exists comment_follows_target_idx on public.comment_follows(target_type, target_id);
alter table public.comment_follows enable row level security;
revoke all on public.comment_follows from public, anon, authenticated;
grant all on public.comment_follows to service_role;
drop policy if exists axiom_banned_accounts on public.comment_follows;
create policy axiom_banned_accounts on public.comment_follows as restrictive for all to authenticated
 using (public.axiom_account_allowed()) with check (public.axiom_account_allowed());

create or replace function public.comment_notice_allowed(recipient uuid, actor uuid, list_id uuid)
returns boolean language sql stable security definer set search_path = pg_catalog, public as $$
 select recipient <> actor
 and not exists (select 1 from auth.users where id in (recipient, actor)
   and raw_app_meta_data ->> 'axiom_banned' = 'true')
 and (list_id is null or exists (
   select 1 from public.reading_lists l where l.id = list_id and
   (l.user_id = recipient or l.visibility = 'public' or (l.visibility = 'friends' and exists (
     select 1 from public.friendships f where f.status = 'accepted' and
     ((f.user_id_1 = recipient and f.user_id_2 = l.user_id) or
      (f.user_id_2 = recipient and f.user_id_1 = l.user_id))
   )))
 ));
$$;
revoke all on function public.comment_notice_allowed(uuid,uuid,uuid) from public, anon, authenticated, service_role;

create or replace function public.notify_comment_activity()
returns trigger
language plpgsql
security definer
set search_path = pg_catalog, public
as $$
declare
  target_user uuid;
  owner_user uuid;
  list_id uuid;
  list_visibility text;
  novel_id bigint;
  review_id bigint;
  reply_id bigint;
  context_name text;
  sender_name text;
  recipient uuid;
  notice_type text;
  notice_subject text;
  notice_body text;
  notice_data jsonb;
  follower_ids uuid[] := array[]::uuid[];
  followed_author text;
begin
  -- UPDATE is used only for adding a comment to a rating-only list review.
  -- Ordinary edits, retries of the same upsert, and rating changes are silent.
  if nullif(btrim(new.comment), '') is null then
    return new;
  end if;
  if tg_op = 'UPDATE' then
    if nullif(btrim(old.comment), '') is not null then
      return new;
    end if;
  end if;

  if exists (select 1 from auth.users u where u.id = new.user_id
      and u.raw_app_meta_data ->> 'axiom_banned' = 'true') then
    return new;
  end if;

  select p.username into sender_name from public.profiles p where p.id = new.user_id;
  sender_name := coalesce(sender_name, 'A reader');

  if tg_table_name = 'review_replies' then
    review_id := new.review_id;
    reply_id := new.id;
    select r.user_id, r.novel_id, n.title into target_user, novel_id, context_name
      from public.reviews r join public.novels n on n.id = r.novel_id
      where r.id = new.review_id;
    if new.parent_reply_id is not null then
      select p.user_id into target_user from public.review_replies p
        where p.id = new.parent_reply_id and p.review_id = new.review_id;
    end if;
  elsif tg_table_name = 'reading_list_review_replies' then
    review_id := new.review_id;
    reply_id := new.id;
    select r.user_id, r.reading_list_id into target_user, list_id
      from public.reading_list_reviews r where r.id = new.review_id;
    if new.parent_reply_id is not null then
      select p.user_id into target_user from public.reading_list_review_replies p
        where p.id = new.parent_reply_id and p.review_id = new.review_id;
    end if;
  elsif tg_table_name = 'reading_list_reviews' then
    review_id := new.id;
    list_id := new.reading_list_id;
  else
    return new;
  end if;

  if list_id is not null then
    select l.user_id, l.name, l.visibility into owner_user, context_name, list_visibility
      from public.reading_lists l where l.id = list_id;
  end if;

  notice_data := jsonb_strip_nulls(jsonb_build_object(
    'sender_id', new.user_id, 'sender_username', sender_name,
    'novel_id', novel_id, 'reading_list_id', list_id, 'owner_id', owner_user,
    'review_id', review_id, 'reply_id', reply_id
  ));

  -- Subscribe to the whole subtree beneath a comment, including nested replies.
  if tg_table_name in ('review_replies', 'reading_list_review_replies') then
    if tg_table_name = 'review_replies' then
      with recursive ancestors as (
        select r.id, r.parent_reply_id from public.review_replies r
          where r.id = new.parent_reply_id and r.review_id = new.review_id
        union
        select r.id, r.parent_reply_id from public.review_replies r join ancestors a
          on r.id = a.parent_reply_id where r.review_id = new.review_id
      ) select array_agg(distinct f.user_id) into follower_ids from public.comment_follows f
        where (f.target_type = 'novel_review' and f.target_id = new.review_id)
          or (f.target_type = 'novel_reply' and f.target_id in (select id from ancestors));
    else
      with recursive ancestors as (
        select r.id, r.parent_reply_id from public.reading_list_review_replies r
          where r.id = new.parent_reply_id and r.review_id = new.review_id
        union
        select r.id, r.parent_reply_id from public.reading_list_review_replies r join ancestors a
          on r.id = a.parent_reply_id where r.review_id = new.review_id
      ) select array_agg(distinct f.user_id) into follower_ids from public.comment_follows f
        where (f.target_type = 'list_review' and f.target_id = new.review_id)
          or (f.target_type = 'list_reply' and f.target_id in (select id from ancestors));
    end if;
  end if;

  -- DISTINCT sends one notice when the reply target is also the list owner.
  for recipient in select distinct id from unnest(array[target_user, owner_user] || coalesce(follower_ids, array[]::uuid[])) as recipients(id)
      where id is not null and id <> new.user_id
  loop
    if exists (select 1 from auth.users u where u.id = recipient
        and u.raw_app_meta_data ->> 'axiom_banned' = 'true') then
      continue;
    end if;
    -- A former reviewer may no longer be allowed to see this list. Mirror
    -- routes.users._visible_list_levels before disclosing new activity.
    if list_id is not null and recipient <> owner_user then
      if list_visibility = 'public' then
        null;
      elsif list_visibility = 'friends' and exists (
        select 1 from public.friendships f where f.status = 'accepted'
          and ((f.user_id_1 = recipient and f.user_id_2 = owner_user)
            or (f.user_id_2 = recipient and f.user_id_1 = owner_user))
      ) then
        null;
      else
        continue;
      end if;
    end if;

    if recipient = target_user then
      notice_type := 'comment_reply';
      notice_subject := 'New reply to your comment';
      notice_body := sender_name || ' replied to your comment on '
        || case when list_id is null then 'the novel "' else 'the reading list "' end
        || coalesce(context_name, 'Untitled') || '".';
    elsif recipient = any(coalesce(follower_ids, array[]::uuid[])) then
      notice_type := 'followed_comment_reply';
      notice_subject := 'New reply to a followed comment';
      -- Choose the closest followed ancestor when several subscriptions match.
      execute format($query$
        with recursive ancestors as (
          select id, parent_reply_id, user_id, 0 as depth from public.%I
            where id = $1 and review_id = $2
          union all
          select p.id, p.parent_reply_id, p.user_id, a.depth + 1
            from public.%I p join ancestors a on p.id = a.parent_reply_id
            where p.review_id = $2
        ), candidates as (
          select a.user_id, a.depth from ancestors a
            join public.comment_follows f on f.target_id = a.id
            where f.user_id = $3 and f.target_type = $4
          union all
          select r.user_id, 2147483647 from public.%I r
            join public.comment_follows f on f.target_id = r.id
            where r.id = $2 and f.user_id = $3 and f.target_type = $5
        ) select coalesce(p.username, 'A reader') from candidates c
          left join public.profiles p on p.id = c.user_id
          order by c.depth limit 1
      $query$,
        case when list_id is null then 'review_replies' else 'reading_list_review_replies' end,
        case when list_id is null then 'review_replies' else 'reading_list_review_replies' end,
        case when list_id is null then 'reviews' else 'reading_list_reviews' end
      ) into followed_author using new.parent_reply_id, new.review_id, recipient,
        case when list_id is null then 'novel_reply' else 'list_reply' end,
        case when list_id is null then 'novel_review' else 'list_review' end;
      notice_body := sender_name || ' replied to a comment you followed, posted by "'
        || coalesce(followed_author, 'A reader') || '" on "'
        || coalesce(context_name, 'Untitled') || '"'
        || case when list_id is null then ' novel.' else ' reading list.' end;
    else
      notice_type := 'reading_list_comment';
      notice_subject := 'New comment on your reading list';
      notice_body := sender_name || ' commented on your reading list "'
        || coalesce(context_name, 'Untitled') || '".';
    end if;

    begin
      insert into public.notifications(user_id, subject, body, type, data)
        values (recipient, notice_subject, notice_body, notice_type, notice_data);
    exception when others then
      -- Match core.notifications: delivery must never prevent a comment save.
      raise warning 'Comment notification delivery failed: %', sqlstate;
    end;
  end loop;
  return new;
exception when others then
  raise warning 'Comment notification preparation failed: %', sqlstate;
  return new;
end;
$$;


revoke all on function public.notify_comment_activity() from public, anon, authenticated, service_role;

create or replace function public.notify_comment_like()
returns trigger language plpgsql security definer set search_path = pg_catalog, public as $$
declare
 c record;
 r record;
 recipient uuid;
 list_id uuid;
 owner_id uuid;
 novel_id bigint;
 review_id bigint;
 reply_id bigint;
 sender_name text;
 context_name text;
 is_list boolean := tg_table_name like 'reading_list_%';
begin
 if tg_table_name in ('review_likes', 'reading_list_review_likes') then
   review_id := new.review_id;
 else
   reply_id := new.reply_id;
   if is_list then
     select * into c from public.reading_list_review_replies where id = reply_id;
   else
     select * into c from public.review_replies where id = reply_id;
   end if;
   review_id := c.review_id;
 end if;
 if is_list then
   select * into r from public.reading_list_reviews where id = review_id;
   list_id := r.reading_list_id;
   select l.user_id, l.name into owner_id, context_name from public.reading_lists l where l.id = list_id;
 else
   select * into r from public.reviews where id = review_id;
   novel_id := r.novel_id;
   select n.title into context_name from public.novels n where n.id = novel_id;
 end if;
 if reply_id is null then
   recipient := r.user_id;
 else
   recipient := c.user_id;
 end if;
 if not public.comment_notice_allowed(recipient, new.user_id, list_id) then return new; end if;
 select p.username into sender_name from public.profiles p where p.id = new.user_id;
 insert into public.notifications(user_id, subject, body, type, data) values (
   recipient, 'Someone liked your comment',
   coalesce(sender_name, 'A reader') || ' liked your comment on "' || coalesce(context_name, 'Untitled') || '".',
   'comment_like', jsonb_strip_nulls(jsonb_build_object(
     'sender_id', new.user_id, 'sender_username', sender_name, 'review_id', review_id,
     'reply_id', reply_id, 'novel_id', novel_id, 'reading_list_id', list_id, 'owner_id', owner_id
   ))
 );
 return new;
exception when others then
 raise warning 'Comment like notification failed: %', sqlstate;
 return new;
end;
$$;
revoke all on function public.notify_comment_like() from public, anon, authenticated, service_role;

drop trigger if exists notify_comment_like on public.review_likes;
create trigger notify_comment_like after insert on public.review_likes
 for each row execute function public.notify_comment_like();

drop trigger if exists notify_comment_like on public.review_reply_likes;
create trigger notify_comment_like after insert on public.review_reply_likes
 for each row execute function public.notify_comment_like();

drop trigger if exists notify_comment_like on public.reading_list_review_likes;
create trigger notify_comment_like after insert on public.reading_list_review_likes
 for each row execute function public.notify_comment_like();

drop trigger if exists notify_comment_like on public.reading_list_review_reply_likes;
create trigger notify_comment_like after insert on public.reading_list_review_reply_likes
 for each row execute function public.notify_comment_like();

create or replace function public.queue_notification_email()
returns trigger
language plpgsql
security definer
set search_path = pg_catalog, public
as $$
begin
  insert into public.notification_email_queue (user_id, subject, body)
  values (new.user_id, new.subject, case
    when new.type in ('comment_reply', 'reading_list_comment', 'followed_comment_reply', 'comment_like') and new.data::jsonb ? 'reading_list_id'
      then 'You have new activity on a reading list.'
    else new.body
  end);
  return new;
exception when others then
  raise warning 'Could not queue inbox email: %', sqlstate;
  return new;
end;
$$;


revoke all on function public.queue_notification_email() from public, anon, authenticated, service_role;
commit;
