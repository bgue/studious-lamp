// A recorded FZK-Haus ledger for the replay tests: rules-only classification, a few decisions, then an id export. Deterministic: fixed times,
// fixed commit id. The recorder is used as the viewer's plugin uses it, with the event data in the shape of plugins/ledger.ts.
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { classifyModel } from '../src/classify/batch';
import { defaultSchema } from '../src/classify/schema';
import { configRegistry } from '../src/config/sections';
import { computeIdentities } from '../src/identity/compute';
import { packResult, resultsDigest } from '../src/ledger/digest';
import { identityEventData } from '../src/ledger/derive';
import type { DerivedInput } from '../src/ledger/derive';
import { createHeadlessReplayHost } from '../src/ledger/headlessHost';
import { writeLedger } from '../src/ledger/jsonl';
import { Ledger } from '../src/ledger/recorder';
import { loadNodeModel } from '../src/ledger/nodeModels';
import { LEDGER_SCHEMA } from '../src/ledger/types';
import { modelIfc, wasmPath } from './ifcsave-helpers';

export const NAME = 'AC20-FZK-Haus.ifc';
export const FZK_PATH = modelIfc(NAME);
export const sha256Of = (b: Uint8Array): string => createHash('sha256').update(b).digest('hex');
const CONCRETE = /^Ifc(Wall|Slab|Column|Beam|Stair)/;

export interface Recorded {
  text: string;
  sha256: string;
  input: DerivedInput;
  /** The configuration the ledger was recorded under. */
  config: Record<string, unknown>;
}

export async function recordFzk(): Promise<Recorded> {
  const bytes = new Uint8Array(readFileSync(FZK_PATH));
  const sha256 = sha256Of(bytes);
  const input = await loadNodeModel({ name: NAME, bytes }, wasmPath);
  const schema = defaultSchema();
  const config = configRegistry.collect();
  let tick = 0;
  const ledger = new Ledger({
    now: () => new Date(Date.UTC(2026, 10, 30, 9, 0, tick++)),
    viewer: { version: 'test', release: null, commit: null },
    settings: () => ({ params: {}, classify: { provider: 'off', rulesMode: 'final', schemaUrl: '' } }),
    config: () => configRegistry.collect(),
  });
  await ledger.begin([{ file: NAME, sha256, bytes: bytes.length, schema: 'IFC4', elements: input.model.elements.length }]);
  ledger.record({ kind: 'model.load', data: { file: NAME, sha256, bytes: bytes.length, schema: 'IFC4', elements: input.model.elements.length } });

  // rules-only classification, recorded as plugins/ledger.ts records a run
  const run = await classifyModel(input.model, { schema, facets: ['discipline'], provider: null });
  const rows = run.results.map(packResult);
  ledger.record({
    kind: 'classify.run',
    data: {
      provider: 'off', modelIds: [], revision: null, decisionMode: null, rulesMode: 'final', minConfidence: schema.minConfidence, calibration: 'auto', seed: null,
      rules: true, scope: { kind: 'all', elements: run.inputs.length },
      counts: { results: run.results.length, bySource: run.stats.models, calls: 0, failed: 0, needsReview: run.stats.needsReview, aborted: false },
      digest: resultsDigest(run.results), resultsStored: true, results: rows,
    },
  });

  // two confirmations and one correction, committed together; the digest comes from the same engine that replays them
  const host = createHeadlessReplayHost([{ name: NAME, sha256, model: input.model }], schema);
  await host.adoptRun(rows);
  const [a, b, c] = run.results;
  const other = schema.disciplines.find((d) => d.code !== c!.discipline.code)!.code;
  const state = (r: typeof a): Record<string, unknown> => ({ discipline: r!.discipline.code, subDiscipline: r!.subDiscipline?.code ?? null, division: r!.masterformat?.division ?? null });
  const steps = [
    { gid: a!.id, action: 'confirm', before: state(a), after: state(a) },
    { gid: b!.id, action: 'confirm', before: state(b), after: state(b) },
    { gid: c!.id, action: 'correct', before: state(c), after: { ...state(c), discipline: other, subDiscipline: null, division: null } },
  ] as const;
  for (const s of steps) {
    const p = await host.propose({ gid: s.gid, action: s.action, before: s.before, after: s.after, unsure: false });
    if (p) throw new Error(p);
  }
  const time = '2026-11-30T09:30:00.000Z';
  const committed = await host.commit('first pass', { id: 'c-0001', time });
  if ('problem' in committed) throw new Error(committed.problem);
  for (const s of steps) ledger.record({ kind: `review.${s.action}`, target: { gid: s.gid, file: sha256 }, data: { action: s.action, before: s.before, after: s.after } });
  ledger.record({ kind: 'review.commit', data: { commitId: 'c-0001', time, note: 'first pass', changes: 3, facetChanges: 0, origin: 'review', digest: host.digest() } });

  // the id export of the concrete elements
  const identity = input.identity!;
  const computed = await computeIdentities({ mesh: identity.mesh, shift: identity.shift, elements: identity.elements, files: [NAME], include: (e) => CONCRETE.test(e.ifcClass) }, (config['identity'] as { resolution: number }).resolution);
  ledger.record({
    kind: 'export.concrete',
    data: {
      exportId: 'xr-test', scheme: 'xr-uid/1', resolutionMm: computed.resolutionMm, elements: computed.records.length, sources: [{ name: NAME, sha256 }], warnings: [], outputs: [],
      identity: identityEventData({ sources: [{ sha256 }], elements: computed.records.map((r) => ({ source: r.source, globalId: r.globalId, uid: r.uid })) }),
    },
  });
  const written = await writeLedger(ledger.header(), ledger.events);
  return { text: written.text, sha256, input, config };
}

/** A ledger text with one line changed (a value edited inside an event line). */
export function tamper(text: string, lineNo: number, from: string, to: string): string {
  const lines = text.split('\n');
  if (!lines[lineNo - 1]!.includes(from)) throw new Error(`line ${lineNo} has no "${from}"`);
  lines[lineNo - 1] = lines[lineNo - 1]!.replace(from, to);
  return lines.join('\n');
}

export { LEDGER_SCHEMA };
