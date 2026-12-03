# Context-Aware Campus Routing: Shortest Isn't Always Best

Intro to AI final project. Team: **[FILL IN names]** · Due: **[FILL IN date]** · Campus: University of Windsor
(plus an offline sample campus for testing).

**Research question.** When a walking route has to be step-free, dry, lit, away from crowds or hill-aware, how much
longer is it than the plain shortest route, what do you get for the extra metres, and how does the changed cost
function change the A* search that finds it?

**The story.** Maya is on crutches. Class starts in 10 minutes. The shortest route climbs an 11% slope she can't use;
the route she can use is 78% longer. A context-aware planner tells her that *before* she leaves.

---

## 1. Prerequisites

- **Python 3.10 or newer** (tested with 3.13 and 3.14). Check with `python --version` (`python3 --version` on
  macOS/Linux). Get it from [python.org](https://www.python.org/downloads/); on Windows tick **"Add python.exe to PATH"**
  in the installer.
- **Internet** only for the first `pip install` and for real-campus maps (section 4). Everything in section 3 works offline.
- **Node.js** is optional. With it, the tests also check the demo's JavaScript against the Python code; without it those
  checks are skipped.
- Unzip `campus-astar.zip` somewhere, for example `C:\campus-astar` on Windows or `~/campus-astar` on macOS/Linux.

## 2. Set up (once)

Run these from inside the unzipped `campus-astar` folder (the one that contains `main.py`).

**Windows (PowerShell)**

```powershell
cd C:\campus-astar
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pytest -q tests
```

If PowerShell says running scripts is disabled, run
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then activate again. In the old Command Prompt (cmd.exe) use
`.venv\Scripts\activate.bat` instead.

**macOS / Linux (Terminal)**

```bash
cd ~/campus-astar
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pytest -q tests
```

The last line should end with **`46 passed`** (fewer pass and some are skipped if Node.js isn't installed). That means
everything is working.

`requirements.txt` installs matplotlib (charts), pytest (tests), and osmnx with scikit-learn (real OpenStreetMap campuses only; osmnx needs scikit-learn to find the nearest walkway to each building).

**Every time you open a new terminal**, `cd` into the folder and activate the environment again
(`.\.venv\Scripts\Activate.ps1` or `source .venv/bin/activate`) before running `python main.py ...`. Your prompt shows
`(.venv)` when it is active. `deactivate` leaves it.

Updating from a newer zip without losing anything: see **UPDATE_WINDOWS.md**.

## 3. Quick start on the offline sample campus (no internet)

The commands are the same on every system. Windows shows paths with `\`, macOS/Linux with `/`.

```bash
python main.py --help                   # list of all commands
python main.py list                     # building names you can type (sample campus)
python main.py demo                     # builds demo/campus_demo.html (see section 6 to open it)
python main.py route "Health Center" "Main Library" --profile accessible --plot route.png
python main.py research                 # every experiment -> results/ (about 5 s)
python main.py compare                  # A*, Dijkstra, greedy, BFS per profile -> results/compare.csv (under 1 s)
python main.py scale                    # synthetic campuses of 100-6,400 nodes -> results/scale.csv, scaling.png (about 3 s)
python main.py batch --trips 300 --combos all   # -> results/batch.csv, batch_summary.csv (about 10 s)
```

- `--profile` is one of `shortest`, `accessible`, `night`, `rain`, `crowded`, `time`. Run `python main.py route --help`
  (or `--help` after any command) to see every option.
- `route`, `compare`, `scale` and `batch` print their tables to the screen. To keep a copy, add `> results/compare.txt`
  (that is how `compare.txt`, `scale.txt`, `batch.txt` and the `demo_route_*.txt` files in `results/` were made), e.g.
  `python main.py route "Health Center" "Main Library" --profile rain --plot results/route_rain.png > results/demo_route_rain.txt`.
- Running a command again overwrites its files in `results/` and `demo/`.

### What lands where

| Folder / file | Made by |
|---|---|
| `demo/campus_demo.html` | `demo` |
| `results/research.txt`, `detours.png`, `heuristics.png`, `weighted_astar_tradeoff.png`, `detours_*.csv`, `heuristics.csv`, `weight_sweep.csv` | `research` |
| `results/compare.csv` | `compare` |
| `results/scale.csv`, `scaling.png` | `scale` |
| `results/batch.csv`, `batch_summary.csv` | `batch` |
| any PNG you name with `--plot` | `route` |
| `field_check.csv` (overwritten!) / `field_check.png` | `field-template` / `field-analyze` |

The zip already contains these files for the sample campus, so you can look at them before running anything.

## 4. Run it on the University of Windsor

```powershell
$place = "University of Windsor, Windsor, Ontario, Canada"

python main.py list     --place $place                          # building names you can use
python main.py demo     --place $place --story "<start building>" "<class building>"
python main.py research --place $place --hubs "<busy building 1>" "<busy building 2>"
python main.py batch    --place $place --trips 300 --combos all
python main.py route "<from>" "<to>" --place $place --profile accessible --plot results\windsor_route.png
```

On macOS/Linux set the variable with `place="University of Windsor, Windsor, Ontario, Canada"` and write `"$place"`
(with quotes) instead of `$place`; use `/` instead of `\` in paths.

- Names are matched case-insensitively and partly ("leddy" finds "Leddy Library"); copy them from `list`.
- `--hubs` names the buildings that get crowded between classes (used by the "between classes" setting).
- Elevation comes from the free Open Topo Data API the first time (about 1 s per 100 points) and is cached in
  `elevation_cache.json`, so later runs are fast and work offline. You can also pass a downloaded elevation file with
  `--elevation raster --raster dem.tif`.
- Each OpenStreetMap download takes a minute or two. If `--place` fails, try `--point 42.3045,-83.0660 --dist 900`
  (approximate campus centre and a radius in metres).

## 5. What each command does

| Command | Output | Use it for |
|---|---|---|
| `demo` | `demo\campus_demo.html` | The live demo: click two buildings, flip toggles, watch the search |
| `research` | `results\research.txt`, `detours.png`, `heuristics.png`, `weighted_astar_tradeoff.png`, CSVs | Every experiment for the research question |
| `batch --combos all` | `results\batch.csv`, `batch_summary.csv` | 300 random trips × 32 settings × 6 algorithms, with an admissibility check |
| `compare` | `results\compare.txt/.csv` | A*, Dijkstra, greedy, BFS, weighted A* per profile |
| `scale` | `results\scale.txt`, `scaling.png` | Search effort on synthetic campuses of 100 to 6,400 nodes |
| `route` | text + optional PNG map | One trip, all algorithms side by side |
| `field-template` / `field-analyze` | `field_check.csv` / `field_check.png` | The real-world stopwatch check (see FIELD_CHECK.md) |
| `list` | building names | Finding names to type |

Add `--place "..."` to any of these (except `scale` and `field-analyze`) to use a real campus.

## 6. The demo

Open `demo/campus_demo.html` in any browser (no server, no internet, no Python needed once it is built). Double-click
it in File Explorer / Finder, or from the terminal:

```bash
start demo\campus_demo.html        # Windows
open demo/campus_demo.html         # macOS
xdg-open demo/campus_demo.html     # Linux
```

The zip already has a built copy for the sample campus; `python main.py demo` rebuilds it (add `--place ...` for a real
campus). You can email or upload the single HTML file on its own.

The page is built for a live demo: controls on the left, the map filling the rest, and it fits a 1280×720 projector
(press F11 for full screen on a small laptop). Everything technical is under **How it works**.

- **1 · Your trip:** pick From and To (or click two buildings on the map), **Swap**, and **Find my route** to watch the
  search. **Try an example** (top right) loads the "Maya on crutches, class in 10 minutes" trip with the steps to present.
- **2 · What matters to you?** Shortest, Fastest (counts hills), Rain (stay under cover), Night (stay on lit paths),
  Avoid crowds, Wheelchair friendly (no stairs or steep slopes). Pick any combination; the route updates at once.
- **3 · Your route:** walking time and distance, your walking speed (normally, on crutches, in a wheelchair), whether you
  make a class that starts in N minutes, and a plain-English reason the route changed (for example "skips 1 set of
  stairs" or "keeps you under cover for 437 m more"). The green line is your route, the grey dashes the shortest one.
- **Map:** scroll or + / − to zoom, drag to pan, **Whole campus** to reset, **Show names** for every building.
- **How it works** (top right) opens the technical part below the map: method (A*, Dijkstra, greedy, weighted A* with a
  w slider), distance guess (straight-line, landmarks/ALT, Manhattan), Animate / One step / Instant, places checked
  (nodes expanded) and frontier size, a "Runs so far" table, and **Test many trips at once** (batch mode, copy the CSV).

| On the page | In the code / write-up |
|---|---|
| Shortest / Fastest / Rain / Night / Avoid crowds / Wheelchair friendly | shortest / time (hill-aware) / rain (dry) / night / crowded / accessible (step-free) |
| places checked · next in line | nodes expanded · frontier |
| distance guess | heuristic |

## 7. How it works (short version)

- **Graph:** OpenStreetMap walkways (via OSMnx) → nodes with lat/lon/elevation, edges with length, stairs, slope,
  lighting, cover and a crowd level.
- **Settings (cost of each segment):** shortest = length; step-free = no stairs or grades over 8.33% (ADA ramp limit),
  1.5× for 5–8.33%; dark = unlit 3×; dry = uncovered 1.6×; between classes = (1 + 2 × crowd)×; hill-aware = walking
  time from Tobler's hiking function. The demo can combine them (32 combinations).
- **Walking time** is separate from route choice: distance ÷ pace, × Tobler when hill-aware, × (1 + 0.4 × crowd) between
  classes. "Unlit 3×" changes which route is picked, not how long it takes. The 0.4 and the crutch/wheelchair paces are
  assumptions to replace with field data.
- **Heuristics:** straight-line distance, scaled by 0.84 in hill-aware mode (it divides by the fastest walking speed,
  6 km/h on a gentle downhill); ALT landmarks computed with the current setting's own costs in both directions; Manhattan
  as a deliberately inadmissible control. Proofs in WRITEUP.md §4; tests check them on every node in all 32 settings.

## 8. Files

| Path | What it is |
|---|---|
| `main.py` | Command-line entry point |
| `campus_astar/graph.py` | Graph model, haversine distance |
| `campus_astar/search.py` | Algorithms, settings, heuristics (incl. ALT), walking-time model |
| `campus_astar/elevation.py` | Elevation from API / DEM / offline hills → slopes |
| `campus_astar/crowding.py` | Between-classes crowd estimate |
| `campus_astar/osm_loader.py` | Real campus from OpenStreetMap |
| `campus_astar/sample_campus.py` | Offline sample campus and synthetic campuses |
| `campus_astar/experiments.py` | Detour, heuristic, weighted-A*, batch and comparison experiments |
| `campus_astar/field.py` | Field-check template and analysis |
| `campus_astar/demo.py`, `demo_core.js`, `demo_template.html` | The demo (search code shared with the tests) |
| `campus_astar/viz.py` | Charts and route maps |
| `tests/` | 46 tests, including JS-vs-Python checks of the demo |
| `results/`, `demo/` | Outputs (sample campus in the zip; yours after you run the commands) |
| `WRITEUP.md` | Full write-up: question, method, proofs, results, literature, slide notes |
| Report | The rough report is a separate doc (export it to Word or PDF from its menu) |
| `slides/Context_Aware_Campus_Routing.pptx` | Presentation deck |
| `FIELD_CHECK.md`, `field_check.csv` | Real-world check protocol and template |
| `UPDATE_WINDOWS.md` | Update this folder from a new zip without deleting anything |

## 9. Still to do (by the team)

- Run section 4 on the University of Windsor and replace the sample-campus numbers in the report and slides.
- Walk 5 routes for the field check (FIELD_CHECK.md), then `python main.py field-analyze field_check.csv`.
  On Windsor, choose your routes with `python main.py field-template --place $place --route "<from>" "<to>" shortest ...`
  (repeat `--route` five times).
- Fill in team names, the due date and the workload slide.
