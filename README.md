# Shortest Isn't Always Best. Context Aware Campus Routing with A*

COMP 8700 Intro to AI final project, Fall 2026. Team T07 is Hargun Singh, Shivam Khajuria,
Aryankumar R. Patel and Duc Hien Nguyen. We use the University of Windsor map, plus an offline
sample campus for testing.

* [Source code on GitHub](https://github.com/HargunSingh12/campus-astar)
* [Demo video on YouTube](https://www.youtube.com/watch?v=PguA8ptUZjQ)
* [Final report (PDF)](report/Final_Research_Report.pdf), with its LaTeX source in [`report/`](report/)

**Research question.** When a walking route has to be step free, dry, lit, away from crowds or hill aware, how much
longer is it than the plain shortest route? What do you get for the extra metres? And how does the new cost function
change the A* search that finds it?

**The story.** Maya is on crutches. Class starts in 10 minutes. The shortest route climbs an 11% slope she can't use.
The route she can use is 78% longer. A context aware planner tells her that *before* she leaves.

## 1. What you need

* **Python 3.10 or newer.** We tested 3.13 and 3.14. Check your version with `python --version`, or
  `python3 --version` on macOS and Linux. Get Python from [python.org](https://www.python.org/downloads/). On Windows,
  tick **"Add python.exe to PATH"** in the installer.
* **Internet.** You only need it for the first `pip install` and for real campus maps (section 4). Everything in
  section 3 works offline.
* **Node.js** is optional. If you have it, the tests also check the demo's JavaScript against the Python code. If you
  don't, those checks are skipped.
* Unzip `campus-astar.zip` somewhere, for example `C:\campus-astar` on Windows or `~/campus-astar` on macOS and Linux.

## 2. Set up (once)

Run these from inside the unzipped `campus-astar` folder, the one that contains `main.py`.

**Windows (PowerShell)**

```powershell
cd C:\campus-astar
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pytest -q tests
```

If PowerShell says running scripts is disabled, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and
activate again. In the old Command Prompt (cmd.exe) use `.venv\Scripts\activate.bat` instead.

**macOS and Linux (Terminal)**

```bash
cd ~/campus-astar
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pytest -q tests
```

The last line should end with **`46 passed`**. If Node.js isn't installed, fewer pass and some are skipped. Either way,
everything works.

`requirements.txt` installs matplotlib for charts and pytest for tests. It also installs osmnx and scikit learn, which
you only need for real OpenStreetMap campuses. osmnx uses scikit learn to find the nearest walkway to each building.

**Every time you open a new terminal**, `cd` into the folder and activate the environment again before you run
`python main.py ...`. Use `.\.venv\Scripts\Activate.ps1` on Windows or `source .venv/bin/activate` elsewhere. Your
prompt shows `(.venv)` when it is active. Type `deactivate` to leave it.

To update from a newer zip without losing anything, read **UPDATE_WINDOWS.md**.

## 3. Quick start on the offline sample campus

The commands are the same on every system. Windows writes paths with `\` and macOS and Linux with `/`.

```bash
python main.py --help                   # list of all commands
python main.py list                     # building names you can type (sample campus)
python main.py demo                     # builds demo/campus_demo.html (section 6 shows how to open it)
python main.py route "Health Center" "Main Library" --profile accessible --plot route.png
python main.py research                 # every experiment, written to results/ (about 5 s)
python main.py compare                  # A*, Dijkstra, greedy, BFS per profile, written to results/compare.csv
python main.py scale                    # synthetic campuses of 100 to 6,400 nodes, written to results/scale.csv and scaling.png
python main.py batch --trips 300 --combos all   # written to results/batch.csv and batch_summary.csv (about 10 s)
```

* `--profile` takes `shortest`, `accessible`, `night`, `rain`, `crowded` or `time`. Run `python main.py route --help`,
  or `--help` after any command, to see every option.
* `route`, `compare`, `scale` and `batch` print their tables to the screen. To keep a copy, add
  `> results/compare.txt` to the command. That is how we made `compare.txt`, `scale.txt`, `batch.txt` and the
  `demo_route_*.txt` files in `results/`. For example
  `python main.py route "Health Center" "Main Library" --profile rain --plot results/route_rain.png > results/demo_route_rain.txt`.
* Running a command again overwrites its files in `results/` and `demo/`.

### What lands where

| Folder or file | Made by |
|---|---|
| `demo/campus_demo.html` | `demo` |
| `results/research.txt`, `detours.png`, `heuristics.png`, `weighted_astar_tradeoff.png`, `detours_*.csv`, `heuristics.csv`, `weight_sweep.csv` | `research` |
| `results/compare.csv` | `compare` |
| `results/scale.csv`, `scaling.png` | `scale` |
| `results/batch.csv`, `batch_summary.csv` | `batch` |
| any PNG you name with `--plot` | `route` |

The zip already has these files for the sample campus, so you can look at them before you run anything.

## 4. Run it on the University of Windsor

```powershell
$place = "University of Windsor, Windsor, Ontario, Canada"

python main.py list     --place $place                          # building names you can use
python main.py demo     --place $place --story "<start building>" "<class building>"
python main.py research --place $place --hubs "<busy building 1>" "<busy building 2>"
python main.py batch    --place $place --trips 300 --combos all
python main.py route "<from>" "<to>" --place $place --profile accessible --plot results\windsor_route.png
```

On macOS and Linux set the variable with `place="University of Windsor, Windsor, Ontario, Canada"` and write
`"$place"` with the quotes instead of `$place`. Use `/` instead of `\` in paths.

* Building names ignore case and can be partial, so "leddy" finds "Leddy Library". Copy them from `list`.
* `--hubs` names the buildings that get crowded between classes. The "between classes" setting uses them.
* The first run gets elevation from the free Open Topo Data API, about 1 s per 100 points. It caches the result in
  `elevation_cache.json`, so later runs are fast and work offline. You can also pass your own elevation file with
  `--elevation raster --raster dem.tif`.
* Each OpenStreetMap download takes a minute or two. If `--place` fails, try `--point 42.3045,-83.0660 --dist 900`.
  That is the rough campus centre and a radius in metres.

## 5. What each command does

| Command | Output | Use it for |
|---|---|---|
| `demo` | `demo\campus_demo.html` | The live demo. Click two buildings, flip toggles and watch the search |
| `research` | `results\research.txt`, `detours.png`, `heuristics.png`, `weighted_astar_tradeoff.png`, CSVs | Every experiment for the research question |
| `batch --combos all` | `results\batch.csv`, `batch_summary.csv` | 300 random trips × 32 settings × 6 algorithms, with an admissibility check |
| `compare` | `results\compare.txt` and `.csv` | A*, Dijkstra, greedy, BFS and weighted A* per profile |
| `scale` | `results\scale.txt`, `scaling.png` | Search effort on synthetic campuses of 100 to 6,400 nodes |
| `route` | text and an optional PNG map | One trip with all algorithms side by side |
| `list` | building names | Finding names to type |

Add `--place "..."` to any of these except `scale` to use a real campus.

## 6. The demo

Open `demo/campus_demo.html` in any browser. You don't need a server, internet or Python once it is built. Double click
it in File Explorer or Finder, or open it from the terminal.

```bash
start demo\campus_demo.html        # Windows
open demo/campus_demo.html         # macOS
xdg-open demo/campus_demo.html     # Linux
```

The zip already has a built copy for the sample campus. `python main.py demo` rebuilds it, and `--place ...` builds it
for a real campus. You can email or upload the single HTML file on its own.

We built the page for a live demo. The controls sit on the left and the map fills the rest. It fits a 1280×720
projector, and F11 gives full screen on a small laptop. Everything technical is under **How it works**.

* **1 · Your trip.** Pick From and To, or click two buildings on the map. Use **Swap** if you need it, then press
  **Find my route** to watch the search. **Try an example** in the top right loads the "Maya on crutches, class in 10
  minutes" trip with the steps to present.
* **2 · What matters to you?** Shortest, Fastest (counts hills), Rain (stay under cover), Night (stay on lit paths),
  Avoid crowds and Wheelchair friendly (no stairs or steep slopes). Pick any combination and the route updates at once.
* **3 · Your route.** You see walking time and distance and your walking speed, which can be normal, on crutches or in a
  wheelchair. It tells you if you make a class that starts in N minutes. It also gives a plain English reason the route
  changed, for example "skips 1 set of stairs" or "keeps you under cover for 437 m more". The green line is your route
  and the grey dashed line is the shortest one.
* **Map.** Scroll or use the plus and minus buttons to zoom and drag to pan. **Whole campus** resets the view and **Show names** labels
  every building.
* **How it works**, in the top right, opens the technical part below the map. You can pick the method (A*, Dijkstra,
  greedy, or weighted A* with a w slider) and the distance guess (straight line, landmarks or ALT, Manhattan). You can
  animate, step once or run instantly. It shows places checked (nodes expanded), frontier size, a "Runs so far" table and
  **Test many trips at once**, which runs batch mode and lets you copy the CSV.

| On the page | In the code and report |
|---|---|
| Shortest, Fastest, Rain, Night, Avoid crowds, Wheelchair friendly | shortest, time (hill aware), rain (dry), night, crowded, accessible (step free) |
| places checked, next in line | nodes expanded, frontier |
| distance guess | heuristic |

## 7. How it works

* **Graph.** We turn OpenStreetMap walkways into a graph with OSMnx. Nodes store latitude, longitude and elevation.
  Edges store length, stairs, slope, lighting, cover and a crowd level.
* **Settings.** Each one sets the cost of a segment. Shortest uses length. Step free blocks stairs and grades over 8.33%
  (the ADA ramp limit) and costs 1.5× for grades between 5% and 8.33%. Dark costs 3× on unlit paths. Dry costs 1.6× on
  uncovered paths. Between classes costs (1 + 2 × crowd)×. Hill aware uses walking time from Tobler's hiking function.
  The demo combines them into 32 settings.
* **Walking time** is separate from route choice. It is distance ÷ pace, × Tobler when hill aware is on and
  × (1 + 0.4 × crowd) between classes. "Unlit 3×" changes which route wins, not how long the walk takes. The 0.4 and the
  crutch and wheelchair paces are assumptions. Replace them with measured data when you have it.
* **Heuristics.** Straight line distance is scaled by 0.84 in hill aware mode, because the fastest walking speed is
  6 km/h on a gentle downhill. ALT landmarks use the current setting's own costs in both directions. Manhattan is an
  inadmissible control we added on purpose. The proofs are in the report and in WRITEUP.md §4. The tests check them on
  every node in all 32 settings.

## 8. Files

| Path | What it is |
|---|---|
| `main.py` | Command line entry point |
| `campus_astar/graph.py` | Graph model and haversine distance |
| `campus_astar/search.py` | Algorithms, settings, heuristics including ALT, and the walking time model |
| `campus_astar/elevation.py` | Elevation from the API, a DEM file or offline hills, turned into slopes |
| `campus_astar/crowding.py` | Between classes crowd estimate |
| `campus_astar/osm_loader.py` | Real campus from OpenStreetMap |
| `campus_astar/sample_campus.py` | Offline sample campus and synthetic campuses |
| `campus_astar/experiments.py` | Detour, heuristic, weighted A*, batch and comparison experiments |
| `campus_astar/field.py` | Template and analysis for timed walks |
| `campus_astar/demo.py`, `demo_core.js`, `demo_template.html` | The demo, whose search code the tests share |
| `campus_astar/viz.py` | Charts and route maps |
| `tests/` | 46 tests, including checks that the demo's JavaScript matches the Python |
| `results/`, `demo/` | Outputs. The zip has them for the sample campus, and you get yours when you run the commands |
| `WRITEUP.md` | Longer write up with the question, method, proofs, results, literature and slide notes |
| `report/` | Final research report with the PDF, `main.tex`, `references.bib` and figures |
| `slides/Context_Aware_Campus_Routing.pptx` | Presentation deck |
| `UPDATE_WINDOWS.md` | How to update this folder from a new zip without deleting anything |
