// The plant extension (docs/design/script-extensions.md A.5, C.10, D.2): connections, flow direction and systems of a distribution model.
//
//   use plant flow from where name contains "V-301"     where the flow starts (a model with no flow direction needs it)
//   use plant tolerance 50 mm                           how close two ends must be to count as touching (default 20 mm)
//   isolate class IfcValve downstream of where name contains "P-101A"
//   select connected to where name contains "P-101A"
//   repeat for each system in systems
//
// Connections come from the file's ports when it has any, else from ends that touch (src/plant/graph.ts). Direction comes from the
// `flow from` option: the edges point away from the source by breadth-first distance. Port flow directions of the loaders are not read.

import { along, buildGraph, connected, distances } from '../../../../plant/graph';
import type { PlantGraph } from '../../../../plant/graph';
import type { SceneModel } from '../../../../types';
import { registerColumns } from '../host';
import { natural, once, warnOnce } from '../clash/shared';
import type { CollectionDef, ColumnDef, CompileCtx, Elements, ExtData, ExtHost, ExtNeed, HelpEntry, ParseCtx, RelationDef, ScriptExtension, Unavailable } from '../types';
import { isPending } from '../types';

export interface SystemRow {
  name: string;
  count: number;
  elements: string[];
}

export interface PlantData {
  graph: PlantGraph;
  scene: SceneModel;
  /** `use plant flow from ...`, resolved when the script compiles (it may name a variable). */
  flow: Elements | null;
  systems: SystemRow[];
  /** By GlobalId: the system names of the element. */
  systemOf: Map<string, string[]>;
  /** Distances from the flow source, once resolved (per compile; see `directed`). */
}

// ---------------------------------------------------------------- the data

function systemRows(scene: SceneModel): SystemRow[] {
  const groups = scene.spatial?.groups.filter((g) => /system/i.test(g.ifcClass) && g.elements.length);
  if (groups?.length) return groups.map((g) => ({ name: g.name, count: g.elements.filter((e) => scene.byGlobalId.has(e)).length, elements: g.elements.filter((e) => scene.byGlobalId.has(e)) }));
  return scene.relations.systems.map((s) => ({ name: s.name, count: s.elements.length, elements: s.elements.map((i) => scene.elements[i]!.globalId) }));
}

export function preparePlant(need: ExtNeed, host: ExtHost): ExtData | Unavailable {
  const model = host.model;
  if (!model) return { unavailable: 'no model is open', hint: 'Open a model, then run the script again.' };
  const scene = model.scene;
  const tol = typeof need.options.tolerance === 'number' ? (need.options.tolerance as number) : 0.02;
  const graph = buildGraph(scene, { tolerance: tol });
  const systems = systemRows(scene);
  const systemOf = new Map<string, string[]>();
  for (const s of systems) for (const g of s.elements) (systemOf.get(g) ?? systemOf.set(g, []).get(g)!).push(s.name);
  const data: PlantData = { graph, scene, flow: (need.options.flow as Elements | undefined) ?? null, systems, systemOf };
  registerColumns(scene, 'plant', COLUMNS, data);
  return data;
}

const usable = (c: CompileCtx): PlantData | null => {
  const d = c.data<PlantData>('plant');
  return isPending(d) ? null : d;
};

const idsOf = (d: PlantData, gids: string[]): number[] => gids.map((g) => d.scene.byGlobalId.get(g)).filter((i): i is number => i !== undefined);
const gidsOf = (d: PlantData, ids: Iterable<number>): Set<string> => new Set([...ids].map((i) => d.scene.elements[i]!.globalId));

function noteInferred(c: CompileCtx, d: PlantData): void {
  if (d.graph.source !== 'inferred') return;
  warnOnce(c, 'inferred', () => c.warn('plant.inferred', c.site(), { mm: Math.round(d.graph.tolerance * 1000), links: d.graph.links }));
}

// ---------------------------------------------------------------- relations

const parseBase = (p: ParseCtx): Elements => p.elementBase();

const connectedTo: RelationDef = {
  words: ['connected', 'to'],
  parse: parseBase,
  resolve(node, c) {
    const d = usable(c);
    if (!d) return new Set<string>();
    noteInferred(c, d);
    const start = c.ids(node as Elements, 'listed');
    const ids = idsOf(d, start).filter((i) => d.graph.nodes.has(i));
    if (!ids.length) {
      const classes = [...new Set(start.map((g) => d.scene.elements[d.scene.byGlobalId.get(g) ?? -1]?.ifcClass).filter(Boolean))].slice(0, 3).join(', ') || 'nothing';
      warnOnce(c, `nothing:${start.length}`, () => c.warn('plant.nothing-connected', c.site(), { count: start.length, classes }));
      return new Set<string>();
    }
    return gidsOf(d, connected(d.graph, ids));
  },
};

/** Distances from the flow source; throws the message when the script did not say where the flow starts. */
function directed(c: CompileCtx, d: PlantData, word: string): Map<number, number> | null {
  if (!d.flow) return once(c, 'no-direction', () => c.err('plant.no-direction', c.site(), { word }));
  const src = idsOf(d, c.ids(d.flow, 'plant flow')).filter((i) => d.graph.nodes.has(i));
  if (!src.length) return once(c, 'flow-nothing', () => c.err('plant.flow-nothing', c.site(), {}));
  return distances(d.graph, src);
}

const flowRelation = (word: 'upstream' | 'downstream', dir: 1 | -1): RelationDef => ({
  words: [word, 'of'],
  parse: parseBase,
  resolve(node, c) {
    const d = usable(c);
    if (!d) return new Set<string>();
    noteInferred(c, d);
    const dist = directed(c, d, `${word} of`);
    if (!dist) return new Set<string>();
    const ids = idsOf(d, c.ids(node as Elements, 'listed')).filter((i) => d.graph.nodes.has(i));
    return gidsOf(d, along(d.graph, dist, ids, dir));
  },
});

// ---------------------------------------------------------------- collection

const systems: CollectionDef<SystemRow> = {
  item: 'system',
  plural: 'systems',
  filter: 'criteria',
  fields: [
    { name: 'name', kind: 'text', describe: 'the name of the system', get: (r) => r.name },
    { name: 'count', kind: 'number', describe: 'how many elements are in it', get: (r) => r.count },
  ],
  orders: {
    name: (rows) => [...rows].sort((a, b) => natural(a.name, b.name)),
    count: (rows) => [...rows].sort((a, b) => b.count - a.count || natural(a.name, b.name)),
  },
  defaultOrder: 'name',
  rows(c) {
    const d = c.data<PlantData>('plant');
    return isPending(d) ? d : d.systems;
  },
  key: (r) => `plant:${r.name}`,
  elements: (r) => r.elements,
  label: (r) => r.name,
};

// ---------------------------------------------------------------- columns

const COLUMNS: ColumnDef[] = [
  { name: 'system', kind: 'text', short: false, describe: 'The system the element is in (several are joined with a comma; empty when none).', get: (g, data) => (data as PlantData).systemOf.get(g)?.join(', ') ?? '' },
  {
    name: 'connections',
    kind: 'number',
    short: false,
    describe: 'How many elements it is connected to.',
    get: (g, data) => {
      const d = data as PlantData;
      const i = d.scene.byGlobalId.get(g);
      return i === undefined ? null : d.graph.adj.get(i)?.length ?? 0;
    },
  },
];

// ---------------------------------------------------------------- help, grammar, messages

const HELP: HelpEntry[] = [
  { id: 'plant.relations', group: 'Plant', syntax: 'connected to <elements> | upstream of <elements> | downstream of <elements>', summary: 'Pipework next to, before or after elements. Connections are read from the ports of the file, or worked out from ends that touch (a warning says so). Upstream and downstream need to know where the flow starts: use plant flow from <elements>.', example: 'use plant flow from where name contains "V-301"\nisolate class IfcValve downstream of where name contains "P-101A"' },
  { id: 'plant.systems', group: 'Plant', syntax: 'repeat for each system in systems [where <filter>] [in order of name|count]', summary: 'Visit each system of the model. `it` is its elements; `the name of it` and `the count of it` read its fields.', example: 'repeat for each system in systems\n  isolate it fading over 0.5 seconds\n  caption the name of it for 1 seconds\nend repeat' },
  { id: 'plant.use', group: 'Plant', syntax: 'use plant [flow from <elements>] [tolerance <length>]', summary: 'Where the flow starts, and how close two ends must be to touch (default 20 mm).', example: 'use plant flow from where name contains "V-301" tolerance 50 mm' },
  { id: 'plant.columns', group: 'Plant', syntax: 'plant.system | plant.connections', summary: 'Columns of every element for criteria and `tint ... by`.', example: 'select where plant.connections = 0 and class = IfcPipeSegment' },
];

const EBNF = `PlantRelation ::= "connected" "to" ElemBase
                | ( "upstream" | "downstream" ) "of" ElemBase
PlantOption   ::= "flow" "from" ElemBase | "tolerance" Length
PlantLoop     ::= "repeat" "for" "each" "system" "in" "systems" ( "where" Criteria )? ( "in" "order" "of" ( "name" | "count" ) ( "descending" )? )?
PlantColumn   ::= "plant.system" | "plant.connections"`;

export const PLANT_EXTENSION: ScriptExtension = {
  ns: 'plant',
  title: 'Plant',
  summary: 'Connections, flow direction and systems of a distribution model.',
  options: [
    {
      name: 'flow',
      plural: 'flow sources',
      once: 'says where the flow starts once',
      usage: 'use plant flow from where name = "P-101A"',
      parse(p: ParseCtx): Elements {
        const t = p.cursor.peek();
        if (!t || t.type !== 'word' || t.text.toLowerCase() !== 'from') throw p.fail('syntax.expected-word', { word: '`from`', after: '`flow`' }, t);
        p.cursor.next();
        return p.elementBase();
      },
    },
    {
      name: 'tolerance',
      plural: 'tolerances',
      once: 'sets one tolerance',
      usage: 'use plant tolerance 50 mm',
      parse(p: ParseCtx): number {
        const len = p.length();
        if (len.v.k !== 'num') throw p.fail('syntax.expected-word', { word: 'a number of millimetres', after: '`tolerance`' }, len);
        const f = len.unit === 'mm' ? 0.001 : len.unit === 'cm' ? 0.01 : 1;
        return len.v.v * f;
      },
    },
  ],
  relations: [connectedTo, flowRelation('upstream', -1), flowRelation('downstream', 1)],
  collections: [systems as CollectionDef<unknown>],
  columns: COLUMNS,
  prepare: preparePlant,
  diagnostics: {
    'plant.no-direction': { severity: 'error', message: '`{word}` needs to know which way the flow goes, and this model does not say (it has no ports with a flow direction).', hint: 'Say where the flow starts, at the top: use plant flow from where name = "P-101A". `connected to` works without it.' },
    'plant.flow-nothing': { severity: 'error', message: 'The flow source matches no pipe, valve or other distribution element.', hint: 'Check the name in `use plant flow from ...`, or use `select ...` to see what it matches.' },
    'plant.inferred': { severity: 'warning', message: 'This model has no ports, so connections are worked out from ends that touch within {mm} mm ({links} links).', hint: 'Check the result on a run you know. Change the distance with: use plant tolerance 50 mm.' },
    'plant.nothing-connected': { severity: 'warning', message: 'Nothing is connected to these {count} elements.', hint: 'Only distribution elements (pipes, ducts, fittings, valves, pumps and the like) have connections; these are {classes}.' },
  },
  help: HELP,
  // No `examples`: the Script tab lists them in its example menu and compiles each one without a model, where these scripts can only say "worked out when the script runs". The help entries carry the examples.
  grammar: { ebnf: EBNF, keywords: ['plant', 'flow', 'tolerance', 'connected', 'upstream', 'downstream', 'system', 'systems'] },
};
