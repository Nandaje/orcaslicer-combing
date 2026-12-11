# /// script
# requires-python = ">=3.12"
# dependencies = []
#
# [tool.orcaslicer.plugin]
# name = "Comb Mode (Cura-style)"
# description = "Approximate Cura combing: rewrites travel moves to follow already-printed wall paths instead of crossing the part. Runs at the G-code post-processing seam."
# author = "Nandaje"
# version = "1.0.0"
# ///
"""Cura-style combing for OrcaSlicer, implemented as a G-code post-processor.

Cura's comb mode reroutes non-printing (travel) moves along the inside of the
printed part so the nozzle never drags across open surfaces. OrcaSlicer has no
combing in its path planner, so this plugin approximates it at the exported
G-code seam: it reconstructs wall polylines per layer from the emitted extrusion
moves, then replaces straight travel moves with a path that "combs" along the
nearest wall polyline.

Settings (Cura equivalents):
  combing_mode           all | not_in_outermost_wall | off   (retraction_combing)
  travel_avoid_distance  mm, margin kept from walls           (travel_avoid_distance)
  max_comb_distance      mm, max detour length before giving up
                          (max_comb_distance_with_no_avoid / comb search bound)
  min_travel_distance    mm, travels shorter than this are left alone
                          (retraction_min_travel analog)
  z_hop_when_blocked     bool, add a small Z hop if no comb path is found
  z_hop_height           mm
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# G-code parsing model
# ---------------------------------------------------------------------------

_MOVE_RE = re.compile(r"^(G0|G1)\s", re.IGNORECASE)
_WORD_RE = re.compile(r"([A-Za-z])([-+]?\d+(?:\.\d+)?)")
_TYPE_RE = re.compile(r"^;\s*TYPE:\s*(.+?)\s*$", re.IGNORECASE)
_LAYER_RE = re.compile(r"^;\s*(?:LAYER_CHANGE|LAYER:)", re.IGNORECASE)
_Z_RE = re.compile(r"^;\s*Z:\s*([-+]?\d+(?:\.\d+)?)", re.IGNORECASE)

WALL_TYPES = {"external wall", "outer wall", "inner wall", "wall", "perimeter", "external perimeter", "thin wall"}
OUTER_TYPES = {"external wall", "outer wall", "external perimeter"}


@dataclass
class Segment:
    """One straight move."""
    kind: str          # 'travel' or 'extrude'
    start: tuple       # (x, y)
    end: tuple
    line: str          # original G-code line (travel) — kept for fallback
    ftype: str = ""    # ;TYPE: feature active when the move was emitted


@dataclass
class Layer:
    z: float
    moves: list = field(default_factory=list)      # Segment list
    walls: dict = field(default_factory=dict)      # ftype -> list of polylines


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------

def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _poly_len(pts):
    return sum(_dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def _nearest_index(pts, p):
    best_i, best_d = 0, float("inf")
    for i, q in enumerate(pts):
        d = _dist(q, p)
        if d < best_d:
            best_d, best_i = d, i
    return best_i, best_d


def comb_along_polyline(poly, start, end, max_snap=8.0):
    """Walk *poly* from the projection of *start* to the projection of *end*.

    Returns (path, length) or None when either endpoint is farther than
    *max_snap* from the polyline.
    """
    if len(poly) < 2:
        return None
    i0, d0 = _nearest_index(poly, start)
    i1, d1 = _nearest_index(poly, end)
    if d0 > max_snap or d1 > max_snap:
        return None
    if i0 <= i1:
        walk = poly[i0:i1 + 1]
    else:
        walk = list(reversed(poly[i1:i0 + 1]))
    length = _poly_len(walk)
    if length < 1e-6:
        return None
    return [start] + walk + [end], length


# ---------------------------------------------------------------------------
# G-code analysis / rewrite
# ---------------------------------------------------------------------------

def parse_gcode(lines):
    """Split G-code into per-layer move lists, tracking feature types."""
    layers = []
    x = y = 0.0
    z = 0.0
    ftype = ""
    cur = None

    def ensure_layer(zz):
        nonlocal cur
        if cur is None or abs(cur.z - zz) > 1e-6:
            cur = Layer(z=zz)
            layers.append(cur)
        return cur

    for raw in lines:
        line = raw.rstrip("\n")
        mtype = _TYPE_RE.match(line)
        if mtype:
            ftype = mtype.group(1).strip().lower()
            continue
        mz = _Z_RE.match(line)
        if mz:
            z = float(mz.group(1))
            continue
        m = _MOVE_RE.match(line)
        if not m:
            continue
        words = dict((k.upper(), float(v)) for k, v in _WORD_RE.findall(line))
        nx = words.get("X", x)
        ny = words.get("Y", y)
        if "Z" in words:
            z = words["Z"]
        e = words.get("E", 0.0)
        kind = "extrude" if e > 0 else "travel"
        seg = Segment(kind=kind, start=(x, y), end=(nx, ny), line=line, ftype=ftype)
        ensure_layer(z).moves.append(seg)
        x, y = nx, ny
    return layers


def build_wall_polylines(layer):
    """Group consecutive extrusion moves of wall types into polylines."""
    groups = {}
    current = None
    current_type = None
    for seg in layer.moves:
        is_wall = seg.ftype in WALL_TYPES and seg.kind == "extrude"
        if not is_wall:
            current = None
            current_type = None
            continue
        if current_type != seg.ftype or current is None or _dist(current[-1], seg.start) > 0.01:
            current = [seg.start]
            groups.setdefault(seg.ftype, []).append(current)
            current_type = seg.ftype
        current.append(seg.end)
    return groups


def comb_layers(layers, cfg):
    """Rewrite travel moves in-place. Returns (stats, out_lines per layer index).

    out_lines: dict[int, list[str]] — replacement lines for the travel segment
    at that move index, keyed by (layer_i, move_i).
    """
    mode = cfg.get("combing_mode", "all")
    avoid = float(cfg.get("travel_avoid_distance", 2.0))
    max_comb = float(cfg.get("max_comb_distance", 30.0))
    min_travel = float(cfg.get("min_travel_distance", 1.5))
    z_hop = bool(cfg.get("z_hop_when_blocked", False))
    z_hop_h = float(cfg.get("z_hop_height", 0.4))

    stats = {"combed": 0, "skipped": 0, "hopped": 0, "too_short": 0}
    replacements = {}
    if mode == "off":
        return stats, replacements

    for li, layer in enumerate(layers):
        groups = build_wall_polylines(layer)
        for mi, seg in enumerate(layer.moves):
            if seg.kind != "travel":
                continue
            if _dist(seg.start, seg.end) < min_travel:
                stats["too_short"] += 1
                continue
            candidates = []
            for ftype, polys in groups.items():
                if mode == "not_in_outermost_wall" and ftype in OUTER_TYPES:
                    continue
                candidates.extend(polys)
            if not candidates and mode == "not_in_outermost_wall":
                for ftype in OUTER_TYPES:
                    candidates.extend(groups.get(ftype, ()))
            best = None
            for poly in candidates:
                res = comb_along_polyline(poly, seg.start, seg.end,
                                          max_snap=max(avoid * 4, 8.0))
                if res is None:
                    continue
                path, length = res
                if length > max_comb:
                    continue
                if best is None or length < best[1]:
                    best = (path, length)
            if best is None:
                if z_hop:
                    replacements[(li, mi)] = [
                        f"G1 Z{layer.z + z_hop_h:.3f} F7200 ; comb z-hop up",
                        seg.line,
                        f"G1 Z{layer.z:.3f} F7200 ; comb z-hop down",
                    ]
                    stats["hopped"] += 1
                else:
                    stats["skipped"] += 1
                continue
            path, _ = best
            speed = _extract_feed(seg.line) or 7200.0
            lines = []
            for pt in path[1:]:
                lines.append(f"G1 X{pt[0]:.3f} Y{pt[1]:.3f} F{speed:.0f} ; comb")
            replacements[(li, mi)] = lines
            stats["combed"] += 1
    return stats, replacements


def _extract_feed(line):
    m = re.search(r"F(\d+(?:\.\d+)?)", line, re.IGNORECASE)
    return float(m.group(1)) if m else None


def process_gcode_text(text, cfg):
    """Full pipeline: text in, combed text out. Returns (new_text, stats)."""
    lines = text.splitlines()
    layers = parse_gcode(lines)
    stats, repl = comb_layers(layers, cfg)

    # Map each travel segment back to its source line index.
    # parse_gcode consumed only move lines; re-walk to align indices.
    move_indices = []
    for i, line in enumerate(lines):
        if _MOVE_RE.match(line):
            move_indices.append(i)

    # Rebuild per-layer move index mapping.
    k = 0
    out = list(lines)
    for li, layer in enumerate(layers):
        for mi, seg in enumerate(layer.moves):
            src = move_indices[k]
            k += 1
            if (li, mi) in repl:
                out[src] = "\n".join(repl[(li, mi)])
    return "\n".join(out) + "\n", stats


DEFAULT_CONFIG = {
    "combing_mode": "all",
    "travel_avoid_distance": 2.0,
    "max_comb_distance": 30.0,
    "min_travel_distance": 1.5,
    "z_hop_when_blocked": False,
    "z_hop_height": 0.4,
}

# ---------------------------------------------------------------------------
# OrcaSlicer plugin registration (no-op when imported outside the host)
# ---------------------------------------------------------------------------

try:
    import orca

    class CombMode(orca.slicing.SlicingPipelineCapabilityBase):
        def get_name(self):
            return "Comb Mode (Cura-style)"

        def get_default_config(self):
            return dict(DEFAULT_CONFIG)

        def execute(self, ctx):
            if ctx.step != orca.slicing.Step.psGCodePostProcess:
                return orca.ExecutionResult.success()
            cfg = json.loads(self.get_config() or "{}")
            merged = dict(DEFAULT_CONFIG)
            merged.update(cfg)
            try:
                with open(ctx.gcode_path, "r", encoding="utf-8", errors="replace") as f:
                    text = f.read()
                new_text, stats = process_gcode_text(text, merged)
                with open(ctx.gcode_path, "w", encoding="utf-8") as f:
                    f.write(new_text)
            except Exception as exc:
                return orca.ExecutionResult.failure(
                    orca.PluginResult.RecoverableError,
                    f"Comb Mode failed: {exc}")
            return orca.ExecutionResult.success(
                f"combed={stats['combed']} skipped={stats['skipped']} "
                f"hopped={stats['hopped']}")

    @orca.plugin
    class CombPlugin(orca.base):
        def register_capabilities(self):
            orca.register_capability(CombMode)

except ImportError:  # imported in tests outside OrcaSlicer
    pass
