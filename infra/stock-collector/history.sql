BEGIN;

-- The upstream FRM cache deletes history on session changes and after one hour.
-- Keep the original UTC sample time and source ID for repeatable backfill.
CREATE TABLE IF NOT EXISTS public.partner_factory_history
    (LIKE public.cache_with_history, PRIMARY KEY (id));

CREATE INDEX IF NOT EXISTS partner_factory_history_lookup
    ON public.partner_factory_history (url, session_name, metric, time);

CREATE INDEX IF NOT EXISTS partner_factory_history_time ON public.partner_factory_history (time);

CREATE OR REPLACE FUNCTION public.partner_record_factory_history()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO public.partner_factory_history (id, metric, data, time, url, session_name)
    VALUES (NEW.id, NEW.metric, NEW.data, NEW.time, NEW.url, NEW.session_name);
    RETURN NULL;
END;
$$;

CREATE OR REPLACE TRIGGER partner_factory_history_insert
AFTER INSERT ON public.cache_with_history
FOR EACH ROW WHEN (NEW.url NOT ILIKE '%fakeserver%')
EXECUTE FUNCTION public.partner_record_factory_history();

INSERT INTO public.partner_factory_history (id, metric, data, time, url, session_name)
SELECT id, metric, data, time, url, session_name
FROM public.cache_with_history WHERE url NOT ILIKE '%fakeserver%'
ON CONFLICT (id) DO NOTHING;

-- These endpoints only write the replaceable cache. Timestamp each incoming
-- transaction at collection instead of assigning today's date to stale rows.
CREATE TABLE IF NOT EXISTS public.partner_entity_history (
    LIKE public.cache,
    sampled_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    PRIMARY KEY (id)
);
CREATE INDEX IF NOT EXISTS partner_entity_history_time ON public.partner_entity_history (sampled_at);
CREATE INDEX IF NOT EXISTS partner_entity_history_lookup
    ON public.partner_entity_history (url, session_name, metric, sampled_at);

CREATE OR REPLACE FUNCTION public.partner_record_entity_history()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO public.partner_entity_history (id, metric, data, url, session_name)
    VALUES (NEW.id, NEW.metric, NEW.data, NEW.url, NEW.session_name);
    RETURN NULL;
END;
$$;

CREATE OR REPLACE TRIGGER partner_entity_history_insert
AFTER INSERT ON public.cache
FOR EACH ROW WHEN (NEW.url NOT ILIKE '%fakeserver%' AND NEW.metric NOT IN
    ('factory','extractor','drone','train','truck','trainStation','truckStation'))
EXECUTE FUNCTION public.partner_record_entity_history();

CREATE TABLE IF NOT EXISTS public.partner_construction_history (
    LIKE public.partner_construction_inventory,
    PRIMARY KEY (sampled_at, session_name)
);
CREATE TABLE IF NOT EXISTS public.partner_alert_history (
    sampled_at timestamptz PRIMARY KEY,
    rule_count integer NOT NULL,
    instances jsonb NOT NULL
);

CREATE OR REPLACE FUNCTION public.partner_record_snapshot()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_TABLE_NAME = 'partner_construction_inventory' THEN
        INSERT INTO public.partner_construction_history (sampled_at, session_name, inventories)
        VALUES (NEW.sampled_at, NEW.session_name, NEW.inventories)
        ON CONFLICT (sampled_at, session_name) DO UPDATE SET inventories = EXCLUDED.inventories;
    ELSE
        INSERT INTO public.partner_alert_history VALUES (NEW.sampled_at, NEW.rule_count, NEW.instances)
        ON CONFLICT (sampled_at) DO UPDATE SET rule_count = EXCLUDED.rule_count, instances = EXCLUDED.instances;
    END IF;
    RETURN NULL;
END;
$$;

CREATE OR REPLACE TRIGGER partner_construction_archive
AFTER INSERT OR UPDATE ON public.partner_construction_inventory
FOR EACH ROW EXECUTE FUNCTION public.partner_record_snapshot();
CREATE OR REPLACE TRIGGER partner_alert_archive
AFTER INSERT OR UPDATE ON public.partner_grafana_alert_snapshot
FOR EACH ROW EXECUTE FUNCTION public.partner_record_snapshot();

INSERT INTO public.partner_construction_history (sampled_at, session_name, inventories)
SELECT sampled_at, session_name, inventories FROM public.partner_construction_inventory ON CONFLICT DO NOTHING;
INSERT INTO public.partner_alert_history
SELECT sampled_at, rule_count, instances FROM public.partner_grafana_alert_snapshot ON CONFLICT DO NOTHING;

COMMIT;
