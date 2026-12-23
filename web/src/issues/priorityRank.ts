// How urgent the priority text of an issue is. The texts come from many systems ("1", "P2", "1 - Immediate", "High", "Normal"), so this reads the
// number when there is one and else the usual words. Pure; tested in tests/issues-field-export.test.ts.

/** Priority 1: "1", "P1", "Priority 1", "1 - Immediate", or a word for it (immediate, critical, urgent, emergency). Not "10", not "non-critical". */
export const isPriorityOne = (text: string | undefined): boolean => priorityRank(text) === 1;

/** 1 the most urgent. Without a number: immediate, critical, urgent, emergency 1; high, major 2; low, minor 4; anything else, also none, 3. */
export function priorityRank(text: string | undefined): number {
  const t = (text ?? '').trim().toLowerCase();
  const n = /^(?:p(?:rio(?:rity)?)?)?[\s.:#-]*0*(\d{1,3})(?!\d|\.\d)/.exec(t);
  if (n && Number(n[1]) >= 1) return Number(n[1]);
  if (/\b(?:non|not|un)\b/.test(t)) return 3;
  if (/\b(?:immediate(?:ly)?|critical|urgent|emergency)\b/.test(t)) return 1;
  if (/\b(?:high|highest|major)\b/.test(t)) return 2;
  if (/\b(?:low|lowest|minor|trivial)\b/.test(t)) return 4;
  return 3;
}
