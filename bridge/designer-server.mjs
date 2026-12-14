import { createServer } from "node:http";
import { randomUUID } from "node:crypto";
import { createReadStream } from "node:fs";
import {
  mkdir,
  open,
  readFile,
  readdir,
  rename,
  rm,
  writeFile,
} from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { spawn } from "node:child_process";
import { designTargets } from "./designer.mjs";
import { renderJobPage } from "./job-page.mjs";
import { designerSql, recordJob } from "./design-db.mjs";

import { projectStore } from "./project-store.mjs";
import { projectRoute } from "./project-editor.mjs";

const planner = fileURLToPath(new URL("../tools/planner/", import.meta.url));
const root = path.join(planner, "runs/designer");
const projects = projectStore(root);
const preset = path.join(planner, "requirements/hmf-2.json");
const hosts = new Set(["localhost:3031", "127.0.0.1:3031"]);
const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/;
const template = JSON.parse(await readFile(preset, "utf8"));
let active;
const esc = (value) =>
  String(value).replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const link = (id) => "http://localhost:3031/jobs/" + id + "/";
const stateFile = (id) => path.join(root, id, "job.json");
const load = async (id) => JSON.parse(await readFile(stateFile(id), "utf8"));

async function saveLocal(job) {
  await writeFile(stateFile(job.id) + ".tmp", JSON.stringify(job));
  await rename(stateFile(job.id) + ".tmp", stateFile(job.id));
}

async function save(job) {
  await saveLocal(job);
  await recordJob({
    ...job,
    detail:
      job.detail === job.title ? job.title : job.title + " · " + job.detail,
  });
}

async function verdict(dir) {
  const summary = await readFile(path.join(dir, "summary.md"), "utf8");
  const final = summary.match(/Final gates: (\{.*\})\s*$/);
  const gates = final && JSON.parse(final[1]);
  const passed =
    gates &&
    ["G1", "G2", "G3", "G4"].every((prefix) =>
      Object.entries(gates).some(
        ([key, value]) => key.startsWith(prefix) && value.pass === true,
      ),
    );
  const warnings = Object.values(gates || {}).reduce(
    (n, g) => n + (g.warnings || 0),
    0,
  );
  return {
    status: passed ? "ready" : "needs review",
    detail: passed
      ? "Passed offline planning, layout, drawing and blueprint checks." +
        (warnings
          ? " See the " +
            warnings +
            " verification warning(s) before placement."
          : "")
      : "Inspect the final verification gates before placement.",
  };
}

async function run(job) {
  const dir = path.dirname(stateFile(job.id));
  try {
    const log = await open(path.join(dir, "worker.log"), "a");
    try {
      const child = spawn(
        process.execPath,
        [
          "ipp.mjs",
          "--req",
          path.join(dir, "request.json"),
          "--gen",
          "codex",
          "--judge",
          "codex",
          "--rounds",
          "1",
          "--out",
          dir,
        ],
        {
          cwd: planner,
          stdio: ["ignore", log.fd, log.fd],
        },
      );
      const code = await new Promise((resolve, reject) => {
        child.once("error", reject);
        child.once("close", resolve);
      });
      if (code !== 0)
        throw new Error(
          "Designer exited early. See worker.log in the local run folder.",
        );
    } finally {
      await log.close();
    }
    Object.assign(job, await verdict(dir));
  } catch (err) {
    job.status = "failed";
    job.detail = err.message;
  }
  try {
    await save(job);
  } finally {
    active = undefined;
  }
}

const html = (title, body) =>
  '<!doctype html><html lang="en"><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>' +
  esc(title) +
  '</title><style>body{max-width:56rem;margin:8vh auto;padding:0 1.3rem;background:#14191d;color:#eee;font:17px/1.6 system-ui}a{color:#ffbb68}button{padding:.7em 1em;font:inherit;cursor:pointer}h1{line-height:1.2}li{overflow-wrap:anywhere}</style><main><a href="http://localhost:3030/d/blueprint-designer">Grafana · Blueprint Designer</a><h1>' +
  esc(title) +
  "</h1>" +
  body +
  "</main></html>";
const designerSizes = new Map([["mk1", 32], ["mk2", 40], ["mk3", 48]]);
const validProjectId = (id) => id.length <= 80 && /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(id);

function home(project) {
  const selected = project ? "mk2" : template.designer;
  const context = project
    ? `<p>Expansion project: <strong>${esc(project.title)}</strong> (<code>${esc(project.id)}</code>)</p>`
    : "";
  if (project && project.job_ids.length >= 64) {
    return html("Blueprint Designer", context + "<p>This project already has 64 linked jobs.</p>");
  }
  const hidden = project
    ? `<input type="hidden" name="project" value="${esc(project.id)}"><input type="hidden" name="revision" value="${esc(project.revision)}">`
    : "";
  const options = Array.from(designerSizes, ([key, size]) =>
    `<option value="${key}"${key === selected ? " selected" : ""}>Mk.${key.slice(2)} (${size} m cube)</option>`
  ).join("");
  return html("Blueprint Designer", context +
    '<p>Generate a factory layout, CAD drawings and tiled blueprints with one Codex design and review round.</p>' +
    '<form method="post" action="/jobs">' + hidden + '<label>Output item <select name="target">' +
    designTargets.map((t) => "<option>" + esc(t) + "</option>").join("") +
    '</select></label> <label>Items/min <input name="rate" type="number" step="any" min=".1" max="120" value="2" required></label> ' +
    '<label>Blueprint Designer <select name="designer">' + options +
    '</select></label> <button>Start design</button></form>');
}

async function registerProjectJob(job, revision) {
  const payload = Buffer.from(JSON.stringify({
    project: job.expansionProject, revision, id: job.id, source: job.source, title: job.title,
  })).toString("base64");
  // One statement commits the link, revision and job row together. A racing editor
  // or job must match the current revision after PostgreSQL acquires the row lock.
  return designerSql(`
    WITH input AS (
      SELECT * FROM jsonb_to_record(convert_from(decode('${payload}', 'base64'), 'UTF8')::jsonb)
        AS i(project text, revision integer, id text, source text, title text)
    ), linked AS (
      UPDATE public.expansion_projects p
      SET job_ids = array_append(p.job_ids, i.id), revision = p.revision + 1,
          updated_at = clock_timestamp()
      FROM input i WHERE p.id = i.project AND p.revision = i.revision AND cardinality(p.job_ids) < 64
      RETURNING p.id
    ), registered AS (
      INSERT INTO public.blueprint_jobs (id, source, status, detail)
      SELECT i.id, i.source, 'running', i.title FROM input i CROSS JOIN linked
      RETURNING id
    )
    SELECT CASE WHEN EXISTS (SELECT FROM registered) THEN 'started'
      WHEN NOT EXISTS (SELECT FROM public.expansion_projects WHERE id = (SELECT project FROM input)) THEN 'missing'
      ELSE 'conflict' END`);
}

async function artifacts(dir, prefix = "") {
  const files = [];
  for (const item of await readdir(path.join(dir, prefix), {
    withFileTypes: true,
  })) {
    const name = path.posix.join(prefix, item.name);
    if (item.name.startsWith(".") || name === "job.json.tmp") continue;
    if (item.isDirectory()) files.push(...(await artifacts(dir, name)));
    else if (item.isFile()) files.push(name);
  }
  return files.sort((a, b) => a.localeCompare(b, "en", { numeric: true }));
}
async function excerpt(dir, name) {
  const file = await open(path.join(dir, name), "r");
  try {
    const buf = Buffer.alloc(8193);
    const { bytesRead } = await file.read(buf, 0, buf.length, 0);
    const text = buf.toString("utf8", 0, Math.min(bytesRead, 8192));
    if (bytesRead === buf.length) return text + "\n…";
    if (name.endsWith(".json")) {
      try {
        return JSON.stringify(JSON.parse(text), null, 2);
      } catch {
        /* File is being written */
      }
    }
    return text;
  } finally {
    await file.close();
  }
}
const contentTypes = {
  ".dxf": "application/dxf",
  ".html": "text/html; charset=utf-8",
  ".svg": "image/svg+xml",
  ".json": "application/json",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
  ".gif": "image/gif",
  ".pdf": "application/pdf",
  ".obj": "text/plain",
  ".mtl": "text/plain",
  ".txt": "text/plain; charset=utf-8",
  ".md": "text/plain; charset=utf-8",
  ".log": "text/plain; charset=utf-8",
};
function archiveFiles(res, dir, files, filename) {
  res.writeHead(200, {
    "Content-Type": "application/gzip",
    "Content-Disposition": 'attachment; filename="' + filename + '"',
  });
  const proc = spawn(
    "tar",
    ["-czf", "-", "--null", "--verbatim-files-from", "-T", "-"],
    { cwd: dir, stdio: ["pipe", "pipe", "ignore"] },
  );
  proc.stdin.on("error", () => {});
  proc.stdin.end(files.join("\0") + "\0");
  proc.stdout.pipe(res, { end: false });
  proc.on("error", () => res.destroy());
  proc.on("close", (code) => (code === 0 ? res.end() : res.destroy()));
  res.on("close", () => proc.kill());
}
function send(res, status, type, body) {
  res.writeHead(status, {
    "Content-Type": type,
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-store",
  });
  res.end(body);
}
const json = (res, status, message) =>
  send(res, status, "application/json", JSON.stringify({ message }));
async function route(req, res) {
  if (!hosts.has(req.headers.host)) return json(res, 403, "Invalid host.");
  const url = new URL(req.url, "http://localhost");
  if (url.pathname.startsWith("/projects/")) {
    return projectRoute(req, res, url, projects);
  }
  if (req.method === "POST" && url.pathname === "/jobs") {
    const browser = req.headers.origin === "http://" + req.headers.host;
    if (req.headers.origin && !browser)
      return json(res, 403, "Unexpected origin.");
    if (!browser && req.headers["content-type"] !== "application/json")
      return json(res, 403, "Open the designer to submit.");
    let body = "";
    for await (const chunk of req) {
      body += chunk;
      if (body.length > 512) return json(res, 413, "Request too large.");
    }
    let input;
    try {
      input = browser
        ? Object.fromEntries(new URLSearchParams(body))
        : JSON.parse(body);
    } catch {
      return json(res, 400, "Invalid request.");
    }
    if (!input || typeof input !== "object")
      return json(res, 400, "Invalid request.");
    const source = browser ? "grafana" : input.source;
    if (!["grafana", "discord", "game", "validation"].includes(source))
      return json(res, 400, "Unknown request source.");
    const target = designTargets.find(
      (t) =>
        t.toLowerCase() ===
        String(input.target ?? template.target).toLowerCase(),
    );
    const rate = Number(input.rate ?? template.ratePerMin);
    if (!target)
      return json(
        res,
        400,
        "Choose an output item: " + designTargets.join(", "),
      );
    if (!Number.isFinite(rate) || rate < 0.1 || rate > 120)
      return json(res, 400, "Choose a rate between 0.1 and 120 items/min.");
    const project = browser ? input.project : undefined;
    const revision = Number(input.revision);
    if (project !== undefined && !validProjectId(project))
      return json(res, 400, "Invalid expansion project.");
    if (project && (!/^[1-9]\d{0,9}$/.test(input.revision ?? "") || revision > 2147483647))
      return json(res, 400, "Reload the project form to get its current revision.");
    const designer = browser ? input.designer ?? (project ? "mk2" : template.designer) : template.designer;
    if (!designerSizes.has(designer)) return json(res, 400, "Choose Mk.1, Mk.2 or Mk.3.");

    if (active) return json(res, 409, "Design already running: " + active);
    const id = randomUUID();
    active = id;
    const title = target + " · " + rate + "/min · Mk." + designer.slice(2);
    const job = { id, source, title, status: "running", detail: title };
    if (project) job.expansionProject = project;
    const dir = path.dirname(stateFile(id));
    let created = false;
    try {
      await mkdir(dir);
      created = true;
      const request = {
        ...template,
        project: target,
        ...(project ? { expansionProject: project } : {}),
        target,
        ratePerMin: rate,
        designer,
        must: [
          ...template.must.filter((constraint) => !constraint.startsWith("Each tile blueprint fits the ")),
          `Each tile blueprint fits the Mk${designer.slice(2)} Blueprint Designer (${designerSizes.get(designer)} m cube)`,
        ],
        site: "Flat industrial site with belted raw inputs at grade and finished products shipped from the south wall.",
      };
      await writeFile(path.join(dir, "request.json"), JSON.stringify(request, null, 2));
      if (project) {
        await saveLocal(job);
        const outcome = await registerProjectJob(job, revision);
        if (outcome !== "started") {
          await rm(dir, { recursive: true });
          active = undefined;
          return outcome === "missing"
            ? json(res, 404, "Unknown expansion project.")
            : json(res, 409, "The project changed or already has 64 jobs. Reload its designer form.");
        }
      } else {
        await save(job);
      }
    } catch (err) {
      try {
        if (created) {
          // Even if a database acknowledgment was lost, recovery must never
          // advertise work that we did not launch.
          await saveLocal({ ...job, status: "failed", detail: "Design could not start." });
          const recorded = await designerSql(`UPDATE public.blueprint_jobs SET status='failed', detail='Design could not start.',
            updated_at=now() WHERE id='${id}' RETURNING id`);
          if (!recorded) await rm(dir, { recursive: true, force: true });
        }
      } finally {
        active = undefined;
      }
      throw err;
    }
    run(job).catch((err) =>
      console.error("Recording design outcome:", err.message),
    );
    if (browser) {
      res.writeHead(303, { Location: link(id) });
      return res.end();
    }
    return json(res, 202, "Design started: " + id + " · " + link(id));
  }
  if (req.method !== "GET") return json(res, 405, "Unsupported method.");
  if (url.pathname === "/preview.css" || url.pathname === "/preview.js") {
    const asset = new URL("../tools/job-viewer/web" + url.pathname, import.meta.url);
    return send(res, 200, url.pathname.endsWith(".css") ? "text/css" : "text/javascript", await readFile(asset));
  }
  if (url.pathname === "/") {
    const id = url.searchParams.get("project");
    if (id !== null && !validProjectId(id)) return json(res, 400, "Invalid expansion project.");
    const project = id ? await projects.get(id) : null;
    if (id && !project) return json(res, 404, "Unknown expansion project.");
    return send(res, 200, "text/html; charset=utf-8", home(project));
  }
  const [, prefix, id, ...rest] = decodeURIComponent(url.pathname).split("/");
  if (prefix !== "jobs" || !uuid.test(id))
    return json(res, 404, "Unknown design.");
  const job = await load(id);
  const relative = rest.join("/");
  if (relative === "status")
    return json(res, 200, job.status + " · " + job.detail + " · " + link(id));
  const dir = path.dirname(stateFile(id));
  const files = await artifacts(dir);
  if (!relative) {
    if (!url.pathname.endsWith("/")) {
      res.writeHead(308, { Location: url.pathname + "/" });
      return res.end();
    }
    const previews = {};
    for (const name of files.filter((f) =>
      /(^|\/)(spec\.json|review\.json|summary\.md|request\.json|gates\.json)$/.test(
        f,
      ),
    )) {
      previews[name] = await excerpt(dir, name);
    }
    return send(
      res,
      200,
      "text/html; charset=utf-8",
      renderJobPage(job, files, previews),
    );
  }
  if (job.status !== "running" && relative === "artifacts.tar.gz") {
    return archiveFiles(res, dir, files, "design-" + id + ".tar.gz");
  }
  if (job.status !== "running" && relative === "blueprints.tar.gz") {
    const blueprints = files.filter((f) => f.includes("/blueprints/"));
    if (!blueprints.some((f) => f.endsWith(".sbp")))
      return json(res, 404, "Blueprints unavailable.");
    return archiveFiles(res, dir, blueprints, "blueprints-" + id + ".tar.gz");
  }
  if (!files.includes(relative)) return json(res, 404, "Unknown artifact.");
  const headers = {
    "Content-Type":
      contentTypes[path.extname(relative).toLowerCase()] ??
      "application/octet-stream",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy":
      "sandbox; default-src 'none'; img-src 'self' data: http://localhost:3031 http://127.0.0.1:3031; style-src 'unsafe-inline'",
    "Cache-Control":
      job.status === "running" ? "no-store" : "private, max-age=60",
  };
  if (url.searchParams.has("download"))
    headers["Content-Disposition"] =
      "attachment; filename*=UTF-8''" +
      encodeURIComponent(path.basename(relative)).replace(/'/g, "%27");
  res.writeHead(200, headers);
  createReadStream(path.join(dir, relative))
    .on("error", () => res.destroy())
    .pipe(res);
}
await mkdir(root, { recursive: true });
let startup;
const server = createServer((req, res) =>
  startup.then(()=>route(req, res)).catch((err) => {
    if (err.code !== "ENOENT") console.error(err.message);
    json(
      res,
      err.code === "ENOENT" ? 404 : 500,
      err.code === "ENOENT"
        ? "Unknown design."
        : "Designer service unavailable.",
    );
  }),
);
async function recover() {
  for (const id of await readdir(root)) {
    if (!uuid.test(id)) continue;
    try {
      const job = await load(id);
      if (["running","ready","needs review"].includes(job.status)) {
        try {
          Object.assign(job, await verdict(path.dirname(stateFile(id))));
        } catch {
          Object.assign(job, {
            status: "interrupted",
            detail: "Service restarted before completion.",
          });
        }
      }
      await save(job);
    } catch (err) {
      if (err.code !== "ENOENT")
        console.error("Recovering design:", err.message);
    }
  }
}
server.listen(3031, "127.0.0.1", () => { startup = recover(); });
