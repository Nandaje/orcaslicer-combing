# orcaslicer-combing

**Comb Mode (Cura-style)** — an OrcaSlicer Python plugin that approximates Cura's combing behavior at the exported G-code seam.

## What it does

OrcaSlicer has no combing in its path planner. This plugin runs at the `psGCodePostProcess` pipeline seam, reconstructs wall polylines per layer from the emitted extrusion moves, and rewrites straight travel moves into paths that follow already-printed wall geometry.

When no usable comb path exists and `z_hop_when_blocked` is enabled, it emits a small Z-hop around the travel move instead.

## Settings

| Key | Default | Meaning |
|---|---|---|
| `combing_mode` | `all` | `all`, `not_in_outermost_wall`, `off` |
| `travel_avoid_distance` | `2.0` | Search margin used when snapping travel endpoints to walls |
| `max_comb_distance` | `30.0` | Maximum allowed detour length in mm |
| `min_travel_distance` | `1.5` | Travels shorter than this are left alone |
| `z_hop_when_blocked` | `false` | Add a Z hop if no comb path is found |
| `z_hop_height` | `0.4` | Z-hop height in mm |

## Install

1. Create a folder in your OrcaSlicer plugin directory:
   `data_dir()/orca_plugins/comb-mode/`
2. Copy `comb_plugin.py` into that folder.
3. Restart OrcaSlicer and enable the plugin from **Plugins**.
4. Use the capability's **Config** tab to edit the JSON settings.

## Development

Run the tests:

```bash
python -m pytest tests
```

If `pytest` is unavailable in the current interpreter, run:

```bash
python -c "import runpy; d=runpy.run_path('tests/test_comb_plugin.py'); [d[n]() for n in sorted(d) if n.startswith('test_')]; print('tests passed')"
```

## Notes

- This is a **post-processing approximation**, not a full port of CuraEngine's path planner.
- Because it works from emitted G-code, it has less geometric information than Cura's in-core combing implementation.
- Best results come from models where wall paths are already well represented in the exported G-code (`;TYPE:` comments present).
