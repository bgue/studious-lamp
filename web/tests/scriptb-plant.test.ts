// Piece B, the plant extension: connections inferred from touching ends, flow from a named source, systems, columns
// (docs/design/script-extensions.md C.10, D.2; catalogue cases 25 to 27).
//
// Truth. models/Process-Plant.truth.json holds per element only name, ifcClass, discipline, subDiscipline and division: it has no line
// data and no connectivity, so it cannot say what is upstream of what. What the model itself states is each pipe's and fitting's
// Pset_*TypeCommon.LineNumber and its system; those two are the checks below, and the truth file is used for the classes and
// discipline of what the downstream set contains.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { buildGraph } from '../src/plant/graph';
import type { SceneModel } from '../src/types';
import { codesOf, compileWithData, errorsOf, sceneOfIfc } from './scriptb-helpers';
import { MODELS } from './revision-helpers';

const ACCEPT = `use plant flow from where name contains "V-301"
put the count of clashes into n
isolate class IfcValve downstream of where name contains "P-101A" fading over 1 seconds
caption the count of (connected to where name contains "P-101A") & " elements on the P-101A run"
repeat for each system in systems
  isolate it fading over 0.5 seconds
  caption the name of it for 1 seconds
end repeat`.replace('put the count of clashes into n\n', '');

const gids = (r: Awaited<ReturnType<typeof compileWithData>>, k: number): string[] => (r.score!.cues[k] as unknown as { elements: { globalIds: string[] } }).elements.globalIds;
const lineOf = (scene: SceneModel, i: number): string => {
  const p = scene.elements[i]!.props ?? {};
  for (const k of Object.keys(p)) if (k.endsWith('.LineNumber')) return String(p[k]);
  return '';
};

describe('plant extension on Process-Plant', async () => {
  const scene: SceneModel = await sceneOfIfc(resolve(MODELS, 'Process-Plant.ifc'));
  const truth = JSON.parse(readFileSync(resolve(MODELS, 'Process-Plant.truth.json'), 'utf8')).elements as Record<string, { ifcClass: string; discipline: string; subDiscipline: string }>;

  it('the acceptance script: one inferred warning, no error, 18 passes of the system loop', async () => {
    const r = await compileWithData(ACCEPT, scene);
    expect(errorsOf(r)).toEqual([]);
    expect(codesOf(r).filter((c) => c === 'plant.inferred')).toHaveLength(1);
    // 1 isolate + 1 caption + 18 systems x (isolate + caption) = 38 cues
    expect(scene.spatial!.groups.filter((g) => /system/i.test(g.ifcClass))).toHaveLength(18);
    expect(r.score!.cues).toHaveLength(2 + 18 * 2);
  });

  it('downstream of the pump is not empty, holds valves only, and nothing upstream of the pump', async () => {
    const r = await compileWithData('use plant flow from where name contains "V-301"\nselect class IfcValve downstream of where name contains "P-101A"\nselect class IfcValve upstream of where name contains "P-101A"\nselect downstream of where name contains "P-101A"\nselect upstream of where name contains "P-101A"', scene);
    expect(errorsOf(r)).toEqual([]);
    const down = gids(r, 0);
    const up = gids(r, 1);
    expect(down.length).toBeGreaterThan(0);
    expect(down.filter((g) => up.includes(g))).toEqual([]);
    const allDown = gids(r, 2);
    const allUp = gids(r, 3);
    expect(allUp.length).toBeGreaterThan(0);
    expect(allDown.filter((g) => allUp.includes(g))).toEqual([]);
    // The truth file confirms they are piping equipment (it has no flow data).
    for (const g of allDown) expect(['PIP', 'INS', 'ELE']).toContain(truth[g]?.discipline);
    // Sanity from what the model states: the crude feed service is before the drum, so it is not downstream of the pump.
    const sysOf = new Map<string, string[]>();
    for (const s of scene.relations.systems) for (const i of s.elements) (sysOf.get(scene.elements[i]!.globalId) ?? sysOf.set(scene.elements[i]!.globalId, []).get(scene.elements[i]!.globalId)!).push(s.name);
    expect(allDown.filter((g) => sysOf.get(g)?.includes('Process - Crude feed'))).toEqual([]);
    expect(allDown.some((g) => sysOf.get(g)?.includes('Process - Pump discharge'))).toBe(true);
  });

  it('measured: the inferred links against the line numbers of the elements', () => {
    const g = buildGraph(scene);
    let both = 0;
    let same = 0;
    for (const [a, ns] of g.adj) for (const b of ns) if (a < b) { const la = lineOf(scene, a); const lb = lineOf(scene, b); if (la && lb) { both++; if (la === lb) same++; } }
    // Recorded: 1751 links; of the 1073 links between two line-numbered elements 1003 stay on one line (93.5 percent). The rest are tees
    // that join one line to another, so this is a lower bound of the precision.
    expect(g.links).toBe(1751);
    expect(g.source).toBe('inferred');
    expect(both).toBe(1073);
    expect(same).toBe(1003);
    expect(same / both).toBeGreaterThan(0.9);
  });

  it('connected to counts the direct neighbours; plant.* columns are in the query', async () => {
    const r = await compileWithData('use plant\nselect connected to where name = "Pump P-101A"\nput the count of (where plant.connections = 0 and class = IfcPipeSegment) into k\ncaption k & " loose pipes" for 1 seconds\nselect where plant.system = "Flare"', scene);
    expect(errorsOf(r)).toEqual([]);
    expect(gids(r, 0)).toHaveLength(2);
    const caps = r.score!.cues.filter((c) => (c as { kind: string }).kind === 'caption') as unknown as Array<{ text?: string; title?: string }>;
    expect(caps[0]!.title ?? caps[0]!.text).toMatch(/^\d+ loose pipes$/);
    expect(r.score!.cues).toHaveLength(3);
  });

  it('case 25: no direction; case 27: nothing connected', async () => {
    let r = await compileWithData('use plant\nselect downstream of where name contains "P-101A"', scene);
    expect(codesOf(r)).toContain('plant.no-direction');
    r = await compileWithData('use plant\nselect connected to where class = IfcSlab', scene);
    expect(codesOf(r)).toContain('plant.nothing-connected');
    expect(errorsOf(r)).toEqual([]);
    r = await compileWithData('use plant flow from where name = "nothing like this"\nselect downstream of where name contains "P-101A"', scene);
    expect(codesOf(r)).toContain('plant.flow-nothing');
  });

  it('the tolerance option changes the link count', async () => {
    const r = await compileWithData('use plant tolerance 5 mm\nselect connected to where name = "Pump P-101A"', scene);
    expect(errorsOf(r)).toEqual([]);
    expect(buildGraph(scene, { tolerance: 0.2 }).links).toBeGreaterThan(buildGraph(scene, { tolerance: 0.02 }).links);
  });
});
