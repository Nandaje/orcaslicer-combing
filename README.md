# 🐋 orcaslicer-combing (Comb Mode for OrcaSlicer)

[![Plugin Version](https://img.shields.io/badge/Plugin-v1.1.2-29ABE2?style=flat-square)](https://github.com/Nandaje/orcaslicer-combing/blob/main/CHANGELOG.md)
[![For OrcaSlicer](https://img.shields.io/badge/For-OrcaSlicer-009688?style=flat-square)](https://github.com/OrcaSlicer/OrcaSlicer)
[![Inspired by Cura](https://img.shields.io/badge/Inspired_by-UltiMaker_Cura-0066CC?style=flat-square)](https://github.com/Ultimaker/Cura)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat-square)](https://www.python.org/)

**orcaslicer-combing (`v1.1.2`)** is a Python G-code post-processing plugin for **[OrcaSlicer](https://github.com/OrcaSlicer/OrcaSlicer)** that brings **[UltiMaker Cura](https://github.com/Ultimaker/Cura)-style Combing Mode** to OrcaSlicer. It hooks into the `psGCodePostProcess` slicing pipeline seam, reconstructs wall polylines per layer from emitted extrusion moves, and reroutes straight travel moves along already-printed walls instead of crossing open spaces.

> 🧵 **Why `orcaslicer-combing`?**
> OrcaSlicer has no native combing in its path planner, and **Avoid crossing wall** often still cuts across open spaces on hollow, thin-walled, or 1-wall prints (such as 3D-printed RC plane airfoils). This plugin reroutes travels directly along printed wall paths to prevent stringing and blobs.
>
> 💡 **Single-Wall Tip (Airfoils / 1-Wall Prints):**
> For best results on single-wall models, set **Wall generator** to **Classic** and enable **Detect thin wall** in OrcaSlicer.

## 📸 Preview

<p align="center">
  <img src="docs/single-wall-combing.jpg" alt="Single-wall combing result in OrcaSlicer" width="600" />
</p>

---

## ✨ Features

- **Cura-Style Combing Modes**: Supports `all`, `not_in_outermost_wall`, and `off` (`retraction_combing` equivalents).
- **Single-Wall Fallback**: Automatically falls back to outer wall polylines when inner walls are absent — ideal for 1-wall 3D-printed aircraft airfoils and ribs.
- **OrcaSlicer G-code Aware (`v1.1.1`)**:
  - Parses OrcaSlicer's leading-dot floats (`E.00265`, `E-.255`, `Z.2`, `Z.6`) and strips inline `;` comments safely.
  - Splits layers strictly on `;LAYER_CHANGE` / `;LAYER:` so Z-hops never fragment layers.
  - Preserves Z-changing travels (`G1 X... Y... Z...`), wipe moves (`;WIPE_START`..`;WIPE_END`), `G91` relative moves, `G2`/`G3` arcs, and start/end G-code (`;TYPE:Custom`).
- **Optional Z-Hop Fallback**: Emits a clean vertical Z-hop (`z_hop_when_blocked`) when no comb path is within `max_comb_distance` (while respecting OrcaSlicer's own Z-hops, including Spiral Z-hop).
- **Zero External Dependencies**: Pure Python standard library with a standalone unit test suite.

---

## ⚙️ Settings & Configuration

| Key | Default | Meaning |
| :--- | :--- | :--- |
| `combing_mode` | `all` | `all`, `not_in_outermost_wall`, `off` |
| `travel_avoid_distance` | `2.0` | Search margin (mm) used when snapping travel endpoints to walls |
| `max_comb_distance` | `30.0` | Maximum allowed rerouted travel length in mm (including approach and departure) |
| `min_travel_distance` | `1.5` | Travels shorter than this (mm) are left alone |
| `z_hop_when_blocked` | `false` | Add a vertical Z-hop if no comb path is found (leave `false` if using OrcaSlicer's Spiral Z-hop) |
| `z_hop_height` | `0.4` | Z-hop height in mm |

Suggested starting JSON configuration in OrcaSlicer's plugin **Config** tab:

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

---

## 📦 Releases & Version Reference

See [**CHANGELOG.md**](CHANGELOG.md) for full details.

| Plugin Release | Date | Key Highlights |
| :--- | :--- | :--- |
| **`v1.1.2`** *(Latest)* | 2026-12-23 | Improved wall-segment projection, closed-loop routing and travel feed preservation; 16 automated tests passed, print validation pending |
| `v1.1.1` | 2026-12-11 | Fixed OrcaSlicer leading-dot float parsing (`E.05`, `Z.2`), fixed Z-hop layer splitting, preserved Z-changing travels/wipes/arcs/`G91`/start-end G-code, added multi-layer unit tests |
| `v1.1.0` | 2026-12-05 | Single-wall fallback for `not_in_outermost_wall`, added `external perimeter` & `thin wall` feature types, added `DOCUMENTATION.md` and single-wall tests |
| `v1.0.0` | 2026-12-05 | Initial Cura-style G-code post-processing combing plugin for OrcaSlicer (`psGCodePostProcess`) |

---

## 📥 Installation

### Windows

1. Download `comb_plugin.py`:
   https://github.com/Nandaje/orcaslicer-combing/raw/main/comb_plugin.py
2. Open this folder in File Explorer (create it if it doesn't exist):
   ```text
   %APPDATA%\OrcaSlicer\orca_plugins
   ```
3. Create a subfolder named `comb-mode` and place `comb_plugin.py` inside:
   ```text
   %APPDATA%\OrcaSlicer\orca_plugins\comb-mode\comb_plugin.py
   ```
4. Restart OrcaSlicer.
5. Open **Plugins**, find **Comb Mode (Cura-style)**, and enable it.
6. Open its **Config** tab and paste the JSON settings above.
7. Slice and export G-code — the plugin runs automatically during export.
   - To confirm combing was applied, open the exported `.gcode` in a text editor and search for `; comb` (or `; comb z-hop`). The regular post-slice preview does not show post-processing changes; reopen the exported G-code to inspect the actual route.

---

## 🗂️ Repository Structure

```text
orcaslicer-combing/
├── comb_plugin.py               # Main OrcaSlicer Python plugin & G-code post-processor
├── tests/
│   └── test_comb_plugin.py      # Standalone / pytest unit test suite
├── docs/
│   └── single-wall-combing.jpg  # Single-wall combing preview screenshot
├── DOCUMENTATION.md             # Feature & architecture overview
├── CHANGELOG.md                 # Release history
├── LICENSE                      # Project license
└── README.md                    # Documentation & installation guide
```

---

## 🛠️ Development & Testing

Run the test suite with `pytest`:

```bash
python -m pytest tests
```

Or run standalone without `pytest`:

```bash
python -c "import runpy; d=runpy.run_path('tests/test_comb_plugin.py'); [d[n]() for n in sorted(d) if n.startswith('test_')]; print('tests passed')"
```

### Notes
- This is a **post-processing approximation**, not a full port of CuraEngine's in-core path planner.
- Because it operates on emitted G-code, it has less geometric context than an in-core slicer planner.
- Best results come from G-code where wall feature comments (`;TYPE:`) are present.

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
