# ai.py
# ============================================================
# Full AI Agent Implementation for 15x15 Grid Simulation
# Supports:
# - Combat Mode (player hunting)
# - Key / Door / Flag Mode (goal planning)
# - Learning via tile values
# - Memory persistence
# - Loop detection and iteration reset
# - BFS search (not used to choose exploration moves)
# - Path replay
# ============================================================

import json
import time
import math
from collections import deque

# -------------------------
# Directions
# -------------------------
DIRS = {
    "UP":    (0, -1),
    "DOWN":  (0,  1),
    "LEFT":  (-1, 0),
    "RIGHT": (1,  0),
}

DIR_ORDER = ["UP", "RIGHT", "DOWN", "LEFT"]


# -------------------------
# AI States (Key Mode)
# -------------------------
EXPLORE       = "EXPLORE"
REPLAY_PATH   = "REPLAY_PATH"
FINISHED = "FINISHED"


# ============================================================
# Agent Class
# ============================================================
class Agent:
    def __init__(self, start_pos, grid_w, grid_h, map_id=None):
        # -------------------------
        # Position & Direction
        # -------------------------
        self.start_pos = start_pos
        self.map_id = map_id
        self.pos = start_pos
        self.facing = "DOWN"
        self.enable_decay = False          # controlled by main.py
        self.decay_delay = 2.0             # seconds before decay starts
        self.decay_rate = 1            # how fast values decay
        self.tile_last_seen = {}           # (x,y) -> last time visited
        self.base_tile_value = 2.0
        self.grid_w = grid_w
        self.grid_h = grid_h
        self.tile_last_influenced = {}  # NEW: scent or visit
        self.last_decay_time = time.time()
        self.actual_path = []   # tiles actually walked this iteration


        # -------------------------
        # Health
        # -------------------------
        self.max_hp = 5
        self.hp = 5

        # -------------------------
        # Timing
        # -------------------------
        self.move_delay = 0.30
        self.last_move_time = 0.0

        self.attack_cooldown = 1.0
        self.last_attack_time = 0.0
        self.goal_path = []
        self.goal_index = 0

        # -------------------------
        # Learning Memory
        # -------------------------
        self.tile_values = {}      # (x,y) -> float
        self.visit_count = {}      # (x,y) -> int
        self.known_blocked = set() # walls / rocks / closed doors
        self.known_hazards = set() # hazard tiles
        self.temporary_blocks = {}  # encountered door position -> door type
        self.encountered_doors = {}
        self.successful_steps = 0

        # -------------------------
        # Loop Detection
        # -------------------------
        self.total_steps = 0
        self.no_progress_steps = 0
        self.recent_positions = deque(maxlen=40)
        self.speed_multiplier = 1.0

        # -------------------------
        # Key Mode State
        # -------------------------
        self.state = EXPLORE
        self.has_key1 = False
        self.has_key2 = False
        self.door1_open = False
        self.door2_open = False

        self.key1_pos = None
        self.key2_pos = None
        self.door1_pos = None
        self.door2_pos = None
        self.flag_pos = None

        # -------------------------
        # Search & Replay
        # -------------------------
        self.replay_index = 0

    # ========================================================
    # Utility
    # ========================================================
    def in_bounds(self, x, y):
        return 0 <= x < self.grid_w and 0 <= y < self.grid_h

    def manhattan(self, a, b):
        return abs(a[0] - b[0]) + abs(a[1] - b[1])
    def follow_goal(self, now):
        if not self.goal_path:
            return False

        if now - self.last_move_time < self.move_delay:
            return True

        if self.goal_index >= len(self.goal_path):
            # goal finished → return to exploration
            self.goal_path = []
            self.goal_index = 0
            self.state = EXPLORE
            return False

        self.pos = self.goal_path[self.goal_index]
        self.goal_index += 1
        self.last_move_time = now
        return True


    # ========================================================
    # Learning System
    # ========================================================
    def decay_tiles(self):
        if not self.enable_decay:
            return

        now = time.time()
        dt = now - self.last_decay_time

        if dt <= 0:
            return

        self.last_decay_time = now

        for pos, value in list(self.tile_values.items()):
            if hasattr(self, "protected_tiles") and pos in self.protected_tiles:
                continue
            # Never decay hard blocks
            if value <= -50.0:
                continue

            last_influenced = self.tile_last_influenced.get(pos)
            if last_influenced is None:
                continue

            # Respect decay delay
            if now - last_influenced < self.decay_delay:
                continue

            # Amount to decay THIS FRAME based on real time
            amount = self.decay_rate * dt * self.speed_multiplier


            if value > self.base_tile_value:
                self.tile_values[pos] = max(
                    self.base_tile_value,
                    value - amount
                )
            elif value < self.base_tile_value:
                self.tile_values[pos] = min(
                    self.base_tile_value,
                    value + amount
                )
    def on_goal_reached(self, goal_type):
        if len(self.recent_positions) >= 6:
            self.reinforce_path(list(self.recent_positions))

        self.recent_positions.clear()

        if goal_type == "KEY1":
            self.has_key1 = True
        elif goal_type == "KEY2":
            self.has_key2 = True
        elif goal_type == "DOOR1":
            self.door1_open = True
        elif goal_type == "DOOR2":
            self.door2_open = True


    def record_tile(self, pos):
        now = time.time()
        self.tile_last_seen[pos] = now
        self.tile_last_influenced[pos] = now
        self.visit_count[pos] = self.visit_count.get(pos, 0) + 1

        if self.visit_count[pos] == 1:
            # first exploration
            self.tile_values[pos] = self.base_tile_value
            self.no_progress_steps = 0
        else:
            # loop penalty (soft)
            val = self.tile_values.get(pos, self.base_tile_value)

            val -= 0.5
            if val < -2:
                val = -2

            self.tile_values[pos] = val
            self.tile_last_influenced[pos] = time.time()
            self.no_progress_steps += 1
    def reinforce_path(self, path, base_reward=40, falloff=3):
        """
        Reinforce a successful path backward.
        path: list of (x,y) positions (oldest -> newest)
        """
        for i, pos in enumerate(reversed(path)):
            reward = max(base_reward - i * falloff, 5)

            new_val = self.tile_values.get(pos, self.base_tile_value) + reward
            self.tile_values[pos] = min(new_val, 200)


    def mark_blocked(self, pos):
        self.known_blocked.add(pos)
        self.tile_values[pos] = -999.0
    def mark_temporarily_blocked(self, pos, door_type=None):
        self.tile_values[pos] = -5.0
        if door_type:
            self.temporary_blocks[pos] = door_type
            self.encountered_doors[pos] = door_type

    def unlock_door(self, door_type):
        """Forget restrictions only for doors already encountered. No reward/hint."""
        for pos, kind in list(self.temporary_blocks.items()):
            if kind == door_type:
                del self.temporary_blocks[pos]
                self.tile_values.pop(pos, None)

    def resolve_movement(self, previous_pos, accepted):
        """Keep attempted actions in learning history, actual travel separate."""
        if accepted:
            self.successful_steps += 1
        else:
            self.pos = previous_pos
            if self.actual_path:
                self.actual_path.pop()


    def mark_hazard(self, pos):
        self.known_hazards.add(pos)
        self.tile_values[pos] = self.tile_values.get(pos, 0) - 5.0

    # ========================================================
    # Movement
    # ========================================================
    def can_move(self, x, y):
        if not self.in_bounds(x, y):
            return False
        if (x, y) in self.known_blocked or (x, y) in self.temporary_blocks:
            return False
        return True

    def choose_direction(self, target=None):
        best = None
        best_score = -1e9

        candidates = []

        for d in DIR_ORDER:
            dx, dy = DIRS[d]
            nx, ny = self.pos[0] + dx, self.pos[1] + dy

            if not self.can_move(nx, ny):
                continue

            score = self.tile_values.get((nx, ny), self.base_tile_value + 0.5)


            if target:
                score += (20 - self.manhattan((nx, ny), target))

            candidates.append((nx, ny, d, score))

            if score > best_score:
                best_score = score
                best = (nx, ny, d)

        # normal case
        if best is not None:
            return best

        # escape hatch — boxed in
        if candidates:
            nx, ny, d, _ = max(
                candidates,
                key=lambda p: self.tile_values.get((p[0], p[1]), -999)
            )
            return (nx, ny, d)

        return None


    def step(self, now, target=None):
        if self.state == FINISHED:
            return False

        effective_delay = self.move_delay / self.speed_multiplier
        if (now - self.last_move_time) < effective_delay:
            return False

        if self.no_progress_steps > 10:
            # temporary curiosity boost
            self.base_tile_value = 3.5
        else:
            self.base_tile_value = 2.0

        choice = self.choose_direction(target)
        if not choice:
            return False

        nx, ny, d = choice
        self.facing = d
        self.pos = (nx, ny)
        if self.state == EXPLORE:
            self.actual_path.append(self.pos)


        if self.state == EXPLORE:
            self.record_tile(self.pos)

        self.recent_positions.append(self.pos)
        self.total_steps += 1
        self.last_move_time = now
        self.decay_tiles()
        return True

    # ========================================================
    # Combat
    # ========================================================
    def can_attack(self, player_pos):
        px, py = player_pos
        ax, ay = self.pos

        if abs(px - ax) + abs(py - ay) != 1:
            return False

        dx, dy = DIRS[self.facing]
        return (ax + dx, ay + dy) == (px, py)

    def try_attack(self, now, player_pos):
        if now - self.last_attack_time < self.attack_cooldown:
            return False
        self.last_attack_time = now
        return self.can_attack(player_pos)

    # ========================================================
    # Loop / Reset Detection
    # ========================================================
    def is_stuck(self):
        if self.total_steps > 800:
            return True
        if self.no_progress_steps > 150:
            return True
        if len(self.recent_positions) == self.recent_positions.maxlen:
            if len(set(self.recent_positions)) <= 4:
                return True
        return False

    def reset_iteration(self):
        self.pos = self.start_pos
        self.hp = self.max_hp
        self.state = EXPLORE
        self.has_key1 = False
        self.has_key2 = False
        self.door1_open = False
        self.door2_open = False
        self.total_steps = 0
        self.successful_steps = 0
        self.no_progress_steps = 0
        self.actual_path.clear()
        self.recent_positions.clear()
        self.goal_path.clear()
        self.goal_index = self.replay_index = 0
        # Encountered doors close again; learned walls, hazards and visits persist.
        self.temporary_blocks = dict(self.encountered_doors)
        self.last_move_time = self.last_attack_time = 0.0
        self.last_decay_time = time.time()

    # ========================================================
    # Search Algorithms
    # ========================================================
    def neighbors(self, node):
        for dx, dy in DIRS.values():
            nx, ny = node[0] + dx, node[1] + dy
            if self.in_bounds(nx, ny) and (nx, ny) not in self.known_blocked:
                yield (nx, ny)

    def bfs(self, start, goal):
        q = deque([(start, [start])])
        seen = {start}
        while q:
            cur, path = q.popleft()
            if cur == goal:
                return path
            for n in self.neighbors(cur):
                if n not in seen:
                    seen.add(n)
                    q.append((n, path + [n]))
        return None

    def bfs_sequential(self):
        """
        BFS in strict order:
        START → KEY1 → DOOR1 → KEY2 → DOOR2 → FLAG
        Returns full path or None
        """

        checkpoints = [
            self.key1_pos,
            self.door1_pos,
            self.key2_pos,
            self.door2_pos,
            self.flag_pos,
        ]

        full_path = []
        current = self.start_pos

        for target in checkpoints:
            if target is None:
                return None

            path = self.bfs(current, target)
            if not path:
                return None

            if full_path:
                full_path.extend(path[1:])  # avoid duplicate node
            else:
                full_path.extend(path)

            current = target

        return full_path


    # ========================================================
    # Replay
    # ========================================================
    def replay_step(self, now):
        effective_delay = self.move_delay / self.speed_multiplier
        if now - self.last_move_time < effective_delay:
            return True

        if self.replay_index >= len(self.goal_path):
            return False

        self.pos = self.goal_path[self.replay_index]
        self.replay_index += 1
        self.last_move_time = now
        return True


    # ========================================================
    # Save / Load Memory
    # ========================================================
    def save_memory(self, path):
        data = {
            "version": 1,
            "map_id": self.map_id,
            "grid_size": [self.grid_w, self.grid_h],
            "tile_values": {f"{x},{y}": v for (x, y), v in self.tile_values.items()},
            "visit_count": {f"{x},{y}": v for (x, y), v in self.visit_count.items()},
            "blocked": list(self.known_blocked),
            "hazards": list(self.known_hazards),
            "temporary_blocks": {f"{x},{y}": v for (x, y), v in self.temporary_blocks.items()},
            "encountered_doors": {f"{x},{y}": v for (x, y), v in self.encountered_doors.items()},
        }
        with open(path, "w") as f:
            json.dump(data, f, indent=2)

    def load_memory(self, path):
        with open(path) as f:
            data = json.load(f)

        if (data.get("version") != 1 or data.get("map_id") != self.map_id
                or data.get("grid_size") != [self.grid_w, self.grid_h]):
            raise ValueError("Memory version or map does not match this simulation")

        def position(value):
            if isinstance(value, str):
                value = [int(n) for n in value.split(",")]
            if (not isinstance(value, (list, tuple)) or len(value) != 2
                    or any(type(n) is not int for n in value)
                    or not self.in_bounds(*value)):
                raise ValueError("Invalid memory coordinate")
            return tuple(value)

        values = {position(k): v for k, v in data["tile_values"].items()}
        visits = {position(k): v for k, v in data["visit_count"].items()}
        blocked = {position(p) for p in data["blocked"]}
        hazards = {position(p) for p in data["hazards"]}
        doors = {position(k): v for k, v in data["temporary_blocks"].items()}
        encountered = {position(k): v for k, v in data["encountered_doors"].items()}
        if any(type(v) not in (int, float) or not math.isfinite(v) for v in values.values()):
            raise ValueError("Invalid tile score")
        if any(type(v) is not int or v < 1 for v in visits.values()):
            raise ValueError("Invalid visit count")
        if any(v not in {"Door1", "Door2"} for v in [*doors.values(), *encountered.values()]):
            raise ValueError("Invalid door memory")
        # Validate everything before replacing current memory.
        self.tile_values, self.visit_count = values, visits
        self.known_blocked, self.known_hazards = blocked, hazards
        self.temporary_blocks = doors
        self.encountered_doors = encountered
        now = time.time()
        self.tile_last_influenced = dict.fromkeys(values, now)
        self.tile_last_seen = dict.fromkeys(visits, now)
        self.last_decay_time = now
