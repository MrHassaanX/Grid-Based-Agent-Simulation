# maps.py -- simple map editor supporting Key1/Door1 and Key2/Door2 (max 2 pairs)
# Controls:
#  LMB: place tile / object
#  RMB: erase object
#  R: rotate object (90°)
#  M: mirror horizontally (toggle)
#  UP/DOWN: change palette selection
#  S: save (enter name in console)
#  L: load (enter name in console)

import pygame
import sys
import json
from pathlib import Path
from world import load_map as read_map

# ========== CONFIG ==========
TILE = 40
GRID_W, GRID_H = 15, 15
PANEL_WIDTH = 260
SCREEN_W, SCREEN_H = GRID_W * TILE + PANEL_WIDTH, GRID_H * TILE
FPS = 60

BASE_DIR = Path(__file__).parent
ASSETS = BASE_DIR / "assets"
MAPS_DIR = BASE_DIR / "maps"
MAPS_DIR.mkdir(exist_ok=True)

TILE_DIR = ASSETS / "tiles"
OBJ_DIR = ASSETS / "objects"
CHAR_DIR = ASSETS / "characters"

def initialize_display():
    global screen, clock, font
    pygame.init()
    screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
    pygame.display.set_caption("Map Editor")
    clock = pygame.time.Clock()
    font = pygame.font.SysFont(None, 20)
    load_assets()

# ========== UTIL FUNCTIONS ==========
def load_and_scale(path):
    img = pygame.image.load(str(path)).convert_alpha()
    return pygame.transform.scale(img, (TILE, TILE))

def slice_sheet(sheet_path, tile_size):
    sheet = pygame.image.load(str(sheet_path)).convert_alpha()
    frames = []
    w, h = sheet.get_size()
    for y in range(0, h, tile_size):
        for x in range(0, w, tile_size):
            frame = sheet.subsurface((x, y, tile_size, tile_size))
            frame = pygame.transform.scale(frame, (TILE, TILE))
            frames.append(frame)
    return frames

# ========== ASSETS ==========
# NOTE: provide your images in assets/...
def load_assets():
    global player_frames, ai_frames, tile_dict
    player_frames = slice_sheet(CHAR_DIR / "Player.png", 64) if (CHAR_DIR / "Player.png").exists() else [pygame.Surface((TILE,TILE))]
    ai_frames     = slice_sheet(CHAR_DIR / "AI.png", 64) if (CHAR_DIR / "AI.png").exists() else [pygame.Surface((TILE,TILE))]

    tile_dict = {
        # floors
        "Grass": load_and_scale(TILE_DIR / "Grass.png"),
        "Dirt":  load_and_scale(TILE_DIR / "Dirt.png"),
        "Stone": load_and_scale(TILE_DIR / "stone.png"),

        # objects
        "Wall":      load_and_scale(OBJ_DIR / "wall.png"),
        "FrontWall": load_and_scale(OBJ_DIR / "frontwall.png"),
        "Rock":      load_and_scale(OBJ_DIR / "rock.png"),
        "Hazard":    load_and_scale(OBJ_DIR / "hazard.png"),
        "Flag":      load_and_scale(OBJ_DIR / "flag.png"),

        # keys and doors (pair id encoded)
        "Key1":  load_and_scale(OBJ_DIR / "key.png"),
        "Door1": load_and_scale(OBJ_DIR / "door.png"),
        "Key2":  load_and_scale(OBJ_DIR / "key.png"),
        "Door2": load_and_scale(OBJ_DIR / "door.png"),

        # characters (first frame used as icon)
        "Player": player_frames[0],
        "AI":     ai_frames[0],
    }

FLOOR_TILES = {"Grass", "Dirt", "Stone"}

# palette order
tile_names = [
    "Grass", "Dirt", "Stone",
    "Wall", "FrontWall", "Rock", "Hazard",
    "Key1", "Door1",
    "Key2", "Door2",
    "Flag",
    "Player", "AI",
]

# ========== GRID INITIALIZATION ==========
grid = [[{"floor": "Grass", "object": None, "rot": 0, "flip": False}
         for _ in range(GRID_W)] for _ in range(GRID_H)]

selected_tile_index = 0
current_rot = 0
current_flip = False
placing = False

# ========== DRAW ==========
def draw_grid():
    for y in range(GRID_H):
        for x in range(GRID_W):
            cell = grid[y][x]
            floor_img = tile_dict[cell["floor"]]
            screen.blit(floor_img, (x*TILE, y*TILE))
            if cell["object"]:
                obj = cell["object"]
                img = tile_dict.get(obj)
                if img:
                    draw_img = pygame.transform.rotate(img, cell.get("rot", 0))
                    if cell.get("flip"): draw_img = pygame.transform.flip(draw_img, True, False)
                    screen.blit(draw_img, (x*TILE, y*TILE))
            pygame.draw.rect(screen, (55,55,55), (x*TILE, y*TILE, TILE, TILE), 1)

def draw_panel():
    panel_x = GRID_W*TILE + 10
    pygame.draw.rect(screen, (30,30,30), (GRID_W*TILE,0,PANEL_WIDTH,SCREEN_H))
    title = font.render("Palette", True, (240,240,240))
    screen.blit(title, (panel_x, 8))
    for i, name in enumerate(tile_names):
        y = 36 + i * 32
        screen.blit(pygame.transform.scale(tile_dict[name], (28, 28)), (panel_x, y))
        label = font.render(name, True, (220,220,220))
        screen.blit(label, (panel_x + TILE + 6, y + 6))
        if i == selected_tile_index:
            pygame.draw.rect(screen, (255,80,80), (panel_x-2, y-2, 32, 32), 2)
    tips = [
        "LMB: place  |  RMB: erase",
        "R: rotate  M: flip",
        "UP/DOWN: select",
        "S: save  L: load"
    ]
    for i, t in enumerate(tips):
        screen.blit(font.render(t, True, (180,180,180)), (panel_x, SCREEN_H - 90 + i*18))

def draw_preview(mouse_pos):
    mx,my = mouse_pos
    gx,gy = mx // TILE, my // TILE
    if 0 <= gx < GRID_W and 0 <= gy < GRID_H:
        name = tile_names[selected_tile_index]
        img = tile_dict[name]
        preview = pygame.transform.rotate(img, current_rot)
        if current_flip: preview = pygame.transform.flip(preview, True, False)
        preview.set_alpha(150)
        screen.blit(preview, (gx*TILE, gy*TILE))

# ========== IO ==========
def save_map():
    name = input("Save as (map name): ").strip()
    if not name:
        print("Invalid name")
        return
    if not name or Path(name).name != name or any(c in name for c in "/\\:"):
        print("Use a filename without paths or drive letters")
        return
    path = MAPS_DIR / (name if name.endswith(".json") else f"{name}.json")
    with open(path, "w") as f:
        json.dump(grid, f, indent=2)
    print(f"Saved map -> maps/{path.name}")

def load_map():
    global grid
    name = input("Load map name: ").strip()
    if not name or Path(name).name != name or any(c in name for c in "/\\:"):
        print("Use a filename without paths or drive letters")
        return
    path = MAPS_DIR / (name if name.endswith(".json") else f"{name}.json")
    if not path.exists():
        print("No such map:", path)
        return
    try:
        grid = read_map(path, combat=path.name == "map.json")
    except (OSError, ValueError, TypeError) as exc:
        print(f"Cannot load map: {exc}")
        return
    print(f"Loaded map -> {path.name}")

# ========== EDIT ACTIONS ==========
def place_at(mx, my):
    if mx >= GRID_W * TILE:
        return
    gx, gy = mx // TILE, my // TILE
    if not (0 <= gx < GRID_W and 0 <= gy < GRID_H):
        return
    name = tile_names[selected_tile_index]
    cell = grid[gy][gx]
    if name in FLOOR_TILES:
        cell["floor"] = name
    else:
        cell["object"] = name
        cell["rot"] = current_rot
        cell["flip"] = current_flip

def erase_at(mx, my):
    if mx >= GRID_W * TILE:
        return
    gx, gy = mx // TILE, my // TILE
    if not (0 <= gx < GRID_W and 0 <= gy < GRID_H):
        return
    cell = grid[gy][gx]
    cell["object"] = None
    cell["rot"] = 0
    cell["flip"] = False

# ========== MAIN LOOP ==========
def main():
    global selected_tile_index, current_rot, current_flip, placing
    initialize_display()
    running = True
    while running:
        mouse_pos = pygame.mouse.get_pos()
        screen.fill((20,20,20))
        draw_grid()
        draw_panel()
        draw_preview(mouse_pos)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.MOUSEBUTTONDOWN:
                mx,my = event.pos
                if event.button == 1:
                    placing = True
                    place_at(mx, my)
                elif event.button == 3:
                    erase_at(mx, my)
            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button == 1:
                    placing = False
            elif event.type == pygame.MOUSEMOTION and placing:
                mx,my = event.pos
                place_at(mx, my)
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_r:
                    current_rot = (current_rot + 90) % 360
                elif event.key == pygame.K_m:
                    current_flip = not current_flip
                elif event.key == pygame.K_s:
                    save_map()
                elif event.key == pygame.K_l:
                    load_map()
                elif event.key == pygame.K_UP:
                    selected_tile_index = max(0, selected_tile_index - 1)
                elif event.key == pygame.K_DOWN:
                    selected_tile_index = min(len(tile_names)-1, selected_tile_index + 1)

        pygame.display.flip()
        clock.tick(FPS)

    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()
