"""Map validation and an observer-only benchmark. No learning policy here."""

import hashlib
import json
from collections import deque
from pathlib import Path

FLOORS = {"Grass", "Dirt", "Stone"}
OBJECTS = {None, "Wall", "FrontWall", "Rock", "Hazard", "Key1", "Key2",
           "Door1", "Door2", "Flag", "Player", "AI"}
SOLID = {"Wall", "FrontWall", "Rock"}


def load_map(path, combat=False):
    grid = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(grid, list) or len(grid) != 15:
        raise ValueError("Maps must have exactly 15 rows")
    counts = {}
    for row in grid:
        if not isinstance(row, list) or len(row) != 15:
            raise ValueError("Each map row must have exactly 15 tiles")
        for cell in row:
            if not isinstance(cell, dict):
                raise ValueError("Each tile must be an object")
            if cell.get("floor") not in FLOORS or cell.get("object") not in OBJECTS:
                raise ValueError("Unknown floor or object")
            if cell.get("rot", 0) not in (0, 90, 180, 270) or type(cell.get("flip", False)) is not bool:
                raise ValueError("Invalid rotation or flip")
            obj = cell.get("object")
            counts[obj] = counts.get(obj, 0) + 1
    if counts.get("AI", 0) != 1:
        raise ValueError("Place exactly one AI spawn")
    if combat and counts.get("Player", 0) != 1:
        raise ValueError("Combat maps need exactly one Player spawn")
    if not combat:
        for obj in ("Key1", "Key2", "Flag"):
            if counts.get(obj, 0) != 1:
                raise ValueError(f"Puzzle maps need exactly one {obj}")
        for obj in ("Door1", "Door2"):
            if not counts.get(obj):
                raise ValueError(f"Puzzle maps need at least one {obj}")
    return grid


def map_identity(grid):
    return hashlib.sha256(json.dumps(grid, sort_keys=True).encode()).hexdigest()


def shortest_puzzle_path(grid, start):
    """Observer-only BFS, called after success. Never passed back to the agent.

    Hazards reject movement in this game, so they are impassable here too.
    States include inventory; the goal requires both keys and reaching the flag.
    """
    initial = (*start, 0)
    queue = deque([initial])
    parents = {initial: None}
    while queue:
        state = queue.popleft()
        x, y, keys = state
        if grid[y][x]["object"] == "Flag" and keys == 3:
            path = []
            while state is not None:
                path.append(state[:2])
                state = parents[state]
            return path[::-1]
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            nx, ny = x + dx, y + dy
            if not (0 <= ny < len(grid) and 0 <= nx < len(grid[ny])):
                continue
            obj = grid[ny][nx]["object"]
            if obj in SOLID or obj == "Hazard":
                continue
            if obj == "Door1" and not keys & 1 or obj == "Door2" and not keys & 2:
                continue
            inventory = keys | (1 if obj == "Key1" else 2 if obj == "Key2" else 0)
            nxt = (nx, ny, inventory)
            if nxt not in parents:
                parents[nxt] = (x, y, keys)
                queue.append(nxt)
    return None
