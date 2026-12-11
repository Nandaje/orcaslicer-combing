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
