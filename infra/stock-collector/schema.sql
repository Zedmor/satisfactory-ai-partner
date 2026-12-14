BEGIN;

CREATE TABLE IF NOT EXISTS public.partner_stock_heartbeat (
    sampled_at timestamptz NOT NULL,
    session_name text NOT NULL CHECK (session_name <> ''),
    scope text NOT NULL CHECK (scope = 'storage'),
    container_count integer NOT NULL CHECK (container_count >= 0),
    item_count integer NOT NULL CHECK (item_count >= 0),
    PRIMARY KEY (session_name, scope, sampled_at)
);

CREATE INDEX IF NOT EXISTS partner_stock_heartbeat_retention_idx
    ON public.partner_stock_heartbeat (sampled_at);

CREATE TABLE IF NOT EXISTS public.partner_stock_snapshot (
    sampled_at timestamptz NOT NULL,
    session_name text NOT NULL,
    item_class text NOT NULL CHECK (item_class <> ''),
    item_name text NOT NULL CHECK (item_name <> ''),
    quantity numeric NOT NULL CHECK (quantity >= 0 AND quantity < 'Infinity'::numeric),
    scope text NOT NULL,
    PRIMARY KEY (session_name, scope, sampled_at, item_class),
    FOREIGN KEY (session_name, scope, sampled_at)
        REFERENCES public.partner_stock_heartbeat ON DELETE CASCADE
);

-- A single replaceable document keeps the heartbeat and its instances atomic,
-- including a successful poll with an empty instance list.
CREATE TABLE IF NOT EXISTS public.partner_grafana_alert_snapshot (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    sampled_at timestamptz NOT NULL,
    rule_count integer NOT NULL CHECK (rule_count >= 0),
    instances jsonb NOT NULL CHECK (jsonb_typeof(instances) = 'array')
);

CREATE OR REPLACE VIEW public.partner_grafana_alert_heartbeat AS
SELECT sampled_at, rule_count, jsonb_array_length(instances) AS instance_count
FROM public.partner_grafana_alert_snapshot;

CREATE OR REPLACE VIEW public.partner_grafana_alert_instances AS
SELECT s.sampled_at, i.*
FROM public.partner_grafana_alert_snapshot AS s
CROSS JOIN LATERAL jsonb_to_recordset(s.instances) AS i(
    rule_uid text, rule_name text, state text, since timestamptz, summary text, labels jsonb
);

CREATE TABLE IF NOT EXISTS public.partner_construction_inventory (
    session_name text PRIMARY KEY,
    sampled_at timestamptz NOT NULL,
    inventories jsonb NOT NULL CHECK (jsonb_typeof(inventories) = 'array')
);

CREATE TABLE IF NOT EXISTS public.partner_project_status (
    session_name text NOT NULL,
    sampled_at timestamptz NOT NULL,
    observations jsonb NOT NULL CHECK (jsonb_typeof(observations) = 'array'),
    PRIMARY KEY (session_name, sampled_at)
);

-- Live reports and compact historical observations share one time axis.
CREATE TABLE IF NOT EXISTS public.partner_operations (
    session_name text NOT NULL,
    sampled_at timestamptz NOT NULL,
    report jsonb NOT NULL CHECK (jsonb_typeof(report) = 'object'),
    PRIMARY KEY (session_name, sampled_at)
);
CREATE OR REPLACE VIEW public.partner_operations_current AS
SELECT DISTINCT ON (session_name) session_name, sampled_at, report
FROM public.partner_operations
WHERE sampled_at BETWEEN now() - interval '100 seconds' AND now()
  AND report ? 'playtime'
ORDER BY session_name, sampled_at DESC;

-- Store only the latest routing survey with matching inventory observations.
CREATE TABLE IF NOT EXISTS public.partner_routing (
    session_name text PRIMARY KEY,
    sampled_at timestamptz NOT NULL,
    report jsonb NOT NULL
);
-- One row per primary output and production site. Secondary outputs do not
-- contribute extra machine counts. This view expires with the live heartbeat.
CREATE OR REPLACE VIEW public.partner_supply_lines AS
SELECT session_name, sampled_at,(report->>'paused')::boolean AS paused, line.*
FROM public.partner_operations_current
CROSS JOIN LATERAL jsonb_to_recordset(report->'chain') line(
  stage text,site text,item text,unit text,units int,active int,actual numeric,capacity numeric,
  inputs jsonb,blocked jsonb,missing jsonb,secondary jsonb,storage numeric,code text
);
COMMIT;
