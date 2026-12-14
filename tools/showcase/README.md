# Factory Dispatch

This optional publisher runs on the game PC. Visitors can read the build feed, search the Foreman work orders, inspect the supply chain, browse warehouse coverage and explore the saved world in Three.js without connecting to the PC. The public operations pages use selected Grafana queries, with charts rendered in the browser.

## Explore the build

Select **Explore the timeline** on the home page or open `#timeline/handoff`. Each bar represents one reviewed save in chronological order. Its height shows the number of production machines. Scroll down the page with the production chart pinned above the story, swipe horizontally through the filmstrip, drag across the bars, focus the chart and use the arrow keys, or select a milestone by name. The address follows the selected save, so you can share a specific step such as `#timeline/aluminum`.

The numbers beside the machine and container counts show changes since the preceding save. The four hourly rates are estimates for selected products at that checkpoint. The product selection can change from one milestone to the next. Photo captions identify which world was photographed. **Save & mod list** opens that exact entry in the download archive.

The timeline uses the same reviewed records and galleries as the archive. A new approved save appears in both on the next successful publish.

## Build feed

Follow **Build feed → RSS** or subscribe to `/feed.xml` in a news reader. Each edition combines reviewed Discord reports and finished work orders. It shows the location, an illustration and a link to the job, and a 3D link. Work without a dedicated plan opens a saved factory view, such as the Circuit 8 coal generators or the south generator deck. A report within one hour of the same job's completion replaces that completion in the combined view. Both source tabs keep their own entries. The site names, plan aliases and covers in `sites.json` apply to both formats. The offline preview uses example.org for absolute feed links. Publishing uses the verified CloudFront domain by default. To use an existing HTTPS alias, set `public_host` to the exact hostname in the private `origin.json` after configuring the certificate, CloudFront alias and DNS. Keep `domain` as the original distribution hostname to preserve RSS identifiers. The publisher checks that the alias belongs to the distribution before uploading.

A report can have its own drawings. In `illustrations.json`, map the local report key to a list of triples containing the site key, the approved image filename without extension and a short public caption. Use `o2b` for the east polymer works within the oil collection. Each site gets its own map link and feed filter. The browser and RSS link to the individual report within its work order. Reports without an entry use the job cover. A missing image stops the export before publication.

For a milestone with several views, set `gallery` in its `saves.json` entry to a reviewed key in `illustrations.json`. The saved world's own photograph leads the carousel. The second image is always a plan and elevation derived from the checkpoint. Other approved views follow in the listed order. Use only imagery applicable to that checkpoint.

For a new save, add its centre and width in metres to `VIEWS` in `milestone_cad.py`. From the repository root run `tools/planner/.venv/bin/python -I tools/showcase/milestone_cad.py "$state" SAVE_ID` with the planner and viewer dependencies installed. Inspect the DXF and PNG under `editions/cad` for framing and relevance. Positions come from the save. Equipment envelopes are approximate. Register the reviewed PNG as `/archive/cad/SAVE_ID.png` in `media.json` and place the exact bytes in `reviewed/SHA256.png` inside the private state directory. Only the approved illustration goes on the website. Set a project drawing for every site in `sites.json` under `cad` using `bank/stem`. The CAD button opens the matching checkpoint when available and otherwise uses the site drawing.

The home page loads the Inside Hamburg player from YouTube's privacy-enhanced domain only when someone selects **Watch the tour**. Closing the dialog removes the player.

## Space Elevator launch evidence

Four full orders mean the elevator is ready. To record the launch, keep separate private copies of the fully paid world and the first world saved after launch. Run `node tools/pilot/phase4-paid.mjs "$before" --after "$after"` from the repository root. The verifier checks the ledger, world, elevator, time order and the transition from Phase 3 targeting 4 to Phase 4 targeting 5.

Prepare both candidates with the privacy review procedure below. For the second one, pass the private pre-launch save as the fourth argument to `node tools/showcase/checkpoint.mjs "$after" launch "$review" "$before"`. This invokes the verifier and records the earlier world's embedded time as `phase4PaidAt`. Retain that field on the launch milestone only. The publisher requires exactly one reviewed, fully paid predecessor at that time. The two saves preserve the Phase 4 results. The live dashboard switches to the four Phase 5 orders and starts a separate delivery chart at zero. For subsequent Phase 5 checkpoints, omit the fourth argument. The scrubber reads the new paid amounts directly. If the elevator target changes before both saves are approved, the publisher retains the last valid edition.

## Phase 5 milestones

The publisher tracks all 17 Phase 5 orders. Add a reviewed public title and site in `jobs.json` for each new order in `tools/pilot/phase5_queue.py`. The catalog test checks coverage. Job notes stay local. A completed Phase 5 order and a nearby report have separate links.

The minute capture records the first delivery and 25%, 50%, 75% and 100% of each order, plus each of the five Tier 9 HUB purchases. A jump over several thresholds records every crossing. The timestamp is the first observation. Events are identified by order and threshold or schematic, so repeated samples do not create duplicate stories. The publisher reads only fixed public event names and numeric timestamps. The five-minute check batches new events into one edition, with an individual build feed entry and RSS link for each. If publication fails the next check retries.

The Milestones tab combines the saved history with Phase 5 events and completed work. The collector looks for a nearby autosave even when the story is already public. A download and its matching CAD join the timeline only after the identity scrub, file review and gallery approval described below. A reviewed field photo can predate the save. Label the photo date explicitly.

## Inputs and privacy

The home page shows the change in accepted Space Elevator parts over the hour before the snapshot. Select an order to open its production chain. Operations samples the Grafana ledger every five minutes over six hours. It accepts the most recent reading up to 90 seconds before each mark, leaves missing readings blank and stops at a counter reset or a change in orders. The **All saves** view uses the reviewed checkpoints and the current snapshot. Machine output and elevator deliveries are separate measurements.

* The WSL backend of the local job viewer supplies completion times, priority, dependencies and state. Only jobs in `jobs.json` appear. Their public titles and site keys come from that catalog. Keep operator notes, user names and free-form job submissions private.
* The [supply chain reader](../../scripts/factory-flow), Grafana warehouse queries and Prometheus provide the production lines, Space Elevator ledger, stock and hourly power data. The game and Grafana use the same local session.
* The viewer reads the local save extraction. The exporter drops custom signs, station names, the player, save filename and mod list. It draws relief textures from height samples and includes reviewed plan geometry. A plan is a design overlay. The saved buildings underneath it show actual construction.
* `media.json` and `plans.json` pin reviewed PNG and plan JSON bytes by SHA-256. Recheck the images for player names, chat, notifications and window borders before updating these digests. Re-encoded images and approved plans stay in a local cache, so unreviewed changes stay offline. The site does not distribute raw saves, game blueprints, external map tiles or private attachments.
* For archived field photographs outside the job viewer, place the reviewed PNG in the private state directory under `reviewed/<sha256>.png`. Add its digest to `media.json` with the key `/archive/<site>/<caption>.png`. The publisher checks the bytes before re-encoding. Keep original screenshots out of Git.
* Only reviewed illustrated Discord reports enter the digest. For a new public update, set `publicJob` to the reviewed job key in a local `bridge/site-report.mjs` report. Check the title and description for personal information, preview the two panels and use the normal authorized Discord publication workflow. The receipt records a hash of the approved text. The publisher checks the guild, channel, bot, receipt and text, omits the trailing links section and uses approved site illustrations. Leave `publicJob` absent for internal posts. The historical catalog in `reports.json` requires corresponding local receipts. There is no channel transcript or chat API. To withdraw a story, remove its catalog entry and receipt's `showcase` field, then publish again. Allow for browser and CDN caching.
* These catalogs describe one specific factory. Other installations should replace the entries, site names and cover selection with their own reviewed data. Keep the state directory, receipts and environment files outside version control.

## Install and operate

Start the local game monitoring, viewer and Foreman services. Install the Node dependencies under both `bridge` and `tools/viewer`. The publisher expects Python 3.12, Node, a local AWS profile and the bot configuration described in [bridge setup](../../bridge/README.md). Use an account with access to the designated distribution and bucket. The initial setup requires S3 bucket creation, CloudFront origin access control and distribution creation. AWS storage, requests and traffic may incur charges.

Run from the repository root.

```sh
state="$HOME/.local/state/factory-showcase"
mkdir -p -m 700 "$state"
uv venv --python 3.12 "$state/venv"
uv pip install --python "$state/venv/bin/python" -r tools/showcase/requirements.txt
"$state/venv/bin/python" tools/showcase/snapshot.py
"$state/venv/bin/python" -m http.server 18767 --bind 127.0.0.1 --directory "$state/preview"
```

Inspect the preview. Run these commands only when ready to publish to the internet.

```sh
"$state/venv/bin/python" tools/showcase/cloud.py setup
tools/showcase/publish.sh --release
tools/showcase/install-cron.sh
```

The dedicated S3 bucket in us-east-1 blocks public access. Its read policy targets the one CloudFront distribution. The HTTPS site accepts GET and HEAD. Only generated objects are uploaded. The publisher checks the origin and uploads the landing page last. If a required source is unavailable or stale during export, the previous snapshot stays online. The time label identifies the last edition. Open tabs need a reload for a newer edition.

Cron checks the **local** job board and approval lists every five minutes while WSL is running. Any completed work order in the approved catalog, a newly approved save or an illustrated public report triggers an edition. Withdrawals of approved saves or reports also trigger publication. Routine rate, stock and time changes do not. An unchanged check does not contact AWS. Use `tools/showcase/publish.sh --check` to check locally or `--release` to publish a reviewed site change. The event record advances only after successful publication.

If a release is already in progress, an overlapping run logs a skip and leaves the success timestamp untouched. Check `cron.log`, `success` and `origin.json` in the state directory. Remove the marked `factory-dispatch-events` line via `crontab -e` to stop updates. Taking down the public site also requires disabling the distribution. Preserve the origin record for cleanup of the distribution, its origin access control and the dedicated bucket.

Run `python -m unittest test_showcase` from this directory for offline privacy checks. For the end-to-end check, install Playwright and Chromium in the same environment and run `python smoke.py https://your-distribution.example`. It verifies both layouts, image previews, navigation, production inputs, stock, queue and map while checking for external requests.

## Sharing the source

The publisher gives the public scripts and styles content-based filenames next to the landing page so relative image URLs still resolve. Only a change to the file creates a new URL. It retains old versions of these code files for cached pages. The retirement rules for save downloads, images and plans still apply.

Review the staged tree for secrets, personal data, image metadata and private attachments before committing. Old commits may still contain author addresses. Run `scripts/share-bundle /path/outside/the/repository/factory.bundle` with Gitleaks installed to package the reviewed committed tree as a single independent Git root. Clone the bundle into a fresh directory to publish that history separately. The original development repository keeps its full private history.

## Milestone saves

The **Saves** page presents reviewed copies in play order. A build or report can point to the next available checkpoint within 24 hours. Its label preserves the delay. The Operations timeline uses the actual save header time and elevator payments, with the current telemetry reading shown separately.

Capture is optional. Put a private `capture.json` in the state directory with the absolute local `folder` holding one account’s saves, the exact `session` prefix, a `since` Unix time and a `baseline` object mapping each elevator item to its starting percentage. Run `tools/showcase/install-cron.sh` again. The marked capture job checks every minute for new completed jobs, reviewed report receipts and elevator quarter milestones. It retains the first stable autosave within 15 minutes of each event in `pending/`, deduplicated by SHA-256. This does not force a save. Missed rotations, a stopped PC or a paused game can leave a gap. Keep this directory private.

1. Inspect the session, custom signs, names, mod data and original file locally. From the repository root run `node tools/showcase/checkpoint.mjs INPUT.sav milestone-id PRIVATE_REVIEW_DIRECTORY`. The tool only handles the reviewed single-player schema. It clears connection options and identity data, marks the copy modified, checks the player records and verifies a strict parser round trip. Review all remaining content separately. Never upload pending files.
2. Extract the candidate and original with separate empty `SF_TAGS_DIR` directories. Compare equipment, lines, payments and inventories. Check mod requirements and the screenshot against the actual checkpoint. A parser check cannot guarantee a game load.
3. After review, store the derivative in `checkpoints/<id>.sav` under the private state directory. Add the metadata and reviewed narrative to `saves.json` and a verified `/archive/history/<id>.png` to the media catalog. Check the SHA-256 against the derivative, leave all save files out of Git and run the preview tests.
4. The event publisher publishes only exact approved bytes. Removing an approval removes that generated object at the next successful publish. Previously downloaded copies cannot be recalled. To stop capture, remove its marked crontab line and move the private configuration outside the state directory.

### Photographing a milestone

Use the game camera for the archive. Keep an untouched backup of the current session. Load an isolated historical copy with the freight worker paused, record the world coordinates and camera angles, then photograph the current world with the same lens and transform. Keep the map and drawings available for engineering detail. Set high graphics quality before starting the game. Live changes can trigger a large graphics allocation. Review each screenshot at full size before pinning it.

Use the `photo` field to identify the world shown. If the photograph comes from a different checkpoint, say so even if the building looks identical. The archive and build feed share the same picture. Each image opens in a gallery with arrow keys, swipe and Escape. The homepage comparison can also be expanded.

### Checkpoint throughput

Run `node tools/showcase/outputs.mjs PRIVATE_CHECKPOINT_DIRECTORY` after adding the reviewed save metadata. The command checks each approved digest and emits one record per checkpoint. Copy the four `output` pairs into the matching entry in `saves.json`. The list in the script selects items relevant to that milestone. An inactive item gives way to a producing line. Each rate is the sum of recipe output adjusted for machine clocks and recent productive time, projected over an hour. It includes parts consumed by other production lines. Operations uses the separate `paid` values for actual elevator deliveries.
