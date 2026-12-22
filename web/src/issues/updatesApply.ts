// An updates file applied to the loaded issues in the viewer: the status, and a "Field update" set (note, time) that Properties shows.
// Pure apart from the callbacks. The file was validated by updates.ts.

import type { FieldTopic } from './fieldTypes';
import { matcher } from './updates';
import type { UpdateEntry, UpdateStatus } from './updates';

export const VIEWER_STATUS: Record<UpdateStatus, string> = { done: 'Done', blocked: 'Blocked', info: 'Needs info' };
export const UPDATE_SET = 'Field update';

export interface ApplyPlan {
  apply: Array<{ topic: FieldTopic; entry: UpdateEntry }>;
  counts: Record<UpdateStatus, number>;
  unknown: number;
  /** The issue already holds this mark, or a later one. */
  older: number;
}

export function planUpdates(entries: readonly UpdateEntry[], topics: readonly FieldTopic[]): ApplyPlan {
  const match = matcher(topics);
  const plan: ApplyPlan = { apply: [], counts: { done: 0, blocked: 0, info: 0 }, unknown: 0, older: 0 };
  for (const entry of entries) {
    const topic = match(entry);
    if (!topic) { plan.unknown++; continue; }
    const had = topic.field?.psets?.[UPDATE_SET]?.['At'];
    if (typeof had === 'string' && Date.parse(had) >= Date.parse(entry.at)) { plan.older++; continue; }
    plan.apply.push({ topic, entry });
    plan.counts[entry.status]++;
  }
  return plan;
}

/** The text of the confirm. */
export function confirmText(name: string, p: ApplyPlan): string {
  const lines = (Object.keys(VIEWER_STATUS) as UpdateStatus[]).filter((s) => p.counts[s]).map((s) => `${p.counts[s]} set to ${VIEWER_STATUS[s]}`);
  if (p.older) lines.push(`${p.older} already up to date (left as they are)`);
  if (p.unknown) lines.push(`${p.unknown} not in this list (skipped)`);
  return `Apply the field updates of ${name.slice(0, 120)}?\n\n${lines.join('\n') || 'Nothing to apply.'}`;
}

/** Write the note set of an entry onto its issue (the status is set by the caller, so that it is recorded as any status change). */
export function writeUpdateSet(topic: FieldTopic, entry: UpdateEntry): void {
  const set = { Status: VIEWER_STATUS[entry.status], ...(entry.note ? { Note: entry.note } : {}), At: entry.at };
  topic.field = { ...topic.field, psets: { ...topic.field?.psets, [UPDATE_SET]: set } };
}
