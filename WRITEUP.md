# Context-Aware Campus Routing: Shortest Isn't Always Best

Intro to AI final project: research question, method, results, proofs, literature and slide-by-slide story.
Everything marked **[FILL IN]** needs your team's details. Campus: **[FILL IN campus name]**. Due: **[FILL IN due date]**.

> **One-line pitch.** Maya sprained her ankle. She is leaving the Health Center on crutches and her class in the
> Library starts in 10 minutes. Every map app sends her up the steepest path on campus. We asked: *what does the
> route that actually works for her cost, and what does it do to the search that finds it?*

## 1. The research question

**RQ.** *Shortest isn't always best. When a walking route has to be step-free, dry, lit, quiet or hill-aware, how much
longer is it than the plain shortest route, what do you get for the extra metres, and how does the changed cost
function change the search?*

Sub-questions and what we expected:

| # | Sub-question | Hypothesis | Answered by |
|---|---|---|---|
| Q1 | How much longer is each context-aware route than the shortest one? | Step-free costs the most; dry and night cost a few %. | Detour study, §5.1 |
| Q2 | What does the detour buy? | Each profile removes most of the hazard it targets. | Detour study, §5.1 |
| Q3 | How does the profile change the search? | Penalties the heuristic can't see make straight-line distance a looser bound, so A* expands more nodes. | §5.2 |
| Q4 | Can a better heuristic win that back without losing optimality? | A profile-aware admissible heuristic (ALT landmarks) restores tightness; an inadmissible one (Manhattan) is faster but sometimes wrong. | Heuristic study, §5.3 |
| Q5 | How much path quality do you trade for speed with weighted A*? | Small w buys large speed-ups on big graphs for ~1% longer paths. | Weighted-A* sweep, §5.4 |
| Q6 | Do the predictions hold up on a real walk? | Within ~15% of a stopwatch. | Field check, §6 **[FILL IN after walking]** |

## 2. Problem statement (Slide 1)

**Story version (say this):**
> Maya sprained her ankle and is on crutches. She's at the Health Center; class in the Library starts in 10 minutes.
> The shortest route is 557 m, about 7 minutes for most students, but it climbs Library Hill on an 11% grade, steeper
> than any wheelchair ramp is allowed to be. The route she can actually use is 994 m: 78% longer, 12 minutes at a
> normal pace and about 20 on crutches. She'll be late either way, but only a context-aware planner tells her *before*
> she leaves. Our project asks how often "shortest" is the wrong answer on a campus, how much the right answer costs,
> and what it does to the AI search that finds it.

**Written version:**
> Students, visitors and people with mobility impairments struggle to find usable walking routes on campus. Map apps
> optimise distance and ignore stairs, steep grades, unlit paths at night, rain, and class-change crowds. We model the
> campus as a weighted graph built from OpenStreetMap and elevation data, and use A* search with user-specific cost
> functions (step-free, dry, night, crowd-avoiding, hill-aware). We measure (a) the detour each need costs and the
> hazard it avoids, and (b) how each cost function changes A*'s search effort and which heuristics keep it optimal
> and fast.

**Is this a real problem? Evidence (checked with Firecrawl):**

| Evidence | What it shows | Strength |
|---|---|---|
| Iftikhar et al. (2020), *The efficacy of campus wayfinding signage*, Facilities 38(11/12). [PDF](https://ira.lib.polyu.edu.hk/bitstream/10397/105052/1/Iftikhar_Efficacy_Campus_Wayfinding.pdf) | 170 students/visitors; campus wayfinding rated moderately difficult; newcomers struggle most. | Peer-reviewed. Main citation. |
| Evelity 2025 student survey (300 students). [Link](https://blog.evelity.com/en/students-getting-lost-on-campus-2025-survey) | 93% got lost in their first months; 40% were late to class. | Vendor survey; use as a hook and say so. |
| Walden et al. (2026), [arXiv:2601.14278](https://arxiv.org/abs/2601.14278) | Stairs and slopes make campus navigation arduous for wheelchair users; campus graph vs Dijkstra. | Directly on-topic. |
| Bolten & Caspi (2021), PLOS ONE. [doi:10.1371/journal.pone.0248399](https://doi.org/10.1371/journal.pone.0248399) | Under a wheelchair profile, Seattle's pedestrian network splits into 100+ disconnected pieces. | Peer-reviewed, quantitative. |
| Ünal et al. (2026), *When Shortest Isn't Safest*, [arXiv:2607.24795](https://arxiv.org/abs/2607.24795) | A* on OSM with configurable costs; older adults preferred barrier-aware routes to shortest ones. | Validates the "shortest isn't best" framing. |

## 3. Method

**Graph.** Nodes are path intersections and building entrances (lat, lon, elevation); edges are walkable segments with
`length_m`, `stairs`, `lit`, `covered`, `slope_pct`, signed `rise_m` (uphill one way is downhill the other) and `crowd`
(0–1). Sources: (a) the offline *Sample University* (75 nodes, 12 buildings, Library Hill 26 m high with stairs and a
switchback ramp, Arts Hill, a covered arcade, unlit paths); (b) any real campus from OpenStreetMap via OSMnx, with
elevation from the Open Topo Data API (cached) or a local DEM, falling back to OSM `incline` tags; (c) synthetic campuses
of 100–6,400 nodes for scaling.

**Slopes.** grade = |elevation(v) − elevation(u)| / length. We only trust DEM grades on edges ≥ 10 m (a 10–30 m DEM is
coarser than a short path), cap them at 35%, and keep OSM `incline` tags and stairs where present.

**Crowding (time of day).** No open foot-traffic data exists, so we use an explainable proxy: during a class change,
crowd(e) = max over busy buildings of exp(−d²/2r²), r = 90 m, d = distance from the segment's midpoint to the building.
Replaceable with Wi-Fi counts if IT publishes them.

**Profiles** (cost per segment):

| Profile | Cost | Rationale |
|---|---|---|
| shortest | length | baseline |
| accessible (step-free) | ∞ on stairs or grade > 8.33%; 1.5× for 5–8.33% | ADA ramp limit 1:12 |
| night | 3× if unlit | safety |
| rain (dry route) | 1.6× if uncovered | prefer arcades / indoor links |
| crowded (class-change rush) | (1 + 2·crowd)× | avoid the crush between classes |
| time (hill-aware) | length × v_flat / v_Tobler(grade) | uphill is slow, gentle downhill is fast |

**Algorithms.** A*, Dijkstra (uniform-cost), greedy best-first, BFS, weighted A* (w = 1, 1.1, 1.25, 1.5, 2, 3, 5).
**Heuristics.** zero, haversine (scaled), Manhattan (inadmissible control), ALT with 4 landmarks.

**Experiments** (`python main.py research`, all seeded and reproducible):
1. *Detour study:* all 132 ordered building-to-building trips plus 300 random point pairs × 6 profiles. Per trip: extra
   metres and minutes vs shortest, whether the route changed, metres of stairs / uncovered / unlit / crowded path and
   metres climbed (shortest vs profile route), A* and Dijkstra expansions, heuristic tightness h(start)/C*.
2. *Heuristic study:* 300 random queries × 4 profiles × 4 heuristics; optimality checked against Dijkstra.
3. *Weighted-A\* sweep:* 300 queries on the campus and 200 on a 6,399-node synthetic campus.
4. *Algorithm comparison and scaling* (from the first version): 300 queries × 6 profiles; synthetic campuses of
   100–6,400 nodes.
5. *Field check:* 5 routes walked with a stopwatch and compared with our predictions and Google Maps (§6).

## 4. Why the heuristics are (or are not) admissible

Notation: c(e) is a segment's profile cost, ℓ(e) its length, h*(n) the true cheapest cost from n to the goal t.
A heuristic is **admissible** if h(n) ≤ h*(n) for all n, and **consistent** if h(u) ≤ c(u,v) + h(v) for every edge.
Consistent implies admissible, and A* with a consistent h returns an optimal path and expands each node at most once
(Hart, Nilsson & Raphael 1968; Russell & Norvig ch. 3).

**Claim 1. Scaled haversine is consistent for every profile.** Let α be the profile's smallest cost per metre:
c(e) ≥ α·ℓ(e) for every edge (α = 1 for shortest/accessible/night/rain/crowded because every multiplier is ≥ 1;
α = 5.04/6 = 0.84 for `time`, because Tobler's fastest speed, 6 km/h on a −5% grade, is 6/5.04 times the flat speed).
Let h(n) = α·d(n, t), where d is great-circle distance.
- Every walkable segment is at least as long as the straight line between its ends: ℓ(u,v) ≥ d(u,v)
  (enforced in `CampusGraph.add_edge`).
- Triangle inequality on the sphere: d(u,t) ≤ d(u,v) + d(v,t).
- So h(u) = α·d(u,t) ≤ α·d(u,v) + α·d(v,t) ≤ α·ℓ(u,v) + h(v) ≤ c(u,v) + h(v). ∎

Admissibility follows by summing along the optimal path. Practical point: **for the `time` profile unscaled haversine
is NOT admissible** (a downhill segment can cost less than its length), which is why the code multiplies by α.

**Claim 2. ALT is consistent for every profile.** Precompute exact profile costs to and from each landmark L. For any
node n, by the triangle inequality on shortest-path costs, δ(n,L) ≤ δ(n,t) + δ(t,L), so δ(n,t) ≥ δ(n,L) − δ(t,L);
similarly δ(n,t) ≥ δ(L,t) − δ(L,n). h_ALT(n) = max over landmarks (and over the scaled haversine) of these lower
bounds, so it never overestimates. Each term is consistent (for the first: δ(u,L) ≤ c(u,v) + δ(v,L)), and a max of
consistent heuristics is consistent. ∎ Because ALT uses the profile's own costs, it "knows" about stairs, rain and
crowd penalties that haversine can't see.

**Claim 3. Manhattan distance is NOT admissible here.** A straight diagonal path of length d between two points has a
north-south plus east-west distance of up to √2·d, so h can exceed the true cost. The test suite finds such nodes on the
sample campus, and the experiment shows the consequence: A* with Manhattan returns a suboptimal route in 14% of queries.

All three claims are checked numerically on every node of the sample campus by `tests/test_research.py`.

## 5. Results (sample campus; rerun on yours)

### 5.1 Q1–Q2: what each profile costs and buys (132 building-to-building trips)

| Profile | Trips where route changes | Mean extra distance | Median extra, when it changes | Worst case | What it avoids |
|---|---|---|---|---|---|
| Step-free | 42% | +16.5% (+1.1 min) | +20.7% | +109% | 100% of stairs and too-steep grades |
| Night | 49% | +5.6% | +8.1% | +45% | 72% of unlit metres |
| Dry route | 50% | +3.4% | +5.5% | +30% | 17% of uncovered metres |
| Class-change rush | 39% | +5.0% | +8.7% | +62% | 23% of crowd exposure |
| Hill-aware time | 13% | +0.5% | +3.7% | +11% | 10% of climbing |

Figure: `results/detours.png`. Reading it:
- **Step-free is the expensive one.** It changes 4 in 10 trips and, when it does, adds a fifth to the walk; trips to the
  hilltop Library roughly double (Health Center → Library: 557 m → 994 m).
- **Night routing is cheap.** About 6% more walking removes almost three-quarters of the dark metres.
- **The dry route is limited by the campus, not the algorithm.** Only 10.6% of path length is covered, so even the
  best route still spends most of its time outside. This is a finding worth saying out loud: the planner can only use the
  shelter that exists.
- No profile disconnects the sample campus (0% unreachable) because the Library has a switchback ramp. Without it the
  Library was unreachable step-free, which is exactly the failure Bolten & Caspi (2021) report for Seattle.

### 5.2 Q3: how the profile changes the search

| Profile | A* nodes expanded | vs shortest profile | A* / Dijkstra | Heuristic tightness h(s)/C* |
|---|---|---|---|---|
| shortest | 18.0 | 1.00× | 0.41 | 0.73 |
| step-free | 21.4 | 1.19× | 0.49 | 0.64 |
| night | 20.7 | 1.15× | 0.46 | 0.64 |
| dry | 25.8 | 1.43× | 0.58 | 0.49 |
| rush | 28.1 | 1.56× | 0.63 | 0.46 |
| hill-aware | 22.8 | 1.27× | 0.52 | 0.60 |

The straight-line heuristic only knows distance. Every penalty it can't see makes it a looser lower bound (tightness drops
from 0.73 to as low as 0.46), so A* explores 15–56% more of the campus and its advantage over Dijkstra shrinks. **Answer
to "how does it change the search": the more context the cost function carries, the less the plain heuristic helps.**

### 5.3 Q4: a better heuristic wins it back (300 queries per profile)

| Profile | h = 0 (Dijkstra) | Haversine | Manhattan (inadmissible) | ALT, 4 landmarks |
|---|---|---|---|---|
| shortest | 39.6 nodes | 14.0 (0.35×) | 10.2, **86% optimal** | 8.7 (0.22×) |
| step-free | 38.1 | 17.0 (0.45×) | 13.0, **91% optimal** | 9.6 (0.25×) |
| dry | 39.6 | 20.8 (0.52×) | 17.1, 100% optimal | 9.0 (0.23×) |
| hill-aware | 39.4 | 18.3 (0.47×) | 14.1, **99% optimal** | 8.5 (0.22×) |

ALT is always optimal, restores tightness to 0.93–0.96, and expands about the same ~9 nodes whatever the profile: it
removes the penalty the profile put on the search. The cost is preprocessing (8 Dijkstra runs per profile) and memory
(8 numbers per node), which is trivial on a campus. Manhattan looks faster but returns the wrong route up to 14% of the
time, which is the practical meaning of "inadmissible". Figure: `results/heuristics.png`.

### 5.4 Q5: weighted A*, path quality vs search effort

| w | Campus (75 nodes): extra cost / nodes expanded | Synthetic campus (6,399 nodes): extra cost / nodes expanded |
|---|---|---|
| 1 (A*) | 0% / 14.0 | 0% / 937 |
| 1.1 | 0.05% / 12.0 | 0.03% / 699 |
| 1.25 | 0.44% / 10.5 | 0.97% / 352 |
| 1.5 | 1.37% / 8.7 | 3.87% / 70 |
| 2 | 3.0% / 7.6 | 5.4% / 56 |
| 5 | 5.3% / 7.1 | 7.4% / 55 |
| greedy | 8.6% / 7.1 | 9.2% / 55 |

On the small campus weighted A* barely matters (everything runs in < 0.1 ms). On a 6,400-node map, w = 1.25 cuts search
by 62% for a route under 1% longer, and w = 1.5 cuts it by 93% for ~4%. The worst case always stayed inside Pohl's
bound (cost ≤ w × optimal). Figure: `results/weighted_astar_tradeoff.png`.

### 5.5 Algorithms and scaling (from v1, rerun with the new terrain)
Shortest profile, 300 queries: A* 100% optimal, 14.0 nodes expanded (0.35× Dijkstra); greedy 41% optimal (+8.6%);
BFS 49% optimal. On a 6,399-node campus A* expands 845 nodes vs Dijkstra's 2,954 (0.29×), 3.0 ms vs 6.3 ms.
Tables: `results/compare.txt`, `results/scale.txt`; figure `results/scaling.png`.

### 5.6 The story route
Health Center → Main Library (`results/demo_route_*.txt`, `route_*.png`):

| Profile | Route | Time at 80 m/min | A* / Dijkstra nodes |
|---|---|---|---|
| shortest | 557 m, includes an 11.3% grade | 7.0 min | 10 / 31 |
| step-free | 994 m (+437 m, +78%) | 12.4 min (≈ 20 min at an assumed 50 m/min on crutches) | 50 / 71 (ALT: 15) |

The crutch pace is an assumption; replace it with a measured one from the field check.

## 6. Real-world check (Q6) **[FILL IN after walking]**
Protocol and template: `FIELD_CHECK.md` and `field_check.csv` (5 routes, two stopwatch trials each, Google Maps time
and distance). `python main.py field-analyze field_check.csv` prints MAE, MAPE, bias and correlation for our flat and
hill-aware predictions and for Google Maps, plus your personal pace factor, and draws `field_check.png`.
Result sentence for the slide: "Across 5 routes our predicted times were within **[X] min ([Y]%)** of a stopwatch,
versus **[Z]%** for Google Maps."

## 7. Research papers (vetted)

All links below were found and checked through Firecrawl's paper/web search unless marked *standard reference*.

**Foundational (Slide 2)**
1. Hart, Nilsson & Raphael (1968). *A Formal Basis for the Heuristic Determination of Minimum Cost Paths.* IEEE Trans. Systems Science and Cybernetics 4(2):100–107. [IEEE Xplore](https://ieeexplore.ieee.org/document/4082128/) · [free PDF](https://www.cs.auckland.ac.nz/courses/compsci709s2c/resources/Mike.d/astarNilsson.pdf). The original A* paper: admissibility ⇒ optimality. Came out of SRI's Shakey the robot project.
2. Dijkstra (1959). *A note on two problems in connexion with graphs.* Numerische Mathematik 1:269–271. doi:10.1007/BF01386390. *Standard reference.* Our main baseline; A* with h=0.
3. Pohl (1970). *Heuristic search viewed as path finding in a graph.* Artificial Intelligence 1(3–4):193–204. *Standard reference.* Introduces weighted A* (cost ≤ w × optimal), which we test.
4. Russell & Norvig, *Artificial Intelligence: A Modern Approach*, 4th ed., Ch. 3 "Solving Problems by Searching" (BFS, uniform-cost, greedy best-first, A*, admissible/consistent heuristics). *Standard reference;* check the section numbers in your course edition.

**Routing on road/pedestrian networks (Slide 3)**
5. Bast et al. (2015). *Route Planning in Transportation Networks.* [arXiv:1504.05140](https://arxiv.org/abs/1504.05140). The standard survey: Dijkstra, A*, ALT, contraction hierarchies, transit routing. Positions our work: campus graphs are small enough that plain A* is fast; preprocessing methods matter at city/continent scale.
6. Strasser & Zeitz (2019). *A Fast and Tight Heuristic for A\* in Road Networks* (CH-Potentials). [arXiv:1910.12526](https://arxiv.org/abs/1910.12526). A* performance depends on heuristic tightness; shows A*'s flexibility for extra constraints, which is why we use it for profiles.
7. Cohen et al. (2017). *The FastMap Algorithm for Shortest Path Computations.* [arXiv:1706.02792](https://arxiv.org/abs/1706.02792). Learns a Euclidean embedding as an admissible A* heuristic; good "future work" for indoor/multi-floor campuses where haversine is weak.
8. Boeing (2017). *OSMnx: New Methods for Acquiring, Constructing, Analyzing, and Visualizing Complex Street Networks.* [arXiv:1611.01890](https://arxiv.org/abs/1611.01890). The tool we use to pull the campus walking graph from OpenStreetMap. Newer: Boeing (2025) [arXiv:2505.00736](https://arxiv.org/abs/2505.00736).
9. Boeing (2017). *The Morphology and Circuity of Walkable and Drivable Street Networks.* [arXiv:1708.00836](https://arxiv.org/abs/1708.00836). Walking networks are less circuitous than driving ones, so straight-line distance is a relatively tight heuristic for pedestrians.

**Campus and accessibility-aware routing (Slide 3)**
10. Walden et al. (2026). *Modeling Accessibility-Constrained Networks with Time-Weighted Graphs.* [arXiv:2601.14278](https://arxiv.org/abs/2601.14278). Closest prior work: a college campus as a graph, accessible paths, compared to Dijkstra.
11. Bolten et al. (2016). *Urban sidewalks: visualization and routing for individuals with limited mobility* (AccessMap). [arXiv:1602.04281](https://arxiv.org/abs/1602.04281). Variable cost-function routing using curb ramps, slope, construction; inspiration for our accessible profile.
12. Bolten & Caspi (2021). *Personalized pedestrian network analysis.* PLOS ONE. [doi:10.1371/journal.pone.0248399](https://doi.org/10.1371/journal.pone.0248399). Same network, different users ⇒ different optimal paths.
13. Mobasheri et al. (2018). *Enrichment of OpenStreetMap Data Completeness with Sidewalk Geometries.* Sensors 18(2):509. [doi:10.3390/s18020509](https://doi.org/10.3390/s18020509). Limitation evidence: OSM often lacks sidewalk/accessibility tags.
14. Ünal et al. (2026). *When Shortest Isn't Safest.* [arXiv:2607.24795](https://arxiv.org/abs/2607.24795). A* on an OSM pedestrian graph with configurable costs; user study.
15. Rathod et al. (2026). *A Reliable Indoor Navigation System for Humans Using AR-based Technique.* [arXiv:2602.23706](https://arxiv.org/abs/2602.23706). Campus/indoor navigation with A*; reports A* 2–3× faster than Dijkstra on small spaces (consistent with our results).
16. Wang et al. (2022). *Path planning of scenic spots based on improved A\* algorithm.* Scientific Reports (2022). [doi:10.1038/s41598-022-05386-6](https://doi.org/10.1038/s41598-022-05386-6). Close analogue (a park/scenic area instead of a campus): adds road-condition costs and a weighted heuristic.

**Added for the research-question version** *(standard references; check page numbers before citing)*
17. Goldberg & Harrelson (2005). *Computing the Shortest Path: A\* Search Meets Graph Theory.* Proc. ACM-SIAM SODA 2005, 156–165. Introduces ALT (A\*, Landmarks, Triangle inequality), our second admissible heuristic.
18. Tobler (1993). *Three Presentations on Geographical Analysis and Modeling: Non-isotropic geographic modeling.* NCGIA Technical Report 93-1. Tobler's hiking function, speed = 6·e^(−3.5·|grade+0.05|) km/h, used by our `time` profile.
19. U.S. Access Board, *ADA Accessibility Guidelines* §405.2: maximum running slope for a ramp is 1:12 (8.33%). The threshold in our `accessible` profile.
20. Open Topo Data (opentopodata.org) and USGS 3D Elevation Program (3DEP): the elevation sources used for real slopes.

Optional extras if you want an "AI trends" angle: Meng et al. (2024) *LLM-A\** [arXiv:2407.02511](https://arxiv.org/abs/2407.02511), LLM-guided waypoints for A*.

## 7b. Batch mode and the walking-time model
- `python main.py batch --trips 300 --combos all` runs 300 random building-to-building trips for each of the 32 toggle
  combinations with six algorithm/heuristic configurations and writes `results/batch.csv` (one row per trip, setting and
  algorithm: from, to, route metres, detour vs shortest, walking minutes, cost, optimal?, % extra cost, nodes expanded).
  On the sample campus every A* run with straight-line or ALT was optimal in all 32 settings; this is the empirical side of
  the proofs in §4. The demo's **Run batch** button does the same for the current toggles.
- **Walking time is not the route cost.** Penalties like "unlit 3×" decide which route is chosen; they don't make you walk
  3× slower. Time = distance ÷ pace, × Tobler's factor when hill-aware is on, × (1 + 0.4·crowd) when "between classes" is
  on. The 0.4 is an assumption (dense class-change flows are slower) and should be replaced with field-check data.

## 8. The demo (`demo/campus_demo.html`)

A single HTML file: no install, no server, no internet. Open it in any browser. The main screen uses plain language
for a non-technical audience: pick **From** and **To** (or click two buildings), then what matters: **Shortest**,
**Fastest** (hill-aware time), **Rain** (dry), **Night**, **Avoid crowds** (crowded) or **Wheelchair friendly**
(step-free); any combination works (32 settings). The left panel shows walking time, distance, whether you make a class
that starts in N minutes at a chosen speed (normal, crutches, wheelchair), and a plain-English reason the route changed,
computed from the two routes (stairs and steep slopes skipped, metres of cover gained, unlit metres avoided, crowd
avoided, metres of climb saved). The route is green and the plain shortest route grey dashes; blue dots are places the
search checked (expanded) and orange rings the next in line (frontier). **How it works** opens the technical panel:
A*, Dijkstra, greedy or weighted A* (w slider), the heuristic (straight-line, ALT, Manhattan), step-by-step animation,
nodes expanded, a "Runs so far" table for fair comparisons, and a batch mode over hundreds of random trips. The search
code is the same logic as the Python version, and a test checks they give identical costs and expansion counts.

**90-second live script**
1. Press **Try an example** (Health Center → Library, class in 10 min). The route goes straight up the hill: 557 m, on time.
2. Click **Wheelchair friendly**. The route jumps to the ramp: 994 m, +78%, and the panel says why (it avoids a steep slope).
3. Set walking to **on crutches**: late by about 10 minutes. "Shortest isn't best; sometimes it isn't even possible."
4. Open **How it works**, switch to **Dijkstra** and animate: more places checked than A*. Back to A* with
   **landmarks (ALT)**: far fewer, same route.
5. Try **Weighted A*** with w = 3: fewer places checked, and "Best route?" shows when it stops being optimal.

For your real campus: `python main.py demo --place "[FILL IN]" --story "<start building>" "<class building>"`.

## 9. Slides: the story, slide by slide

The headings follow the required sections; the narrative runs through them. Speaker notes are in *italics*.

**Slide 1: Problem: "Maya has 10 minutes"**
- Photo or map: Health Center → Library, two routes drawn (`route_shortest.png` and `route_accessible.png` side by side).
- "Maya is on crutches. Class starts in 10 minutes. Every map app sends her up an 11% slope."
- Shortest: 557 m, 7 min. The route she can use: 994 m, 12 min walking, ~20 on crutches.
- Newcomers get lost (Iftikhar et al. 2020); 40% of surveyed students were late to class (2025 industry survey); wheelchair users get cut off entirely (Bolten & Caspi 2021).
- **Research question:** how much longer is the step-free / dry / safe route, what does it buy, and how does it change the search?
- *Say: "We're not asking whether A\* works; we know it does. We're asking what happens to it when 'shortest' is the wrong goal."*

**Slide 2: Foundational context: routing is search**
- States = campus locations, actions = walk a segment, path cost = *whatever matters to the walker*.
- Uninformed: BFS, uniform-cost (Dijkstra 1959). Informed: A\* (Hart, Nilsson & Raphael 1968), f = g + h; greedy (h only); weighted A\* (Pohl 1970).
- Admissible h ⇒ optimal; consistent h ⇒ each node expanded once.
- Our twist: the cost function changes per person, so the heuristic must stay admissible under every one of them.
- *Say: "Maya's needs change g. The question is whether h keeps up."*

**Slide 3: Literature review: who else asked this?**
- Pedestrian accessibility routing: AccessMap (Bolten et al. 2016), personalised networks (Bolten & Caspi 2021), senior-friendly A\* (Ünal et al. 2026), campus accessibility graphs (Walden et al. 2026).
- Faster search: survey (Bast et al. 2015), ALT landmarks (Goldberg & Harrelson 2005), tight heuristics (Strasser & Zeitz 2019).
- Data: OSMnx (Boeing 2017); OSM accessibility tags are incomplete (Mobasheri et al. 2018); walking speed on slopes (Tobler 1993).
- **Gap:** these papers build routes for one need. Nobody measures, on one campus, what *each* need costs and what it does to the search.

**Slide 4: Methodology: turning a campus into a graph that knows about Maya**
- OpenStreetMap walkways + elevation (Open Topo Data / DEM) → graph with length, stairs, slope, lighting, cover, crowding.
- Six profiles (table from §3). One line each.
- Algorithms: A\*, Dijkstra, greedy, BFS, weighted A\*. Heuristics: haversine, ALT, Manhattan (as a control).
- Experiments: 132 building pairs + 300 random pairs × 6 profiles; heuristic study; weighted-A\* sweep on 75 and 6,400 nodes; 5-route field check.
- Proof sketch on the slide: c(e) ≥ α·ℓ(e) ≥ α·d(u,v) ⇒ h = α·haversine is consistent.

**Slide 5: Progress and results: what "shortest isn't best" costs**
- Chart: `detours.png`. Step-free changes 42% of trips, +16.5% on average, up to +109%; night costs 6% and removes 72% of dark metres; the dry route is limited by how little of campus is covered (11%).
- Chart: `heuristics.png`. Context makes straight-line distance looser (A\* explores up to 56% more); ALT brings it back to ~9 nodes, always optimal; Manhattan is faster but wrong up to 14% of the time.
- Chart: `weighted_astar_tradeoff.png`. On 6,400 nodes, w = 1.25 cuts search 62% for a route under 1% longer.
- Field check: `field_check.png` **[FILL IN]**.
- **Live demo** (90 s, §8): the frontier spreading around Library Hill when "avoid stairs" is ticked.

**Slide 6: Next steps**
- Load **[FILL IN campus]** and repeat every experiment; fix OSM tags the field check shows are wrong.
- Indoor shortcuts and building opening hours (time-dependent edges).
- Real crowd data (Wi-Fi counts) instead of the proxy.
- Multi-criteria: show the Pareto set (distance vs dryness) instead of one weighted cost.
- Short user study with people who actually use the step-free route.

**Slide 7: Workload distribution** **[FILL IN names]**
| Member | Responsibilities |
|---|---|
| [Member 1] | Problem framing, literature review, slides 1–3, story |
| [Member 2] | OSM + elevation pipeline, tag cleaning, field check walks |
| [Member 3] | Search algorithms, heuristics + proofs, tests |
| [Member 4] | Experiments, charts, demo |
| All | Presentation, Q&A prep |

**Slide 8: Q&A: back to Maya**
- Show the demo frozen on Maya's step-free route.
- "Shortest isn't always best, and sometimes it isn't even possible. A good planner knows the difference and still searches efficiently."
- Likely questions:
  - *Why is haversine admissible?* Paths are never shorter than the straight line, and every cost multiplier is ≥ α; for the hill-aware profile we scale by 0.84 because downhill can be faster than flat.
  - *Why not just Dijkstra?* On a campus both take well under a millisecond; A\*/ALT explore 3–4.5× fewer nodes, which matters on a phone, a city-sized map, or thousands of queries.
  - *Isn't 1.6× for rain arbitrary?* Yes, it's a preference weight. The detour table shows how results change; a Pareto view is a next step.
  - *How good is the elevation data?* A 10–30 m DEM is coarse, so we ignore grades on very short segments and trust OSM incline tags and stairs first.
  - *How do you know crowd levels?* We don't measure them; it's a distance-to-busy-buildings proxy and we say so.

## 10. What you need to fill in
- Campus name and the OSM place name or centre lat/lon; re-run `research`, `demo` and `field-template` on it.
- Due date (top of this file).
- Field-check times (§6) and the slide 5 sentence.
- Team names and workload (slide 7). Slide 5: trim to what your team will claim as done.
- Optional: measured crutch / wheelchair pace for the demo (currently labelled "assumed").
