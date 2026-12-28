-- Tables for the tutor in a Supabase project that it shares with another app.
-- Run once in the SQL editor. The tutor gets its own schema and its own login, and that login
-- cannot read the other app's tables. The schema is not exposed through Supabase's public API.

create schema tutor;
revoke all on schema tutor from public;

create table tutor.questions (
    id text primary key,
    asked_at text not null,
    question text not null,
    basis text not null,
    answer text not null,
    sources text not null,
    helpful integer
);
create table tutor.days (day text primary key, usd double precision not null, salt text);
create table tutor.clients (
    day text not null, client text not null, questions integer not null,
    primary key (day, client)
);
create table tutor.recent (client text not null, asked_at double precision not null);
create table tutor.chunks (position integer primary key, data text not null);

-- Has no password yet, so nobody can log in. Set one separately and never commit it:
--   alter role tutor password '...';
create role tutor login;
alter role tutor set search_path = tutor;
alter role tutor set statement_timeout = '10s';
grant usage on schema tutor to tutor;
grant select, insert, update, delete on all tables in schema tutor to tutor;

-- Every night: questions older than 90 days, and everything that tells visitors apart.
create extension if not exists pg_cron;
select cron.schedule('tutor-cleanup', '5 0 * * *', $$
    delete from tutor.questions where asked_at::timestamptz < now() - interval '90 days';
    delete from tutor.clients where day < (now() at time zone 'utc')::date::text;
    delete from tutor.recent where asked_at < extract(epoch from now()) - 60;
    update tutor.days set salt = null where day < (now() at time zone 'utc')::date::text;
$$);
