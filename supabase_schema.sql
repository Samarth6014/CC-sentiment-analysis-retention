-- Run this once in Supabase: Dashboard -> SQL Editor -> New query -> paste -> Run

-- 1. Product reviews with sentiment and retention action
create table if not exists public.reviews (
  id bigint generated always as identity primary key,
  product_id integer not null,
  customer_name text not null,
  customer_email text not null,
  rating integer not null check (rating between 1 and 5),
  review_text text not null,
  sentiment text not null,
  polarity double precision not null,
  subjectivity double precision not null,
  action text not null,
  coupon_code text,
  follow_up_status text not null default 'None',
  created_at timestamptz default now()
);

-- 2. Sentiment Lab analyses (same table as the original SmartText AI project;
--    skipped automatically if you already have it)
create table if not exists public.text_analyses (
  id bigint generated always as identity primary key,
  input_text text not null,
  sentiment text not null,
  polarity double precision,
  subjectivity double precision,
  created_at timestamptz default now()
);

-- 3. Access rules: the Flask server uses your project key, so allow it to
--    read, add and update reviews (fine for a class demo).
alter table public.reviews enable row level security;

drop policy if exists "shopsense read reviews" on public.reviews;
drop policy if exists "shopsense add reviews" on public.reviews;
drop policy if exists "shopsense update reviews" on public.reviews;

create policy "shopsense read reviews" on public.reviews for select using (true);
create policy "shopsense add reviews" on public.reviews for insert with check (true);
create policy "shopsense update reviews" on public.reviews for update using (true) with check (true);
