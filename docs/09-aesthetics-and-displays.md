# 9. Aesthetics, displays & "real factory" feel

**Short answer:** yes, but not by asking a model to sculpt 3D buildings freehand, which language models do poorly. The approach that works: the model **chooses and configures** from a **design system** (style kits), **deterministic code applies it**, a **vision model reviews screenshots**, and **you curate**. Models are also strong at writing code, so live in-game displays (Lua for FicsIt-Networks) suit them well.

## What the game gives us

| Layer | Vanilla pieces | Kept in blueprints? |
|---|---|---|
| Architecture | Foundations, frame foundations, walls (window, door, conveyor and pipe hole variants), beams, pillars, roofs, glass, catwalks, walkways, stairs, ladders, railings | Yes |
| Finish | Customizer: paint swatches, materials (concrete, metal, asphalt…), patterns | Yes (as reported; check) |
| Lighting | Ceiling lights, floodlights, street lights, **Light Control Panel** (colour, intensity, day/night) | Yes. Lights use power. |
| Signage | Label, display and portrait signs, billboards (text, item icons, colours) | Yes (as reported; check) |
| Status | Machines' built-in status lights, priority power switch indicators | Built in |
| **Live displays** | Not in vanilla. Use the **FicsIt-Networks (FIN)** mod. | Hardware yes, **Lua code no** |

**FicsIt-Networks**: ficsit.app v1.3.0 (2026-12-06), game 1.2, 210k downloads. It adds computers, screens and GPUs, **indicator poles**, **modular control panels** (buttons, switches, gauges, text displays, lamps), and networking. Lua reads machine state and drives displays. Its internet card can make HTTP requests (check on 1.3), so screens could show data from our twin and bridge: "Motor line 97% · 4.0/min · next: build Stator cell".

## Design system: style kits

A **style kit** is a named, versioned bundle of rules that the shell generator applies on top of a module's working layout (see the module standard's "Shell" variant):

```yaml
kit: industrial-concrete-v1
materials: { floor: polished-concrete, walls: concrete, trim: caterium-metal }
palette:   { structure: "#5A5F66", accent: "#F2A900", danger: "#D7263D" }
walls:     { type: window-every-2nd, height_walls: 2, roof: flat-beam }
pillars:   { every_m: 16, style: frame }
lighting:  { ceiling_every_m: 8, color: "#FFE2B8", night_only: true }
walkway:   { side: left, width_m: 2, railings: true, stairs_between_storeys: true }
signage:   { above_each_port: "{icon} {item} {rate}/min", module_title: "front", font_color: accent }
belts:     { color_code_by: product_family }      # e.g. ores = grey, parts = blue, fluids = green
control:   { fin_panel: entrance, indicators: per_machine, screen: module_summary }
```

- The **model** picks a kit and its parameters for the module, writes the sign text and module names, and chooses the colour coding. It never places geometry.
- **Deterministic code** (in the builder mod) turns the kit into walls, lights, signs and panels at fixed slots. It checks clearances and keeps standard port positions uncovered.
- **Consistency**: every module from the same kit matches, so the factory reads as one design.
- **Your taste**: import community blueprints you like (SCIM and satisfactoryblueprints.com, for example through Factory Archive) as **references**. We extract their palette, wall types and lighting rhythm into a new kit, then rate the results 👍/👎 and adjust.

## Vision feedback loop (research item)

The builder mod already spawns a module briefly before writing its blueprint. While it exists, the mod could:
1. Take 3–4 screenshots of it from fixed camera angles (a scene-capture render target saved as PNG).
2. Send them to the agent. Codex and other current models can read images and critique them ("entrance unlit", "signs overlap the lift", "too monotonous: add a window band").
3. Adjust the kit parameters, regenerate, and repeat up to N times. You approve the final one.

Fallback that needs no capture: you place the blueprint in the Designer, take a screenshot, and drop it in Discord. The agent critiques and adjusts.

## A control-room feel

- **Every module:** a title sign, port signs (item and rate), per-machine indicator poles (green = running, yellow = starved, red = blocked, driven by FIN or derived from FRM data), and a small summary screen at the entrance.
- **Central control room module:** a large FIN screen wall with plant overview, power, top bottlenecks and Space Elevator progress, fed from the twin over HTTP. Buttons can toggle lines (FRM `setEnabled` or FIN).
- **Alarms:** flashing lamps and a siren light on fuse trips or low batteries, mirroring the monitoring stack's Discord alerts.
- **Outside the game:** Grafana on a second monitor or a tablet.

## Limits

- Looks cost materials and power: lights, glass and FIN parts. Early in the game use bare modules, and add shells later as an upgrade (swap the module variant).
- FIN Lua isn't saved in blueprints. After placing, insert or paste the code once, or have a minimal loader script that fetches the real code over the internet card. Check this.
- Whether paint, materials and sign text survive in **generated** blueprints depends on our mod setting the customisation and sign data on the spawned buildings. Test this early (add it as experiment 6 in [07](07-roadmap.md)).
- Terrain integration (fitting buildings to hills and cliffs) stays manual.
