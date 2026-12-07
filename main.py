import pygame
import sys
import time
import csv
import argparse
import copy
from datetime import datetime, timezone
from world import load_map, map_identity, shortest_puzzle_path
from pathlib import Path
from ai import (
    Agent,
    EXPLORE,
    REPLAY_PATH,
    FINISHED,
)


TILE = 40
GRID_W = GRID_H = 15
SIDEBAR_W = 320

SCREEN_W = GRID_W * TILE + SIDEBAR_W
SCREEN_H = GRID_H * TILE
FPS = 60
CHAR_SCALE = 1.3
CHAR_SIZE = int(TILE * CHAR_SCALE)
CHAR_OFFSET = (CHAR_SIZE - TILE) // 2


BASE = Path(__file__).parent
ASSETS = BASE / "assets"
MAPS = BASE / "maps"
ITER_DIR = BASE / "iterations"
CSV_PATH = ITER_DIR / "runs.csv"


def log_iteration(agent, iteration, outcome, benchmark=None):
    ITER_DIR.mkdir(exist_ok=True)
    exists = CSV_PATH.exists()
    with CSV_PATH.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not exists:
            writer.writerow(["timestamp_utc", "map_id", "iteration", "outcome",
                             "attempts", "moves", "tiles_learned", "hp_remaining",
                             "key1", "key2", "benchmark_moves"])
        writer.writerow([datetime.now(timezone.utc).isoformat(), agent.map_id,
                         iteration, outcome, agent.total_steps, agent.successful_steps,
                         len(agent.tile_values), agent.hp, agent.has_key1,
                         agent.has_key2, benchmark])


player_anim_timer = 0.0
ai_anim_timer = 0.0
ANIM_DELAY = 0.15  # try 0.15-0.2

KEY1  = "Key1"
KEY2  = "Key2"
DOOR1 = "Door1"
DOOR2 = "Door2"
FLAG  = "Flag"

def initialize_display():
    global screen, clock, font, font_big, tiles, PREY_IMG, player_frames, ai_frames
    pygame.init()
    screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
    pygame.display.set_caption("AI Agent Simulation")
    clock = pygame.time.Clock()
    font = pygame.font.SysFont(None, 20)
    font_big = pygame.font.SysFont(None, 28)
    load_assets()

# ============================================================
# SPRITE SHEET UTILS
# ============================================================
def slice_sheet(path, tile_px=64):
    sheet = pygame.image.load(str(path)).convert_alpha()
    frames = []
    for row in range(4):
        row_frames = []
        for col in range(4):
            rect = pygame.Rect(col * tile_px, row * tile_px, tile_px, tile_px)
            frame = sheet.subsurface(rect)
            size = int(TILE * CHAR_SCALE)
            frame = pygame.transform.scale(frame, (size, size))

            row_frames.append(frame)
        frames.append(row_frames)
    return frames

DIR_TO_ROW = {
    "DOWN": 0,
    "LEFT": 1,
    "RIGHT": 2,
    "UP": 3,
}

# ============================================================
# ASSET LOADING
# ============================================================
def load_img(path):
    img = pygame.image.load(str(path)).convert_alpha()
    return pygame.transform.scale(img, (TILE, TILE))


def draw_shortcuts(is_combat, finished=False):
    """Compact help in the sidebar; never covers the map or changes simulation."""
    rows = [("Arrows", "Move player")] if is_combat else [
        ("S / L", "Save / load memory"),
        ("R", "Restart; keep learning"),
    ]
    rows += [("V", "Show / hide tile scores"),
             ("1 / 5 / 0", "AI speed: 1x / 5x / 50x"),
             ("Esc", "Back / exit custom map")]
    if finished:
        rows = [("A / O / C", "Actual / optimal / both")] + rows
    left = GRID_W * TILE + 12
    height = 38 + len(rows) * 24
    top = SCREEN_H - height - 12
    pygame.draw.rect(screen, (30, 33, 42), (left, top, SIDEBAR_W - 24, height), border_radius=8)
    screen.blit(font.render("SHORTCUTS", True, (130, 195, 230)), (left + 10, top + 10))
    for index, (key, action) in enumerate(rows):
        y = top + 34 + index * 24
        screen.blit(font.render(key, True, (245, 215, 135)), (left + 10, y))
        screen.blit(font.render(action, True, (205, 210, 220)), (left + 85, y))


def draw_final_paths(actual_path, optimal_path, view="both"):
    """Draw each route once on separate lanes, including its starting tile."""
    layer = pygame.Surface((GRID_W * TILE, GRID_H * TILE), pygame.SRCALPHA)
    routes = []
    if view in {"both", "actual"}:
        routes.append((actual_path, (255, 110, 100), -6 if view == "both" else 0))
    if view in {"both", "optimal"}:
        routes.append((optimal_path, (80, 190, 255), 6 if view == "both" else 0))
    for path, color, offset in routes:
        # Unique tile fills avoid darkening tiles every time a route revisits them.
        for x, y in set(path):
            pygame.draw.rect(layer, (*color, 35), (x * TILE, y * TILE, TILE, TILE))
    # Draw all lines after the fills so the second route cannot erase the first.
    for path, color, offset in routes:
        points = [(x * TILE + TILE // 2 + offset,
                   y * TILE + TILE // 2 + offset) for x, y in path]
        if len(points) > 1:
            pygame.draw.lines(layer, (*color, 240), False, points, 3)
        for start, end in zip(points, points[1:]):
            direction = pygame.Vector2(end) - start
            if not direction.length_squared():
                continue
            direction = direction.normalize()
            normal = pygame.Vector2(-direction.y, direction.x)
            tip = pygame.Vector2(start).lerp(end, 0.65)
            pygame.draw.polygon(layer, (*color, 255),
                                [tip, tip - direction * 7 + normal * 4,
                                 tip - direction * 7 - normal * 4])
    screen.blit(layer, (0, 0))
    if actual_path:
        for label, pos, color in (("S", actual_path[0], (100, 235, 160)),
                                  ("F", actual_path[-1], (255, 215, 100))):
            center = (pos[0] * TILE + TILE // 2, pos[1] * TILE + TILE // 2)
            pygame.draw.circle(screen, (18, 20, 26), center, 11)
            pygame.draw.circle(screen, color, center, 11, 2)
            text = font.render(label, True, color)
            screen.blit(text, text.get_rect(center=center))

def load_assets():
    global tiles, PREY_IMG, player_frames, ai_frames
    tiles = {
        "Grass": load_img(ASSETS / "tiles/Grass.png"),
        "Dirt": load_img(ASSETS / "tiles/Dirt.png"),
        "Stone": load_img(ASSETS / "tiles/stone.png"),

        "Wall": load_img(ASSETS / "objects/wall.png"),
        "FrontWall": load_img(ASSETS / "objects/frontwall.png"),
        "Rock": load_img(ASSETS / "objects/rock.png"),
        "Hazard": load_img(ASSETS / "objects/hazard.png"),

        "Key1": load_img(ASSETS / "objects/key.png"),
        "Key2": load_img(ASSETS / "objects/key.png"),
        "Door1": load_img(ASSETS / "objects/door.png"),
        "Door2": load_img(ASSETS / "objects/door.png"),
        "Flag": load_img(ASSETS / "objects/flag.png"),
    }
    PREY_IMG = pygame.image.load(
        ASSETS / "extra/prey_slaughtered.png"
    ).convert_alpha()
    player_frames = slice_sheet(ASSETS / "characters/Player.png")
    ai_frames = slice_sheet(ASSETS / "characters/AI.png")

BLOCKING_OBJECTS = {"Wall", "FrontWall", "Rock", "Door1", "Door2"}
def show_prey_slaughtered(screen, stats):
    clock = pygame.time.Clock()

    # dark overlay
    overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 180))  # dim strength

    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if e.type == pygame.KEYDOWN:
                return  # exit screen

        screen.blit(overlay, (0, 0))

        # image centered
        img_rect = PREY_IMG.get_rect(center=(SCREEN_W // 2, SCREEN_H // 2 - 80))
        screen.blit(PREY_IMG, img_rect)

        # stats text
        y = img_rect.bottom + 20
        for line in stats:
            txt = font.render(line, True, (220, 220, 220))
            screen.blit(txt, (SCREEN_W // 2 - txt.get_width() // 2, y))
            y += 24

        pygame.display.flip()
        clock.tick(60)
def show_ai_death_flash(screen, iteration):
    overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
    overlay.fill((120, 0, 0, 180))  # dark red flash

    txt1 = font_big.render("AI DEFEATED", True, (255, 255, 255))
    txt2 = font.render(f"Iteration {iteration} restarting", True, (230, 230, 230))

    start = pygame.time.get_ticks()
    while pygame.time.get_ticks() - start < 900:  # ~0.9 sec
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.quit()
                sys.exit()

        screen.blit(overlay, (0, 0))
        screen.blit(
            txt1,
            (SCREEN_W // 2 - txt1.get_width() // 2, SCREEN_H // 2 - 40),
        )
        screen.blit(
            txt2,
            (SCREEN_W // 2 - txt2.get_width() // 2, SCREEN_H // 2 + 5),
        )
        pygame.display.flip()
        clock.tick(60)

# ============================================================
# HEALTH BAR
# ============================================================
def draw_health_bar(x, y, hp, max_hp, color):
    hp = max(0, hp)
    ratio = hp / max_hp
    pygame.draw.rect(screen, (0, 0, 0), (x, y, TILE, 6))
    pygame.draw.rect(screen, color, (x, y, int(TILE * ratio), 6))

# ============================================================
# MAIN MENU
# ============================================================
def main_menu():
    options = [("Combat Mode", "map.json"), ("Key & Door Mode", "key.json")]
    selected = 0
    pygame.event.clear()

    while True:
        screen.fill((18, 18, 22))
        title = font_big.render("AI Agent Simulation", True, (240, 240, 240))
        screen.blit(title, (SCREEN_W // 2 - title.get_width() // 2, 100))

        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_UP:
                    selected = (selected - 1) % len(options)
                elif e.key == pygame.K_DOWN:
                    selected = (selected + 1) % len(options)
                elif e.key == pygame.K_RETURN:
                    return options[selected][1]

        for i, (label, _) in enumerate(options):
            rect = pygame.Rect(SCREEN_W // 2 - 160, 220 + i * 80, 320, 55)
            pygame.draw.rect(
                screen,
                (70, 130, 180) if i == selected else (50, 50, 60),
                rect,
                border_radius=10
            )
            txt = font.render(label, True, (255, 255, 255))
            screen.blit(
                txt,
                (rect.centerx - txt.get_width() // 2,
                 rect.centery - txt.get_height() // 2)
            )

        hint = font.render("Up / Down: choose mode    Enter: start", True, (175, 185, 200))
        screen.blit(hint, (SCREEN_W - hint.get_width() - 20, SCREEN_H - 32))

        pygame.display.flip()
        clock.tick(FPS)

# ============================================================
# GAME LOOP
# ============================================================
def run_game(map_name, mode=None):
    global player_anim_timer, ai_anim_timer

    show_tile_values = False
    path_view = "both"

    is_combat = mode == "combat" if mode else map_name == "map.json"
    grid = load_map(MAPS / map_name, combat=is_combat)
    identity = map_identity(grid)

    # ------------------------------------
    # STRIP ENTITY MARKERS BEFORE FREEZING
    # ------------------------------------
    player_pos = None
    ai_pos = None

    for y in range(GRID_H):
        for x in range(GRID_W):
            if grid[y][x]["object"] == "Player":
                player_pos = (x, y)
                grid[y][x]["object"] = None
            elif grid[y][x]["object"] == "AI":
                ai_pos = (x, y)
                grid[y][x]["object"] = None

    original_grid = copy.deepcopy(grid)


    door_positions = {
        DOOR1: [],
        DOOR2: []
    }


    for y in range(GRID_H):
        for x in range(GRID_W):
            if grid[y][x]["object"] == DOOR1:
                door_positions[DOOR1].append((x, y))
            elif grid[y][x]["object"] == DOOR2:
                door_positions[DOOR2].append((x, y))

    SCENT_RADIUS = 4
    SCENT_BASE = 5.0
    SCENT_MAX = 15.0


    agent = Agent(ai_pos, GRID_W, GRID_H, map_id=identity)
    agent.enable_decay = is_combat
    # Map coordinates remain environment-only. The agent discovers by contact.

    player_hp = 3.0
    player_max_hp=3.0
    player_facing = "DOWN"
    player_anim = 0
    ai_anim = 0
    player_step = 1
    ai_step = 1
    iteration = 1


    while True:
        protected_tiles = set()
        dx = dy = 0
        prev_player_pos = player_pos

        now = (pygame.time.get_ticks() / 1000.0)
        moved_player = False


        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.quit()
                sys.exit()

            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_1:
                    agent.speed_multiplier = 1
                elif e.key == pygame.K_5:
                    agent.speed_multiplier = 5
                elif e.key == pygame.K_0:
                    agent.speed_multiplier = 50


                # ----------------------------------
                # GLOBAL CONTROLS
                # ----------------------------------
                if e.key == pygame.K_ESCAPE:
                    if not is_combat and agent.state != FINISHED:
                        log_iteration(agent, iteration, "stopped")
                    return

                if e.key == pygame.K_v:
                    show_tile_values = not show_tile_values

                if agent.state == FINISHED:
                    path_view = {pygame.K_a: "actual", pygame.K_o: "optimal",
                                 pygame.K_c: "both"}.get(e.key, path_view)

                # ----------------------------------
                # KEY & DOOR MODE (AI ONLY)
                # ----------------------------------
                if not is_combat:
                    if e.key == pygame.K_r:
                        if agent.state != FINISHED:
                            log_iteration(agent, iteration, "manual_reset")
                        grid = copy.deepcopy(original_grid)
                        agent.reset_iteration()
                        iteration += 1
                    elif e.key == pygame.K_s:
                        ITER_DIR.mkdir(exist_ok=True)
                        path = ITER_DIR / f"{identity}_iteration_{iteration}.json"
                        try:
                            agent.save_memory(path)
                            print(f"[SAVE] Iteration {iteration} saved")
                        except OSError as exc:
                            print(f"[SAVE] Cannot save memory: {exc}")

                    elif e.key == pygame.K_l:
                        files = list(ITER_DIR.glob(f"{identity}_iteration_*.json"))
                        if files:
                            latest = max(files, key=lambda p: p.stat().st_mtime_ns)
                            try:
                                agent.load_memory(latest)
                                # Load learned memory, not a world/inventory checkpoint.
                                agent.temporary_blocks = {
                                    pos: kind for pos, kind in agent.encountered_doors.items()
                                    if not (kind == DOOR1 and agent.has_key1
                                            or kind == DOOR2 and agent.has_key2)
                                }
                                print(f"[LOAD] Loaded {latest.name}")
                            except (OSError, ValueError, KeyError, TypeError) as exc:
                                print(f"[LOAD] Cannot load memory: {exc}")
                        else:
                            print("[LOAD] No saved memory for this map")

                # ----------------------------------
                # COMBAT MODE (PLAYER ONLY)
                # ----------------------------------
                if is_combat:
                    if e.key == pygame.K_UP:
                        dy = -1
                        player_facing = "UP"
                    elif e.key == pygame.K_DOWN:
                        dy = 1
                        player_facing = "DOWN"
                    elif e.key == pygame.K_LEFT:
                        dx = -1
                        player_facing = "LEFT"
                    elif e.key == pygame.K_RIGHT:
                        dx = 1
                        player_facing = "RIGHT"

                if (dx or dy) and is_combat:
                    nx, ny = player_pos[0] + dx, player_pos[1] + dy
                    if 0 <= nx < GRID_W and 0 <= ny < GRID_H:
                        if grid[ny][nx]["object"] not in BLOCKING_OBJECTS:
                            player_pos = (nx, ny)
                            moved_player = True
        if is_combat and moved_player:
            px, py = player_pos

            for dx in range(-SCENT_RADIUS, SCENT_RADIUS + 1):
                for dy in range(-SCENT_RADIUS, SCENT_RADIUS + 1):
                    tx, ty = px + dx, py + dy

                    # bounds check
                    if not (0 <= tx < GRID_W and 0 <= ty < GRID_H):
                        continue
                    dist = abs(dx) + abs(dy)
                    if dist > SCENT_RADIUS:
                        continue

                    protected_tiles.add((tx, ty))
                    bonus = SCENT_BASE * (1 - dist / (SCENT_RADIUS + 1))

                    # Initialize unseen tiles as neutral
                    # do not apply scent through walls or hazards
                    if grid[ty][tx]["object"] in BLOCKING_OBJECTS:
                        continue
                    if grid[ty][tx]["object"] == "Hazard":
                        continue

                    current = agent.tile_values.get((tx, ty), agent.base_tile_value)
                    target = min(agent.base_tile_value + bonus, SCENT_MAX)

                    # raise value only if scent is stronger
                    if current < target:
                        agent.tile_values[(tx, ty)] = target

                    # mark influence time so decay applies
                    agent.tile_last_influenced[(tx, ty)] = time.time()


        # -------------------------------
        # SCENT PROTECTION (always active)
        # -------------------------------
        if is_combat:
            px, py = player_pos
            for dx in range(-SCENT_RADIUS, SCENT_RADIUS + 1):
                for dy in range(-SCENT_RADIUS, SCENT_RADIUS + 1):
                    tx, ty = px + dx, py + dy

                    if not (0 <= tx < GRID_W and 0 <= ty < GRID_H):
                        continue

                    if abs(dx) + abs(dy) <= SCENT_RADIUS:
                        protected_tiles.add((tx, ty))
            # Apply hazard damage once, outside the scent-radius loops.
            px, py = player_pos
            if moved_player and grid[py][px]["object"] == "Hazard":
                player_hp -= 1
                player_pos = prev_player_pos
                moved_player = False


        agent.protected_tiles = protected_tiles
        prev_ai_pos = agent.pos

        if agent.state == FINISHED:
            moved = False

        elif is_combat:
            moved = agent.step(now, None)

        else:
            if agent.state == EXPLORE:
                moved = agent.step(now, None)
            else:
                moved = False


        ax, ay = agent.pos


        # Resolve only the chosen action; never inspect neighbouring tiles for AI.
        if moved:
            obj = grid[ay][ax]["object"]
            accepted = True
            if obj in {"Wall", "FrontWall", "Rock"}:
                agent.mark_blocked((ax, ay))
                accepted = False
            elif obj in {DOOR1, DOOR2}:
                agent.mark_temporarily_blocked((ax, ay), obj)
                accepted = False
            elif obj == "Hazard":
                agent.hp -= 1
                agent.mark_hazard((ax, ay))
                accepted = False
            agent.resolve_movement(prev_ai_pos, accepted)
            moved = accepted
        ax, ay = agent.pos

        # force AI to face player if adjacent
        if is_combat:
            ax, ay = agent.pos
            px, py = player_pos

            if abs(px - ax) + abs(py - ay) == 1:
                if px > ax: agent.facing = "RIGHT"
                elif px < ax: agent.facing = "LEFT"
                elif py > ay: agent.facing = "DOWN"
                elif py < ay: agent.facing = "UP"
        # ============================================================
        # KEY & DOOR MODE - GOAL DETECTION (AI ONLY)
        # ============================================================
        if not is_combat:
            ax, ay = agent.pos
            obj = grid[ay][ax]["object"]

            # -------------------------
            # KEY 1
            # -------------------------
            if obj == KEY1 and not agent.has_key1:
                agent.has_key1 = True
                grid[ay][ax]["object"] = None

                for dx, dy in door_positions[DOOR1]:
                    grid[dy][dx]["object"] = None
                agent.unlock_door(DOOR1)
                agent.door1_open = True

                print("[AI] Picked up Key 1 -> Door 1 unlocked")


            # -------------------------
            # KEY 2
            # -------------------------
            if obj == KEY2 and not agent.has_key2:
                agent.has_key2 = True
                grid[ay][ax]["object"] = None

                for dx, dy in door_positions[DOOR2]:
                    grid[dy][dx]["object"] = None
                agent.unlock_door(DOOR2)
                agent.door2_open = True

                print("[AI] Picked up Key 2 -> Door 2 unlocked")


            # -------------------------
            # FLAG (END GOAL)
            # -------------------------
            elif (obj == FLAG and agent.has_key1 and agent.has_key2
                  and agent.state != FINISHED):
                print("[AI] FLAG REACHED - FREEZING SIMULATION")

                # compute optimal BFS path ONCE
                optimal_path = shortest_puzzle_path(original_grid, agent.start_pos)

                agent.optimal_path = optimal_path or []
                agent.actual_path_final = [agent.start_pos, *agent.actual_path]
                path_view = "both"

                agent.state = FINISHED
                log_iteration(agent, iteration, "success",
                              len(optimal_path) - 1 if optimal_path else None)


        # AI attack (combat)
        if is_combat and agent.try_attack(now, player_pos):
            player_hp -= 1

        # Death conditions
        if player_hp <= 0:
            show_prey_slaughtered(
                screen,
                stats=[
                    f"Steps Survived: {agent.total_steps}",
                    f"AI HP Remaining: {agent.hp:.1f}",
                    f"Tiles Learned: {len(agent.tile_values)}",
                ]
            )
            return
        # ================= AI DEATH RESET (KEY MAP ONLY) =================
        if not is_combat and agent.hp <= 0:

            log_iteration(agent, iteration, "death")

            show_ai_death_flash(screen, iteration)

            iteration += 1

            grid = copy.deepcopy(original_grid)
            agent.reset_iteration()
            door_positions = {DOOR1: [], DOOR2: []}
            for y in range(GRID_H):
                for x in range(GRID_W):
                    if grid[y][x]["object"] == DOOR1:
                        door_positions[DOOR1].append((x, y))
                    elif grid[y][x]["object"] == DOOR2:
                        door_positions[DOOR2].append((x, y))


            continue

        if is_combat and agent.hp <= 0:
            agent.hp = agent.max_hp
            agent.pos = agent.start_pos
            agent.recent_positions.clear()
            agent.no_progress_steps = 0


        # ================= DRAW =================
        screen.fill((0, 0, 0))

        for y in range(GRID_H):
            for x in range(GRID_W):
                cell = grid[y][x]
                screen.blit(tiles[cell["floor"]], (x * TILE, y * TILE))
                if cell["object"] and cell["object"] in tiles:
                    img = tiles[cell["object"]]
                    img = pygame.transform.rotate(img, cell.get("rot", 0))
                    if cell.get("flip", False):
                        img = pygame.transform.flip(img, True, False)
                    screen.blit(img, (x * TILE, y * TILE))

        if show_tile_values:
            for (tx, ty), val in agent.tile_values.items():
                txt = font.render(f"{val:.1f}", True, (255, 255, 0))
                screen.blit(txt, (tx * TILE + 4, ty * TILE + 4))
        if show_tile_values and is_combat:
            px, py = player_pos

            for dx in range(-SCENT_RADIUS, SCENT_RADIUS + 1):
                for dy in range(-SCENT_RADIUS, SCENT_RADIUS + 1):
                    dist = abs(dx) + abs(dy)
                    if dist > SCENT_RADIUS:
                        continue

                    tx, ty = px + dx, py + dy
                    if not (0 <= tx < GRID_W and 0 <= ty < GRID_H):
                        continue

                    # stronger alpha near player, weaker farther
                    alpha = int(120 * (1 - dist / (SCENT_RADIUS + 1)))
                    if alpha <= 0:
                        continue


                    # draw tile border (no overlay)
                    rect = pygame.Rect(
                        tx * TILE + 2,
                        ty * TILE + 2,
                        TILE - 4,
                        TILE - 4
                    )

                    pygame.draw.rect(
                        screen,
                        (0, 180, 255),  # soft cyan-blue
                        rect,
                        2               # thickness
                    )

        # ================= FINAL PATH VISUALIZATION =================
        if agent.state == FINISHED:
            draw_final_paths(agent.actual_path_final, agent.optimal_path, path_view)


        if moved_player:
            if now - player_anim_timer > ANIM_DELAY:
                player_step = 3 if player_step == 1 else 1
                player_anim_timer = now
            player_anim = player_step
        else:
            player_anim = 0

        # ================= SIDEBAR =================
        sidebar_x = GRID_W * TILE
        pygame.draw.rect(
            screen,
            (22, 22, 28),
            (sidebar_x, 0, SIDEBAR_W, SCREEN_H)
        )

        y = 20
        line = 22

        def sb(text, color=(220, 220, 220)):
            nonlocal y
            t = font.render(text, True, color)
            screen.blit(t, (sidebar_x + 20, y))
            y += line
        if is_combat:
            sb("AI STATUS")
            sb(f"Position: {agent.pos}")
            sb(f"Facing: {agent.facing}")
            sb(f"HP: {agent.hp}/{agent.max_hp}")
            sb(f"Steps: {agent.total_steps}")
            sb(f"No-progress: {agent.no_progress_steps}")
            sb(f"Memory tiles: {len(agent.tile_values)}")
        if not is_combat:
            sb("ITERATION INFO")
            sb(f"Iteration: {iteration}")
            sb(f"Attempts / moves: {agent.total_steps} / {agent.successful_steps}")
            sb(f"Tiles learned: {len(agent.tile_values)}")
            sb(f"HP: {agent.hp}/{agent.max_hp}")
            sb(f"Key1: {agent.has_key1}")
            sb(f"Key2: {agent.has_key2}")
        if agent.state == FINISHED:
            sb("")
            sb("FINAL COMPARISON")
            sb(f"Red: bot route ({len(agent.actual_path_final) - 1} moves)", (255, 110, 100))
            sb(f"Blue: optimal ({len(agent.optimal_path) - 1 if agent.optimal_path else 'N/A'} moves)", (80, 190, 255))

            if agent.optimal_path:
                diff = len(agent.actual_path_final) - len(agent.optimal_path)
                sb(f"Extra Moves Taken: {diff}")
            sb(f"Viewing: {path_view} | S: start / F: finish")


        if agent.state == REPLAY_PATH:
            sb("BFS RESULT")
            sb(f"Path length: {len(agent.goal_path)}")

        draw_shortcuts(is_combat, agent.state == FINISHED)

        if is_combat:
            px, py = player_pos
            player_img = player_frames[DIR_TO_ROW[player_facing]][player_anim].copy()


            screen.blit(
                player_img,
                (px * TILE - CHAR_OFFSET, py * TILE - CHAR_OFFSET)
            )


            draw_health_bar(px * TILE, py * TILE - 8, player_hp, player_max_hp, (50, 200, 50))


        if moved:
            if now - ai_anim_timer > ANIM_DELAY:
                ai_step = 3 if ai_step == 1 else 1
                ai_anim_timer = now
            ai_anim = ai_step
        else:
            ai_anim = 0

        draw_health_bar(ax * TILE, ay * TILE - 8, agent.hp, agent.max_hp, (200, 50, 50))

        if agent.state not in (REPLAY_PATH, FINISHED):
            screen.blit(
                ai_frames[DIR_TO_ROW[agent.facing]][ai_anim],
                (ax * TILE - CHAR_OFFSET, ay * TILE - CHAR_OFFSET)
            )


        pygame.display.flip()
        clock.tick(FPS)

# ============================================================
# RUN
# ============================================================
def main():
    parser = argparse.ArgumentParser(description="Grid agent simulation")
    parser.add_argument("--map", dest="map_name", help="JSON filename in maps/")
    parser.add_argument("--mode", choices=("combat", "puzzle"))
    args = parser.parse_args()
    if args.map_name and not args.mode:
        parser.error("--map requires --mode combat or --mode puzzle")
    if args.map_name and Path(args.map_name).name != args.map_name:
        parser.error("--map must be a filename inside maps/")
    try:
        initialize_display()
        if args.map_name:
            run_game(args.map_name, args.mode)
        else:
            while True:
                run_game(main_menu())
    except (OSError, ValueError, TypeError, pygame.error) as exc:
        print(f"Cannot run simulation: {exc}", file=sys.stderr)
        raise SystemExit(1)
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
