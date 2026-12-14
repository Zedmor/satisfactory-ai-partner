-- FRM quantities are items or m³ according to the item class. Production
-- rate and capacity use the same unit per minute. Coordinates are world metres.
CREATE OR REPLACE VIEW public.partner_item_locations AS
WITH buildings AS (
    SELECT url, session_name, metric, data AS actor, data->>'Name' AS building
    FROM public.cache
    WHERE metric IN ('storageInv', 'truckStation', 'factory', 'extractor')
      AND url NOT ILIKE '%fakeserver%'

    UNION ALL

    SELECT url, session_name, metric, platform,
           concat_ws(' / ', data->>'Name', platform->>'Name') AS building
    FROM public.cache
    CROSS JOIN LATERAL jsonb_array_elements(nullif(data->'CargoInventory', 'null'::jsonb)) AS p(platform)
    WHERE metric = 'trainStation' AND url NOT ILIKE '%fakeserver%'
), item_lists AS (
    SELECT b.*, lists.kind, lists.entries
    FROM buildings AS b
    CROSS JOIN LATERAL (VALUES
        ('Storage', CASE WHEN metric IN ('storageInv', 'trainStation', 'truckStation')
                         THEN actor->'Inventory' END),
        ('Production', CASE WHEN metric IN ('factory', 'extractor')
                            THEN actor->'production' END),
        ('Machine input', CASE WHEN metric IN ('factory', 'extractor')
                               THEN actor->'InputInventory' END),
        ('Machine output', CASE WHEN metric = 'factory' THEN actor->'OutputInventory'
                                -- Extractors report the actual output buffer in the product.
                                WHEN metric = 'extractor' THEN
                                    coalesce(nullif(actor->'OutputInventory', 'null'::jsonb), actor->'production') END)
    ) AS lists(kind, entries)
)
SELECT url, session_name, item->>'Name' AS item_name, item->>'ClassName' AS item_class,
       kind, building, actor->>'ID' AS building_id,
       (actor #>> '{location,x}')::numeric * 0.01 AS x_m,
       (actor #>> '{location,y}')::numeric * 0.01 AS y_m,
       (actor #>> '{location,z}')::numeric * 0.01 AS z_m,
       CASE WHEN kind <> 'Production' THEN (item->>'Amount')::numeric END AS quantity,
       CASE WHEN kind = 'Production' THEN (item->>'CurrentProd')::numeric END AS rate,
       CASE WHEN kind = 'Production' THEN (item->>'MaxProd')::numeric END AS capacity
FROM item_lists
CROSS JOIN LATERAL jsonb_array_elements(nullif(entries, 'null'::jsonb)) AS items(item)
WHERE item->>'ClassName' NOT IN ('', 'Unassigned', 'Desc_Null');
