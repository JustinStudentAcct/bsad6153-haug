begin;

create table public.recipes (
    recipe_id bigint generated always as identity primary key,
    meal_id text not null unique check (meal_id ~ '^[0-9]+$'),
    name text not null check (btrim(name) <> ''),
    category text not null check (btrim(category) <> ''),
    country text not null check (btrim(country) <> ''),
    area text,
    instructions text not null check (btrim(instructions) <> ''),
    image_url text,
    source_url text,
    source_modified_at timestamp without time zone,
    raw_payload jsonb not null check (jsonb_typeof(raw_payload) = 'object'),
    first_seen_at timestamptz not null default now(),
    last_updated_at timestamptz not null default now()
);

create table public.ingredients (
    ingredient_key text primary key check (btrim(ingredient_key) <> ''),
    name text not null check (btrim(name) <> ''),
    first_seen_at timestamptz not null default now(),
    last_updated_at timestamptz not null default now()
);

create table public.recipe_ingredients (
    recipe_id bigint references public.recipes (recipe_id) on delete cascade,
    slot_number smallint check (slot_number between 1 and 20),
    ingredient_key text not null references public.ingredients (ingredient_key),
    measure text check (btrim(measure) <> ''),
    first_seen_at timestamptz not null default now(),
    last_updated_at timestamptz not null default now(),
    primary key (recipe_id, slot_number)
);

-- Milestone 6: run this section on an existing catalog, then apply db/roles.sql.
create table public.agent_runs (
    run_id bigint generated always as identity primary key,
    started_at timestamptz not null default now(),
    finished_at timestamptz,
    status text not null check (status in ('running', 'proposed', 'declined', 'limited', 'failed')),
    goal text not null check (btrim(goal) <> ''),
    steps jsonb not null default '[]' check (jsonb_typeof(steps) = 'array'),
    tokens_in integer not null default 0 check (tokens_in >= 0),
    tokens_out integer not null default 0 check (tokens_out >= 0),
    cost_usd numeric(10, 6) not null default 0 check (cost_usd >= 0),
    check ((status = 'running') = (finished_at is null))
);

create table public.agent_proposals (
    proposal_id bigint generated always as identity primary key,
    run_id bigint not null unique references public.agent_runs (run_id),
    created_at timestamptz not null default now(),
    content text not null check (btrim(content) <> ''),
    evidence jsonb not null check (jsonb_typeof(evidence) = 'object'),
    status text not null default 'pending' check (status in ('pending', 'accepted', 'rejected')),
    reviewed_at timestamptz,
    reviewer_note text check (char_length(reviewer_note) <= 500),
    check ((status = 'pending') = (reviewed_at is null))
);

alter table public.agent_runs enable row level security;
alter table public.agent_proposals enable row level security;

commit;
