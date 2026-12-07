"""Headless asset and event-loop smoke checks; no player window is opened."""

import importlib.util
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")


@unittest.skipUnless(importlib.util.find_spec("pygame"), "Install requirements.txt for display checks")
class DisplayTests(unittest.TestCase):
    def tearDown(self):
        import pygame
        pygame.quit()

    def test_game_import_has_no_display_side_effect(self):
        import pygame
        import main
        self.assertFalse(pygame.display.get_init())

    def test_assets_and_both_modes_start(self):
        import pygame
        import main
        main.initialize_display()
        # One full update/render, then leave through Escape.
        for name in ("map.json", "key.json"):
            batches = [[], [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)]]
            with patch.object(pygame.event, "get", side_effect=batches), patch.object(main, "log_iteration"):
                main.run_game(name)

    def test_editor_assets_and_palette_render(self):
        import maps
        maps.initialize_display()
        maps.draw_grid()
        maps.draw_panel()
        maps.draw_preview((0, 0))

    def test_final_routes_remain_visible_when_they_overlap(self):
        import main
        main.initialize_display()
        path = [(0, 0), (1, 0), (2, 0)]
        original = list(path)
        main.screen.fill((0, 0, 0))
        main.draw_final_paths(path, path, "both")
        red = main.screen.get_at((40, 14))
        blue = main.screen.get_at((40, 26))
        self.assertGreater(red.r, red.b)
        self.assertGreater(blue.b, blue.r)
        self.assertEqual(path, original)
        for view in ("actual", "optimal", "both"):
            main.draw_final_paths(path, [], view)
        main.draw_final_paths([], [])


if __name__ == "__main__":
    unittest.main()
