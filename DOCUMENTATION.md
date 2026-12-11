# OrcaSlicer Comb Mode Plugin

Cura-style combing plugin for OrcaSlicer, implemented as a G-code post-processor.

## Overview
OrcaSlicer has no native combing in its path planner. This plugin approximates Cura's combing behavior at the exported G-code seam by:
1. Reconstructing wall polylines per layer from emitted extrusion moves.
2. Replacing straight travel moves with paths that "comb" along the nearest wall polyline, preventing the nozzle from crossing open spaces and eliminating stringing/blobs on delicate prints (such as 1-wall 3D plane airfoils).

## Features
- **Single-wall fallback:** Automatically combs along outer wall polylines even when inner walls are absent (ideal for 1-wall 3D printed aircraft).
- **Customizable avoidance:** Configure avoidance distance, max comb distance, min travel distance, and Z-hops.
- **Pure Python standalone test runner:** Includes unit tests for easy validation.
