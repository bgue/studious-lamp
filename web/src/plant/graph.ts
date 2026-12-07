// Connectivity of a distribution model (docs/design/script-extensions.md A.5, C.10): a graph of elements, from the ports the file states
// or, when it has none, from ends that touch; flow direction from sources the script names. Pure over a SceneModel: no viewer, no I/O.
//
// Inference. Two elements are linked when the gap between their bounds is at most the tolerance (default 20 mm) AND, for a pipe run
// element (pipe, duct, cable tray and their fittings), the contact lies at one of its ends along its long axis, not along its side.
// Elements of runs that both belong to systems must share one system ("same system when systems exist"); equipment and valves bridge
// systems (a pump joins the suction system to the discharge system).

import type { ElementRecord, SceneModel } from '../types';

export interface PlantGraph {
  /** Neighbours by element id. */
  adj: Map<number, number[]>;
  /** `ports`: the file's own connections; `inferred`: worked out from touching ends. */
  source: 'ports' | 'inferred';
  links: number;
  tolerance: number;
  /** Elements that belong to the graph (distribution elements). */
  nodes: Set<number>;
}

const RUN = /^Ifc(Pipe|Duct|CableCarrier|Cable)(Segment|Fitting)$|^IfcFlow(Segment|Fitting)$/;
const DISTRIBUTION = /^Ifc(Pipe|Duct|CableCarrier|Cable|Flow|Distribution|Valve|Pump|Tank|HeatExchanger|Boiler|Chiller|Compressor|Fan|Filter|Junction|Electric|Interceptor|Sanitary|Fire|Burner|Damper|AirTerminal|Coil|Evaporator|Condenser|Tube|Unitary|WasteTerminal|StackTerminal|Medical|Motor|Transformer|Switching|Protective|Outlet|Actuator|Controller)/;

export const isDistribution = (cls: string): boolean => DISTRIBUTION.test(cls);
/** Pipework and the devices that sit in it: these stay inside one system; equipment (pumps, tanks, exchangers) joins systems. */
const inline = (cls: string): boolean => RUN.test(cls) || /^Ifc(Valve|Damper|Junction|Flow(Meter|Controller)|Sensor|Actuator)/.test(cls);
export const isRun = (cls: string): boolean => RUN.test(cls);

type Box = [number, number, number, number, number, number];

/** The axis a run element is long along, with the width of its ends, or null when it is not a long thin element. */
function longAxis(b: Box): { axis: 0 | 1 | 2; thin: number } | null {
  const ext = [b[3] - b[0], b[4] - b[1], b[5] - b[2]] as const;
  let a: 0 | 1 | 2 = 0;
  if (ext[1] > ext[a]) a = 1;
  if (ext[2] > ext[a]) a = 2;
  const others = [0, 1, 2].filter((i) => i !== a).map((i) => ext[i]!);
  const thin = Math.max(...others);
  return ext[a] > 2 * thin ? { axis: a, thin } : null;
}

const gap = (a: Box, b: Box): number => {
  let g = 0;
  for (let i = 0; i < 3; i++) g = Math.max(g, b[i]! - a[i + 3]!, a[i]! - b[i + 3]!);
  return g;
};

/** Does the contact of `other` with run element `e` lie at an end of `e`? */
function atEnd(e: Box, other: Box, tol: number): boolean {
  const la = longAxis(e);
  if (!la) return true;
  const w = Math.max(tol, la.thin) + tol;
  const i = la.axis;
  // The other box must reach into the end slice of e along its long axis.
  return other[i + 3]! >= e[i]! - tol && other[i]! <= e[i]! + w || other[i]! <= e[i + 3]! + tol && other[i + 3]! >= e[i + 3]! - w;
}

export function sharesSystem(a: number, b: number, sysOf: Map<number, Set<string>>): boolean {
  const sa = sysOf.get(a);
  const sb = sysOf.get(b);
  if (!sa || !sb) return true;
  for (const s of sa) if (sb.has(s)) return true;
  return false;
}

export function systemsOf(scene: SceneModel): Map<number, Set<string>> {
  const m = new Map<number, Set<string>>();
  for (const s of scene.relations.systems) for (const e of s.elements) (m.get(e) ?? m.set(e, new Set()).get(e)!).add(s.name);
  return m;
}

/** The graph: from the file's ports when it has any, else inferred from touching ends. */
export function buildGraph(scene: SceneModel, opts: { tolerance?: number } = {}): PlantGraph {
  const tolerance = opts.tolerance ?? 0.02;
  const sysOf = systemsOf(scene);
  const adj = new Map<number, number[]>();
  const nodes = new Set<number>();
  const add = (a: number, b: number): boolean => {
    if (a === b) return false;
    const la = adj.get(a) ?? adj.set(a, []).get(a)!;
    if (la.includes(b)) return false;
    la.push(b);
    (adj.get(b) ?? adj.set(b, []).get(b)!).push(a);
    return true;
  };
  let links = 0;
  if (scene.relations.ports.length) {
    for (const [a, b] of scene.relations.ports) {
      nodes.add(a); nodes.add(b);
      if (add(a, b)) links++;
    }
    return { adj, source: 'ports', links, tolerance, nodes };
  }
  const els: ElementRecord[] = scene.elements.filter((e) => e.bounds && (isDistribution(e.ifcClass) || sysOf.has(e.id)));
  for (const e of els) nodes.add(e.id);
  // A grid over the boxes grown by the tolerance: pairs are tested only within a cell.
  const cell = 2;
  const grid = new Map<string, ElementRecord[]>();
  const keys = (b: Box): string[] => {
    const out: string[] = [];
    const lo = [0, 1, 2].map((i) => Math.floor((b[i]! - tolerance) / cell));
    const hi = [0, 1, 2].map((i) => Math.floor((b[i + 3]! + tolerance) / cell));
    for (let x = lo[0]!; x <= hi[0]!; x++) for (let y = lo[1]!; y <= hi[1]!; y++) for (let z = lo[2]!; z <= hi[2]!; z++) out.push(`${x},${y},${z}`);
    return out;
  };
  const seen = new Set<string>();
  for (const e of els) {
    const b = e.bounds as Box;
    for (const k of keys(b)) {
      const list = grid.get(k) ?? grid.set(k, []).get(k)!;
      for (const o of list) {
        const pk = o.id < e.id ? `${o.id}:${e.id}` : `${e.id}:${o.id}`;
        if (seen.has(pk)) continue;
        seen.add(pk);
        const ob = o.bounds as Box;
        if (gap(b, ob) > tolerance) continue;
        if (inline(e.ifcClass) && inline(o.ifcClass) && !sharesSystem(e.id, o.id, sysOf)) continue;
        // Contact along the side of a run only counts for a device that sits in it (a valve is drawn over the pipe it is in).
        if (isRun(e.ifcClass) && isRun(o.ifcClass) && (!atEnd(b, ob, tolerance) || !atEnd(ob, b, tolerance))) continue;
        if (add(e.id, o.id)) links++;
      }
      list.push(e);
    }
  }
  return { adj, source: 'inferred', links, tolerance, nodes };
}

/** Breadth-first distance from the sources over the whole graph. */
export function distances(g: PlantGraph, from: Iterable<number>): Map<number, number> {
  const dist = new Map<number, number>();
  let frontier: number[] = [];
  for (const s of from) if (g.nodes.has(s) && !dist.has(s)) { dist.set(s, 0); frontier.push(s); }
  while (frontier.length) {
    const next: number[] = [];
    for (const u of frontier) for (const v of g.adj.get(u) ?? []) if (!dist.has(v)) { dist.set(v, dist.get(u)! + 1); next.push(v); }
    frontier = next;
  }
  return dist;
}

/** Everything reachable from `start` along edges that point away from (dir 1) or towards (dir -1) the source, excluding `start` itself. */
export function along(g: PlantGraph, dist: Map<number, number>, start: Iterable<number>, dir: 1 | -1): Set<number> {
  const out = new Set<number>();
  const own = new Set(start);
  const stack = [...own];
  while (stack.length) {
    const u = stack.pop()!;
    const du = dist.get(u);
    if (du === undefined) continue;
    for (const v of g.adj.get(u) ?? []) {
      const dv = dist.get(v);
      if (dv === undefined || dv !== du + dir || out.has(v) || own.has(v)) continue;
      out.add(v);
      stack.push(v);
    }
  }
  return out;
}

/** Elements linked directly to one of `start` (an end touching an end, or a port connection), excluding `start` itself. */
export function connected(g: PlantGraph, start: Iterable<number>): Set<number> {
  const own = new Set(start);
  const out = new Set<number>();
  for (const u of own) for (const v of g.adj.get(u) ?? []) if (!own.has(v)) out.add(v);
  return out;
}
