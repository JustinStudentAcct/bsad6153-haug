-- db/roles.sql: who may do what in your database (Week 2, extended in Week 6).
--
-- NEVER PUT A PASSWORD IN THIS FILE. It is committed to GitHub.
-- Create each role here without a password, then set the password separately
-- in the Supabase SQL editor (and nowhere in your repository):
--
--     alter role app_reader with password '...long random password...';
--
--     alter role agent_writer with password '...long random password...';
--
-- Set APP_DATABASE_URL and AGENT_DATABASE_URL outside the repository.
--
-- Week 2: a read-only role for the website, chatbot, and golden-question checker.
-- Run after db/schema.sql and db/sync_runs.sql in the Supabase SQL Editor.
begin;

do $$
begin
    if not exists (select 1 from pg_roles where rolname = 'app_reader') then
        create role app_reader login;
    end if;
    if not exists (select 1 from pg_roles where rolname = 'agent_writer') then
        create role agent_writer login;
    end if;
end;
$$;

grant usage on schema public to app_reader;
revoke all privileges on table public.sync_runs from app_reader;
grant select on table public.recipes, public.ingredients, public.recipe_ingredients, public.sync_runs
    to app_reader;

grant usage on schema public to agent_writer;
revoke all privileges on public.recipes, public.ingredients, public.recipe_ingredients,
    public.sync_runs, public.agent_runs, public.agent_proposals from agent_writer;
revoke all privileges on public.agent_runs, public.agent_proposals from public, app_reader;
grant select on public.recipes, public.ingredients, public.recipe_ingredients, public.sync_runs,
    public.agent_runs, public.agent_proposals to agent_writer;
grant insert, update on public.agent_runs to agent_writer;
grant insert (run_id, content, evidence) on public.agent_proposals to agent_writer;
grant select on public.agent_runs, public.agent_proposals to app_reader;
grant update (status, reviewed_at, reviewer_note) on public.agent_proposals to app_reader;

drop policy if exists agent_write_runs on public.agent_runs;
create policy agent_write_runs on public.agent_runs to agent_writer using (true) with check (true);
drop policy if exists app_read_runs on public.agent_runs;
create policy app_read_runs on public.agent_runs for select to app_reader using (true);

drop policy if exists read_proposals on public.agent_proposals;
create policy read_proposals on public.agent_proposals for select to agent_writer, app_reader using (true);
drop policy if exists create_pending_proposal on public.agent_proposals;
create policy create_pending_proposal on public.agent_proposals for insert to agent_writer
    with check (status = 'pending');
drop policy if exists review_pending_proposal on public.agent_proposals;
create policy review_pending_proposal on public.agent_proposals for update to app_reader
    using (status = 'pending') with check (status in ('accepted', 'rejected'));

commit;
