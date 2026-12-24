// The words of an update from site, shared by both kinds of field page, the updates file (updates.ts), the BCF return (src/bcf/fieldReturn.ts)
// and the viewer. An update says where the work stands: Done, Not done, Constrained (with a reason from a fixed list) or Question.
// Pure and small: the field runtime bundles it. Design: docs/design/register-and-responses.md, section 2.

export const UPDATE_STATUSES = ['done', 'notdone', 'constrained', 'question'] as const;
export type UpdateStatus = (typeof UPDATE_STATUSES)[number];

/** The label of the button, and the status the update gives the issue. Only Done closes it. */
export const UPDATE_LABEL: Record<UpdateStatus, string> = { done: 'Done', notdone: 'Not done', constrained: 'Constrained', question: 'Question' };
export const UPDATE_TOPIC_STATUS: Record<UpdateStatus, string> = { done: 'Done', notdone: 'Open', constrained: 'Constrained', question: 'Question' };

/** Why work is constrained: key and label, in the order of the list. */
export const REASONS = [
  ['access', 'Access'], ['material', 'Material'], ['equipment', 'Equipment'], ['labour', 'Labour'], ['earlier-work', 'Earlier work not finished'],
  ['design', 'Design or information'], ['permit', 'Permit'], ['safety', 'Safety'], ['weather', 'Weather'], ['other', 'Other'],
] as const;
export type Reason = (typeof REASONS)[number][0];
export const isReason = (v: unknown): v is Reason => REASONS.some((r) => r[0] === v);
export const reasonLabel = (r: Reason | undefined): string => REASONS.find((x) => x[0] === r)?.[1] ?? '';

/** "Constrained: Material". */
export const updateText = (s: UpdateStatus, r?: Reason): string => (s === 'constrained' && r ? `${UPDATE_LABEL[s]}: ${reasonLabel(r)}` : UPDATE_LABEL[s]);

/** The key of an issue as the pages and this file say it: `source:externalId` in lower case, else `guid:<guid>`. */
export const keyOf = (e: { source?: string; externalId?: string; guid: string }): string =>
  (e.externalId ? `${(e.source ?? '').trim().toLowerCase()}:${e.externalId.trim().toLowerCase()}` : `guid:${e.guid.trim().toLowerCase()}`);

/** The property sets an update writes on its issue. */
export const UPDATE_SET = 'Field update';
export const CONSTRAINT_SET = 'Constraint';

type Psets = Record<string, Record<string, unknown>>;
interface WithPsets { field?: { psets?: Psets } }

/** The time of the update the issue holds, or null. */
export function updateTime(t: WithPsets): number | null {
  const at = t.field?.psets?.[UPDATE_SET]?.['At'];
  const ms = typeof at === 'string' ? Date.parse(at) : NaN;
  return Number.isFinite(ms) ? ms : null;
}

/** Write an update onto its issue: the "Field update" set, and `Constraint.Reason`, which an update that is not constrained clears. */
export function writeUpdateSets(t: WithPsets, u: { status: UpdateStatus; reason?: Reason; note?: string; at: string }): void {
  const psets: Psets = { ...t.field?.psets };
  psets[UPDATE_SET] = { Status: UPDATE_TOPIC_STATUS[u.status], ...(u.note ? { Note: u.note } : {}), At: u.at };
  t.field = { ...t.field, psets } as typeof t.field;
  setConstraint(t, u.status === 'constrained' && u.reason ? reasonLabel(u.reason) : '');
}

/** Set `Constraint.Reason`, or take it away (an empty reason). Other properties of the set stay. */
export function setConstraint(t: WithPsets, reason: string): void {
  const psets: Psets = { ...t.field?.psets };
  const { Reason: _old, ...rest } = psets[CONSTRAINT_SET] ?? {};
  if (reason) psets[CONSTRAINT_SET] = { ...rest, Reason: reason };
  else if (Object.keys(rest).length) psets[CONSTRAINT_SET] = rest;
  else delete psets[CONSTRAINT_SET];
  t.field = { ...t.field, psets } as typeof t.field;
}
export const clearConstraint = (t: WithPsets): void => setConstraint(t, '');
