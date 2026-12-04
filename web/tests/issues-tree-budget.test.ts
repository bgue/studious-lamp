// The issue tree for 5,000 issues builds and flattens fast enough to rebuild on every change (no cache).
import { describe, expect, it } from 'vitest';
import { buildIssueTree, flattenIssueTree } from '../src/issues/issueTree';
import { topic } from './field-helpers-a';

describe('issue tree budget', () => {
  it('builds Level › Type › Status for 5,000 issues in under 150 ms (best of 3)', () => {
    const types = ['RFI', 'Punch', 'Inspection', 'Work order'];
    const status = ['Open', 'In progress', 'Closed'];
    const ts = Array.from({ length: 5000 }, (_, i) => {
      const t = topic({ title: `Issue ${i}` });
      t.topicType = types[i % 4]!;
      t.topicStatus = status[i % 3]!;
      t.pinNumber = i + 1;
      t.field = { ...(t.field ?? {}), level: { name: `L${i % 12}` } } as never;
      return t;
    });
    let best = Infinity;
    let rows = 0;
    for (let k = 0; k < 3; k++) {
      const t0 = performance.now();
      const roots = buildIssueTree(ts, { levels: ['level', 'type', 'status'] });
      rows = flattenIssueTree(roots, new Set()).length;
      best = Math.min(best, performance.now() - t0);
    }
    console.log(`issue tree 5000: ${best.toFixed(1)} ms, ${rows} rows`);
    expect(rows).toBeGreaterThan(5000);
    expect(best).toBeLessThan(150);
  });
});
