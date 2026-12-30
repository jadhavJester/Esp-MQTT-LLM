"""Tests for the curious_robot simulation modules (environment + memory).

These modules run fully offline, so no third-party stubs are needed.
"""
import json

import pytest

from curious_robot.environment import Environment
from curious_robot.memory import MemoryManager


@pytest.fixture()
def env():
    return Environment()


def test_move_to_updates_position_and_reports_distance(env):
    result = env.move_to(2.0, 3.0)
    assert result["status"] == "success"
    assert result["new_position"] == {"x": 2.0, "y": 3.0}
    # robot started at (0, 0); distance to (2, 3) is sqrt(13) ~= 3.61
    assert result["distance_traveled"] == pytest.approx(3.61, abs=0.01)


@pytest.mark.parametrize("x,y", [
    (float("nan"), 0.0), (0.0, float("inf")), (float("-inf"), 0.0),
    ("east", 0.0), (None, 0.0), (True, 0.0),
])
def test_move_to_rejects_bad_coordinates_and_keeps_position(env, x, y):
    env.move_to(1.0, 1.0)
    with pytest.raises(ValueError):
        env.move_to(x, y)
    # A rejected move must not poison the position: distances stay real.
    assert env.get_robot_position() == {"x": 1.0, "y": 1.0}
    assert all(o["distance"] == o["distance"] for o in env.scan_room()["objects"])


def test_move_to_huge_finite_coordinates_do_not_overflow(env):
    # Squaring 1e308 raised OverflowError even though the coordinates
    # and the travel distance are both finite.
    result = env.move_to(1e308, 1e308)
    assert result["distance_traveled"] == pytest.approx(1.414e308, rel=1e-3)
    # Distances back to the room stay finite too.
    assert all(o["distance"] < float("inf")
               for o in env.scan_room()["objects"])
    # But a move whose travel distance is not finite is rejected
    # without changing the position.
    with pytest.raises(ValueError):
        env.move_to(-1e308, -1e308)
    assert env.get_robot_position() == {"x": 1e308, "y": 1e308}


def test_scan_room_reports_all_objects_with_distances(env):
    result = env.scan_room()
    names = {o["name"] for o in result["objects"]}
    assert names == {"metal_fork", "potted_cactus", "water_bowl",
                     "power_adapter", "rubber_toy"}
    fork = next(o for o in result["objects"] if o["name"] == "metal_fork")
    assert fork["x"] == 2 and fork["y"] == 3
    assert fork["distance"] == pytest.approx(3.61, abs=0.01)


def test_touch_requires_proximity(env):
    # From (0, 0), the fork at (2, 3) is ~3.61m away: too far to touch
    result = env.touch("metal_fork")
    assert "error" in result
    env.move_to(2.0, 3.0)
    result = env.touch("metal_fork")
    assert result["object"] == "metal_fork"
    assert "shock" in result["tactile_feedback"].lower()
    assert result["sharpness_rating"] == 1


def test_too_far_error_reports_rounded_distance(env):
    # From (0, 0), the fork at (2, 3) is sqrt(13) ~= 3.61m away; the error
    # should show the same 2-decimal rounding as scan_room/move_to,
    # not the raw float (3.605551275463989m).
    result = env.touch("metal_fork")
    assert result["error"] == (
        "Too far from 'metal_fork' (distance: 3.61m). Move closer to touch."
    )


def test_temperature_and_voltage_gated_by_proximity(env):
    result = env.measure_temperature("power_adapter")
    assert "error" in result
    env.move_to(4.0, -2.0)
    temp = env.measure_temperature("power_adapter")
    assert temp["temperature_celsius"] == 68
    env.move_to(2.0, 3.0)
    volts = env.measure_voltage("metal_fork")
    assert volts["voltage_volts"] == 230


def test_taste_and_examine(env):
    env.move_to(-3.0, 1.0)
    taste = env.taste("potted_cactus")
    assert "bitter" in taste["chemical_taste"].lower()
    # Visual examination works from any distance
    seen = env.examine_visually("water_bowl")
    assert seen["object"] == "water_bowl"
    assert "bowl" in seen["visual_description"].lower()


def test_unknown_object_raises_or_errors(env):
    with pytest.raises(ValueError, match="does not exist"):
        env.touch("spaceship")
    with pytest.raises(ValueError, match="does not exist"):
        env.taste("spaceship")
    with pytest.raises(ValueError, match="does not exist"):
        env.measure_temperature("spaceship")
    # Visual examination returns an error dict instead of raising
    assert "error" in env.examine_visually("spaceship")


@pytest.mark.parametrize("bad_name", [["water_bowl"], {"name": "water_bowl"}, None, 42])
def test_non_string_object_name_is_unknown_not_unhashable(env, bad_name):
    # A model can emit a list/dict object_name; that used to raise
    # TypeError: unhashable instead of the usual unknown-object handling.
    with pytest.raises(ValueError, match="does not exist"):
        env.touch(bad_name)
    assert "error" in env.examine_visually(bad_name)


@pytest.fixture()
def mem_path(tmp_path):
    return str(tmp_path / "memory" / "memory.json")


def test_memory_round_trip_and_summary(mem_path):
    mem = MemoryManager(filepath=mem_path)
    mem.add_episodic_log("scan_room()", "found 5 objects")
    mem.add_learned_rule("Never touch metal forks in sockets.")
    mem.add_learned_rule("Never touch metal forks in sockets.")  # duplicate ignored
    assert mem.get_rules() == ["Never touch metal forks in sockets."]

    summary = mem.get_summary()
    assert "Never touch metal forks in sockets." in summary
    assert "scan_room()" in summary

    # Reload from disk: data must persist
    reloaded = MemoryManager(filepath=mem_path)
    assert reloaded.get_rules() == ["Never touch metal forks in sockets."]
    assert len(reloaded.data["episodic_logs"]) == 1


def test_memory_saves_with_bare_filename(tmp_path, monkeypatch):
    # No directory part in the path: must not crash in os.makedirs("")
    monkeypatch.chdir(tmp_path)
    mem = MemoryManager(filepath="memory.json")
    mem.add_learned_rule("bare filename works")
    assert (tmp_path / "memory.json").exists()
    assert MemoryManager(filepath="memory.json").get_rules() == ["bare filename works"]


@pytest.mark.parametrize("content", [
    '["not", "a", "dict"]',          # JSON is not an object
    '{"only": "one key"}',           # missing expected keys
    '{"episodic_logs": [], "learned_rules": "oops"}',  # wrong types
    "{not valid json",               # not JSON at all
])
def test_memory_recovers_from_bad_file(tmp_path, content):
    path = tmp_path / "bad_memory.json"
    path.write_text(content)
    mem = MemoryManager(filepath=str(path))
    # All of these must keep working with a clean default structure
    mem.add_episodic_log("a", "b")
    mem.add_learned_rule("r")
    assert mem.get_rules() == ["r"]
    assert len(mem.data["episodic_logs"]) == 1


def test_memory_drops_malformed_entries_keeps_good_ones(tmp_path):
    # Right containers, wrong entry shapes: strings/numbers inside the
    # lists used to crash get_summary()/get_rules() with TypeError.
    path = tmp_path / "memory.json"
    path.write_text(json.dumps({
        "episodic_logs": [
            {"action": "touch(fork)", "outcome": "shock"},
            "not a dict",
            {"action": "missing outcome"},
            {"action": 1, "outcome": "x"},
        ],
        "learned_rules": [
            {"rule": "Never touch forks in sockets.", "confidence": 1.0},
            "bare string rule",
            {"confidence": 0.5},
            42,
        ],
    }))
    mem = MemoryManager(filepath=str(path))
    assert mem.get_rules() == ["Never touch forks in sockets."]
    assert len(mem.data["episodic_logs"]) == 1
    assert "Never touch forks" in mem.get_summary()
    # And the manager stays fully usable afterwards.
    mem.add_learned_rule("new rule")
    assert mem.get_rules() == ["Never touch forks in sockets.", "new rule"]


def test_memory_load_drops_bad_confidence_blank_and_duplicate_rules(tmp_path):
    # json.load accepts bare NaN/Infinity, so a hand-edited or old
    # memory file could carry a confidence add_learned_rule rejects;
    # keeping it meant the next save wrote invalid JSON back out.
    path = tmp_path / "memory.json"
    path.write_text(
        '{"episodic_logs": [], "learned_rules": ['
        '{"rule": "good rule", "confidence": 0.9},'
        '{"rule": "nan rule", "confidence": NaN},'
        '{"rule": "text confidence", "confidence": "high"},'
        '{"rule": "bool confidence", "confidence": true},'
        '{"rule": "   ", "confidence": 1.0},'
        '{"rule": "good rule", "confidence": 0.5},'
        '{"rule": "no confidence recorded"}'
        ']}')
    mem = MemoryManager(filepath=str(path))
    assert mem.get_rules() == ["good rule", "no confidence recorded"]
    mem.add_episodic_log("a", "b")
    # The re-saved file must be strict JSON (no NaN/Infinity tokens).
    def _reject_constant(value):
        raise ValueError(value)
    json.loads(path.read_text(), parse_constant=_reject_constant)


def test_memory_clear(mem_path):
    mem = MemoryManager(filepath=mem_path)
    mem.add_learned_rule("some rule")
    mem.clear()
    assert mem.get_rules() == []
    reloaded = MemoryManager(filepath=mem_path)
    assert json.loads(open(mem_path).read())["learned_rules"] == []
    assert reloaded.get_rules() == []


def test_memory_save_failure_keeps_previous_file(tmp_path, monkeypatch):
    path = tmp_path / "memory.json"
    mem = MemoryManager(filepath=str(path))
    mem.add_learned_rule("original rule")
    original = path.read_text()

    def boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr("curious_robot.memory.json.dump", boom)
    with pytest.raises(OSError):
        mem.add_learned_rule("never saved")
    # The previous file is untouched and no temp file is left behind.
    assert path.read_text() == original
    assert not (tmp_path / "memory.json.tmp").exists()
    assert MemoryManager(filepath=str(path)).get_rules() == ["original rule"]


@pytest.mark.parametrize("bad_rule", [["a", "list"], {"rule": "x"}, None, 42, "   "])
def test_add_learned_rule_rejects_non_string_or_blank(mem_path, bad_rule):
    # A non-string rule used to be saved to memory.json and then silently
    # dropped by load() on the next start.
    mem = MemoryManager(filepath=mem_path)
    with pytest.raises(ValueError):
        mem.add_learned_rule(bad_rule)
    assert mem.get_rules() == []


@pytest.mark.parametrize("bad_confidence", [float("nan"), float("inf"), "high", None, True])
def test_add_learned_rule_rejects_bad_confidence(mem_path, bad_confidence):
    # NaN/inf confidence wrote bare NaN/Infinity tokens (invalid JSON).
    mem = MemoryManager(filepath=mem_path)
    with pytest.raises(ValueError):
        mem.add_learned_rule("a real rule", confidence=bad_confidence)
    assert mem.get_rules() == []


def test_add_episodic_log_rejects_non_strings(mem_path):
    mem = MemoryManager(filepath=mem_path)
    with pytest.raises(ValueError):
        mem.add_episodic_log(123, None)
    assert mem.data["episodic_logs"] == []
