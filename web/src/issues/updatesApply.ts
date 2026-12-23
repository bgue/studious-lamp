// An updates file applied to the loaded issues in the viewer: the status, a "Field update" set (note, time) and `Constraint.Reason`, which Properties shows.
// Pure apart from the callbacks. The file was validated by updates.ts.

import type { FieldTopic } from './fieldTypes';
import { matcher } from './updates';
import type { UpdateEntry } from './updates';
import { UPDATE_SET, UPDATE_STATUSES, UPDATE_TOPIC_STATUS, updateTime, writeUpdateSets } from './updateWords';
import type { UpdateStatus } from './updateWords';

export { UPDATE_SET };
export const VIEWER_STATUS = UPDATE_TOPIC_STATUS;

export interface ApplyPlan {
  apply: Array<{ topic: FieldTopic; entry: UpdateEntry }>;
  counts: Record<UpdateStatus, number>;
  unknown: number;
  /** The issue already holds this mark, or a later one. */
  older: number;
}

export function planUpdates(entries: readonly UpdateEntry[], topics: readonly FieldTopic[]): ApplyPlan {
  const match = matcher(topics);
  const plan: ApplyPlan = { apply: [], counts: { done: 0, notdone: 0, constrained: 0, question: 0 }, unknown: 0, older: 0 };
  for (const entry of entries) {
    const topic = match(entry);
    if (!topic) { plan.unknown++; continue; }
    const had = updateTime(topic);
    if (had !== null && had >= Date.parse(entry.at)) { plan.older++; continue; }
    plan.apply.push({ topic, entry });
    plan.counts[entry.status]++;
  }
  return plan;
}

/** The text of the confirm. */
export function confirmText(name: string, p: ApplyPlan): string {
  const lines = UPDATE_STATUSES.filter((s) => p.counts[s]).map((s) => `${p.counts[s]} set to ${VIEWER_STATUS[s]}`);
  if (p.older) lines.push(`${p.older} already up to date (left as they are)`);
  if (p.unknown) lines.push(`${p.unknown} not in this list (skipped)`);
  return `Apply the field updates of ${name.slice(0, 120)}?\n\n${lines.join('\n') || 'Nothing to apply.'}`;
}

/** Write the sets of an entry onto its issue (the status is set by the caller, so that it is recorded as any status change). */
export const writeUpdateSet = (topic: FieldTopic, entry: UpdateEntry): void => writeUpdateSets(topic, entry);
