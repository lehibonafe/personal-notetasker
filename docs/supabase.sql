-- Run once in your Supabase project: SQL Editor, New query, paste all of this, Run.
-- Makes one table for notes, folders and tasks. Each signed-in person can reach only their own rows.

create table public.items (
  user_id uuid not null default auth.uid() references auth.users on delete cascade,
  id text not null,
  data text, -- the note, folder or task as JSON; empty once it is erased
  rev bigint not null default 0,
  primary key (user_id, id)
);
create index items_by_rev on public.items (user_id, rev);

-- Every change gets the next number. The lock makes the numbers appear in order,
-- so a device that has seen number 7 never misses a late number 6.
create sequence public.items_rev;
revoke all on sequence public.items_rev from public, anon, authenticated;

create function public.set_item_rev() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  perform pg_catalog.pg_advisory_xact_lock(7265001);
  new.rev := pg_catalog.nextval('public.items_rev'::pg_catalog.regclass);
  return new;
end;
$$;
revoke all on function public.set_item_rev() from public, anon, authenticated;

create trigger set_item_rev before insert or update on public.items
  for each row execute function public.set_item_rev();

alter table public.items enable row level security;
create policy "own items only" on public.items for all to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

-- Only signed-in people, and only what the app needs.
revoke all on public.items from public, anon, authenticated;
grant select, insert (id, data), update (data) on public.items to authenticated;

-- ---------------------------------------------------------------------------
-- Photos, files and drawings. Their contents are too large for the table above,
-- so they go in Storage, each in a folder named after the person who owns it.
-- Safe to run on its own if your project was set up before files synced.

insert into storage.buckets (id, name, public, file_size_limit)
  values ('files', 'files', false, 52428800) -- 50 MB each, the free plan's limit
  on conflict (id) do update set public = false, file_size_limit = 52428800;

drop policy if exists "own files only" on storage.objects;
create policy "own files only" on storage.objects for all to authenticated
  using (bucket_id = 'files' and (storage.foldername(name))[1] = (select auth.uid())::text)
  with check (bucket_id = 'files' and (storage.foldername(name))[1] = (select auth.uid())::text);
