-- Reference designs can stay linked for their drawings without purchasing their kit.
CREATE TABLE IF NOT EXISTS public.expansion_construction_basis (
    project_id text PRIMARY KEY REFERENCES public.expansion_projects(id) ON DELETE CASCADE,
    reference_jobs text[] NOT NULL DEFAULT '{}',
    field_materials jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(field_materials)='object')
);

CREATE OR REPLACE VIEW public.partner_construction_cost AS
WITH parts AS (
    SELECT p.id project_id, t.key item, t.value::numeric quantity
    FROM public.expansion_projects p
    LEFT JOIN public.expansion_construction_basis b ON b.project_id=p.id
    JOIN public.blueprint_jobs j ON j.id=ANY(p.job_ids)
      AND NOT (j.id=ANY(coalesce(b.reference_jobs,'{}'::text[])))
    CROSS JOIN LATERAL jsonb_each_text(j.construction_bom->'total') t
    UNION ALL
    SELECT b.project_id, t.key, t.value::numeric
    FROM public.expansion_construction_basis b CROSS JOIN LATERAL jsonb_each_text(b.field_materials) t
)
SELECT project_id,item,sum(quantity) AS required FROM parts GROUP BY project_id,item;

CREATE OR REPLACE VIEW public.partner_construction_stock AS
SELECT s.session_name,s.sampled_at,i.*
FROM public.partner_construction_inventory s
CROSS JOIN LATERAL jsonb_to_recordset(s.inventories) AS i(
    item text,item_class text,category text,location text,actor_id text,pocket text,
    qty numeric,x_m numeric,y_m numeric,z_m numeric)
WHERE s.sampled_at BETWEEN now()-interval '3 minutes' AND now();
