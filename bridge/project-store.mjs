import { readFile } from 'node:fs/promises';
import path from 'node:path';
import { capacityColumns } from './project-capacity.mjs';
import { designerSql } from './design-db.mjs';

export const jobId = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;

// Only a base64 literal enters SQL. Cast and validate the decoded form in Postgres.
function payload(value) {
  const encoded = Buffer.from(JSON.stringify(value)).toString('base64');
  return `convert_from(decode('${encoded}', 'base64'), 'UTF8')::jsonb`;
}

export function projectStore(jobRoot, sql = designerSql) {
  return {
    async activeSession() {
      // The local collector samples the configured game every 30 seconds.
      // A standalone designer may have no collector or no recent sample.
      const present = await sql("SELECT to_regclass('public.partner_stock_heartbeat') IS NOT NULL");
      if (present !== 't') return '';
      return sql(`SELECT min(session_name) FROM public.partner_stock_heartbeat
        WHERE scope = 'storage' AND sampled_at BETWEEN now() - interval '2 minutes' AND now()
        HAVING count(DISTINCT session_name) = 1`);
    },

    async get(id) {
      const row = await sql(`SELECT to_jsonb(p) || jsonb_build_object('capacity', coalesce((
        SELECT jsonb_agg(jsonb_build_array(${capacityColumns.map(c => 'c.' + c + '::text').join(', ')}) ORDER BY c.work_center, c.item)
        FROM public.expansion_capacity c WHERE c.project_id = p.id
      ), '[]')) FROM public.expansion_projects p WHERE id = (${payload(id)} #>> '{}')`);
      return row ? JSON.parse(row) : null;
    },

    async jobs() {
      const rows = await sql(`SELECT json_build_object('id', id, 'status', status)
        FROM public.blueprint_jobs ORDER BY updated_at DESC NULLS LAST, id`);
      const jobs = [];
      for (const line of rows.split('\n').filter(Boolean)) {
        const job = JSON.parse(line);
        if (!jobId.test(job.id)) continue;
        try {
          const local = JSON.parse(await readFile(path.join(jobRoot, job.id, 'job.json'), 'utf8'));
          if (local.id === job.id) jobs.push({ ...job, title: String(local.title || job.id).slice(0, 200) });
        } catch (error) {
          if (error.code !== 'ENOENT' && !(error instanceof SyntaxError)) throw error;
        }
      }
      return jobs;
    },

    async save(project, create, capacity) {
      const columns = 'id, title, session_name, status, brief, sections, checks, utilities, job_ids';
      const mutation = create
        ? `INSERT INTO public.expansion_projects (${columns}) SELECT ${columns} FROM valid
           ON CONFLICT (id) DO NOTHING RETURNING id`
        : `UPDATE public.expansion_projects p SET title = v.title, session_name = v.session_name,
              status = v.status, brief = v.brief, sections = v.sections, checks = v.checks, utilities = v.utilities, job_ids = v.job_ids,
              revision = p.revision + 1, updated_at = clock_timestamp()
           FROM valid v WHERE p.id = v.id AND p.revision = v.revision RETURNING p.id`;
      // Both sheet mutations depend on winning the project revision. Their item
      // sets are disjoint, including when a user explicitly clears the sheet.
      const sheet = capacity === undefined ? '' : `, incoming AS (
          SELECT * FROM jsonb_populate_recordset(NULL::public.expansion_capacity, ${payload(capacity)})
        ), written AS (
          INSERT INTO public.expansion_capacity (project_id, ${capacityColumns.join(', ')})
          SELECT saved.id, ${capacityColumns.join(', ')} FROM saved CROSS JOIN incoming
          ON CONFLICT (project_id, item) DO UPDATE SET
            ${capacityColumns.filter(c => c !== 'item').map(c => c + ' = EXCLUDED.' + c).join(', ')}
        ), removed AS (
          DELETE FROM public.expansion_capacity c USING saved WHERE c.project_id = saved.id
          AND NOT EXISTS (SELECT FROM incoming i WHERE i.item = c.item)
        )`;
      return sql(`WITH input AS (
          SELECT * FROM jsonb_populate_record(NULL::public.expansion_projects, ${payload(project)})
        ), valid AS (
          SELECT * FROM input i WHERE NOT EXISTS (
            SELECT unnest(i.job_ids) EXCEPT SELECT id FROM public.blueprint_jobs
          )
        ), saved AS (${mutation})${sheet}
        SELECT CASE WHEN EXISTS (SELECT FROM saved) THEN 'saved'
                    WHEN NOT EXISTS (SELECT FROM valid) THEN 'invalid-jobs'
                    WHEN NOT ${create ? 'true' : 'false'} AND NOT EXISTS (
                      SELECT FROM public.expansion_projects WHERE id = (SELECT id FROM input)
                    ) THEN 'missing'
                    ELSE 'conflict' END`);
    },
  };
}
