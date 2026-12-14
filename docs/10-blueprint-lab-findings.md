# 10. Blueprint lab: feasibility results (2026-12-08, on macOS)

Code: `tools/bp-lab/` (Node plus `@etothepii/satisfactory-file-parser` 4.1.2, and Python with matplotlib for previews). Pictures: `gallery/`.

## 1. Pulling community blueprints: works

- **SCIM** (satisfactory-calculator.com): each blueprint page links straight to `/en/blueprints/index/download/id/<id>/name/<name>` (.sbp) and `/download-cfg/...` (.sbpcfg). **No login** was needed. The index can be sorted by downloads, name or date.
- **satisfactoryblueprints.com**: the page links to `/blueprint/download/<uuid>`.
- This matches how Factory Archive imports from a link (scan the page for `.sbp` or download links, then fetch).
- Be polite: one request every ~1.5 s, a handful of files, for personal analysis only. Don't redistribute other people's blueprints. `downloads/` is gitignored.

Sample (7 blueprints): Early Modular Frame Factory (#2654), Computer 7.5/m (#2475), Coal power plant 2700 MW (#4047), Ultracompact Rubber/Plastic (#10013), SFS Foundry x3 (#10327), Steampunk Clock (#13081), Kabaneri HexaTunnel Entrance (#13093).

## 2. Parsing: easy and reliable

| Check | Result |
|---|---|
| Parse all 7 | ✅ 10–76 ms each, 83–4,930 objects |
| Contents available | building class, transform (position and quaternion), recipe (`mCurrentRecipe`), clock (`mPendingPotential`), Customizer data (`mCustomizationData`: swatch, colours, material), **sign text, icons and colours** (`mPrefabTextElementSaveData`, `mPrefabIconElementSaveData`, `mForegroundColor`/`mBackgroundColor`, `mEmissive`), belt, pipe and power components and their connections, header (designer size, item costs, recipe references) |
| Round-trip (parse, write, parse) | ✅ every `.sbp` came out the same size and re-parsed identical. The `.sbpcfg` bytes differ slightly but parse fine. |
| Designer size | Some community blueprints declare sizes far beyond Mk3 (e.g. 24×24×6 foundations), which confirms oversized blueprints are possible |

**Gotcha: save versions.** The sample spans **save versions 36, 46, 52 and 60** (1.0 to 1.2). The parser **doesn't convert between versions**. Objects cloned from a v60 blueprint into a v52 blueprint fail to write, because the property-tag format changed in v60 / UE 5.4+. Older-format templates (v36) do write fine inside a v52 core. What this means:
- Keep the template library **per save version**, or normalise it once by loading each template in the game and re-saving it in the Designer, so the game upgrades it to the current version.
- The builder-mod route (the game writes the blueprint) avoids this completely.

## 3. Generating a decorated blueprint: works as files, not yet tested in the game

`shell.mjs` wraps a working module, the SFS Foundry ×3 (32×16×9 m), in a generated shell. Pieces are **cloned from real community blueprints** (walls, window walls, gates, bands, foundations and signs from #4047; pilasters from the core's own painted beams). Each clone gets a new instance name and transform, the needed recipe references are added to the header, and the result is written and re-parsed.
- The kit vocabulary: per face (front, back, sides) and tier (lower, upper) a repeating pattern of `Concrete | Window_01 | Window_04 | Gate | Ficsit | open`; a band of `Orange | Concrete | Steel`; floor; pilasters; signs (title, subtitle, colours, port tags).
- The output **parses and re-parses**. It's **not yet placed in the game**. Snap offsets were estimated, not calibrated: wall pivot and thickness, sign mounting. Experiment 1 in [07](07-roadmap.md) plus a calibration pass is the next step.
- The item cost in the header is still the core's. Re-save in the Designer, or compute it from game data.

`render.py` makes a rough 3D preview (shaded boxes per class, translucent glazing, sign text drawn as labels; views: front-right isometric, front elevation, back-left isometric). It's good enough for humans and vision models to judge composition, colour and signage. It's **not** a real game render.

## 4. Generator → judge pipeline

`tools/bp-lab/pipeline/pipeline.mjs`: requirements (JSON) → **designer agent** fills in the kit JSON (a schema with fixed choices) → `shell.mjs` builds the blueprint → `render.py` → **independent judge agent** scores the image, build stats and kit (requirements, composition, colour, signage, practicality), lists issues and suggests changes in catalog terms → back to the designer → repeat for N rounds or until the score is 9 or more.

- The language model never writes coordinates. It only fills in kit parameters.
- Different model families for designer and judge, to avoid a model favouring its own work: **A**: Claude Opus 5.5 designs, Codex (GPT-6.2 Astra) judges. **B**: the reverse.
- Structured I/O: `claude -p --json-schema …` and `codex exec --output-schema … -i render.png`.

### Results (3 rounds each, the same requirements: a steel foundry module, repeated ×6 along a road)

| Run | Designer → judge | R1 | R2 | R3 | Best design |
|---|---|---|---|---|---|
| A | Opus 5.5 → GPT-6.2 Astra | 8.4 | 8.9 | **9.0** | "Dark Cap, Centred Glazing": steel band, open front for belts, orange-on-dark signs |
| B | GPT-6.2 Astra → Opus 5.5 | 6.0 | 6.7 | **6.8** | symmetric gate/glass front, but weak signage hierarchy and no pilasters |

- Both loops converge: every round improved on the judge's main complaint.
- The Opus-designed kits scored higher from the start, and Opus was the stricter judge: it flagged sign overlaps with pilasters, titles no bigger than port tags, and cryptic labels.
- What models are good at: picking a coherent style within a fixed vocabulary and reacting to concrete critique. What still needs code: geometry, snapping and collision rules.
- Pictures: `gallery/04-06`. Run folders (prompts, kits, judge JSON, renders) are in `tools/bp-lab/pipeline/run-*` (gitignored).

**Conclusion:** a "designer + independent judge + deterministic builder" loop works for looks. [11](11-industrial-planning-pipeline.md) extends it to whole multi-floor plants.
