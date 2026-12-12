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

### Windows

1. Download `comb_plugin.py`:
   https://github.com/Nandaje/orcaslicer-combing/raw/main/comb_plugin.py
2. Open this folder in File Explorer:
   ```text
   %APPDATA%\OrcaSlicer\orca_plugins
   ```
   If the folder does not exist, create it.
3. Create a subfolder:
   ```text
   comb-mode
   ```
4. Put `comb_plugin.py` inside so the final path is:
   ```text
   %APPDATA%\OrcaSlicer\orca_plugins\comb-mode\comb_plugin.py
   ```
5. Restart OrcaSlicer.
6. Open **Plugins**, find **Comb Mode (Cura-style)**, and enable it.
7. Open its **Config** tab and set the JSON settings. Suggested starting configuration:
   ```json
   {
     "combing_mode": "all",
     "travel_avoid_distance": 2.0,
     "max_comb_distance": 30.0,
     "min_travel_distance": 1.5,
     "z_hop_when_blocked": false,
     "z_hop_height": 0.4
   }
   ```
8. Slice and export G-code. The plugin runs during export.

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

---

## 👥 Contributors & Credits

### Contributors
- **[@Nandaje](https://github.com/Nandaje)** — Creator & Lead Maintainer
- **Google Gemini 4 Antigravity** *(Google DeepMind)* — AI Engineering & Maintenance Contributor

### Special Credits & Upstream Inspiration
- **[UltiMaker Cura](https://github.com/Ultimaker/Cura)** *(CuraSlicer / CuraEngine)* — Original Combing Mode concept, travel avoidance settings (`retraction_combing`, `travel_avoid_distance`, `max_comb_distance`), and open-source 3D printing foundations.
- **[OrcaSlicer](https://github.com/OrcaSlicer/OrcaSlicer)** — Python slicing pipeline plugin API (`psGCodePostProcess`), G-code feature tagging, and open-source 3D printing ecosystem.

---

## ☕ Support & Donation

If you find **orcaslicer-combing** useful for your 3D printing workflow, consider supporting ongoing development:

[![Buy Me A Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-ffdd00?style=for-the-badge&logo=buy-me-a-coffee&logoColor=black)](https://buymeacoffee.com/nandaje)

- **Buy Me a Coffee (@Nandaje)**: [https://buymeacoffee.com/nandaje](https://buymeacoffee.com/nandaje)

### 🐋 Don't Forget to Support the Official OrcaSlicer & UltiMaker Cura Teams!
Don't forget to also support the official **[OrcaSlicer Team on Ko-fi](https://ko-fi.com/G2G5IP3CP)** and **[UltiMaker Cura on GitHub Sponsors](https://github.com/sponsors/Ultimaker)** as they continue developing the open-source 3D printing ecosystem!

[![Support OrcaSlicer on Ko-fi](https://img.shields.io/badge/Support_OrcaSlicer_on_Ko--fi-FF5E5B?style=for-the-badge&logo=ko-fi&logoColor=white)](https://ko-fi.com/G2G5IP3CP)
[![Sponsor UltiMaker Cura on GitHub](https://img.shields.io/badge/Sponsor_UltiMaker_Cura-EA4AAA?style=for-the-badge&logo=github-sponsors&logoColor=white)](https://github.com/sponsors/Ultimaker)

- **OrcaSlicer Official Ko-fi**: [https://ko-fi.com/G2G5IP3CP](https://ko-fi.com/G2G5IP3CP)
- **UltiMaker Cura GitHub Sponsors**: [https://github.com/sponsors/Ultimaker](https://github.com/sponsors/Ultimaker)
