CREATE TABLE IF NOT EXISTS public.expansion_projects (
    id text PRIMARY KEY CHECK (length(id) <= 80 AND id ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
    title text NOT NULL CHECK (length(btrim(title)) > 0 AND length(title) <= 160),
    session_name text NOT NULL DEFAULT '' CHECK (length(session_name) <= 160),
    status text NOT NULL DEFAULT 'Draft'
        CHECK (status IN ('Draft', 'Design', 'Construction', 'Commissioning', 'Complete')),
    brief text NOT NULL DEFAULT '' CHECK (length(brief) <= 4000),
    sections jsonb NOT NULL DEFAULT '{}' CHECK (
        jsonb_typeof(sections) = 'object'
        AND sections - ARRAY['output','site','inputs','machines','power','water','logistics',
                             'materials','blueprints','construction','commissioning'] = '{}'::jsonb
        AND NOT jsonb_path_exists(sections, '$.* ? (@.type() != "string")')
    ),
    job_ids text[] NOT NULL DEFAULT '{}' CHECK (
        cardinality(job_ids) <= 64 AND coalesce(array_ndims(job_ids), 1) = 1
        AND array_position(job_ids, NULL) IS NULL
    ),
    revision integer NOT NULL DEFAULT 1 CHECK (revision > 0),
    updated_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE public.expansion_projects ADD COLUMN IF NOT EXISTS checks jsonb NOT NULL DEFAULT '{}'
    CHECK (jsonb_typeof(checks) = 'object'
           AND checks - ARRAY['output','site','inputs','machines','power','water','logistics',
                              'materials','blueprints','construction','commissioning'] = '{}'::jsonb
           AND NOT jsonb_path_exists(checks, '$.* ? (@.type() != "boolean")'));

CREATE TABLE IF NOT EXISTS public.expansion_capacity (
    project_id text NOT NULL REFERENCES public.expansion_projects(id) ON DELETE CASCADE,
    work_center text NOT NULL,
    item text NOT NULL,
    unit text NOT NULL,
    rate numeric NOT NULL CHECK (rate >= 0),
    equipment text NOT NULL,
    per_machine numeric NOT NULL CHECK (per_machine >= 0),
    dedicated integer NOT NULL CHECK (dedicated >= 0),
    clock_pct numeric NOT NULL CHECK (clock_pct >= 0),
    live_capacity numeric NOT NULL CHECK (live_capacity >= 0),
    extra integer NOT NULL CHECK (extra >= 0),
    inputs text NOT NULL DEFAULT '',
    coproducts text NOT NULL DEFAULT '',
    PRIMARY KEY (project_id, item)
);

ALTER TABLE public.expansion_projects ADD COLUMN IF NOT EXISTS utilities jsonb NOT NULL DEFAULT '{}'
    CHECK (jsonb_typeof(utilities) = 'object'
           AND utilities - ARRAY['process_mw','auxiliary_mw','generation_mw','reserve_pct',
                                 'existing_peak_mw','existing_generation_mw','water_gross',
                                 'water_return','water_supply'] = '{}'::jsonb
           AND NOT jsonb_path_exists(utilities, '$.* ? (@.type() != "number" || @ < 0)')
           AND (utilities->>'water_return')::numeric <= (utilities->>'water_gross')::numeric);
