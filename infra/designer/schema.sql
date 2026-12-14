CREATE TABLE IF NOT EXISTS public.blueprint_jobs (
    id text PRIMARY KEY,
    source text,
    status text,
    created_at timestamptz DEFAULT now(),
    updated_at timestamptz DEFAULT now(),
    detail text
);

ALTER TABLE public.blueprint_jobs ADD COLUMN IF NOT EXISTS production_plan jsonb;
ALTER TABLE public.blueprint_jobs ADD COLUMN IF NOT EXISTS construction_bom jsonb;
