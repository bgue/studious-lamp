import { describe, expect, it } from 'vitest';
import { computeSteps, compute } from '../src/partition/compute';
import { createLocator } from '../src/partition/locate';
import { DEFAULT_PARTITION_PARAMS } from '../src/partition/types';
import { makePlant, rng } from './partition-synth';

// Budgets of design section 5, asserted with a 5x allowance for CI (laptop numbers in the comments). Single thread.
const ALLOW = 5;
const RUNS = 6;
// CPU time of this process in ms (user + system). A machine under load preempts a run and stretches its wall time, not the CPU time it used, so
// the budgets are measured on the CPU clock: they still fail when the code does more work.
const cpuMs = (): number => {
  const u = (globalThis as unknown as { process: { cpuUsage(): { user: number; system: number } } }).process.cpuUsage();
  return (u.user + u.system) / 1000;
};


function timed(input: ReturnType<typeof makePlant>) {
  const g = computeSteps(input, DEFAULT_PARTITION_PARAMS);
  let worst = 0;
  const each: number[] = [];
  let slices = 0;
  const t0 = cpuMs();
  let last = t0;
  for (;;) {
    const r = g.next();
    const t = cpuMs();
    worst = Math.max(worst, t - last);
    each.push(t - last);
    last = t;
    slices++;
    if (r.done) return { result: r.value, total: t - t0, worst, slices, each };
  }
}

describe('partition budgets', () => {
  for (const [n, all, slice] of [[5000, 40, 40], [50000, 350, 40]] as const) {
    it(`computes ${n} elements within budget`, { timeout: 120_000 }, () => {
      const input = makePlant({ elements: n, rack: true });
      expect(input.globalIds.length).toBeGreaterThan(n * 0.95);
      timed(input); // warm up
      // no slice over `slice` ms: the viewer runs the steps on the main thread. Several runs of the same work, so that
      // a machine under load, which stalls a run at random, does not fail it: a real slowdown shows in every run.
      const runs = Array.from({ length: RUNS }, () => timed(input));
      const run = runs[0]!;
      const { result } = run;
      const total = Math.min(...runs.map((r) => r.total));
      // per slice, its fastest run (the steps are the same each run): one slow slice shows in every run, a preempted one in one run only
      const worst = Math.max(...run.each.map((_, i) => Math.min(...runs.map((r) => r.each[i] ?? Infinity))));
      expect(runs.every((r) => r.slices === run.slices)).toBe(true);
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

  it('locates 5000 issue points in 10 ms (x5)', { timeout: 120_000 }, () => {
    const input = makePlant({ elements: 50000, rack: true });
    const { result } = timed(input);
    const loc = createLocator(result.set, input);
    const r = rng(7);
    for (let i = 0; i < 500; i++) loc.entries({ point: [r() * 400, r() * 400, r() * 13] });
    // the same 5000 points each time; the best of several passes, as a loaded machine only ever makes a pass slower
    let hit = 0;
    let ms = Infinity;
    for (let pass = 0; pass < 5; pass++) {
      const rr = rng(11);
      const t0 = cpuMs();
      let h = 0;
      for (let i = 0; i < 5000; i++) if (loc.entries({ point: [rr() * 400, rr() * 400, rr() * 13] }).length > 0) h++;
      ms = Math.min(ms, cpuMs() - t0);
      hit = h;
    }
    console.log(`locate 5000 points: ${ms.toFixed(1)} ms`);
    expect(hit).toBeGreaterThan(0);
    expect(ms).toBeLessThan(10 * ALLOW);
    expect(compute(input, DEFAULT_PARTITION_PARAMS).set.hash).toBe(result.set.hash);
  });
});
