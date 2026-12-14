const entities = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
};
const escape = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => entities[c]);
const segment = (value) =>
  encodeURIComponent(value).replace(
    /[!'()*]/g,
    (c) => "%" + c.charCodeAt(0).toString(16).toUpperCase(),
  );

const css = `
:root{color-scheme:dark;--line:#39464d;--accent:#ffc479;background:#13191d;color:#edf2f2;font:100%/1.6 system-ui,sans-serif}
*{box-sizing:border-box}body{margin:0}main,nav{width:min(72rem,92%);margin:auto}
nav,.actions,.row{display:flex;align-items:center;gap:.6rem 1.2rem;flex-wrap:wrap}
nav{padding:1rem 0;border-bottom:1px solid var(--line);justify-content:space-between}
main{padding-bottom:4rem;overflow-wrap:anywhere}header{padding:2rem 0;border-bottom:1px solid var(--line)}
h1,h2{line-height:1.15}h1{font-size:clamp(2rem,5vw,3.6rem);margin:.5rem 0}h2{margin:2rem 0 1rem}
a{color:var(--accent);text-underline-offset:.2em}a:hover{text-decoration-thickness:2px}
:focus-visible{outline:3px solid #8ddce7;outline-offset:3px}
code,pre,.status{font-family:ui-monospace,monospace}.status{display:inline-block;color:#13191d;background:#a3d7bd;padding:.1rem .65rem;border-radius:1rem}
.running{background:#ffca7e}.failed{background:#ffa7a2}.meta,figcaption{color:#bfd0d5}
.actions a{padding:.4rem .8rem;border:1px solid var(--line);border-radius:.4rem}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,19rem),1fr));gap:1rem}
figure,details{background:#1d272d;border:1px solid var(--line);border-radius:.55rem;margin:0;min-width:0}
figure{overflow:hidden}img{display:block;width:100%;height:15rem;object-fit:contain;background:#101619}figcaption,summary,article{padding:.75rem 1rem}
summary{cursor:pointer;font-weight:600}details+details{margin-top:.5rem}article{border-top:1px solid var(--line)}pre{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.5;margin:0 0 .75rem}
ul{list-style:none;padding:0;margin:0}.row{padding:.55rem 1rem;border-top:1px solid var(--line);justify-content:space-between}
`;

function excerpt(path, value) {
  if (path.toLowerCase().endsWith(".json")) {
    try {
      return JSON.stringify(JSON.parse(value), null, 2);
    } catch {
      /* A short excerpt may end midway through a JSON value. */
    }
  }
  return value;
}

export function renderJobPage(job, files, previews = {}) {
  const base = "/jobs/" + segment(job.id) + "/";
  const url = (path) => base + path.split("/").map(segment).join("/");
  const paths = [...new Set(files)].sort((a, b) =>
    a.localeCompare(b, "en", { numeric: true }),
  );
  const folders = new Map();
  for (const path of paths) {
    const folder = path.slice(0, Math.max(0, path.lastIndexOf("/")));
    if (!folders.has(folder)) folders.set(folder, []);
    folders.get(folder).push(path);
  }
  const gallery = paths
    .filter((p) => /\.(png|svg|jpe?g|webp|gif)$/i.test(p))
    .map(
      (p) =>
        `<figure><a href="${url(p)}"><img loading="lazy" src="${url(p)}" alt="Open ${escape(p)}"></a><figcaption>${escape(p)}</figcaption></figure>`,
    )
    .join("");
  const documents = paths
    .filter((p) => Object.hasOwn(previews, p))
    .map(
      (p) =>
        `<details><summary>${escape(p)}</summary><article><pre>${escape(excerpt(p, previews[p]))}</pre><a href="${url(p)}">Open ${escape(p)}</a></article></details>`,
    )
    .join("");
  const tree = [...folders]
    .map(([folder, entries]) => {
      const rows = entries
        .map(
          (
            p,
          ) => `<li class="row"><a href="${url(p)}">${escape(p.split("/").at(-1))}</a>
      <a href="${url(p)}?download=1" download aria-label="Download ${escape(p)}">Download</a></li>`,
        )
        .join("");
      return `<details open><summary>${escape(folder || "Job root")} (${entries.length})</summary><ul>${rows}</ul></details>`;
    })
    .join("");
  const running = job.status === "running";
  const title = escape(job.title || "Design job");
  const dashboard =
    "http://localhost:3030/d/blueprint-designer/blueprint-designer";
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${title} · Blueprint Designer</title><style>${css}</style>
<link rel="icon" href="data:,"><link rel="stylesheet" href="/preview.css"><script defer src="/preview.js"></script></head>
<body><nav aria-label="Job navigation"><a href="${dashboard}">Grafana · Blueprint Designer</a><a href="#files">Browse files</a></nav>
<main><header><span class="status ${running ? "running" : job.status === "failed" ? "failed" : ""}">${escape(job.status)}</span>
<h1>${title}</h1><div class="meta">Job <code>${escape(job.id)}</code></div>
<p>${escape(job.detail)}</p><div class="actions">
${running ? `<a href="${base}">Refresh job</a>` : ""}
${running ? "" : `<a href="${base}artifacts.tar.gz" download>Download all artifacts</a>`}
${!running && paths.some((p) => /\.sbp$/i.test(p)) ? `<a href="${base}blueprints.tar.gz" download>Download blueprints</a>` : ""}
</div></header>
${gallery ? `<section><h2>Gallery</h2><div class="grid">${gallery}</div></section>` : ""}
${documents ? `<section><h2>Design documents</h2>${documents}</section>` : ""}
<section id="files"><h2>Generated files <small>(${paths.length})</small></h2>${tree || (running ? "<p>Waiting for the first artifact.</p>" : "<p>No artifacts were generated.</p>")}</section>
</main></body></html>`;
}
