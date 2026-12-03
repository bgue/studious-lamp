import { describe, expect, it } from 'vitest';
import { computeSteps, compute } from '../src/partition/compute';
import { createLocator } from '../src/partition/locate';
import { DEFAULT_PARTITION_PARAMS } from '../src/partition/types';
import { makePlant, rng } from './partition-synth';

// Budgets of design section 5, asserted with a 5x allowance for CI (laptop numbers in the comments). Single thread.
const ALLOW = 5;

function timed(input: ReturnType<typeof makePlant>) {
  const g = computeSteps(input, DEFAULT_PARTITION_PARAMS);
  let worst = 0;
  let slices = 0;
  const t0 = performance.now();
  let last = t0;
  for (;;) {
    const r = g.next();
    const t = performance.now();
    worst = Math.max(worst, t - last);
    last = t;
    slices++;
    if (r.done) return { result: r.value, total: t - t0, worst, slices };
  }
}

describe('partition budgets', () => {
  for (const [n, all, slice] of [[5000, 40, 40], [50000, 350, 40]] as const) {
    it(`computes ${n} elements within budget`, () => {
      const input = makePlant({ elements: n, rack: true });
      expect(input.globalIds.length).toBeGreaterThan(n * 0.95);
      timed(input); // warm up
      // no slice over `slice` ms: the viewer runs the steps on the main thread; the best of two runs, so that one noisy run does not fail it
      const run = timed(input);
      const again = timed(input);
      const { result } = run;
      const total = Math.min(run.total, again.total);
      const worst = Math.min(run.worst, again.worst);
      console.log(`partition ${n}: all ${total.toFixed(0)} ms, worst slice ${worst.toFixed(0)} ms`, result.report.perScheme.map((s) => `${s.id} ${s.ms.toFixed(0)}`).join(', '));
      expect(total).toBeLessThan(all * ALLOW);
      expect(worst).toBeLessThan(slice);
      expect(run.slices).toBeGreaterThan(n / 5000);
      // the plant gives units, decks and tag prefixes
      expect(result.set.schemes.map((s) => s.id)).toEqual(expect.arrayContaining(['tagPrefix', 'xyCluster', 'elevationBand']));
      // the stored file stays small
      expect(JSON.stringify(result.stored).length).toBeLessThan(60_000);
    });
  }

  it('locates 5000 issue points in 10 ms (x5)', () => {
    const input = makePlant({ elements: 50000, rack: true });
    const { result } = timed(input);
    const loc = createLocator(result.set, input);
    const r = rng(7);
    for (let i = 0; i < 500; i++) loc.entries({ point: [r() * 400, r() * 400, r() * 13] });
    const t0 = performance.now();
    let hit = 0;
    for (let i = 0; i < 5000; i++) if (loc.entries({ point: [r() * 400, r() * 400, r() * 13] }).length > 0) hit++;
    const ms = performance.now() - t0;
    console.log(`locate 5000 points: ${ms.toFixed(1)} ms`);
    expect(hit).toBeGreaterThan(0);
    expect(ms).toBeLessThan(10 * ALLOW);
    expect(compute(input, DEFAULT_PARTITION_PARAMS).set.hash).toBe(result.set.hash);
  });
});
