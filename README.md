<div align="center">

<img src="docs/hero.svg" alt="AI Agent Grid Simulation — Explore. Remember. Adapt." width="100%" />

<br />

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)
![Pygame](https://img.shields.io/badge/Pygame-Community_Edition-71E7CA?style=flat-square)
![World](https://img.shields.io/badge/World-15_x_15-65B8FF?style=flat-square)
![Learning](https://img.shields.io/badge/Learning-Experience_based-FF8B84?style=flat-square)

### A small world. Every step leaves a memory.

Watch an agent explore, make mistakes, remember obstacles, and change its movement preferences through experience.

[Quick start](#quick-start) · [Watch it run](#watch-it-run) · [Controls](#controls) · [How it learns](#how-it-learns) · [Build a map](#map-editor-and-custom-maps)

</div>

---

## Watch it run

<div align="center">

<img src="docs/demo.gif" alt="Accelerated recording of the puzzle agent exploring the included map and learning from encounters" width="736" />

<sub>Actual puzzle gameplay, recorded with accelerated timing. No scripted route or planner guides the agent.</sub>

</div>

## Three ways to explore

| 🔑 Puzzle mode | ⚔️ Combat mode | 🧱 Map editor |
|:---|:---|:---|
| Discover the world, collect two keys, unlock doors, and reach the flag. | Move the player while the agent tracks a scent-like field of tile scores. | Paint terrain, place objects, rotate sprites, and build your own challenge. |
| Experience persists between attempts. | Adjacent attacks and hazards affect health. | Save and load maps as editable JSON. |

> **Experience first.** The puzzle agent receives no preloaded goal coordinates or optimal route. BFS runs only after success, to compare paths.

This is an educational **heuristic agent with experience-based memory**. It does not use a neural network, pretrained model, LLM, Q-learning, or an external AI service.

## Quick start

Use a desktop with Python **3.11 or newer**, pip, and a graphical display. Python
3.11–3.13 are configured in the GitHub Actions test matrix. No API keys, paid
services, database, or GPU are needed.

Clone your fork/repository, open a terminal in its root, then:

```bash
python -m venv .venv
```

Activate the environment:

| Terminal | Command |
|---|---|
| Windows PowerShell | `.\.venv\Scripts\Activate.ps1` |
| Windows Command Prompt | `.venv\Scripts\activate.bat` |
| macOS / Linux | `source .venv/bin/activate` |

```bash
python -m pip install -r requirements.txt
python main.py
```

<details>
<summary><strong>Windows: activation blocked?</strong></summary>

Use the environment directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

</details>

The dependency is **pygame-ce**, the community edition providing the `pygame`
import. Use a fresh environment rather than installing both pygame distributions
into the same environment. Keep the `assets/` and `maps/` folders alongside the scripts.

## Controls

Choose a mode with **Up / Down**, then press **Enter**.

| Key | Use |
|---|---|
| Arrow keys | Move the player in combat; movement is per keypress |
| `V` | Toggle tile values and the combat scent radius |
| `1` / `5` / `0` | Set AI movement speed to 1× / 5× / 50× |
| `S` | Save learned memory in puzzle mode |
| `L` | Load the most recently modified memory file for this exact puzzle map |
| `R` | Restart the puzzle attempt, retaining learned experience |
| `A` / `O` / `C` | Final comparison: actual route / optimal route / both |
| `Esc` | Return to the menu; exit when a custom map was launched directly |
| Window close | Quit |

The 50× option is still limited to one AI action per rendered frame. Combat decay
scales with the speed multiplier, while its delay and attack cooldown use real
time; speed controls are not an exact accelerated simulation clock.

## How it learns

1. The agent considers the four adjacent coordinates using only its own memory.
2. It chooses the tile with the highest score. Ties use the existing order:
   **Up → Right → Down → Left**.
3. Unvisited tiles have a slight preference. First visits receive the existing
   base score; repeated visits subtract **0.5**, with a floor of **−2**. The existing
   curiosity rule raises the base score after more than ten non-progress actions.
4. The environment resolves the chosen action. Wall contact teaches a hard block;
   hazard contact costs health and applies the existing penalty. A closed door is
   remembered only after contact and remains blocked until its key is collected.
5. In combat, player movement supplies the original scent signal, and tile scores
   decay toward the base value outside the protected scent region.

**The puzzle agent is not given key, door, flag, or wall coordinates in advance.**
No route is supplied, no reward points toward unopened doors, and no automatic
escape move or path planner guides exploration. The environment knows the map to
enforce its rules, but movement selection does not receive the map. Picking up a
key unlocks its matching doors as a game rule without awarding a directional bonus.

Attempted actions still update the original visit/score learning rule, including
failed actions. The red final path and `moves` statistic count only accepted
movement. `attempts` includes rejected movement into walls, doors, and hazards.

This is not learning without design assumptions: scores, penalties, curiosity,
tie order, and combat scent are handcrafted rules inherited from the project.
The agent can repeat mistakes, get stuck, or fail to finish. There is deliberately
no automatic stuck recovery; press `R` for another attempt or restart the program
for a fresh agent. Puzzle memory is not automatically loaded on startup.

Combat additionally retains the original adjacent-player facing behavior. It is a
game mechanic, so combat should not be presented as a fully unguided experiment.

### Two paths. One fair comparison.

| 🔴 Actual route | 🔵 Optimal route |
|---|---|
| Accepted moves from the successful attempt, including detours. | Shortest valid route computed independently after success. |
| Press **A** to isolate it. | Press **O** to isolate it. |

Press **C** to view both. Arrows show direction; separate lanes keep shared sections visible.

<details>
<summary><strong>How the comparison stays separate from learning</strong></summary>


Only **after success**, `world.shortest_puzzle_path()` computes a benchmark using
the original map and states `(x, y, keys_collected)`. It respects walls, locked
doors, and the requirement to finish with both keys. Hazards are impassable because
this game's hazard collision rejects movement. The benchmark is the shortest
valid route under those rules, not a strict requirement to visit Door1 before Key2.

It is observer-only: the route is displayed in blue and never supplied to the
agent or used to change its memory. Path lengths are compared in **moves**; the
benchmark includes a starting coordinate, which is excluded from its move count.
An unavailable benchmark is displayed as `N/A`.

The final view draws the bot's route in red and the optimal route in blue, with
direction arrows on separate lanes so shared sections stay visible. `S` and `F`
markers indicate start and finish. Press **A** for the actual route, **O** for the
optimal route, or **C** for both. Both routes include their starting coordinate;
their move counts exclude it. The displayed bot route is the successful attempt,
not a combined path across previous deaths or manual resets.

</details>

## Map editor and custom maps

```bash
python maps.py
```

| Input | Action |
|---|---|
| Up / Down | Select palette item |
| Left click / drag | Paint floor or object |
| Right click | Erase an object |
| `R` / `M` | Rotate 90° / mirror the object |
| `S` / `L` | Save / load; enter the filename in the terminal |

Save/load uses terminal input, so the editor waits while you type there. Enter a
filename such as `my_puzzle`; `.json` is optional. Existing filenames are overwritten.
Avoid overwriting the included maps unless intended.

<details>
<summary><strong>Map format and validation rules</strong></summary>

Maps are **15×15** arrays. Each tile stores `floor`, `object`, `rot`, and `flip`:

```json
{"floor": "Grass", "object": "Key1", "rot": 0, "flip": false}
```

- Floors: `Grass`, `Dirt`, `Stone`.
- Objects: `Wall`, `FrontWall`, `Rock`, `Hazard`, `Key1`, `Key2`, `Door1`,
  `Door2`, `Flag`, `AI`, `Player`, or `null`.
- Every runnable map needs exactly one `AI` spawn. Combat needs exactly one
  `Player`. Puzzles need exactly one of each key and the flag, and at least one
  of each door. Multiple doors of one type are allowed.
- Rotation is 0, 90, 180, or 270; `flip` is a Boolean. Validation checks structure
  and required objects; it does not guarantee a solvable map.

</details>

Launch a custom map explicitly:

```bash
python main.py --map my_puzzle.json --mode puzzle
python main.py --map my_combat.json --mode combat
```

The menu uses `map.json` for combat and `key.json` for puzzles. The editor treats
`map.json` as combat when validating a load; other filenames use puzzle validation.
You can save unfinished maps, but loading/running them requires the objects above.

## Saved memory and statistics

Runtime files go into `iterations/` and are excluded from Git:

- `<map-hash>_iteration_<number>.json`: manually saved learned memory. Saving again
  within the same iteration overwrites that snapshot.
- `runs.csv`: puzzle success, death, manual reset, and Escape-before-success records.
  Closing the window does not currently write a final interrupted record.

CSV columns include UTC time, map hash, iteration, outcome, attempts, accepted
moves, learned tiles, remaining health, keys, and benchmark moves when available.
Iteration numbers restart when a new game is opened; timestamps distinguish runs.
The old `iteration_stats.csv`, if present locally, is historical data and is not
used by the new logger.

Memory includes scores, visits, encountered obstacles, and doors. The format is
versioned and bound to the map contents and dimensions. Editing a map changes its
identity, preventing accidental reuse of unrelated memory. Older unversioned
snapshots are rejected. Loading restores learned memory, **not** position, health,
inventory, or a paused session. Timestamps restart at load time.

## Under the hood

| Component | Responsibility |
|---|---|
| `main.py` | Menu, event loop, game rules, rendering, and CSV logging |
| `ai.py` | Original score-based policy, experience, attacks, memory, and legacy BFS helpers |
| `world.py` | Map validation, map identity, and the separate post-run benchmark |
| `maps.py` | Visual map editor |
| `assets/` | Terrain/object PNGs and character sprite sheets |
| `maps/` | Included JSON maps |
| `tests/` | Policy boundaries, collision accounting, reset, memory, maps, and display smoke checks |
| `.github/workflows/tests.yml` | Automated tests on pushes and pull requests |

**Runtime:** Python and pygame-ce. **Standard library:** JSON, CSV, pathlib,
collections/deque for BFS, hashlib for map identity, time/datetime, argparse,
copy, math, and sys. **Tests:** unittest, unittest.mock, and tempfile.
**Version control/automation:** Git, GitHub, and GitHub Actions.

The legacy `ai.py` goal/replay/reinforcement helpers are not invoked by the game
loop. DFS, UCS, and A* are not implemented.

## Checks and tests

From the repository root:

```bash
python -m unittest discover -s tests -v
```

Core tests work without Pygame; display checks are skipped if it is unavailable.
With requirements installed, display checks use SDL's dummy drivers to load assets
and run an update/render cycle for each mode without opening a window. These are
smoke checks, not a replacement for trying the interactive controls.

<details>
<summary><strong>Regenerate the animated preview</strong></summary>

The README GIF is captured from the real puzzle loop, with accelerated timing and
CSV logging disabled for the recording. It does not supply moves or alter scores.
Pillow is an optional documentation dependency, not required to run the game.

```bash
python -m pip install Pillow
python tools/generate_preview.py
```

The script replaces `docs/demo.gif`. A shared color palette keeps it compact and
avoids flicker. The banner and GIF are stored in the repository; badges are served
by Shields.io.

</details>

## Make it yours

<details>
<summary><strong>Push your copy to GitHub</strong></summary>

Create an **empty** repository on GitHub without an initial README, then run:

```bash
git init -b main
git add .
git status
git commit -m "Prepare AI agent simulation for sharing"
git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPOSITORY.git
git push -u origin main
```

Replace both placeholders with your own values. Review `git status` before the
commit: local memories, old run statistics, virtual environments, and the temporary
runner should be ignored. If this folder is already a Git repository, skip `git init`;
if it already has an `origin`, use `git remote set-url origin ...` instead.

</details>

## Credits and licensing

See [ASSETS.md](ASSETS.md). Source URLs, authors, and redistribution permission for
the existing images were not supplied with the project. No project-wide license
has been selected, and no ownership or licensing claim is made for those images.
Before making a public release, verify their redistribution terms and add the
required credits or replace them with assets you can redistribute. Choose a code
license separately if you want to grant reuse rights.

---

<div align="center">

**Explore a tile. Learn from the outcome. Take the next step.**

<sub>Built with Python, Pygame, and a little curiosity.</sub>

</div>

## Project team

| **Team member** | **Contribution** |
|:---|:---|
| Mohammed Hassaan | UI and Graphics Rendering |
| Mohammad Muneeb | |
| Mohammad Umair Z | |
| Mohammad Zayid Khan | |
