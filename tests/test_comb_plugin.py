import sys
import importlib.util
from pathlib import Path

P = Path(__file__).parents[1] / "comb_plugin.py"
spec = importlib.util.spec_from_file_location("comb_plugin", P)
mod = importlib.util.module_from_spec(spec)
sys.modules["comb_plugin"] = mod
spec.loader.exec_module(mod)


def test_combs_travel_along_wall():
    gcode = """;LAYER_CHANGE
;Z:0.2
G1 Z0.2
;TYPE:Inner wall
G1 X0 Y0 E1
G1 X10 Y0 E1
G1 X10 Y10 E1
;TYPE:Travel
G0 X0 Y0 F9000
"""
    out, stats = mod.process_gcode_text(gcode, {
        **mod.DEFAULT_CONFIG,
        "min_travel_distance": 0,
        "max_comb_distance": 50,
    })
    assert stats["combed"] == 1
    assert "; comb" in out
    assert "G1 X10.000 Y0.000" in out


def test_off_leaves_gcode_unchanged():
    gcode = "G0 X10 Y10 F9000\n"
    out, stats = mod.process_gcode_text(gcode, {
        **mod.DEFAULT_CONFIG,
        "combing_mode": "off",
    })
    assert out == gcode
    assert stats["combed"] == 0


def test_z_hops_when_no_comb_path():
    gcode = ";Z:0.2\nG1 Z0.2\nG0 X20 Y20 F9000\n"
    out, stats = mod.process_gcode_text(gcode, {
        **mod.DEFAULT_CONFIG,
        "min_travel_distance": 0,
        "z_hop_when_blocked": True,
    })
    assert stats["hopped"] >= 1
    assert "comb z-hop up" in out
    assert "comb z-hop down" in out


def test_single_wall_combing_fallback():
    gcode = """;LAYER_CHANGE
;Z:0.2
G1 Z0.2
;TYPE:Outer wall
G1 X0 Y0 E1
G1 X15 Y0 E1
G1 X15 Y15 E1
;TYPE:Travel
G0 X0 Y0 F9000
"""
    out, stats = mod.process_gcode_text(gcode, {
        **mod.DEFAULT_CONFIG,
        "combing_mode": "not_in_outermost_wall",
        "min_travel_distance": 0,
        "max_comb_distance": 50,
    })
    assert stats["combed"] == 1
    assert "; comb" in out
    assert "G1 X15.000 Y0.000" in out


def test_multilayer_leading_dot_floats_and_zhops():
    gcode = """G90 ; absolute
M83 ; relative E
G1 Z50 F240
G1 Y140 E10 F1500 ; prime
;LAYER_CHANGE
;Z:0.2
G1 Z.6 F9000
G1 X0 Y0 Z.6
G1 Z.2
;TYPE:Outer wall
G1 X10 Y0 E.05
G1 X10 Y10 E.05
;WIPE_START
G1 X10 Y9 E-.02
;WIPE_END
G1 Z.6 F9000
G1 X0 Y0 Z.6
G1 Z.2
;LAYER_CHANGE
;Z:0.4
G1 Z.4
;TYPE:Outer wall
G1 X0 Y0 E.05
G1 X10 Y0 E.05
G1 X10 Y10 E.05
G0 X0 Y0 F9000
;TYPE:Custom
G1 Z2.4 F600 ; end
G1 X5 Y176 F9000 ; present print
"""
    out, stats = mod.process_gcode_text(gcode, {
        **mod.DEFAULT_CONFIG,
        "min_travel_distance": 1.0,
        "max_comb_distance": 50,
    })
    layers = mod.parse_gcode(gcode.splitlines())
    assert len(layers) == 3  # start block + 2 layers (Z-hops did not split layers)
    assert stats["combed"] == 2  # 1 combed travel on layer 1, 1 on layer 2
    assert "G1 X10 Y9 E-.02" in out  # wipe untouched
    assert "G1 X5 Y176 F9000 ; present print" in out  # end gcode untouched
    assert "G1 Z.4" in out  # layer 2 Z preserved


def test_preserves_z_on_combined_xyz_travel():
    gcode = """;LAYER_CHANGE
;Z:0.2
G1 Z0.2
;TYPE:Inner wall
G1 X0 Y0 E1
G1 X10 Y0 E1
G1 X10 Y10 E1
;LAYER_CHANGE
;Z:0.4
G1 X0 Y0 Z0.4 F9000
;TYPE:Inner wall
G1 X10 Y0 E1
"""
    out, stats = mod.process_gcode_text(gcode, {
        **mod.DEFAULT_CONFIG,
        "min_travel_distance": 0,
        "max_comb_distance": 50,
    })
    assert "G1 X0 Y0 Z0.4 F9000" in out  # Z-changing travel must not have Z stripped
    assert stats["combed"] == 0


def test_sparse_wall_segments_snap_to_edges_not_vertices():
    # A long narrow neutral calibration tray; both travel endpoints lie
    # near the middle of a long edge, far from any emitted vertex.
    gcode = """G90
M83
;LAYER_CHANGE
;Z:0.2
G1 Z0.2
;TYPE:Outer wall
G1 X100 Y0 E1
G1 X100 Y10 E1
G1 X0 Y10 E1
G1 X0 Y0 E1
;TYPE:Internal infill
G1 X20 Y9 E1
G0 X80 Y9 F9000
"""
    out, stats = mod.process_gcode_text(gcode, {
        **mod.DEFAULT_CONFIG, "max_comb_distance": 600,
    })
    assert stats["combed"] == 1
    assert "G1 X20.000 Y10.000 F9000 ; comb" in out
    assert "G1 X80.000 Y10.000 F9000 ; comb" in out
    assert "G1 X80.000 Y9.000 F9000 ; comb" in out
    assert "G0 X80 Y9 F9000" not in out


def test_closed_wall_can_wrap_across_seam():
    poly = [(0, 0), (100, 0), (100, 10), (0, 10), (0, 0)]
    path, length = mod.comb_along_polyline(poly, (2, 0), (0, 8))
    assert abs(length - 10) < 1e-6
    assert (0, 0) in path
    assert (100, 0) not in path


def test_route_length_includes_approach_and_departure():
    path, length = mod.comb_along_polyline([(0, 0), (100, 0)], (20, 2), (80, 3))
    assert abs(length - 65) < 1e-6
    assert path == [(20, 2), (20, 0), (80, 0), (80, 3)]


def test_wall_fragments_are_not_joined_across_real_gaps():
    poly = [(0, 0), (10, 0), (10, 10)]
    path, length = mod.comb_along_polyline(poly, (1, 0), (10, 9))
    assert abs(length - 18) < 1e-6
    assert (10, 0) in path


def test_distant_endpoints_still_skip():
    assert mod.comb_along_polyline([(0, 0), (100, 0)], (20, 9), (80, 1)) is None


def test_rewritten_travel_keeps_inherited_feed():
    gcode = """M83
;LAYER_CHANGE
;Z:0.2
G1 Z0.2
;TYPE:Outer wall
G1 X10 Y0 E1
G1 X10 Y10 E1 F4321
;TYPE:Travel
G0 X0 Y0
G1 X0 Y1 E1
"""
    out, stats = mod.process_gcode_text(gcode, {**mod.DEFAULT_CONFIG, "max_comb_distance": 50})
    assert stats["combed"] == 1
    assert all(" F" not in line for line in out.splitlines() if line.endswith("; comb"))
    assert "G1 X0 Y1 E1" in out


def test_stationary_commands_do_not_fragment_wall():
    gcode = """M83
;LAYER_CHANGE
;Z:0.2
G1 Z0.2
;TYPE:Outer wall
G1 X100 Y0 E1
G1 F1800
G1 X100 Y10 E1
G1 X0 Y10 E1
G1 X0 Y0 E1
;TYPE:Internal infill
G1 X20 Y1 E1
G0 X80 Y9 F9000
"""
    out, stats = mod.process_gcode_text(gcode, {**mod.DEFAULT_CONFIG, "max_comb_distance": 600})
    assert stats["combed"] == 1
    assert "G1 X20.000 Y0.000 F9000 ; comb" in out
    assert "G1 X100.000 Y0.000 F9000 ; comb" in out or "G1 X0.000 Y0.000 F9000 ; comb" in out


def test_total_route_over_limit_leaves_original():
    gcode = """M83
;LAYER_CHANGE
;Z:0.2
G1 Z0.2
;TYPE:Outer wall
G1 X100 Y0 E1
G1 X100 Y10 E1
G1 X0 Y10 E1
G1 X0 Y0 E1
;TYPE:Internal infill
G1 X20 Y9 E1
G0 X80 Y9 F9000
"""
    out, stats = mod.process_gcode_text(gcode, {**mod.DEFAULT_CONFIG, "max_comb_distance": 61})
    assert stats["combed"] == 0
    assert "G0 X80 Y9 F9000" in out
    out, stats = mod.process_gcode_text(gcode, {**mod.DEFAULT_CONFIG, "max_comb_distance": 62})
    assert stats["combed"] == 1


def test_closed_wall_wrap_works_in_reverse():
    poly = [(0, 0), (100, 0), (100, 10), (0, 10), (0, 0)]
    path, length = mod.comb_along_polyline(poly, (0, 8), (2, 0))
    assert abs(length - 10) < 1e-6
    assert (0, 0) in path
    assert (100, 0) not in path


def test_nonstationary_travels_do_not_bridge_disconnected_wall():
    gcode = """M83
;LAYER_CHANGE
;Z:0.2
G1 Z0.2
;TYPE:Outer wall
G1 X10 Y0 E1
G0 X40 Y0 F9000
G1 X50 Y0 E1
G0 X0 Y0 F9000
"""
    layer = mod.parse_gcode(gcode.splitlines())[0]
    groups = mod.build_wall_polylines(layer)
    assert groups["outer wall"] == [[(0, 0), (10, 0)], [(40, 0), (50, 0)]]
    out, stats = mod.process_gcode_text(gcode, {**mod.DEFAULT_CONFIG, "max_comb_distance": 600})
    assert stats["combed"] == 0
    assert "G0 X0 Y0 F9000" in out
