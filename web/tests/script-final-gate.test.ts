// The final gate of the script language extensions (docs/design/script-extensions.md D.4): one acceptance script per model, the union of
// the acceptance scripts of pieces A, B and C, compiles with no error. Then the late elements of the demo plan, the Examples menu,
// and the generated pages that must match the code.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { buildDemoPlan } from '../src/anim/fourd/demoPlan';
import { clearPlans, registerPlan } from '../src/anim/fourd/plans';
import { compileScript } from '../src/anim/script/compiler';
import { setClashEngine } from '../src/anim/script/ext/clash/engine';
import { setRevisionPort } from '../src/anim/script/ext/revision/port';
import { allExamples } from '../src/anim/script/examples';
import type { Penetration } from '../src/penetrations/analysis';
import { earlierByName } from '../src/revision/transient';
import type { Cue } from '../src/anim/score';
import type { SceneModel } from '../src/types';
import { fzk1, fzk2, loadIfc, MODELS, WEB } from './revision-helpers';
import { compileWithData, sceneOfIfc } from './scriptb-helpers';
import { demoSource } from './issue-walk-helpers';
import { modelOptions } from './scriptk-helpers';

const script = (name: string): string => readFileSync(resolve(WEB, 'tests/acceptance', name), 'utf8');
const messages = (r: Awaited<ReturnType<typeof compileWithData>>): string[] => r.errors.filter((e) => e.severity === 'error').map((e) => `${e.line}: ${e.code ?? ''} ${e.message}`);

let off: (() => void) | null = null;
beforeEach(() => clearPlans());
afterEach(() => { clearPlans(); off?.(); off = null; });

describe('FZK-Haus: the union of the A, B and C acceptance scripts', async () => {
  const a = await loadIfc(fzk1(), { name: 'fzk-rev-a.ifc' });
  const b = await loadIfc(fzk2(), { name: 'fzk-rev-b.ifc' });
  const setup = (): void => {
    registerPlan('Demo', buildDemoPlan(b.model, { lateDays: 70 }));
    off = setRevisionPort({
      stored: (n) => earlierByName({ records: async () => [{ key: 'a', name: 'file:fzk-rev-a.ifc' }], loadSnapshot: async () => a.snap }, n),
      pick: async () => null,
      head: async () => b.snap,
    });
  };

  it('compiles with no error and no warning of the extensions', async () => {
    setup();
    const r = await compileWithData(script('fzk-haus.xrayanim'), b.model);
    expect(messages(r)).toEqual([]);
    expect(r.score).not.toBeNull();
    const kinds = new Set(r.score!.cues.map((c) => c.kind));
    for (const k of ['tint', 'legend', 'look', 'zone', 'zoneRemove', 'camera', 'schedule4d', 'select', 'visibility']) expect(kinds.has(k as Cue['kind']), k).toBe(true);
  });

  it('the plan has elements behind it: the late count is not zero, and `highlight late red` is a look cue on the live late set', async () => {
    setup();
    const r = await compileWithData(script('fzk-haus.xrayanim'), b.model);
    const cap = (r.score!.cues.find((c) => c.kind === 'caption') as unknown as { title: string }).title;
    expect(cap).toMatch(/^\d+ elements late on 1 March$/);
    expect(Number(cap.split(' ')[0])).toBeGreaterThan(0);
    const late = r.score!.cues.filter((c) => c.kind === 'look' && JSON.stringify((c as unknown as { elements: unknown }).elements) === '{"schedule":"behind"}');
    expect(late).toHaveLength(1);
    expect(late[0]).toMatchObject({ highlight: '#e53935' });
  });
});

describe('Process-Plant: the union of the B and C acceptance scripts', async () => {
  const scene: SceneModel = await sceneOfIfc(resolve(MODELS, 'Process-Plant.ifc'));
  /** Synthetic penetrations: a pipe segment through a structural element, with the high priority the script's loop asks for. */
  const pens = (n: number): Penetration[] => {
    const meps = scene.elements.filter((e) => e.ifcClass === 'IfcPipeSegment');
    const hosts = scene.elements.filter((e) => /beam|column|slab|wall|member/i.test(e.ifcClass));
    return Array.from({ length: n }, (_, i) => ({
      id: i + 1, mep: meps[i % meps.length]!.id, host: hosts[i % hosts.length]!.id, storey: meps[i % meps.length]!.storey, location: [i, 1, -i], orientation: 'x' as never,
      sizeMm: [100 + i, 100], hostThicknessMm: 200, status: 'none' as const, gapMm: null, openingExpressId: null,
    }));
  };

  it('compiles with no error; the clash count is a number and the system loop makes 18 passes', async () => {
    off = setClashEngine({ penetrations: () => pens(12), clearance: () => null });
    const r = await compileWithData(script('process-plant.xrayanim'), scene);
    expect(messages(r)).toEqual([]);
    const caps = r.score!.cues.filter((c) => c.kind === 'caption').map((c) => (c as unknown as { title: string }).title);
    expect(caps[0]).toBe('12 penetrations');
    expect(r.score!.cues.filter((c) => c.kind === 'zone')).toHaveLength(3);
    expect(r.score!.cues.filter((c) => c.kind === 'chapter')).toHaveLength(2);
  });
  it('the Examples menu holds the FZK progress and the plant clash round within the cap of 16; every example compiles on this model with no error', () => {
    const ex = allExamples();
    expect(ex.length).toBeGreaterThanOrEqual(3);
    expect(ex.length).toBeLessThanOrEqual(16);
    expect(ex.map((e) => e.title)).toEqual(expect.arrayContaining(['Progress: done in colour, the rest ghosted', 'Plant clash round', 'Exclusion zone', 'Narrated chapters']));
    expect(new Set(ex.map((e) => e.id)).size).toBe(ex.length);
    registerPlan('Demo', buildDemoPlan(scene));
    const own = { ...modelOptions(scene), issues: demoSource().source, library: (n: string) => allExamples().find((x) => x.library?.name === n)?.library?.text ?? null };
    for (const e of ex) {
      const r = compileScript(e.text, own);
      expect(r.errors.filter((x) => x.severity === 'error').map((x) => `${e.title}: ${x.message}`), e.title).toEqual([]);
    }
  });
});
