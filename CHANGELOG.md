# Changelog

## [1.1.2] - 2026-12-23
- Snap travel endpoints to wall segments, not just vertices, and consider both directions on closed walls.
- Count approach and departure toward the maximum combing distance, preserve inherited travel feed, and keep stationary moves from splitting walls.
- Added regression tests (16 passing total); the specific tester export and physical-print validation remain pending.

## [1.1.1] - 2026-12-11
- Fixed `_WORD_RE` to parse OrcaSlicer's leading-dot floats (e.g., `E.00265`, `E-.255`, `Z.2`, `Z.6`) and strip `;` comments before parsing.
- Fixed layer parsing to split on `;LAYER_CHANGE` / `;LAYER:` instead of splitting on every Z-hop `G1 Z...` move.
- Preserved Z-changing travel moves (e.g., combined `G1 X... Y... Z...` layer changes), wipe moves (`;WIPE_START`..`;WIPE_END`), `G91` relative moves, and start/end G-code (`;TYPE:Custom`).
- Added modal tracking for `G90`/`G91`, `M82`/`M83`, `G92`, and `G2`/`G3` arcs, plus multi-layer unit tests.

## [1.1.0] - 2026-12-05
- Added single-wall fallback for `not_in_outermost_wall` combing mode.
- Expanded recognized wall feature types to include `external perimeter` and `thin wall`.
- Added unit tests for single-wall combing.
- Created `DOCUMENTATION.md`.
