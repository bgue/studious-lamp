// Agent issue proposals: validation, caps, dedupe, accept and discard, list, ledger records. Pure: a fake host stands in for the viewer.
import { describe, expect, it } from 'vitest';
import { PROPOSAL_LIMITS } from '../src/mcp/protocol';
import type { BridgeError, IssueProposeResult } from '../src/mcp/protocol';
import { ProposalService, ProposalStore, TITLE_MAX, dedupeKey, isError, validateArgs } from '../src/issues/proposals';
import { privacyProblems } from '../src/ledger/privacy';
import { fakeHost } from './proposals-helpers';

const make = () => {
  const host = fakeHost();
  const store = new ProposalStore();
  return { host, store, svc: new ProposalService(store, host) };
};
const ok = (x: IssueProposeResult | BridgeError): IssueProposeResult => {
  if (isError(x)) throw new Error(`${x.code}: ${x.message}`);
  return x;
};

describe('validation', () => {
  it('needs a non-empty title of at most 200 characters', async () => {
    const { svc } = make();
    expect(await svc.propose({ title: '   ', say: 's' })).toMatchObject({ code: 'bad_args' });
    expect(await svc.propose({ title: 'x'.repeat(TITLE_MAX + 1), say: 's' })).toMatchObject({ code: 'bad_args' });
    expect(await svc.propose({ title: 'x'.repeat(TITLE_MAX), say: 's' })).toMatchObject({ deduped: false });
    expect(await svc.propose({ title: 5 as never, say: 's' })).toMatchObject({ code: 'bad_args' });
  });
  it('checks the priority against the enum', async () => {
    const { svc } = make();
    expect(await svc.propose({ title: 'a', priority: 'Urgent' as never, say: 's' })).toMatchObject({ code: 'bad_args' });
    for (const p of ['Low', 'Normal', 'High', 'Critical'] as const) expect(await svc.propose({ title: `t ${p}`, priority: p, say: 's' })).toMatchObject({ deduped: false });
  });
  it('names the first few unknown GlobalIds', async () => {
    const { svc } = make();
    const r = await svc.propose({ title: 'a', globalIds: ['g1', 'x1', 'x2', 'x3', 'x4', 'x5', 'x6', 'x7'], say: 's' });
    expect(r).toMatchObject({ code: 'bad_args' });
    const m = (r as { message: string }).message;
    expect(m).toContain('x1, x2, x3, x4, x5');
    expect(m).not.toContain('x6');
    expect(m).toContain('7 GlobalIds');
  });
  it('rejects malformed globalIds and fields', () => {
    expect(validateArgs({ title: 'a', globalIds: 'g1' as never, say: '' }, () => true)).toMatchObject({ code: 'bad_args' });
    expect(validateArgs({ title: 'a', description: 3 as never, say: '' }, () => true)).toMatchObject({ code: 'bad_args' });
    expect(validateArgs({ title: ' a ', description: ' d ', say: '' }, () => true)).toEqual({ title: 'a', description: 'd', globalIds: [] });
  });
  it('answers no_model without a model', async () => {
    const { svc, host } = make();
    host.model = false;
    expect(await svc.propose({ title: 'a', say: 's' })).toMatchObject({ code: 'no_model' });
  });
});

describe('caps', () => {
  it('allows 10 per rolling 60 s, then answers limit; the window slides', async () => {
    const { svc, host } = make();
    for (let i = 0; i < PROPOSAL_LIMITS.perCall; i++) ok(await svc.propose({ title: `p${i}`, say: 's' }));
    const r = await svc.propose({ title: 'one more', say: 's' });
    expect(r).toMatchObject({ code: 'limit' });
    expect((r as { message: string }).message).toMatch(/10 proposals per minute/);
    host.clock.t += 59_000;
    expect(await svc.propose({ title: 'still no', say: 's' })).toMatchObject({ code: 'limit' });
    host.clock.t += 1_001;
    expect(await svc.propose({ title: 'now yes', say: 's' })).toMatchObject({ deduped: false });
  });
  it('allows 25 pending, then answers limit; accepting or discarding frees room', async () => {
    const { svc, host } = make();
    for (let i = 0; i < PROPOSAL_LIMITS.pending; i++) {
      host.clock.t += 7_000; // 8-9 per minute, under the per-call cap
      ok(await svc.propose({ title: `p${i}`, say: 's' }));
    }
    expect(svc.pending()).toHaveLength(25);
    host.clock.t += 7_000;
    const r = await svc.propose({ title: 'p25', say: 's' });
    expect(r).toMatchObject({ code: 'limit' });
    expect((r as { message: string }).message).toContain('25');
    expect(svc.discard(svc.pending()[0]!.id)).toBe(true);
    expect(await svc.propose({ title: 'p25', say: 's' })).toMatchObject({ deduped: false, pending: 25 });
  });
  it('does not count a deduped call against either cap', async () => {
    const { svc } = make();
    ok(await svc.propose({ title: 'same', say: 's' }));
    for (let i = 0; i < 30; i++) expect(await svc.propose({ title: 'same', say: 's' })).toMatchObject({ deduped: true });
    expect(await svc.propose({ title: 'other', say: 's' })).toMatchObject({ deduped: false });
  });
});

describe('dedupe', () => {
  it('uses the trimmed, case-folded title and the sorted GlobalId set', () => {
    expect(dedupeKey('  Clash A ', ['g2', 'g1'])).toBe(dedupeKey('clash a', ['g1', 'g2', 'g1']));
    expect(dedupeKey('clash a', ['g1'])).not.toBe(dedupeKey('clash a', ['g1', 'g2']));
    expect(dedupeKey('clash a', [])).not.toBe(dedupeKey('clash b', []));
  });
  it('returns the existing id with deduped:true and keeps one row', async () => {
    const { svc } = make();
    const a = ok(await svc.propose({ title: 'Duct hits beam', globalIds: ['g2', 'g1'], say: 's' }));
    const b = ok(await svc.propose({ title: '  DUCT hits BEAM ', globalIds: ['g1', 'g2'], priority: 'High', say: 's' }));
    expect(b).toMatchObject({ proposalId: a.proposalId, deduped: true, pending: 1 });
    expect(ok(await svc.propose({ title: 'Duct hits beam', globalIds: ['g1'], say: 's' })).deduped).toBe(false);
    expect(svc.pending()).toHaveLength(2);
  });
  it('does not dedupe against an accepted one (it is a topic then)', async () => {
    const { svc } = make();
    const a = ok(await svc.propose({ title: 'x', say: 's' }));
    svc.accept(a.proposalId);
    expect(ok(await svc.propose({ title: 'x', say: 's' })).deduped).toBe(false);
  });
});

describe('accept and discard', () => {
  it('accept makes a normal topic: label agent, status Draft, viewpoint and snapshot kept', async () => {
    const { svc, host } = make();
    const r = ok(await svc.propose({ title: 'Leak', globalIds: ['g1'], priority: 'High', say: 's' }));
    expect(host.project).toHaveLength(0);
    const guid = svc.accept(r.proposalId)!;
    expect(guid).toBe(r.proposalId);
    expect(svc.pending()).toHaveLength(0);
    const t = host.project[0]!;
    expect(t).toMatchObject({ title: 'Leak', topicStatus: 'Draft', priority: 'High' });
    expect(t.labels).toEqual(['agent']);
    expect(t.viewpoints[0]!.snapshot).toBeInstanceOf(Uint8Array);
    expect(t.viewpoints[0]!.data!.selection).toEqual([{ ifcGuid: 'g1' }]);
    expect(svc.accept(r.proposalId)).toBeNull();
  });
  it('discard drops it and never reaches the project', async () => {
    const { svc, host } = make();
    const r = ok(await svc.propose({ title: 'Leak', say: 's' }));
    expect(svc.discard(r.proposalId)).toBe(true);
    expect(svc.discard(r.proposalId)).toBe(false);
    expect(svc.pending()).toHaveLength(0);
    expect(host.project).toHaveLength(0);
  });
  it('accept all and discard all', async () => {
    const { svc, host } = make();
    for (const n of ['a', 'b', 'c']) await svc.propose({ title: n, say: 's' });
    expect(svc.acceptAll()).toBe(3);
    expect(host.project.map((t) => t.title)).toEqual(['a', 'b', 'c']);
    for (const n of ['d', 'e']) await svc.propose({ title: n, say: 's' });
    expect(svc.discardAll()).toBe(2);
    expect(svc.pending()).toHaveLength(0);
    expect(host.project).toHaveLength(3);
  });
});

describe('list', () => {
  it('lists topics and proposals with kind and the summary fields; includeProposals:false and limit', async () => {
    const { svc, host } = make();
    const a = ok(await svc.propose({ title: 'Acc', globalIds: ['g1', 'g2'], priority: 'Low', say: 's' }));
    svc.accept(a.proposalId);
    const p = ok(await svc.propose({ title: 'Pend', globalIds: ['g3'], say: 's' }));
    const all = svc.list({});
    expect(all.truncated).toBe(false);
    expect(all.issues).toEqual([
      { id: a.proposalId, title: 'Acc', status: 'Draft', priority: 'Low', labels: ['agent'], elements: 2, kind: 'topic' },
      { id: p.proposalId, title: 'Pend', status: 'Draft', labels: ['agent'], elements: 1, kind: 'proposal' },
    ]);
    expect(svc.list({ includeProposals: false }).issues.map((i) => i.kind)).toEqual(['topic']);
    expect(svc.list({ limit: 1 })).toMatchObject({ truncated: true });
    expect(svc.list({ limit: 1 }).issues).toHaveLength(1);
    expect(host.project).toHaveLength(1);
  });
});

describe('ledger', () => {
  it('records creation, accept and discard with data.via "agent", on existing kinds only', async () => {
    const { svc, host } = make();
    const a = ok(await svc.propose({ title: 'A', say: 's' }));
    const b = ok(await svc.propose({ title: 'B', say: 's' }));
    svc.accept(a.proposalId);
    svc.discard(b.proposalId);
    expect(host.records.map((r) => [r.kind, r.what['via'], r.what['change'] ?? 'create'])).toEqual([
      ['issue.create', 'agent', 'create'], ['issue.create', 'agent', 'create'], ['issue.update', 'agent', 'accept'], ['issue.update', 'agent', 'discard'],
    ]);
    const lines = host.records.map((r) => JSON.stringify({ kind: r.kind, data: { guid: r.guid, title: 'A', ...r.what } })).join('\n');
    expect(privacyProblems(lines)).toEqual([]);
  });
});

describe('store', () => {
  it('adopt skips known ids and malformed entries', async () => {
    const { svc, store } = make();
    const a = ok(await svc.propose({ title: 'A', say: 's' }));
    const mine = store.get(a.proposalId)!;
    expect(store.adopt([mine, { id: 'z' } as never, null as never])).toBe(0);
    const other = new ProposalStore();
    expect(other.adopt([mine])).toBe(1);
    expect(other.get(a.proposalId)!.topic.title).toBe('A');
  });
});
