-- Game headings are clockwise from north. Increasing world Y is south.
CREATE OR REPLACE FUNCTION public.partner_compass(degrees numeric)
RETURNS text LANGUAGE sql IMMUTABLE STRICT AS $$
    SELECT (ARRAY['N','NE','E','SE','S','SW','W','NW'])[1 + mod(round(degrees / 45)::int, 8)]
           || ' ' || mod(round(degrees)::int, 360) || '°'
$$;

CREATE OR REPLACE VIEW public.partner_map_players AS
SELECT url, session_name, data->>'ID' AS player_id, data->>'Name' AS player_name,
       (data #>> '{location,x}')::numeric / 100 AS x_m,
       (data #>> '{location,y}')::numeric / 100 AS y_m,
       (data #>> '{location,z}')::numeric / 100 AS z_m,
       (data #>> '{location,rotation}')::numeric AS heading
FROM public.cache
WHERE metric = 'player' AND url NOT ILIKE '%fakeserver%'
  AND data->>'Online' = 'true' AND data->>'Dead' = 'false'
  AND data #>> '{location,x}' IS NOT NULL AND data #>> '{location,y}' IS NOT NULL;

CREATE OR REPLACE FUNCTION public.partner_item_directions(server_url text, save_name text, selected_item text, pioneer_id text)
RETURNS TABLE(kind text, building text, building_id text, x_m numeric, y_m numeric, z_m numeric,
              quantity numeric, rate numeric, capacity numeric, distance_m numeric, bearing text)
LANGUAGE sql STABLE AS $$
    WITH sites AS (
        SELECT s.kind, s.building, s.building_id, s.x_m, s.y_m, s.z_m,
               sum(s.quantity) AS quantity, sum(s.rate) AS rate, sum(s.capacity) AS capacity
        FROM public.partner_item_locations s
        WHERE s.url = server_url AND s.session_name = save_name AND s.item_class = selected_item
          AND (s.kind = 'Production' OR s.quantity > 0)
          AND s.x_m IS NOT NULL AND s.y_m IS NOT NULL
        GROUP BY s.kind, s.building, s.building_id, s.x_m, s.y_m, s.z_m
    )
    SELECT s.*, round(sqrt((s.x_m-p.x_m)^2 + (s.y_m-p.y_m)^2)),
           CASE WHEN abs(s.x_m-p.x_m) + abs(s.y_m-p.y_m) > 0.01 THEN
               public.partner_compass(mod(360 + degrees(atan2((s.x_m-p.x_m)::float8, (p.y_m-s.y_m)::float8))::numeric, 360))
           END
    FROM sites s
    LEFT JOIN public.partner_map_players p
      ON p.url = server_url AND p.session_name = save_name AND p.player_id = pioneer_id
$$;
