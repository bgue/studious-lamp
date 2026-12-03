// `op.run` in the ledger: written by the registry hook for operators that change data (with no private parameter), accepted by the privacy check,
// and replayed by the one `op.run` case of the engine (rerun operators run again and the facts digest is compared; the others are noted).
import { describe, expect, it } from 'vitest';
import { createHeadlessReplayHost } from '../src/ledger/headlessHost';
import { writeLedger } from '../src/ledger/jsonl';
import { privacyProblems } from '../src/ledger/privacy';
import { Ledger } from '../src/ledger/recorder';
import { replayLedger } from '../src/ledger/replay';
import { LEDGER_KINDS } from '../src/ledger/types';
import { createRegistry, replayRecord } from '../src/ops/registry';
import { createServices } from '../src/ops/services';
import type { AnyOp, OpContext, OpOutcome, OpRunRecord } from '../src/ops/types';

const ctx = (via: OpContext['via'] = 'cli'): OpContext => ({
  host: 'cli', via, model: null, selection: { get: () => [], set: () => undefined }, issues: null, partitions: null, services: createServices(),
  io: { read: async () => { throw new Error('no'); }, write: async () => undefined }, viewer: null, signal: new AbortController().signal, progress: () => undefined,
});

function op(over: Partial<AnyOp>, facts: () => Record<string, number | boolean | string>): AnyOp {
  return {
    id: 'demo.tally', label: 'Tally', group: 'Demo', version: 1, effect: 'write', needs: [], undo: 'none', surfaces: ['cli'], ledger: 'run', replay: 'rerun',
    params: { type: 'object', properties: { n: { type: 'integer', default: 1 }, title: { type: 'string', 'x-private': true } }, additionalProperties: false },
    load: async () => ({ execute: (): OpOutcome => ({ ok: true, value: 0, facts: facts() }) }),
    ...over,
  } as AnyOp;
}

async function record(reg = createRegistry()): Promise<string> {
  let tick = 0;
  const ledger = new Ledger({ now: () => new Date(Date.UTC(2026, 10, 30, 9, 0, tick++)), viewer: { version: 'test', release: null, commit: null }, settings: () => ({ params: {}, classify: {} }), config: () => ({}) });
  await ledger.begin([]);
  reg.hooks.ledger = (rec) => ledger.record({ kind: 'op.run', data: rec as unknown as Record<string, unknown> });
  await reg.run('demo.tally', { n: 4, title: 'A private title' }, ctx());
  return (await writeLedger(ledger.header(), ledger.events)).text;
}

describe('op.run in the ledger', () => {
  it('is a ledger kind', () => { expect(LEDGER_KINDS).toContain('op.run'); });

  it('is recorded for a data operator, without the private title, and passes the privacy check', async () => {
    const reg = createRegistry();
    reg.register(op({}, () => ({ n: 4 })));
    const text = await record(reg);
    expect(text).toContain('"op.run"');
    expect(text).not.toContain('private title');
    expect(privacyProblems(text)).toEqual([]);
    const line = text.split('\n').filter(Boolean).map((l) => JSON.parse(l)).find((e) => e.kind === 'op.run');
    expect(line.data).toMatchObject({ op: 'demo.tally', v: 1, via: 'cli', host: 'cli', params: { n: 4 }, ok: true, facts: { n: 4 } });
  });

  it('replay: a rerun operator is run again and the digest compared; a different result is reported', async () => {
    const reg = createRegistry();
    let n = 4;
    reg.register(op({}, () => ({ n })));
    const text = await record(reg);
    const run = (r: typeof reg) => (rec: Record<string, unknown>) => replayRecord(r, ctx('replay'), rec as unknown as OpRunRecord);
    const same = await replayLedger(text, createHeadlessReplayHost([], undefined, run(reg)), { mode: 'reapply' });
    expect(same.applied).toBe(1);
    expect(same.differing).toEqual([]);
    n = 5;
    const differs = await replayLedger(text, createHeadlessReplayHost([], undefined, run(reg)), { mode: 'reapply' });
    expect(differs.applied).toBe(1);
    expect(differs.differing).toHaveLength(1);
    expect(differs.differing[0]).toMatchObject({ kind: 'op.run' });
  });

  it('replay: without a runner, or for a `note` operator, the event is noted; an operator that is gone is skipped with a reason', async () => {
    const reg = createRegistry();
    reg.register(op({}, () => ({ n: 4 })));
    const text = await record(reg);
    const bare = await replayLedger(text, createHeadlessReplayHost([]), { mode: 'reapply' });
    expect(bare.noted).toBeGreaterThanOrEqual(1);
    expect(bare.skipped).toEqual([]);
    const noteReg = createRegistry();
    noteReg.register(op({ replay: 'note' }, () => ({ n: 4 })));
    const noted = await replayLedger(text, createHeadlessReplayHost([], undefined, (rec) => replayRecord(noteReg, ctx('replay'), rec as unknown as OpRunRecord)), { mode: 'reapply' });
    expect(noted.noted).toBeGreaterThanOrEqual(1);
    expect(noted.applied).toBe(0);
    const goneReg = createRegistry();
    const gone = await replayLedger(text, createHeadlessReplayHost([], undefined, (rec) => replayRecord(goneReg, ctx('replay'), rec as unknown as OpRunRecord)), { mode: 'reapply' });
    expect(gone.skipped[0]?.reason).toMatch(/not known/);
  });
});
