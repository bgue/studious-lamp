// What the crews reported, for the next plan: the updates files of their pages put onto the issues, what waits (constrained, or a question that is open),
// and "this can go on". Pure; tested in tests/dispatch-site.test.ts. The files are untrusted and strictly read (updates.ts, fieldReturn.ts).

import { readReturnUpdates } from '../bcf/fieldReturn';
import { readZip } from '../bcf/zip';
import type { FieldTopic } from '../issues/fieldTypes';
import { UPDATE_LIMITS, matcher, parseUpdates, problemText } from '../issues/updates';
import type { UpdateEntry } from '../issues/updates';
import { CONSTRAINT_SET, UPDATE_LABEL, UPDATE_SET, UPDATE_STATUSES, UPDATE_TOPIC_STATUS, clearConstraint, updateTime, writeUpdateSets } from '../issues/updateWords';
import type { UpdateStatus } from '../issues/updateWords';
import { DispatchError } from './read';

/** A page made before v64: its file has no list of updates, but the viewer can still open it. */
export class OlderPage extends DispatchError {}

const ZIP_BYTES = 200 * 1024 * 1024;
const isZip = (b: Uint8Array): boolean => b[0] === 0x50 && b[1] === 0x4b;

/** The updates in a file that came back from site: the `.json` of Save updates or of `xray responses apply`, or the `.bcfzip` a GPS page sends. */
export async function readSite(name: string, bytes: Uint8Array): Promise<UpdateEntry[]> {
  if (!isZip(bytes)) {
    const r = parseUpdates(bytes);
    if (!r.ok) throw new DispatchError(problemText(name, r.problems));
    return r.doc.updates;
  }
  if (bytes.length > ZIP_BYTES) throw new DispatchError(`${name} is too large.`);
  const no = (why: string): never => { throw new DispatchError(`${name}: ${why}`); };
  let doc: { updates?: unknown } | null = null;
  try {
    const e = readZip(bytes).find((x) => x.name === 'xray-field.json');
    if (e && e.size <= UPDATE_LIMITS.maxBytes) doc = JSON.parse(new TextDecoder().decode(await e.read())) as { updates?: unknown };
  } catch { no('it cannot be read.'); }
  if (!doc) return no('it did not come back from a page of X-ray.');
  if (!Array.isArray(doc.updates)) throw new OlderPage(`${name}: it comes from an older page. Open it in the viewer (Issues > Open BCF) and plan there.`);
  return [...readReturnUpdates(doc.updates)].map(([guid, u]) => ({ key: `guid:${guid}`, guid, n: 0, ...u }));
}

export interface SiteResult { topics: FieldTopic[]; counts: Record<UpdateStatus, number>; unknown: number; older: number }

/** The issues with the updates on them. The latest of each issue counts. The issues given are not changed: the ones with an update are copies. */
export function withUpdates(topics: readonly FieldTopic[], entries: readonly UpdateEntry[]): SiteResult {
  const match = matcher(topics);
  const at = new Map(topics.map((t, i) => [t, i]));
  const out = [...topics];
  const last = new Map<number, UpdateEntry>();
  const unknown = new Set<string>();
  let older = 0;
  for (const e of entries) {
    const t = match(e);
    if (!t) { unknown.add(e.key); continue; }
    const i = at.get(t)!, had = last.get(i);
    if (!had || Date.parse(e.at) >= Date.parse(had.at)) last.set(i, e);
  }
  const counts: Record<UpdateStatus, number> = { done: 0, notdone: 0, constrained: 0, question: 0 };
  for (const [i, e] of last) {
    const had = updateTime(topics[i]!);
    if (had !== null && had > Date.parse(e.at)) { older++; continue; }
    const t = { ...topics[i]!, topicStatus: UPDATE_TOPIC_STATUS[e.status] };
    writeUpdateSets(t, e);
    out[i] = t;
    counts[e.status]++;
  }
  return { topics: out, counts, unknown: unknown.size, older };
}

/** "5 done, 2 not done, 1 constrained". */
export const countsText = (c: Record<UpdateStatus, number>): string => UPDATE_STATUSES.filter((s) => c[s]).map((s) => `${c[s]} ${UPDATE_LABEL[s].toLowerCase()}`).join(', ') || 'none';

export interface Waits { reason: 'constrained' | 'other'; /** "Constrained: Material", or "Question". */ why: string; /** What the crew wrote. */ note: string }

/** Whether an issue waits for the office, and for what. A reason that the source system or the crew gave counts until it is taken away. */
export function waitsFor(t: FieldTopic): Waits | null {
  const ps = t.field?.psets;
  const status = t.topicStatus.trim();
  const reason = String(ps?.[CONSTRAINT_SET]?.['Reason'] ?? '').trim();
  const constrained = /^(constrained|blocked)$/i.test(status) || !!reason;
  if (!constrained && !/^question$/i.test(status)) return null;
  const words = { [UPDATE_TOPIC_STATUS.constrained]: true, [UPDATE_TOPIC_STATUS.question]: true }[String(ps?.[UPDATE_SET]?.['Status'] ?? '')];
  return { reason: constrained ? 'constrained' : 'other', why: constrained ? `Constrained${reason ? `: ${reason}` : ''}` : 'Question', note: words ? String(ps?.[UPDATE_SET]?.['Note'] ?? '') : '' };
}

/** The issue as it is when it can go on: open, with no reason to wait. A copy. */
export function goingOn(t: FieldTopic): FieldTopic {
  const c = { ...t, topicStatus: UPDATE_TOPIC_STATUS.notdone };
  clearConstraint(c);
  return c;
}
