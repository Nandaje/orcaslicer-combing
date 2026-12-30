# /// script
# requires-python = ">=3.12"
# dependencies = []
#
# [tool.orcaslicer.plugin]
# name = "Comb Mode (Cura-style)"
# description = "Approximate Cura combing: rewrites travel moves to follow already-printed wall paths instead of crossing the part. Runs at the G-code post-processing seam."
# author = "Nandaje"
# version = "1.1.3"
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
  max_comb_distance      mm, max total rerouted travel length before giving up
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
_ARC_RE = re.compile(r"^(G2|G3)\s", re.IGNORECASE)
_WORD_RE = re.compile(r"([A-Za-z])([-+]?(?:\d+(?:\.\d*)?|\.\d+))")
_TYPE_RE = re.compile(r"^;\s*TYPE:\s*(.+?)\s*$", re.IGNORECASE)
_LAYER_RE = re.compile(r"^;\s*(?:LAYER_CHANGE|LAYER:)", re.IGNORECASE)
_Z_RE = re.compile(r"^;\s*Z:\s*([-+]?(?:\d+(?:\.\d*)?|\.\d+))", re.IGNORECASE)
_WIPE_START_RE = re.compile(r"^;\s*WIPE_START\b", re.IGNORECASE)
_WIPE_END_RE = re.compile(r"^;\s*WIPE_END\b", re.IGNORECASE)
_G90_RE = re.compile(r"^G90\b", re.IGNORECASE)
_G91_RE = re.compile(r"^G91\b", re.IGNORECASE)
_M82_RE = re.compile(r"^M82\b", re.IGNORECASE)
_M83_RE = re.compile(r"^M83\b", re.IGNORECASE)
_G92_RE = re.compile(r"^G92\b", re.IGNORECASE)

PLUGIN_VERSION = "1.1.3"

WALL_TYPES = {"external wall", "outer wall", "inner wall", "wall", "perimeter", "external perimeter", "thin wall"}
OUTER_TYPES = {"external wall", "outer wall", "external perimeter"}


@dataclass
class Segment:
    """One straight move."""
    kind: str          # 'travel', 'extrude', or 'other'
    start: tuple       # (x, y)
    end: tuple
    line: str          # original G-code line — kept for fallback
    ftype: str = ""    # ;TYPE: feature active when the move was emitted
    src_index: int = -1
    z_before: float = 0.0
    z_after: float = 0.0
    can_comb: bool = True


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


def _project_on_polyline(poly, cumulative, p):
    """Closest point on an emitted wall segment and its arc-length position."""
    best = None
    for i, (a, b) in enumerate(zip(poly, poly[1:])):
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = cumulative[i + 1] - cumulative[i]
        if length <= 1e-9:
            continue
        t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy)
                         / (length * length)))
        q = (a[0] + t * dx, a[1] + t * dy)
        d = _dist(p, q)
        if best is None or d < best[0]:
            best = (d, cumulative[i] + t * length, q)
    return best


def comb_along_polyline(poly, start, end, max_snap=8.0):
    """Walk along the wall between closest segment projections.

    For a closed wall, consider both directions across its seam.
    Return total travel length including approach and departure, or None
    if either endpoint is too far from the wall.
    """
    if len(poly) < 2:
        return None
    cumulative = [0.0]
    for a, b in zip(poly, poly[1:]):
        cumulative.append(cumulative[-1] + _dist(a, b))
    total = cumulative[-1]
    if total <= 1e-9:
        return None
    a = _project_on_polyline(poly, cumulative, start)
    b = _project_on_polyline(poly, cumulative, end)
    if a is None or b is None or max(a[0], b[0]) > max_snap:
        return None

    _, s0, q0 = a
    _, s1, q1 = b

    def between(lo, hi, first, last):
        return [first] + [p for pos, p in zip(cumulative, poly)
                          if lo < pos < hi] + [last]

    if s0 <= s1:
        direct = between(s0, s1, q0, q1)
        other = (list(reversed(between(0, s0, poly[0], q0)))
                 + list(reversed(between(s1, total, q1, poly[-1]))))
    else:
        direct = list(reversed(between(s1, s0, q1, q0)))
        other = (between(s0, total, q0, poly[-1])
                 + between(0, s1, poly[0], q1))

    walks = [direct]
    if _dist(poly[0], poly[-1]) <= 1e-6:
        walks.append(other)
    best = None
    for walk in walks:
        path = []
        for point in [start] + walk + [end]:
            if not path or _dist(path[-1], point) > 1e-9:
                path.append(point)
        if len(path) < 2:
            continue
        length = _poly_len(path)
        if best is None or length < best[1]:
            best = (path, length)
    return best


# ---------------------------------------------------------------------------
# G-code analysis / rewrite
# ---------------------------------------------------------------------------

def parse_gcode(lines):
    """Split G-code into per-layer move lists, tracking feature types and modal state."""
    layers = []
    x = y = 0.0
    z = 0.0
    e_pos = 0.0
    ftype = ""
    cur = None
    relative_xyz = False
    relative_e = True
    in_wipe = False

    has_layer_markers = any(_LAYER_RE.match(l.rstrip("\r\n")) for l in lines)
    has_z_comments = any(_Z_RE.match(l.rstrip("\r\n")) for l in lines)
    in_body = not has_layer_markers

    def start_layer(zz):
        nonlocal cur
        cur = Layer(z=zz)
        layers.append(cur)
        return cur

    def ensure_layer(zz):
        nonlocal cur
        if cur is None:
            return start_layer(zz)
        if not has_layer_markers and not has_z_comments and abs(cur.z - zz) > 1e-6:
            return start_layer(zz)
        return cur

    for idx, raw in enumerate(lines):
        line = raw.rstrip("\r\n")
        if _LAYER_RE.match(line):
            in_body = True
            start_layer(z)
            continue
        if _WIPE_START_RE.match(line):
            in_wipe = True
            continue
        if _WIPE_END_RE.match(line):
            in_wipe = False
            continue
        mtype = _TYPE_RE.match(line)
        if mtype:
            ftype = mtype.group(1).strip().lower()
            continue
        mz = _Z_RE.match(line)
        if mz:
            z = float(mz.group(1))
            if cur is not None and not cur.moves:
                cur.z = z
            elif not has_layer_markers:
                if cur is None or abs(cur.z - z) > 1e-6:
                    start_layer(z)
            continue

        code = line.split(";", 1)[0].strip()
        if not code:
            continue

        if _G90_RE.match(code):
            relative_xyz = False
            continue
        if _G91_RE.match(code):
            relative_xyz = True
            continue
        if _M82_RE.match(code):
            relative_e = False
            continue
        if _M83_RE.match(code):
            relative_e = True
            continue
        if _G92_RE.match(code):
            words = {k.upper(): float(v) for k, v in _WORD_RE.findall(code)}
            if "E" in words:
                e_pos = words["E"]
            if "X" in words:
                x = words["X"]
            if "Y" in words:
                y = words["Y"]
            if "Z" in words:
                z = words["Z"]
            continue

        if _ARC_RE.match(code):
            words = {k.upper(): float(v) for k, v in _WORD_RE.findall(code)}
            if relative_xyz:
                x += words.get("X", 0.0)
                y += words.get("Y", 0.0)
                z += words.get("Z", 0.0)
            else:
                x = words.get("X", x)
                y = words.get("Y", y)
                z = words.get("Z", z)
            if "E" in words and not relative_e:
                e_pos = words["E"]
            continue

        m = _MOVE_RE.match(code)
        if not m:
            continue

        words = {k.upper(): float(v) for k, v in _WORD_RE.findall(code)}
        has_xy = ("X" in words) or ("Y" in words)
        has_z = "Z" in words
        has_e = "E" in words

        if relative_xyz:
            nx = x + words.get("X", 0.0)
            ny = y + words.get("Y", 0.0)
            nz = z + words.get("Z", 0.0)
        else:
            nx = words.get("X", x)
            ny = words.get("Y", y)
            nz = words.get("Z", z)

        if has_e:
            if relative_e:
                de = words["E"]
            else:
                de = words["E"] - e_pos
                e_pos = words["E"]
        else:
            de = 0.0

        if de > 0:
            kind = "extrude"
        elif has_xy and not has_e:
            kind = "travel"
        else:
            kind = "other"

        z_changed = has_z and abs(nz - z) > 1e-6
        can_comb = (
            kind == "travel"
            and in_body
            and not relative_xyz
            and not in_wipe
            and not z_changed
            and ftype != "custom"
        )
        seg = Segment(
            kind=kind,
            start=(x, y),
            end=(nx, ny),
            line=line,
            ftype=ftype,
            src_index=idx,
            z_before=z,
            z_after=nz,
            can_comb=can_comb,
        )
        ensure_layer(nz).moves.append(seg)
        x, y, z = nx, ny, nz
    return layers


def build_wall_polylines(layer):
    """Group consecutive extrusion moves of wall types into polylines."""
    groups = {}
    current = None
    current_type = None
    for seg in layer.moves:
        # Feed changes and E-only moves at a stationary XY coordinate do
        # not break a continuous wall, and must not create zero-length edges.
        if _dist(seg.start, seg.end) <= 1e-9 and abs(seg.z_before - seg.z_after) <= 1e-6:
            continue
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


def comb_layers(layers, cfg, *, diagnostics=None):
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

    def record(seg, reason):
        if diagnostics is not None:
            diagnostics[seg.src_index] = reason

    if mode == "off":
        return stats, replacements

    for li, layer in enumerate(layers):
        groups = build_wall_polylines(layer)
        for mi, seg in enumerate(layer.moves):
            if seg.kind != "travel":
                continue
            if not seg.can_comb:
                record(seg, "ineligible")
                continue
            if _dist(seg.start, seg.end) < min_travel:
                stats["too_short"] += 1
                record(seg, "below_min_travel")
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
            found_projected_route = False
            for poly in candidates:
                res = comb_along_polyline(poly, seg.start, seg.end,
                                          max_snap=max(avoid * 4, 8.0))
                if res is None:
                    continue
                found_projected_route = True
                path, length = res
                if length > max_comb:
                    continue
                if best is None or length < best[1]:
                    best = (path, length)
            if best is None:
                if z_hop and abs(seg.z_before - layer.z) <= 1e-6:
                    replacements[(li, mi)] = [
                        f"G1 Z{layer.z + z_hop_h:.3f} F7200 ; comb z-hop up",
                        seg.line,
                        f"G1 Z{layer.z:.3f} F7200 ; comb z-hop down",
                    ]
                    stats["hopped"] += 1
                else:
                    stats["skipped"] += 1
                    reason = ("no_wall_candidate" if not candidates else
                              "over_max_comb_distance" if found_projected_route else
                              "no_nearby_wall_route")
                    record(seg, reason)
                continue
            path, _ = best
            # A travel with no F inherits the preceding feed. Do not
            # silently change that modal feed (including for following moves).
            speed = _extract_feed(seg.line)
            feed = f" F{speed:.12g}" if speed is not None else ""
            lines = []
            for pt in path[1:]:
                lines.append(f"G1 X{pt[0]:.3f} Y{pt[1]:.3f}{feed} ; comb")
            replacements[(li, mi)] = lines
            stats["combed"] += 1
    return stats, replacements


def _extract_feed(line):
    code = line.split(";", 1)[0]
    m = re.search(r"F(\d+(?:\.\d+)?|\.\d+)", code, re.IGNORECASE)
    return float(m.group(1)) if m else None


def process_gcode_text(text, cfg, *, diagnostic_comments=False):
    """Full pipeline: text in, combed text out. Returns (new_text, stats)."""
    lines = text.splitlines()
    layers = parse_gcode(lines)
    diagnostics = {} if diagnostic_comments else None
    stats, repl = comb_layers(layers, cfg, diagnostics=diagnostics)

    out = list(lines)
    for li, layer in enumerate(layers):
        for mi, seg in enumerate(layer.moves):
            if (li, mi) in repl and seg.src_index >= 0:
                out[seg.src_index] = "\n".join(repl[(li, mi)])
    if diagnostic_comments:
        # Comment-only provenance. Keep the original motion commands unchanged.
        for idx, reason in diagnostics.items():
            out[idx] = f"; COMB_SKIP {reason}\n" + out[idx]
        # Log only the known plugin settings, not arbitrary host configuration.
        effective = {k: cfg.get(k, v) for k, v in DEFAULT_CONFIG.items()}
        summary = {
            "version": PLUGIN_VERSION,
            "settings": effective,
            "stats": stats,
            "skip_reasons": {reason: sum(v == reason for v in diagnostics.values())
                             for reason in sorted(set(diagnostics.values()))},
        }
        stamp = "; COMB_PLUGIN " + json.dumps(summary, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        # Preserve OrcaSlicer's generated-by header and header block if present.
        header_end = next((i + 1 for i, line in enumerate(lines)
                           if line.strip() == "; HEADER_BLOCK_END"), None)
        if header_end is None:
            header_end = next((i + 1 for i, line in enumerate(lines)
                               if line.lower().startswith("; generated by ")), 0)
        out.insert(header_end, stamp)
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
                new_text, stats = process_gcode_text(text, merged, diagnostic_comments=True)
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
