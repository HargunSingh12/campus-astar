// Search core for the clickable demo. Mirrors campus_astar/search.py so the demo and the experiments agree.
// Plain JS, no dependencies; also runs under Node for the cross-check test (tests/test_demo.py).
"use strict";

const R_EARTH = 6371008.8;
const TOBLER_FLAT = 6.0 * Math.exp(-3.5 * 0.05); // ~5.04 km/h
const TOBLER_MAX = 6.0;

function haversine(lat1, lon1, lat2, lon2) {
  const r = Math.PI / 180, p1 = lat1 * r, p2 = lat2 * r, dp = p2 - p1, dl = (lon2 - lon1) * r;
  const a = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
  return 2 * R_EARTH * Math.asin(Math.sqrt(a));
}

// opts: {avoidStairs, night, dry, crowd, hills}. Each alone equals the Python profile of the same idea.
function makeCost(opts) {
  return function (e) {
    if (opts.avoidStairs && (e.stairs || e.slope > 8.33)) return Infinity;
    let m = 1;
    if (opts.avoidStairs && e.slope > 5) m *= 1.5;
    if (opts.night && !e.lit) m *= 3.0;
    if (opts.dry && !e.covered) m *= 1.6;
    if (opts.crowd) m *= 1 + 2 * e.crowd;
    if (opts.hills) {
      let g = e.len ? e.rise / e.len : 0;
      if (e.stairs) g = Math.sign(g || 1) * Math.max(Math.abs(g), e.slope / 100);
      m *= TOBLER_FLAT / (6.0 * Math.exp(-3.5 * Math.abs(g + 0.05)));
    }
    return e.len * m;
  };
}
// Lower bound on cost per metre of straight-line distance. Every multiplier above is >= 1 except Tobler's,
// whose smallest value is TOBLER_FLAT / TOBLER_MAX = 0.84 (a -5% downhill is ~19% faster than flat).
// So h = hScale * straight-line distance never overestimates: dividing by the FASTEST speed, not the normal one.
function hScaleFor(opts) { return opts.hills ? TOBLER_FLAT / TOBLER_MAX : 1.0; }

// Walking-time model, separate from the route-choice cost (penalties like "unlit 3x" are preferences, not time).
// pace = flat walking speed in m/min. Hills: Tobler. Crowds: up to CROWD_SLOWDOWN slower on the busiest paths.
const CROWD_SLOWDOWN = 0.4;  // assumption: dense class-change flow walks ~30-40% slower; replace with field data
function edgeMinutes(e, pace, { hills = false, crowd = false } = {}) {
  let t = e.len / pace;
  if (hills) {
    let g = e.len ? e.rise / e.len : 0;
    if (e.stairs) g = Math.sign(g || 1) * Math.max(Math.abs(g), e.slope / 100);
    t *= TOBLER_FLAT / (6.0 * Math.exp(-3.5 * Math.abs(g + 0.05)));
  }
  if (crowd) t *= 1 + CROWD_SLOWDOWN * e.crowd;
  return t;
}
function pathEdges(G, path, cost) {
  const out = [];
  for (let i = 0; i + 1 < path.length; i++) {
    const es = G.adj.get(path[i]).filter(e => e.to === path[i + 1]);
    out.push(es.reduce((a, b) => (cost(b) < cost(a) ? b : a)));
  }
  return out;
}
function walkMinutes(G, path, cost, pace, opts) {
  return pathEdges(G, path, cost).reduce((t, e) => t + edgeMinutes(e, pace, opts), 0);
}

// Batch mode: many random trips, every configuration, one row per (trip, configuration).
function mulberry32(a) { return function () { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a);
  t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const BATCH_CONFIGS = [
  { name: "Dijkstra", algo: "dijkstra", heuristic: "zero" },
  { name: "A* straight-line", algo: "astar", heuristic: "haversine" },
  { name: "A* ALT", algo: "astar", heuristic: "alt" },
  { name: "A* Manhattan", algo: "astar", heuristic: "manhattan" },
  { name: "Greedy", algo: "greedy", heuristic: "haversine" },
  { name: "Weighted A*", algo: "wastar", heuristic: "haversine" },
];
function batch(G, opts, { n = 200, seed = 1, w = 1.5, useBuildings = true, configs = BATCH_CONFIGS } = {}) {
  const rnd = mulberry32(seed);
  const pool = useBuildings && G.names.size >= 2 ? [...G.names.keys()].sort() : [...G.coords.keys()].sort();
  const cost = makeCost(opts), scale = hScaleFor(opts), lm = landmarks(G, cost);
  const base = makeCost({});
  const rows = [];
  for (let q = 0; q < n; q++) {
    const s = pool[Math.floor(rnd() * pool.length)];
    let t = s; while (t === s) t = pool[Math.floor(rnd() * pool.length)];
    const opt = search(G, s, t, cost, { algo: "dijkstra" });
    const short = search(G, s, t, base, { algo: "dijkstra" });
    for (const c of configs) {
      const r = c.algo === "dijkstra" ? opt : search(G, s, t, cost, { algo: c.algo, w, heuristic: c.heuristic, scale, lm });
      rows.push({ trip: q, from: G.names.get(s) || s, to: G.names.get(t) || t, config: c.algo === "wastar" ? `${c.name} (w=${w})` : c.name,
        reachable: opt.found, route_m: r.found ? r.length : null, shortest_m: short.length,
        detour_pct: r.found ? 100 * (r.length / short.length - 1) : null,
        cost: r.found ? r.cost : null, optimal: r.found && Math.abs(r.cost - opt.cost) <= 1e-6 * Math.max(1, opt.cost),
        subopt_pct: r.found ? 100 * (r.cost / opt.cost - 1) : null, expanded: r.expanded, dijkstra_expanded: opt.expanded,
        ms: r.ms });
    }
  }
  return rows;
}
function summarizeBatch(rows) {
  const out = [];
  for (const name of [...new Set(rows.map(r => r.config))]) {
    const rs = rows.filter(r => r.config === name && r.reachable);
    const mean = f => rs.length ? rs.reduce((a, r) => a + f(r), 0) / rs.length : 0;
    out.push({ config: name, trips: rows.filter(r => r.config === name).length, reachable: rs.length,
      optimal_pct: rs.length ? 100 * rs.filter(r => r.optimal).length / rs.length : 0,
      mean_subopt_pct: mean(r => r.subopt_pct), max_subopt_pct: Math.max(0, ...rs.map(r => r.subopt_pct)),
      mean_detour_pct: mean(r => r.detour_pct), mean_expanded: mean(r => r.expanded),
      vs_dijkstra: mean(r => r.expanded) / (mean(r => r.dijkstra_expanded) || 1), mean_ms: mean(r => r.ms) });
  }
  return out;
}
function toCSV(rows) {
  if (!rows.length) return "";
  const keys = Object.keys(rows[0]);
  const esc = v => { const s = v === null || v === undefined ? "" : String(v); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
  return [keys.join(","), ...rows.map(r => keys.map(k => esc(r[k])).join(","))].join("\n");
}

class Heap {
  constructor() { this.a = []; }
  get size() { return this.a.length; }
  push(x) { const a = this.a; a.push(x); let i = a.length - 1;
    while (i > 0) { const p = (i - 1) >> 1; if (Heap.lt(a[i], a[p])) { [a[i], a[p]] = [a[p], a[i]]; i = p; } else break; } }
  pop() { const a = this.a, top = a[0], last = a.pop();
    if (a.length) { a[0] = last; let i = 0;
      for (;;) { const l = 2 * i + 1, r = l + 1; let m = i;
        if (l < a.length && Heap.lt(a[l], a[m])) m = l;
        if (r < a.length && Heap.lt(a[r], a[m])) m = r;
        if (m === i) break; [a[i], a[m]] = [a[m], a[i]]; i = m; } }
    return top; }
  static lt(x, y) { return x[0] < y[0] || (x[0] === y[0] && x[1] < y[1]); }
}

function sssp(G, src, cost, reverse) {
  const dist = new Map([[src, 0]]), pq = new Heap(); let tie = 0;
  pq.push([0, tie++, src]);
  const adj = reverse ? G.radj : G.adj;
  while (pq.size) {
    const [d, , u] = pq.pop();
    if (d > dist.get(u)) continue;
    for (const e of adj.get(u) || []) {
      const c = cost(e.edge || e); if (c === Infinity) continue;
      const v = reverse ? e.from : e.to, nd = d + c;
      if (nd < (dist.has(v) ? dist.get(v) : Infinity)) { dist.set(v, nd); pq.push([nd, tie++, v]); }
    }
  }
  return dist;
}

function landmarks(G, cost, k = 4) {
  const nodes = [...G.coords.keys()].sort();
  const sl = (a, b) => haversine(...G.coords.get(a), ...G.coords.get(b));
  const chosen = [nodes.reduce((best, n) => (sl(nodes[0], n) > sl(nodes[0], best) ? n : best), nodes[0])];
  while (chosen.length < k) {
    let best = null, bd = -1;
    for (const n of nodes) { const d = Math.min(...chosen.map(c => sl(c, n))); if (d > bd) { bd = d; best = n; } }
    chosen.push(best);
  }
  return { chosen, from: chosen.map(L => sssp(G, L, cost, false)), to: chosen.map(L => sssp(G, L, cost, true)) };
}

function makeHeuristic(G, goal, kind, scale, lm) {
  const [glat, glon] = G.coords.get(goal);
  const hav = n => { const [a, b] = G.coords.get(n); return scale * haversine(a, b, glat, glon); };
  if (kind === "zero") return () => 0;
  if (kind === "manhattan") return n => { const [a, b] = G.coords.get(n);
    return scale * (haversine(a, b, glat, b) + haversine(glat, b, glat, glon)); };
  if (kind === "alt") return n => {
    let best = hav(n);
    for (let i = 0; i < lm.chosen.length; i++) {
      const fl = lm.from[i], tl = lm.to[i];
      if (tl.has(n) && tl.has(goal)) best = Math.max(best, tl.get(n) - tl.get(goal));
      if (fl.has(goal) && fl.has(n)) best = Math.max(best, fl.get(goal) - fl.get(n));
    }
    return best;
  };
  return hav;
}

// algo: "astar" | "dijkstra" | "greedy" | "wastar". Returns result + an event trace for animation.
function search(G, start, goal, cost, { algo = "astar", w = 1.5, heuristic = "haversine", scale = 1, lm = null } = {}) {
  const t0 = (typeof performance !== "undefined" ? performance : Date).now();
  const [gw, hw] = { astar: [1, 1], dijkstra: [1, 0], greedy: [0, 1], wastar: [1, w] }[algo];
  const h = hw ? makeHeuristic(G, goal, heuristic, scale, lm) : () => 0;
  const g = new Map([[start, 0]]), parent = new Map([[start, null]]), closed = new Set();
  const pq = new Heap(); let tie = 0, generated = 1, maxFrontier = 0;
  pq.push([hw * h(start), tie++, start]);
  const trace = [];
  while (pq.size) {
    maxFrontier = Math.max(maxFrontier, pq.size);
    const [, , u] = pq.pop();
    if (closed.has(u)) continue;
    closed.add(u);
    const opened = [];
    if (u !== goal) {
      for (const e of G.adj.get(u)) {
        const c = cost(e); if (c === Infinity || closed.has(e.to)) continue;
        const ng = g.get(u) + c;
        if (ng < (g.has(e.to) ? g.get(e.to) : Infinity)) {
          g.set(e.to, ng); parent.set(e.to, u); generated++; opened.push(e.to);
          pq.push([gw * ng + hw * h(e.to), tie++, e.to]);
        }
      }
    }
    trace.push({ node: u, opened, frontier: pq.size });
    if (u === goal) break;
  }
  const ms = (typeof performance !== "undefined" ? performance : Date).now() - t0;
  if (!closed.has(goal)) return { found: false, path: [], cost: Infinity, length: Infinity, expanded: closed.size, generated, maxFrontier, trace, ms };
  const path = [goal]; while (parent.get(path[path.length - 1]) !== null) path.push(parent.get(path[path.length - 1]));
  path.reverse();
  let tc = 0, len = 0;
  for (let i = 0; i + 1 < path.length; i++) {
    const es = G.adj.get(path[i]).filter(e => e.to === path[i + 1]);
    const best = es.reduce((a, b) => (cost(b) < cost(a) ? b : a));
    tc += cost(best); len += best.len;
  }
  return { found: true, path, cost: tc, length: len, expanded: closed.size, generated, maxFrontier, trace, ms };
}

function buildGraph(data) {
  const G = { coords: new Map(), names: new Map(), elev: new Map(), adj: new Map(), radj: new Map() };
  for (const n of data.nodes) {
    G.coords.set(n.id, [n.lat, n.lon]); G.adj.set(n.id, []);
    if (n.name) G.names.set(n.id, n.name);
    if (n.elev !== undefined && n.elev !== null) G.elev.set(n.id, n.elev);
  }
  for (const e of data.edges) {
    const edge = { to: e.v, len: e.len, stairs: !!e.stairs, lit: !!e.lit, covered: !!e.covered,
                   slope: e.slope, rise: e.rise, crowd: e.crowd, from: e.u };
    G.adj.get(e.u).push(edge);
    if (!G.radj.has(e.v)) G.radj.set(e.v, []);
    G.radj.get(e.v).push({ from: e.u, edge });
  }
  return G;
}

if (typeof module !== "undefined") module.exports = { buildGraph, search, makeCost, hScaleFor, landmarks, haversine,
  walkMinutes, edgeMinutes, batch, summarizeBatch, toCSV, makeHeuristic, sssp };
