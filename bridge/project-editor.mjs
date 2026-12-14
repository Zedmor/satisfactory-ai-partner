import { randomUUID } from 'node:crypto';
import { capacityCsv, csvBytes, parseCapacity } from './project-capacity.mjs';
import { jobId } from './project-store.mjs';

const sections = {
  output: 'Output targets and production rates',
  site: 'Site, footprint and access',
  inputs: 'Input supply and extraction rates',
  machines: 'Machines, recipes and clock speeds',
  power: 'Power demand and grid headroom',
  water: 'Water supply, head lift and pipe routing',
  logistics: 'Belts, trains and delivery routes',
  materials: 'Build materials and stock on hand',
  blueprints: 'Blueprint placement and assembly notes',
  construction: 'Construction sequence and milestone progress',
  commissioning: 'Commissioning checks and acceptance criteria',
};
const utilities = {
  process_mw: 'Additional processing peak (MW)',
  auxiliary_mw: 'Additional pumps, extraction and transport load (MW)',
  generation_mw: 'Additional dependable generation (MW)',
  reserve_pct: 'Target reserve above projected peak (%)',
  existing_peak_mw: 'Receiving grid peak load (MW)',
  existing_generation_mw: 'Receiving grid dependable generation (MW)',
  water_gross: 'Gross water demand (m³/min)',
  water_return: 'Reusable water return (m³/min)',
  water_supply: 'Reserved fresh water (m³/min)',
};
const statuses = ['Draft', 'Design', 'Construction', 'Commissioning', 'Complete'];
const projectId = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const validId = id => id.length <= 80 && projectId.test(id);
const sectionKeys = Object.keys(sections);
const dashboard = 'http://localhost:3030/d/partner-expansion-project';
const projectUrl = id => dashboard + '?var-project=' + encodeURIComponent(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[c]);
const invalidText = /[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/;

const style = `
:root{color-scheme:dark;background:#14191d;color:#e8eff0;font:100%/1.55 system-ui,sans-serif}
*{box-sizing:border-box}main{width:min(62rem,94%);margin:2rem auto 5rem}h1,h2{line-height:1.2}
h1{font-size:clamp(1.8rem,5vw,3rem)}h2{margin-top:2rem}a{color:#ffc982}
label,legend{font-weight:600}label{display:block}input,textarea,select,button{font:inherit}
input:not([type=checkbox]),textarea,select{width:100%;margin:.35rem 0 1rem;padding:.55rem .7rem;background:#18232a;
color:inherit;border:1px solid #77878f;border-radius:.3rem}textarea{resize:vertical}input[type=checkbox]{accent-color:#ffc982}
button{background:#ffc982;color:#192128;padding:.6rem 1.2rem;border:0;border-radius:.3rem;cursor:pointer;font-weight:700}
:focus-visible{outline:3px solid #8ddce7;outline-offset:3px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,22rem),1fr));gap:1rem}
fieldset,details{border:1px solid #54636b;padding:1rem;min-width:0;margin:.7rem 0}
section>p,small{color:#c1d1d4}.job{display:flex;gap:.4rem 1rem;align-items:baseline;flex-wrap:wrap}.job a{overflow-wrap:anywhere}
[role=alert]{background:#402c23;border-left:4px solid #ffc982;padding:1rem}summary{cursor:pointer;font-weight:650}
`;

function form(res, code, p, jobs, create, errors = []) {
  const nonce = randomUUID();
  const heading = create ? 'New expansion project' : 'Edit expansion project';
  const action = create ? '/projects/new' : '/projects/' + p.id + '/edit';
  const field = (label, name, limit, required = false) =>
    `<label>${label}<input name="${name}" value="${esc(p[name])}" maxlength="${limit}" ${name === 'session_name' ? 'placeholder="e.g. test"' : ''} ${required ? 'required' : ''}></label>`;
  const unavailable = p.job_ids.filter(id => !jobs.some(job => job.id === id));
  const choices = jobs.map(job => `<div class="job"><label><input type="checkbox" name="job_ids" value="${esc(job.id)}"
    ${p.job_ids.includes(job.id) ? 'checked' : ''}> ${esc(job.title)} · ${esc(job.status)}</label>
    <a href="/jobs/${esc(job.id)}/" target="_blank" rel="noopener">Open job ${esc(job.id)}</a></div>`);
  for (const id of unavailable) choices.push(`<label><input type="checkbox" name="job_ids" value="${esc(id)}" checked> Unavailable job ${esc(id)} · uncheck to remove</label>`);
  const csv = p.csv ?? capacityCsv(p.capacity);
  res.writeHead(code, {
    'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store',
    'X-Content-Type-Options': 'nosniff',
    'Content-Security-Policy': `default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-${nonce}'; form-action 'self' http://localhost:3030; base-uri 'none'; frame-ancestors 'none'`,
  });
  res.end(`<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${heading}</title><style>${style}</style></head><body><main>
<a href="${create ? dashboard : projectUrl(p.id)}">Back to project dashboard</a>
<h1>${heading}</h1>${errors.length ? `<div role="alert"><strong>Project could not be saved</strong><ul>${errors.map(e => '<li>' + esc(e) + '</li>').join('')}</ul>
${code === 409 && !create ? `<a target="_blank" rel="noopener" href="${action}">Open the latest revision in a new tab</a> and merge your changes. Your submitted text is below.` : ''}</div>` : ''}
<form method="post" action="${action}">
${create ? field('Project ID (lowercase slug or UUID)', 'id', 80, true) : `<p>Project <code>${esc(p.id)}</code> · Revision ${esc(p.revision)}</p><input type="hidden" name="revision" value="${esc(p.revision)}">`}
${field('Project title', 'title', 160, true)}
<div class="grid">${field('Save session', 'session_name', 160)}
<label>Lifecycle status<select name="status">${statuses.map(s => `<option${s === p.status ? ' selected' : ''}>${s}</option>`).join('')}</select></label></div>
<label>Project brief<textarea name="brief" maxlength="4000" rows="3">${esc(p.brief)}</textarea></label>
<h2>Project plan</h2><p>Save work in progress at any stage. Mark a section verified after checking it in the factory.</p>
<div class="grid">${sectionKeys.map(key => `<fieldset><legend>${sections[key]}</legend>
<label for="section-${key}">Plan notes</label><textarea id="section-${key}" name="${key}" rows="4" maxlength="4000">${esc(p.sections[key])}</textarea>
<label><input type="checkbox" name="verified" value="${key}" ${p.checks[key] === true ? 'checked' : ''}> Verified<span aria-label="section"> · ${esc(key)}</span></label></fieldset>`).join('')}</div>
<h2>Utility budget</h2><p>Leave unknown quantities blank. Enter zero when you have confirmed there is no load, supply or return.</p>
<div class="grid">${Object.entries(utilities).map(([key, label]) => `<label>${label}<input type="number" step="any" min="0" name="${key}" value="${esc(p.utilities[key])}"></label>`).join('')}</div>
<h2>Blueprint jobs</h2><fieldset><legend>Attach existing jobs</legend>${choices.join('') || '<p>No local blueprint jobs are available.</p>'}</fieldset>
<details ${p.replace ? 'open' : ''}><summary>Capacity sheet</summary>
<p>Edit the rows below or load a local CSV. Both the displayed header and the Phase 4 file are supported.
The ledger stores the 12 displayed columns. Use a header without rows to clear the sheet.</p>
<label>Load CSV file<input type="file" id="csv-file" accept=".csv,text/csv"></label>
<label>Capacity rows (CSV)<textarea name="csv" id="csv" rows="10" spellcheck="false">${esc(csv)}</textarea></label>
<label><input type="checkbox" name="replace" value="yes" ${p.replace ? 'checked' : ''}> Replace capacity sheet on save</label>
<p role="status" id="file-status"></p></details><button type="submit">Save project</button></form></main>
<script nonce="${nonce}">const file=document.querySelector('#csv-file'), submit=document.querySelector('button[type=submit]'), statusLine=document.querySelector('#file-status');
file.onchange=async()=>{const selected=file.files[0];if(!selected)return;submit.disabled=true;file.disabled=true;
try{if(selected.size>${csvBytes})throw Error('Choose a CSV of at most 256 KiB.');document.querySelector('#csv').value=await selected.text();
statusLine.textContent='CSV loaded. Review the rows and select Replace capacity sheet to save them.';}catch(e){statusLine.textContent=e.message;}
finally{submit.disabled=false;file.disabled=false;}};</script></body></html>`);
}

function message(res, code, body, headers = {}) {
  res.writeHead(code, { 'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'no-store', ...headers });
  res.end(body);
}

function submitted(params, id, create) {
  const errors = [];
  const get = name => params.get(name) ?? '';
  const selected = params.getAll('verified');
  const p = {
    id: create ? get('id') : id, revision: get('revision'), title: get('title').trim(),
    session_name: get('session_name').trim(), brief: get('brief'), status: get('status'),
    sections: Object.fromEntries(sectionKeys.map(k => [k, get(k)])),
    checks: Object.fromEntries(selected.filter(k => sectionKeys.includes(k)).map(k => [k, true])),
    job_ids: params.getAll('job_ids'), replace: get('replace') === 'yes', csv: get('csv'),
  };
  p.utilities = {};
  for (const [key, label] of Object.entries(utilities)) {
    const raw = get(key).trim();
    if (!raw) continue;
    const number = Number(raw);
    if (raw.length > 64 || !/^(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(raw) ||
        !Number.isFinite(number) || (number === 0 && /[1-9]/.test(raw.split(/e/i)[0]))) {
      errors.push(label + ' must be a finite, nonnegative number.');
      p.utilities[key] = raw;
    } else {
      p.utilities[key] = number;
    }
  }
  const { water_gross, water_return } = p.utilities;
  if (typeof water_return === 'number' && typeof water_gross === 'number' && water_return > water_gross) {
    errors.push('Reusable water return must be at or below gross demand.');
  }
  const allowed = new Set([...sectionKeys, 'title', 'session_name', 'brief', 'status', 'verified',
    'job_ids', 'csv', 'replace', ...Object.keys(utilities), create ? 'id' : 'revision']);
  const seen = new Set();
  for (const [key, value] of params) {
    if (!allowed.has(key) || invalidText.test(value) || (seen.has(key) && !['job_ids', 'verified'].includes(key))) {
      errors.push('The form contains an unknown, repeated or invalid field.');
      break;
    }
    seen.add(key);
  }
  if (!validId(p.id)) errors.push('Use an ID of up to 80 lowercase letters and digits separated by single hyphens.');
  if (!create && (!/^[1-9]\d{0,9}$/.test(p.revision) || Number(p.revision) > 2147483647)) errors.push('Reload the edit page to obtain a valid revision.');
  if (!p.title || p.title.length > 160 || p.session_name.length > 160) errors.push('Enter a title and limit title and session to 160 characters each.');
  if (!statuses.includes(p.status)) errors.push('Choose a listed lifecycle status.');
  if (p.brief.length > 4000 || Object.values(p.sections).some(s => s.length > 4000)) errors.push('Limit the brief and each plan section to 4,000 characters.');
  if (selected.some(k => !sectionKeys.includes(k)) || new Set(selected).size !== selected.length) errors.push('Choose each verified section only once.');
  if (params.has('replace') && !p.replace) errors.push('Invalid capacity replacement option.');
  if (p.job_ids.length > 64 || p.job_ids.some(id => !jobId.test(id)) || new Set(p.job_ids).size !== p.job_ids.length) errors.push('Choose up to 64 distinct blueprint jobs.');
  return { p, errors };
}

// The designer server validates the loopback Host before dispatching here.
export async function projectRoute(req, res, url, store) {
  const create = url.pathname === '/projects/new';
  const match = /^\/projects\/([a-z0-9-]{1,80})\/edit$/.exec(url.pathname);
  const id = match?.[1];
  if (!create && (!id || !validId(id))) return message(res, 404, 'Unknown project route.');
  if (!['GET', 'POST'].includes(req.method)) return message(res, 405, 'Use GET or POST.', { Allow: 'GET, POST' });
  if (req.method === 'GET') {
    const project = create ? {
      id: randomUUID(), title: '', session_name: (url.searchParams.get('var-session') ?? url.searchParams.get('session') ?? await store.activeSession()).slice(0, 160),
      status: 'Draft', brief: '', sections: {}, checks: {}, utilities: {}, job_ids: [],
    } : await store.get(id);
    if (!project) return message(res, 404, 'Project not found.');
    return form(res, 200, project, await store.jobs(), create);
  }
  if (req.headers.origin !== 'http://' + req.headers.host) return message(res, 403, 'Open the local project editor to save.');
  if (!/^application\/x-www-form-urlencoded(?:\s*;\s*charset=utf-8)?$/i.test(req.headers['content-type'] || '')) {
    return message(res, 415, 'Submit the URL-encoded project form.');
  }
  const chunks = [];
  let bytes = 0;
  for await (const chunk of req.iterator({ destroyOnReturn: false })) {
    bytes += chunk.length;
    if (bytes > 2 * 1024 * 1024) {
      req.resume();
      return message(res, 413, 'Project form exceeds 2 MiB.');
    }
    chunks.push(chunk);
  }
  const { p, errors } = submitted(new URLSearchParams(Buffer.concat(chunks).toString('utf8')), id, create);
  const jobs = await store.jobs();
  if (p.job_ids.some(id => !jobs.some(j => j.id === id))) errors.push('Remove unavailable jobs before saving.');
  let capacity;
  if (p.replace) {
    try { capacity = parseCapacity(p.csv); } catch (e) { errors.push(e.message); }
  }
  if (errors.length) return form(res, 422, p, jobs, create, errors);
  const { csv, replace, ...record } = p;
  record.revision = create ? 1 : Number(p.revision);
  const outcome = await store.save(record, create, capacity);
  if (outcome === 'missing') return message(res, 404, 'Project not found.');
  if (outcome === 'invalid-jobs') return form(res, 422, p, jobs, create, ['A selected blueprint job is no longer registered.']);
  if (outcome === 'conflict') return form(res, 409, p, jobs, create, [
    create ? 'This ID already exists. Choose another ID to create a separate project.' : 'Another edit has already been saved.',
  ]);
  if (outcome !== 'saved') throw new Error('Unexpected project save result.');
  res.writeHead(303, { Location: projectUrl(p.id), 'Cache-Control': 'no-store' });
  res.end();
}
