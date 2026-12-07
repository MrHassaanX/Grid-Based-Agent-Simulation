import json
import copy
import struct
import tempfile
import unittest
from pathlib import Path

from ai import Agent
from world import load_map, map_identity, shortest_puzzle_path

ROOT = Path(__file__).resolve().parents[1]


class AgentTests(unittest.TestCase):
    def test_fresh_agent_has_no_map_hints(self):
        agent = Agent((1, 1), 15, 15)
        self.assertFalse(agent.tile_values)
        self.assertFalse(agent.known_blocked)
        self.assertFalse(agent.temporary_blocks)
        self.assertIsNone(agent.key1_pos)
        self.assertIsNone(agent.flag_pos)
        # Existing UP/RIGHT/DOWN/LEFT tie order is preserved.
        self.assertEqual(agent.choose_direction(), (1, 0, "UP"))

    def test_existing_visit_penalty_is_preserved(self):
        agent = Agent((0, 0), 2, 1)
        agent.record_tile((1, 0))
        self.assertEqual(agent.tile_values[(1, 0)], 2.0)
        agent.record_tile((1, 0))
        self.assertEqual(agent.tile_values[(1, 0)], 1.5)

    def test_wall_attempt_is_learned_but_not_walked(self):
        agent = Agent((0, 0), 2, 1)
        self.assertTrue(agent.step(1))
        agent.mark_blocked(agent.pos)
        agent.resolve_movement((0, 0), False)
        self.assertEqual(agent.pos, (0, 0))
        self.assertEqual(agent.actual_path, [])
        self.assertEqual(agent.total_steps, 1)
        self.assertEqual(agent.successful_steps, 0)
        self.assertIn((1, 0), agent.known_blocked)
        self.assertEqual(agent.visit_count[(1, 0)], 1)

    def test_successful_movement_is_counted(self):
        agent = Agent((0, 0), 2, 1)
        agent.step(1)
        agent.resolve_movement((0, 0), True)
        self.assertEqual(agent.successful_steps, 1)
        self.assertEqual(agent.actual_path, [(1, 0)])

    def test_doors_are_encountered_unlocked_and_reclosed(self):
        agent = Agent((0, 0), 3, 1)
        agent.mark_temporarily_blocked((1, 0), "Door1")
        self.assertFalse(agent.can_move(1, 0))
        agent.unlock_door("Door1")
        self.assertTrue(agent.can_move(1, 0))
        self.assertNotIn((1, 0), agent.tile_values)  # no door reward
        agent.record_tile((2, 0))
        agent.reset_iteration()
        self.assertFalse(agent.can_move(1, 0))
        self.assertEqual(agent.visit_count[(2, 0)], 1)

    def test_hazard_penalty_is_not_a_hard_movement_hint(self):
        agent = Agent((0, 0), 2, 1)
        agent.mark_hazard((1, 0))
        self.assertTrue(agent.can_move(1, 0))
        self.assertEqual(agent.tile_values[(1, 0)], -5.0)

    def test_memory_roundtrip_and_wrong_map_rejection(self):
        agent = Agent((0, 0), 3, 1, map_id="map-a")
        agent.record_tile((1, 0))
        agent.mark_blocked((2, 0))
        agent.mark_temporarily_blocked((1, 0), "Door1")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "memory.json"
            agent.save_memory(path)
            restored = Agent((0, 0), 3, 1, map_id="map-a")
            restored.load_memory(path)
            self.assertEqual(restored.tile_values, agent.tile_values)
            self.assertEqual(restored.visit_count, agent.visit_count)
            self.assertEqual(restored.encountered_doors, agent.encountered_doors)
            with self.assertRaises(ValueError):
                Agent((0, 0), 3, 1, map_id="map-b").load_memory(path)
            data = json.loads(path.read_text())
            data["tile_values"]["999,0"] = 1
            path.write_text(json.dumps(data))
            before = dict(restored.tile_values)
            with self.assertRaises(ValueError):
                restored.load_memory(path)
            self.assertEqual(restored.tile_values, before)


class WorldTests(unittest.TestCase):
    def test_supplied_maps_validate(self):
        for name, combat in (("map.json", True), ("key.json", False)):
            grid = load_map(ROOT / "maps" / name, combat=combat)
            self.assertEqual(len(grid), 15)
            changed = copy.deepcopy(grid)
            changed[0][0]["flip"] = not changed[0][0].get("flip", False)
            self.assertNotEqual(map_identity(grid), map_identity(changed))

    def test_asset_names_match_case_and_sprite_sheets_fit(self):
        assets = ROOT / "assets"
        expected = {
            "tiles": ["Grass.png", "Dirt.png", "stone.png"],
            "objects": ["wall.png", "frontwall.png", "rock.png", "hazard.png",
                        "key.png", "door.png", "flag.png"],
            "characters": ["Player.png", "AI.png"],
            "extra": ["prey_slaughtered.png"],
        }
        for directory, names in expected.items():
            actual = {p.name for p in (assets / directory).iterdir()}
            for name in names:
                self.assertIn(name, actual)
        for name in expected["characters"]:
            header = (assets / "characters" / name).read_bytes()[:24]
            self.assertEqual(header[:8], b"\x89PNG\r\n\x1a\n")
            width, height = struct.unpack(">II", header[16:24])
            self.assertGreaterEqual(width, 256)
            self.assertGreaterEqual(height, 256)
            self.assertEqual(width % 64, 0)
            self.assertEqual(height % 64, 0)

    def test_benchmark_respects_locked_doors_and_inventory(self):
        def cell(obj=None):
            return {"floor": "Grass", "object": obj}
        grid = [[cell(), cell("Door1"), cell("Flag")],
                [cell("Key1"), cell("Key2"), cell("Wall")]]
        before = json.dumps(grid)
        path = shortest_puzzle_path(grid, (0, 0))
        self.assertIsNotNone(path)
        self.assertEqual(path[-1], (2, 0))
        self.assertLess(path.index((0, 1)), path.index((1, 0)))
        self.assertIn((1, 1), path)
        self.assertEqual(json.dumps(grid), before)

    def test_benchmark_does_not_cross_hazards(self):
        grid = [[{"object": obj} for obj in (None, "Hazard", "Flag")]]
        self.assertIsNone(shortest_puzzle_path(grid, (0, 0)))

    def test_incomplete_editor_map_is_rejected(self):
        grid = [[{"floor": "Grass", "object": None} for _ in range(15)]
                for _ in range(15)]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "empty.json"
            path.write_text(json.dumps(grid))
            with self.assertRaisesRegex(ValueError, "AI spawn"):
                load_map(path)


if __name__ == "__main__":
    unittest.main()
