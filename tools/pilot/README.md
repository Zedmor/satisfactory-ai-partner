# Local Pioneer pilot

For the project MCP server, CLI, mission payload and vehicle, climbing, pickup and construction skills, see [Character control](CONTROL.md).

This experiment runs in the Windows game through the SatisfactoryAgent mod. A quantized MiniLM sentence encoder in WSL matches an English request to a supported landmark or stop. The game thread samples collision geometry and applies a finite stride through Unreal's normal pawn movement. The pilot uses no screenshots, cloud inference or desktop input.

## Setup

The pilot requires a running SatisfactoryAgent mailbox with its commissioning dispatcher, the accompanying Python bridge client, and FRM for the Pioneer and landmark coordinates. The sensor installer adds three methods to that dispatcher. Supply the actual install paths for your machine.

From the repository root, prepare the local model. The revision pins both the tokenizer and quantized weights.

```sh
uv venv tools/pilot/.venv
uv pip install --python tools/pilot/.venv/bin/python -r tools/pilot/requirements.txt
mkdir -p downloads/pilot-minilm
rev=c9745ed1d9f207416be6d2e6f8de32d1f16199bf
model_url="https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/$rev"
curl -fL "$model_url/onnx/model_quint8_avx2.onnx" -o downloads/pilot-minilm/model.onnx
curl -fL "$model_url/tokenizer.json" -o downloads/pilot-minilm/tokenizer.json
python3 tools/pilot/install_sensor.py "$AGENT_SCRIPTS"
```

`AGENT_SCRIPTS` is the installed SatisfactoryAgent Scripts directory. `BRIDGE_TOOLS` below points to the directory containing the companion's `bridge_client.py`. If the mailbox is outside that client's default installation, pass `--mailbox PATH`. FRM's HTTP origin is supplied through `FRM_URL`.

## Run

```sh
tools/pilot/.venv/bin/python -I tools/pilot/pilot.py 'approach the space elevator' \
  --model-dir downloads/pilot-minilm --benchmark

tools/pilot/.venv/bin/python -I tools/pilot/pilot.py 'approach the space elevator' \
  --model-dir downloads/pilot-minilm --bridge-tools "$BRIDGE_TOOLS" --frm "$FRM_URL"
```

The second command reads the live sensor once. For movement, load a separate session whose in-game name starts with `Pilot-`, stand on foot, then add `--drive --steps 10 --session Pilot-Dec09` using the actual session name. A different filename alone may still carry the original session name. Reload the same named checkpoint to compare trajectories.

## What a reading means

Seven directions cover 90 degrees to either side of the goal. Every 25 cm, out to 3 m, the game checks for blocking collision with the current Pioneer capsule and probes for support below its feet. It tests nearby elevations to follow slopes. Ranges are sampled clearance in centimetres. Gaps, overhangs, steps and walkability between samples can still be misclassified. Unreal applies actual collision during movement.

Each receipt reports measured displacement in centimetres. A completed receipt refers to one stride. Arrival is checked separately. The controller recognizes a blocking collision sample from the exact requested actor within one metre of the Pioneer capsule, or proximity to its origin (3.5 m horizontal, 3 m vertical). This allows the pilot to approach buildings whose origin lies inside the structure. The experiment does not operate the building. The local controller favors clear directions toward the target and penalizes revisited ground. It has no world-scale route planner.

The encoder sees only the instruction. Seven collision distances and their reasons stay local. A fresh command requires starting a new run. Interrupting the controller leaves at most the current bounded stride in flight.

## Live trial

On Satisfactory build 523335, two reloads of the same checkpoint put the Pioneer 44.15 m from the Space Elevator origin. The instruction “approach the orbital elevator” selected the correct actor both times. The pilot completed 14 strides per replay, covering 18.70 m and 18.88 m. In both cases the final capsule probe first hit the exact target actor at a 100 cm sample offset. This measures approach to an elevator leg. Interaction with its terminal was outside this trial.

Across the two runs the median WSL-to-game sensor round trip was 420 ms. The warm CPU encoder benchmark measured 14 ms median for 30 short phrases. These timings measure different operations. The game and model ran on a Ryzen 9 7945HX laptop.

For the stacked-belt check, the same standing capsule (40 cm radius, 96 cm half-height) was queried at three elevations at one XY position. The belts were 4 m apart vertically. The lowest sample reported the lower belt, the middle sample reported no blocking component, and the top sample reported the upper belt. This checks occupied volume at a point. The middle measurement alone cannot establish a supported walking surface.

The local trial evidence is in `tools/planner/runs/pilot-dec09-live/` on the experiment machine. The restore check found the starting session active and unpaused with the original position (within 1 cm) and 100 HP.
