-- Explode only unmet parent demand. Each item consumes its available stock once
-- after all higher-level parents have contributed their requirements.
CREATE OR REPLACE FUNCTION partner_batch_mrp(plan jsonb, batch numeric, stock jsonb)
RETURNS TABLE(item text, action text, gross numeric, on_hand numeric, use_stock numeric, net numeric)
LANGUAGE plpgsql IMMUTABLE STRICT AS $$
DECLARE
  step jsonb;
  ingredient jsonb;
  demand jsonb = '{}'::jsonb;
  names jsonb = '{}'::jsonb;
  k text;
  target_class text;
BEGIN
  SELECT s->>'itemClass' INTO target_class FROM jsonb_array_elements(plan->'steps') s
    WHERE s->>'item' = plan->>'target';
  IF target_class IS NULL OR batch <= 0 THEN RETURN; END IF;
  demand := jsonb_build_object(target_class, batch);
  FOR step IN SELECT s FROM jsonb_array_elements(plan->'steps') s
      ORDER BY (s->>'level')::integer DESC LOOP
    k := step->>'itemClass';
    item := step->>'item';
    action := 'Manufacture';
    gross := coalesce((demand->>k)::numeric,0);
    on_hand := coalesce((stock->>k)::numeric,0);
    use_stock := least(gross,on_hand);
    net := gross-use_stock;
    demand := demand-k;
    IF gross > 0 THEN RETURN NEXT; END IF;
    FOR ingredient IN SELECT jsonb_array_elements(step->'inputs') LOOP
      k := ingredient->>'itemClass';
      names := names || jsonb_build_object(k,ingredient->>'item');
      demand := demand || jsonb_build_object(k,coalesce((demand->>k)::numeric,0)
        + net*(ingredient->>'perMin')::numeric/(step->>'ratePerMin')::numeric);
    END LOOP;
  END LOOP;
  FOR k IN SELECT jsonb_object_keys(demand) LOOP
    item := names->>k;
    action := 'Source';
    gross := (demand->>k)::numeric;
    on_hand := coalesce((stock->>k)::numeric,0);
    use_stock := least(gross,on_hand);
    net := gross-use_stock;
    IF gross > 0 THEN RETURN NEXT; END IF;
  END LOOP;
END $$;

CREATE OR REPLACE FUNCTION partner_job_requirements(job_id text, batch numeric, factory text)
RETURNS TABLE(item text, action text, gross numeric, on_hand numeric, use_stock numeric, net numeric)
LANGUAGE sql STABLE AS $$
  WITH fresh AS (
    SELECT sampled_at FROM partner_stock_heartbeat
    WHERE session_name=factory AND scope='storage' AND sampled_at > now()-interval '3 minutes'
    ORDER BY sampled_at DESC LIMIT 1
  ), inventory AS (
    SELECT coalesce(jsonb_object_agg(item_class,quantity) FILTER (WHERE item_class IS NOT NULL),'{}'::jsonb) AS amounts
    FROM fresh LEFT JOIN partner_stock_snapshot s
    ON s.sampled_at=fresh.sampled_at AND s.scope='storage' AND s.session_name=factory
    GROUP BY fresh.sampled_at
  )
  SELECT r.* FROM blueprint_jobs j CROSS JOIN inventory
  CROSS JOIN LATERAL partner_batch_mrp(j.production_plan,batch,inventory.amounts) r
  WHERE j.id=job_id AND j.production_plan IS NOT NULL
$$;
