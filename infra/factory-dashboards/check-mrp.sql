-- Shared components must be netted once, after deducting stock of their parents.
DO $$
DECLARE actual jsonb;
BEGIN
  SELECT jsonb_object_agg(item,net) INTO actual FROM partner_batch_mrp(
    '{"target":"A","steps":[
      {"item":"B","itemClass":"b","level":1,"ratePerMin":1,"inputs":[{"item":"D","itemClass":"d","perMin":3}]},
      {"item":"C","itemClass":"c","level":1,"ratePerMin":1,"inputs":[{"item":"D","itemClass":"d","perMin":2}]},
      {"item":"A","itemClass":"a","level":2,"ratePerMin":1,"inputs":[{"item":"B","itemClass":"b","perMin":2},{"item":"C","itemClass":"c","perMin":1}]}
    ]}',10,'{"a":2,"b":6,"d":10}');
  IF actual IS DISTINCT FROM '{"A":8,"B":10,"C":8,"D":36}'::jsonb THEN
    RAISE EXCEPTION 'Unexpected net demand: %', actual;
  END IF;
END $$;
