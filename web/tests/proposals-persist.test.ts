// Pending proposals persist per model in the work store (next to the issues of the model) and come back after a reload; they stay
// out of `topics` and are dropped by "Clear all" for their model.
import { describe, expect, it } from 'vitest';
import { BcfController } from '../src/bcf/controller';
import { emptyProject } from '../src/bcf/model';
import { modelIdentity } from '../src/markup/model';
import type { MarkupSet, ModelIdentity } from '../src/markup/model';
import { identityKey } from '../src/markup/scope';
import { ProposalService, ProposalStore } from '../src/issues/proposals';
import { WorkPersistence, groupByModel, recordOf } from '../src/work/persist';
import { MemoryWorkBackend, WorkStore } from '../src/work/store';
import { fakeHost, stagedTopic } from './proposals-helpers';

const A: ModelIdentity = modelIdentity('A.ifc', 3, ['g1', 'g2', 'g3']);
const B: ModelIdentity = modelIdentity('B.ifc', 2, ['h1', 'h2']);

function session(model: ModelIdentity, store: WorkStore) {
  const bcf = { project: emptyProject('2.1'), dirty: false, markupRev: 0, get topics() { return bcf.project.topics; }, onChange: (_cb: () => void) => undefined, setStatus: () => undefined, topic: (g: string) => bcf.project.topics.find((t) => t.guid === g), adoptTopics: (t: never[], d: never[] = []) => BcfController.prototype.adoptTopics.call(bcf, t, d), deleteTopic: () => true };
  const sets: MarkupSet[] = [];
  const mk = { sets, onChange: (_cb: () => void) => undefined, get: () => undefined, adoptSet: (s: MarkupSet) => s, deleteSet: () => undefined, setStatus: () => undefined };
  const app = { loaded: {} as object | null, modelName: model.name, controller: { model: { elements: [] as Array<{ globalId: string }> } } };
  app.controller.model.elements = (model.name === 'A.ifc' ? ['g1', 'g2', 'g3'] : ['h1', 'h2']).map((globalId) => ({ globalId }));
  const p = new WorkPersistence(app as never, mk as never, bcf as never, store);
  const proposals = new ProposalStore();
  p.proposals = proposals;
  const host = fakeHost();
  host.capture = (a) => { const t = stagedTopic(a); t.model = { ...model }; return t; };
  const svc = new ProposalService(proposals, host);
  return { p, bcf, proposals, svc, host };
}

describe('proposals in the work store', () => {
  it('groups a proposal with its model and writes it as `proposals`, not `topics`', () => {
    const t = stagedTopic({ title: 'P', globalIds: ['g1'] });
    t.model = { ...A };
    const prop = { id: t.guid, topic: t, globalIds: ['g1'], proposedAt: 1 };
    const g = groupByModel([], [], A, new WeakMap(), [prop]).get(identityKey(A))!;
    expect(g.topics).toEqual([]);
    expect(g.proposals).toEqual([prop]);
    const rec = recordOf(identityKey(A), g, []);
    expect(rec.topics).toEqual([]);
    expect(rec.proposals).toHaveLength(1);
    expect(recordOf(identityKey(A), groupByModel([], [], A).get(identityKey(A)) ?? { model: A, sets: [], topics: [] }, []).proposals).toBeUndefined();
  });

  it('a reload keeps the pending proposals (snapshot bytes too) and not the accepted or discarded ones', async () => {
    const be = new MemoryWorkBackend();
    const one = session(A, new WorkStore(async () => be));
    await one.p.onModel();
    const ids: string[] = [];
    for (const title of ['keep', 'accept', 'discard']) ids.push(((await one.svc.propose({ title, globalIds: ['g1'], say: 's' })) as { proposalId: string }).proposalId);
    one.svc.accept(ids[1]!);
    one.svc.discard(ids[2]!);
    await one.p.save();

    const two = session(A, new WorkStore(async () => be));
    await two.p.onModel();
    expect(two.proposals.all().map((p) => p.topic.title)).toEqual(['keep']);
    const back = two.proposals.all()[0]!;
    expect(back.id).toBe(ids[0]);
    expect(back.globalIds).toEqual(['g1']);
    expect(back.topic.viewpoints[0]!.snapshot).toBeInstanceOf(Uint8Array);
    expect(two.bcf.project.topics).toHaveLength(0); // restored as proposals, not as issues
  });

  it('keeps the proposals of each model apart', async () => {
    const be = new MemoryWorkBackend();
    const a = session(A, new WorkStore(async () => be));
    await a.p.onModel();
    await a.svc.propose({ title: 'on A', say: 's' });
    await a.p.save();
    const b = session(B, new WorkStore(async () => be));
    await b.p.onModel();
    expect(b.proposals.all()).toHaveLength(0);
    await b.svc.propose({ title: 'on B', say: 's' });
    await b.p.save();
    const a2 = session(A, new WorkStore(async () => be));
    await a2.p.onModel();
    expect(a2.proposals.all().map((p) => p.topic.title)).toEqual(['on A']);
  });

  it('removing the last proposal deletes the record', async () => {
    const be = new MemoryWorkBackend();
    const one = session(A, new WorkStore(async () => be));
    await one.p.onModel();
    const r = (await one.svc.propose({ title: 'x', say: 's' })) as { proposalId: string };
    await one.p.save();
    expect(await be.keys()).toHaveLength(1);
    one.svc.discard(r.proposalId);
    await one.p.save();
    expect(await be.keys()).toHaveLength(0);
  });
});
