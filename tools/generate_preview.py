"""Record actual puzzle gameplay for the README without modifying its policy.

Optional dependency: python -m pip install Pillow
Run from the repository root: python tools/generate_preview.py
Only clock/event input and CSV logging are replaced for this offline recording.
"""

import os
import sys
from pathlib import Path
from unittest.mock import patch

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame
from PIL import Image
import main


def record():
    frames = []
    agent = None
    frame_number = 0
    finished_frames = 0
    fake_time = 0
    original_agent = main.Agent

    def create_agent(*args, **kwargs):
        nonlocal agent
        agent = original_agent(*args, **kwargs)
        return agent

    def events():
        nonlocal frame_number, finished_frames
        frame_number += 1
        if agent is not None and agent.state == main.FINISHED:
            finished_frames += 1
        if frame_number > 900 or finished_frames > 30:
            return [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)]
        return []

    def ticks():
        nonlocal fake_time
        fake_time += 400
        return fake_time

    def capture():
        if frame_number % 5 == 0 or finished_frames == 1:
            raw = pygame.image.tobytes(main.screen, "RGB")
            frame = Image.frombytes("RGB", main.screen.get_size(), raw)
            frames.append(frame.resize((736, 480), Image.Resampling.LANCZOS))

    main.initialize_display()
    # Timing is compressed solely to record an accelerated preview.
    try:
        with (patch.object(main, "Agent", side_effect=create_agent),
              patch.object(main, "log_iteration"),
              patch.object(main, "clock") as clock,
              patch.object(pygame.event, "get", side_effect=events),
              patch.object(pygame.time, "get_ticks", side_effect=ticks),
              patch.object(pygame.display, "flip", side_effect=capture)):
            clock.tick.return_value = 0
            main.run_game("key.json")
        output = ROOT / "docs" / "demo.gif"
        # Shared palette avoids flicker and makes unchanged regions compress well.
        samples = Image.new("RGB", (736, 480 * 3))
        for index, frame in enumerate((frames[0], frames[len(frames) // 2], frames[-1])):
            samples.paste(frame, (0, index * 480))
        palette = samples.quantize(colors=96)
        frames = [frame.quantize(palette=palette, dither=Image.Dither.NONE) for frame in frames]
        durations = [90] * len(frames)
        durations[0], durations[-1] = 900, 2600
        frames[0].save(output, save_all=True, append_images=frames[1:],
                       duration=durations, loop=0, optimize=True)
        print(f"Saved {output.name}: {len(frames)} frames, {output.stat().st_size // 1024} KiB")
        print(f"Recorded outcome: {agent.state}")
    finally:
        pygame.quit()


if __name__ == "__main__":
    record()
