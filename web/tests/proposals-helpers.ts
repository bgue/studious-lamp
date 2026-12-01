import { newGuid, nowIso } from '../src/bcf/model';
import type { BcfTopic } from '../src/bcf/model';
import type { ProposalHost, ValidArgs } from '../src/issues/proposals';

export const KNOWN = ['g1', 'g2', 'g3', 'g4', 'g5', 'g6', 'g7', 'g8'];

export function stagedTopic(a: ValidArgs, author = 'unknown'): BcfTopic {
  const vp = newGuid();
  return {
    guid: newGuid(), topicType: a.type ?? 'Issue', topicStatus: 'Draft', title: a.title, labels: ['agent'], referenceLinks: [], creationDate: nowIso(),
    creationAuthor: author, headerFiles: [], documentReferences: [], relatedTopics: [], comments: [],
    ...(a.priority ? { priority: a.priority } : {}), ...(a.description ? { description: a.description } : {}),
    viewpoints: [{ guid: vp, snapshot: new Uint8Array([0x89, 0x50, 0x4e, 0x47, 9]), snapshotMime: 'image/png', data: { guid: vp, camera: { kind: 'perspective', position: [1, 2, 3], direction: [0, 1, 0], up: [0, 0, 1], fov: 45, aspect: 1.5 }, selection: a.globalIds.map((ifcGuid) => ({ ifcGuid })), visibility: null, coloring: [], clipping: [], lines: [] } } as never],
  } as BcfTopic;
}

export interface FakeHost extends ProposalHost {
  now: () => number;
  clock: { t: number };
  adopted: BcfTopic[];
  records: Array<{ kind: string; guid: string; what: Record<string, unknown> }>;
  project: BcfTopic[];
  model: boolean;
}

export function fakeHost(): FakeHost {
  const clock = { t: 1_000_000 };
  const h: FakeHost = {
    clock, adopted: [], records: [], project: [], model: true,
    hasModel: () => h.model,
    hasGlobalId: (g) => KNOWN.includes(g),
    capture: (a) => stagedTopic(a),
    inScope: () => true,
    adopt: (t) => { h.adopted.push(t); h.project.push(t); },
    record: (kind, t, what) => { h.records.push({ kind, guid: t.guid, what }); },
    topics: () => h.project,
    now: () => clock.t,
  };
  return h;
}
