// Acceptance D.2 (docs/design/script-extensions.md), FZK-Haus with the demo plan and a rev A / rev B pair (the FZK-Haus fixture and its
// edited copy). The demo plan has some elements running late (`lateDays`), so `late at date` is not empty. The union with the look and
// zone scripts is tests/script-final-gate.test.ts. The Process-Plant half is in scriptb-plant.test.ts; the clash count is in scriptb-clash.test.ts
// (the Penetrations panel count cannot be read without a browser: bench/smoke-script-data.mjs measured 45 penetrations on Process-Plant in
// the default scope, the same 45 in the panel and in the script's clash loop, and 18 passes of the system loop).
import { createRequire } from 'node:module';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { buildDemoPlan } from '../src/anim/fourd/demoPlan';
import { clearPlans, registerPlan } from '../src/anim/fourd/plans';
import { setRevisionPort } from '../src/anim/script/ext/revision/port';
import { earlierByName } from '../src/revision/transient';
import { codesOf, compileWithData, errorsOf } from './scriptb-helpers';
import { fzk1, fzk2, loadIfc } from './revision-helpers';

const require_ = createRequire(import.meta.url);
let off: (() => void) | null = null;
beforeEach(() => clearPlans());
afterEach(() => { clearPlans(); off?.(); off = null; });

describe('FZK-Haus with the demo plan and a rev A / rev B pair', async () => {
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
  const SCRIPT = (last: string): string => `use fourd plan "Demo"
use revision "fzk-rev-a.ifc"
tint everything by fourd.percent ramp traffic reversed
legend "Percent complete"
schedule "Demo" over 20 seconds
caption the count of (late at date "2027-03-01") & " elements late on 1 March"
at date "2027-03-01"
  highlight late red
select where class = IfcWallStandardCase and revision.changed
repeat for each change in changes where category = "new"
  fly to it over 1 seconds
end repeat
${last}`;

  it('compiles with no error; the at-date count is a number; the loop visits the new elements', async () => {
    setup();
    const r = await compileWithData(SCRIPT('show deleted'), b.model);
    expect(errorsOf(r)).toEqual([]);
    const cap = r.score!.cues.find((c) => c.kind === 'caption') as unknown as { title: string };
    expect(cap.title).toMatch(/^\d+ elements late on 1 March$/);
    // Recorded: the last quarter of the structure and envelope elements of the demo plan run 70 days late, so they are behind on 1 March.
    expect(Number(cap.title.split(' ')[0])).toBeGreaterThan(0);
    const late = r.score!.cues.filter((c) => c.kind === 'look' && JSON.stringify((c as unknown as { elements: unknown }).elements) === '{"schedule":"behind"}');
    expect(late).toHaveLength(1);
    const flies = r.score!.cues.filter((c) => c.kind === 'camera');
    expect(flies.length).toBeGreaterThan(0);
  });

  it('`hide deleted` in place of the last line is exactly catalogue case 19', async () => {
    setup();
    const r = await compileWithData(SCRIPT('hide deleted'), b.model);
    const errs = r.errors.filter((e) => e.severity === 'error');
    expect(errs).toHaveLength(1);
    expect(errs[0]!.code).toBe('revision.deleted-not-here');
    expect(errs[0]!.message).toBe('`hide deleted` cannot work: deleted elements are not in this model.');
    expect(codesOf(r)).not.toContain('revision.no-earlier');
  });
});
