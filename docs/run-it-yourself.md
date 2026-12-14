# Run the AI factory tools

[Explore the published factory](https://satisfactory.zedmor.com/) · [How the AI plays](https://satisfactory.zedmor.com/#how) · [Download a checkpoint](https://satisfactory.zedmor.com/#saves/handoff)

You can reproduce the analysis with a copy of a save. The design tools also run offline once installed. Playing the game through a local agent is a separate integration that requires Windows, a matching mod and a bridge.

## First result in a terminal

On Linux or Ubuntu in WSL, install Git, Node.js 20+ and npm. Download the first checkpoint from the site, put the file in your Linux home directory and rename the copy to `handoff.sav`. These commands read it without opening Satisfactory. No model key, Discord login or AWS account is required.

```bash
git clone https://github.com/Zedmor/satisfactory-ai-partner.git
cd satisfactory-ai-partner
npm ci --prefix tools/bp-lab --no-audit --no-fund
git init -q references/ficsit-foreman
git -C references/ficsit-foreman fetch --depth 1 https://github.com/StuartMeeks/ficsit-foreman.git 21cf5a411664bd438e28e1ba00a2e06b5912e3a0
git -C references/ficsit-foreman checkout --detach FETCH_HEAD
mkdir -p tools/planner/runs/save
node tools/planner/save-info.mjs "$HOME/handoff.sav" --md tools/planner/runs/save/report.md
head -20 tools/planner/runs/save/report.md
```

For the first world, check for 69h 34m of play and save version 60. The pinned recipe data predates the game build, so confirm rate assumptions in the game. To run the full planner setup later, use a fresh checkout so the partial reference checkout above does not replace a complete clone.

## Choose the next layer

| Goal | Where to start | Check the result |
| --- | --- | --- |
| Inspect a save in 3D | [Viewer setup](../README.md#8-your-save-report-and-3d-viewer) after the full setup | Open the Inventory tab, select Concrete and inspect highlighted storage. |
| Plan production | [Run the planner](../README.md#5-plan-a-base-offline) and [engineering pipeline](11-industrial-planning-pipeline.md) | Compare the material balance, floor drawings and clearance checks before exporting. |
| Connect a running session | [Install guide](08-install-and-build.md) and [dashboards](../infra/factory-dashboards/README.md) | Check the session, freshness and the in-game elevator against the dashboard before trusting the queue. |
| Control the Pioneer | [Character control](../tools/pilot/CONTROL.md#install-in-another-checkout) | Use a separate test save. Read status before sending movement. Inspect displacement and inventory before repeating. |
| Dispatch work | [Queue and permissions](../tools/pilot/QUEUE.md) and [Discord bridge](../bridge/README.md) | Start with a stock query. Test pause and verify the operator restriction before allowing construction. |
| Publish a read-only site | [Showcase setup](../tools/showcase/README.md) | Replace site-specific catalogs, review a local preview and check the downloaded bytes. |

## What the agent actually does

1. **Choose a constraint.** The [supply chain reader](../scripts/factory-flow) uses the same production data as Grafana. The agent compares the elevator bill with measured throughput and available stock. A nominal recipe rate does not prove supply.
2. **Design the job.** The solver works backward to input rates. The layout scripts place machines, calculate services and split the result into constrained blueprint tiles. A review can reject a design before construction.
3. **Execute and record.** The [worker](../tools/pilot/foreman.py) persists orders and checks dependencies. A model chooses goals. Python and Lua handle the frequent movement and receipt checks. Direct game integration can place a quoted stamp or move a bounded lot between inventories without a walk for each item.
4. **Verify the outcome.** A blueprint receipt checks placement and payment. A rate test checks successive samples. A freight test checks arrivals. The [Phase 4 run](phase-4-execution.md) documents project-specific decisions. [The cooling controller](../tools/pilot/nitrogen_shift.py) is an example of a temporary operating change limited by stored inputs.

## What is specific to this installation

The source includes mission logic, Lua extensions, bridge adapters and project plans. The live SatisfactoryAgent dispatcher and companion Python mailbox client are separate prerequisites. They are not bundled. The plans, coordinates, session names, actor identifiers, mods and resource thresholds describe one world. Re-survey and reconfigure them for yours. Keep a backup and use a separate save for commissioning.

The live operator sets goals and can pause dispatch. Some jobs run unattended and others require site checks or an approved material quote. The public website reads snapshots. It has no connection back into the game. Keep game control, service credentials, local saves, derived reports and chat receipts private.

For a fuller installation, start with the [Windows and WSL setup](../README.md#setup-windows--wsl-ubuntu). The numbered design notes include early proposals and experiments. The control, queue and deployment guides above describe the working interfaces.
